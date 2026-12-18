"""Opt-in local HTTP surface for bounded CSV ingestion and quality results."""
from __future__ import annotations

import hashlib
import json
import logging
from urllib.parse import unquote
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from fraudlens.csv_pipeline.contracts import (
    MAX_SOURCE_BYTES,
    IdempotencyRequest,
    JobKind,
    MonitoringRequestContract,
    PreparationRequestContract,
)
from fraudlens.csv_pipeline.lineage import reproduce_prediction, resolve_prediction_lineage
from fraudlens.csv_pipeline.observability import emit_service_event, operations_snapshot, safe_code
from fraudlens.csv_pipeline.registry import release_readiness
from fraudlens.csv_pipeline.repository import (
    CsvPipelineRepository,
    EmptyDatasetError,
    IdempotencyConflict,
    QueueCapacityError,
    RepositoryError,
)
from fraudlens.csv_pipeline.settings import PipelineSettings
from fraudlens.security import (
    InvalidMediaTypeError,
    PayloadTooLargeError,
    is_disallowed_binary_upload,
    read_bounded_json,
    require_json_content_type,
    validate_local_host,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/csv-pipeline/v1', tags=['csv-pipeline'])


def _error(status: int, code: str, message: str, retryable: bool = False) -> JSONResponse:
    return JSONResponse(status_code=status, content={
        'error': {'code': code, 'message': message, 'retryable': retryable},
    })


def _enabled(request: Request) -> tuple[PipelineSettings, CsvPipelineRepository] | JSONResponse:
    settings: PipelineSettings = request.app.state.csv_pipeline_settings
    if not settings.enabled:
        return _error(404, 'pipeline_disabled', 'CSV pipeline is disabled.')
    if not validate_local_host(request):
        return _error(403, 'origin_not_allowed', 'Request host is not allowed.')
    return settings, request.app.state.csv_pipeline_repository


def _mutation_guard(request: Request, settings: PipelineSettings) -> JSONResponse | None:
    if request.headers.get('sec-fetch-site', '').strip().lower() == 'cross-site':
        return _error(403, 'origin_not_allowed', 'Request origin is not allowed.')
    if request.headers.get('origin') not in settings.allowed_origins:
        return _error(403, 'origin_not_allowed', 'Request origin is not allowed.')
    if request.headers.get('x-fraudlens-client') != 'csv-ui-v1':
        return _error(403, 'client_not_allowed', 'CSV client header is required.')
    return None


def _job_payload(row: dict[str, object]) -> dict[str, object]:
    return {
        'job_id': row['id'], 'kind': row['kind'], 'status': row['status'],
        'stage': row['stage'], 'attempt': row['attempt'], 'reason': row['reason'],
        'dataset_id': row['dataset_id'],
        'run_id': row['id'] if row['kind'] == JobKind.PREPARATION.value else None,
        'counts': row['counts'],
        'created_at': row['created_at_utc'], 'updated_at': row['updated_at_utc'],
    }


@router.post('/uploads')
async def upload(request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    settings, repository = initialized
    blocked = _mutation_guard(request, settings)
    if blocked:
        return blocked
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'text/csv':
        return _error(415, 'unsupported_media_type', 'Upload must use text/csv.')
    if request.headers.get('x-csv-schema') != 'csv-transactions-v1' or request.headers.get('x-synthetic-data') != 'true':
        return _error(422, 'invalid_request', 'Required CSV upload headers are invalid.')
    key = request.headers.get('idempotency-key', '')
    try:
        IdempotencyRequest(idempotency_key=key, request_fingerprint='0' * 64)
    except ValidationError:
        return _error(422, 'invalid_request', 'Idempotency-Key is invalid.')
    content_length = request.headers.get('content-length')
    if content_length is not None:
        try:
            if int(content_length) > MAX_SOURCE_BYTES:
                return _error(413, 'source_too_large', 'CSV upload exceeds the source size limit.')
        except ValueError:
            return _error(422, 'invalid_request', 'Content-Length is invalid.')
    chunks: list[bytes] = []
    size = 0
    try:
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_SOURCE_BYTES:
                return _error(413, 'source_too_large', 'CSV upload exceeds the source size limit.')
            chunks.append(chunk)
    except Exception as exc:
        logger.warning('CSV upload stream failed (%s)', type(exc).__name__)
        return _error(503, 'storage_unavailable', 'CSV upload could not be accepted.', True)
    try:
        source = b''.join(chunks)
        if not source:
            return _error(422, 'invalid_request', 'CSV upload body must not be empty.')
        if is_disallowed_binary_upload(source):
            return _error(415, 'unsupported_media_type', 'Upload must contain plain UTF-8 CSV text.')
        identical = repository.upload_exists_for_content(source, key)
        filename = request.headers.get('x-upload-filename')
        if filename is not None:
            from fraudlens.coverage.models import safe_label
            filename = safe_label(unquote(filename, errors='strict'), 180)
        receipt = repository.submit_upload(source, idempotency_key=key, filename=filename)
    except IdempotencyConflict:
        return _error(409, 'idempotency_conflict', 'Idempotency-Key is bound to different content.')
    except QueueCapacityError:
        return _error(429, 'queue_full', 'CSV pipeline queue is full.', True)
    except (OSError, RepositoryError):
        logger.error('CSV upload persistence failed')
        return _error(503, 'storage_unavailable', 'CSV upload could not be accepted.', True)
    except (ValidationError, ValueError, TypeError):
        return _error(422, 'invalid_request', 'CSV upload request is invalid.')
    status = 200 if identical else 202
    return JSONResponse(status_code=status, content={
        'job_id': str(receipt.id), 'status': receipt.status.value, 'dataset_id': None,
    })


@router.get('/jobs/{job_id}')
def get_job(job_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    details = repository.get_job_details(job_id)
    return _error(404, 'not_found', 'Job not found.') if details is None else _job_payload(details)


@router.post('/jobs/{job_id}/retry')
async def retry(job_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    settings, repository = initialized
    blocked = _mutation_guard(request, settings)
    if blocked:
        return blocked
    key = request.headers.get('idempotency-key', '')
    try:
        IdempotencyRequest(idempotency_key=key, request_fingerprint='0' * 64)
    except ValidationError:
        return _error(422, 'invalid_request', 'Idempotency-Key is invalid.')
    try:
        body = await read_bounded_json(request, 1024)
    except PayloadTooLargeError:
        return _error(413, 'source_too_large', 'Retry request exceeds the size limit.')
    except Exception:
        return _error(422, 'invalid_request', 'Retry body must be an empty JSON object.')
    if body != {}:
        return _error(422, 'invalid_request', 'Retry body must be an empty JSON object.')
    try:
        details, queued = repository.retry_job(job_id, key)
    except KeyError:
        return _error(404, 'not_found', 'Job not found.')
    except IdempotencyConflict:
        return _error(409, 'idempotency_conflict', 'Idempotency-Key is already bound.')
    except ValueError:
        return _error(409, 'job_not_retryable', 'Job is not eligible for retry.')
    return JSONResponse(status_code=202 if queued else 200, content={
        'job_id': details['id'], 'status': details['status'], 'dataset_id': details['dataset_id'],
    })


@router.get('/datasets/{dataset_id}/quality')
def quality(dataset_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    dataset = repository.get_dataset(dataset_id)
    if dataset is None:
        return _error(404, 'not_found', 'Dataset not found.')
    counts = {name: dataset[name] for name in (
        'source_count', 'accepted_count', 'rejected_count', 'duplicate_count',
    )}
    reason_counts: dict[str, int] = {}
    # Aggregation is performed with SQL so public reporting remains bounded by row count.
    with repository.connection() as connection:
        rows = connection.execute(
            'SELECT primary_reason, count(*) AS n FROM row_outcomes '
            'WHERE dataset_id=? AND primary_reason IS NOT NULL GROUP BY primary_reason ORDER BY primary_reason',
            (str(UUID(dataset_id)),),
        ).fetchall()
    reason_counts = {row['primary_reason']: row['n'] for row in rows}
    return {'dataset_id': dataset_id, 'empty': bool(dataset['empty']), 'counts': counts,
            'reason_counts': reason_counts, 'quality_digest': dataset['quality_digest']}


@router.get('/datasets/{dataset_id}/rows')
def rows(dataset_id: str, request: Request, offset: int = 0, limit: int = 100, outcome: str | None = None):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    if set(request.query_params) - {'offset', 'limit', 'outcome'}:
        return _error(422, 'invalid_request', 'Rows query contains an unsupported field.')
    try:
        UUID(dataset_id)
        page = repository.list_row_outcomes(dataset_id, outcome=outcome, offset=offset, limit=limit)
    except (ValueError, TypeError):
        return _error(422, 'invalid_request', 'Rows query is invalid.')
    except Exception as exc:
        logger.error('CSV rows query failed (%s)', type(exc).__name__)
        return _error(404, 'not_found', 'Dataset not found.')
    if repository.get_dataset(dataset_id) is None:
        return _error(404, 'not_found', 'Dataset not found.')
    return {'items': [item.model_dump(mode='json') for item in page.items],
            'total': page.total, 'offset': page.offset, 'limit': page.limit}


@router.post('/datasets/{dataset_id}/preparations')
async def submit_preparation(dataset_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    settings, repository = initialized
    blocked = _mutation_guard(request, settings)
    if blocked:
        return blocked
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json':
        return _error(415, 'unsupported_media_type', 'Preparation request must use application/json.')
    key = request.headers.get('idempotency-key', '')
    try:
        IdempotencyRequest(idempotency_key=key, request_fingerprint='0' * 64)
        UUID(dataset_id)
        body = await read_bounded_json(request, 4096)
        declaration = PreparationRequestContract.model_validate(body)
    except PayloadTooLargeError:
        return _error(413, 'source_too_large', 'Preparation request exceeds the size limit.')
    except Exception:
        return _error(422, 'invalid_request', 'Preparation request is invalid.')
    config_digest = hashlib.sha256(
        b'csv-preparation-v1|hi-small-temporal-v1'
    ).hexdigest()
    try:
        receipt = repository.submit_preparation(
            dataset_id,
            idempotency_key=key,
            coverage_start_utc=declaration.coverage_start_utc,
            coverage_end_utc=declaration.coverage_end_utc,
            continuous=declaration.continuous,
            synthetic=declaration.synthetic,
            config_digest=config_digest,
        )
    except EmptyDatasetError:
        return _error(409, 'empty_dataset', 'Dataset has no accepted records to prepare.')
    except KeyError:
        return _error(404, 'not_found', 'Dataset not found.')
    except IdempotencyConflict:
        return _error(409, 'idempotency_conflict', 'Idempotency-Key is bound to different preparation input.')
    except QueueCapacityError:
        return _error(429, 'queue_full', 'CSV pipeline queue is full.', True)
    except (ValueError, TypeError):
        return _error(404, 'not_found', 'Dataset not found.')
    except (OSError, RepositoryError):
        logger.error('CSV preparation could not be queued')
        return _error(503, 'storage_unavailable', 'Preparation could not be accepted.', True)
    return JSONResponse(status_code=202, content={
        'job_id': str(receipt.id), 'run_id': str(receipt.id), 'status': receipt.status.value,
    })


@router.get('/runs/{run_id}')
def get_run(run_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    result = repository.get_preparation_request(run_id)
    if result is None:
        return _error(404, 'not_found', 'Preparation run not found.')
    job_status = result['job_status']
    status = result['status'] if job_status == 'succeeded' else job_status
    return {
        'run_id': result['id'],
        'dataset_id': result['dataset_id'],
        'status': status,
        'coverage': {
            'coverage_start_utc': result['coverage_start_utc'],
            'coverage_end_utc': result['coverage_end_utc'],
            'continuous': bool(result['continuous']),
            'synthetic': bool(result['synthetic']),
        },
        'counts': {
            'accepted_count': result['accepted_count'],
            'rejected_count': result['rejected_count'],
            'duplicate_count': result['duplicate_count'],
            'feature_count': result['feature_count'],
            'warmup_count': result['warmup_count'],
            'scoreable_count': result['scoreable_count'],
        },
        'scoring_eligible': bool(result['scoring_eligible']),
        'first_scoreable_at_utc': result['first_scoreable_at_utc'],
        'feature_digest': result['feature_digest'],
        'reason': result['job_reason'],
    }


@router.get('/runs/{run_id}/features')
def get_run_features(run_id: str, request: Request, offset: int = 0, limit: int = 100):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    if set(request.query_params) - {'offset', 'limit'}:
        return _error(422, 'invalid_request', 'Feature query contains an unsupported field.')
    try:
        return repository.list_feature_records(run_id, offset=offset, limit=limit)
    except KeyError:
        return _error(404, 'not_found', 'Preparation run not found.')
    except RuntimeError:
        return _error(409, 'not_ready', 'Feature publication is not complete.')
    except (ValueError, TypeError):
        return _error(422, 'invalid_request', 'Feature query is invalid.')


@router.get('/operations')
def operations(request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    if set(request.query_params) - {'limit'} or len(request.query_params.getlist('limit')) > 1:
        return _error(422, 'invalid_request', 'Operations query is invalid.')
    try:
        limit_text = request.query_params.get('limit', '20')
        if not limit_text.isascii() or not limit_text.isdecimal():
            raise ValueError('invalid limit')
        limit = int(limit_text)
        if not 1 <= limit <= 100:
            raise ValueError('invalid limit')
    except ValueError:
        return _error(422, 'invalid_request', 'Operations limit must be between 1 and 100.')
    try:
        return operations_snapshot(repository, limit=limit)
    except Exception:
        emit_service_event('OPERATIONS_UNAVAILABLE')
        return _error(503, 'pipeline_unavailable', 'Operations are temporarily unavailable.', True)


async def _submit_monitoring(request: Request, source_id: str, *, prediction: bool):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    settings, repository = initialized
    blocked = _mutation_guard(request, settings)
    if blocked:
        return blocked
    try:
        UUID(source_id)
        if request.query_params or request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json':
            raise ValueError('invalid monitoring request')
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 1024:
                raise ValueError('monitoring request exceeds bounded envelope')
            body.extend(chunk)
        declaration = MonitoringRequestContract.model_validate(json.loads(body))
        preparation_id = source_id
        if prediction:
            run = repository.get_prediction_request(source_id)
            if run is None:
                raise KeyError('source_not_found')
            preparation_id = run['preparation_id']
        receipt = repository.submit_monitoring(
            preparation_id=preparation_id, reference_id=declaration.reference_id,
            prediction_run_id=source_id if prediction else None,
            idempotency_key=request.headers.get('idempotency-key', ''),
        )
        return JSONResponse(status_code=202, content=receipt)
    except IdempotencyConflict:
        return _error(409, 'idempotency_conflict', 'Monitoring key conflicts with existing input.')
    except QueueCapacityError:
        return _error(429, 'queue_full', 'CSV pipeline queue is full.', True)
    except KeyError:
        return _error(404, 'not_found', 'Monitoring source was not found.')
    except (ValueError, TypeError) as exc:
        if str(exc) == 'monitoring_version_mismatch':
            return _error(409, 'version_mismatch', 'Reference and target versions are incompatible.')
        if str(exc) == 'monitoring_source_not_ready':
            return _error(409, 'not_ready', 'Monitoring source is not complete.')
        return _error(422, 'invalid_request', 'Monitoring request is invalid.')
    except Exception:
        emit_service_event('MONITORING_UNAVAILABLE')
        return _error(503, 'pipeline_unavailable', 'Monitoring could not be accepted.', True)


@router.post('/runs/{run_id}/monitoring')
async def monitor_preparation(run_id: str, request: Request):
    return await _submit_monitoring(request, run_id, prediction=False)


@router.post('/prediction-runs/{prediction_run_id}/monitoring')
async def monitor_prediction(prediction_run_id: str, request: Request):
    return await _submit_monitoring(request, prediction_run_id, prediction=True)


@router.get('/monitoring/{monitoring_id}')
def get_monitoring(monitoring_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    try:
        UUID(monitoring_id)
        if request.query_params:
            raise ValueError('unsupported query')
    except ValueError:
        return _error(422, 'invalid_request', 'Monitoring identifier or query is invalid.')
    try:
        pending = repository.get_monitoring_request(monitoring_id)
        receipt = repository.get_monitoring_report(monitoring_id) if pending is None or pending['status'] == 'succeeded' else None
        if receipt is None and pending is None:
            return _error(404, 'not_found', 'Monitoring report was not found.')
        if pending is not None and pending['status'] == 'succeeded' and receipt is None:
            raise RuntimeError('missing publication')
        return {
            'monitoring_id': monitoring_id,
            'job_id': None if pending is None else pending['job_id'],
            'reference_id': receipt['requested_reference_id'] if pending is None else pending['reference_id'],
            'target_preparation_id': receipt['preparation_id'] if pending is None else pending['preparation_id'],
            'target_prediction_run_id': receipt['prediction_run_id'] if pending is None else pending['prediction_run_id'],
            'status': receipt['status'] if receipt is not None else pending['status'],
            'reason': receipt['reason'] if receipt is not None else safe_code(pending['reason']),
            'report': None if receipt is None else receipt['report'],
        }
    except Exception:
        emit_service_event('MONITORING_UNAVAILABLE')
        return _error(503, 'pipeline_unavailable', 'Monitoring report is temporarily unavailable.', True)


@router.get('/releases')
def releases(request: Request):
    """Expose path-free release metadata and trusted active-model readiness."""
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    try:
        return release_readiness(repository)
    except Exception as exc:
        logger.error('CSV release readiness check failed (%s)', type(exc).__name__)
        return _error(503, 'pipeline_unavailable', 'Model release readiness is unavailable.', True)


@router.post('/runs/{run_id}/predictions')
async def submit_predictions(run_id: str, request: Request):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    settings, repository = initialized
    blocked = _mutation_guard(request, settings)
    if blocked:
        return blocked
    key = request.headers.get('idempotency-key', '')
    try:
        require_json_content_type(request)
        IdempotencyRequest(idempotency_key=key, request_fingerprint='0'*64)
        body = await read_bounded_json(request, 1024)
        if not isinstance(body, dict) or set(body) != {'release_id'} or not isinstance(body['release_id'], str):
            raise ValueError('closed request body required')
        receipt = repository.submit_prediction(run_id, release_id=body['release_id'], idempotency_key=key)
    except InvalidMediaTypeError:
        return _error(415, 'unsupported_media_type', 'Prediction request must use application/json.')
    except PayloadTooLargeError:
        return _error(413, 'source_too_large', 'Prediction request exceeds the size limit.')
    except ValueError as exc:
        if str(exc) == 'preparation_ineligible':
            return _error(409, 'scoring_ineligible', 'Preparation is not eligible for scoring.')
        return _error(422, 'invalid_request', 'Prediction request is invalid.')
    except IdempotencyConflict:
        return _error(409, 'idempotency_conflict', 'Idempotency-Key is bound to different prediction input.')
    except QueueCapacityError:
        return _error(429, 'queue_full', 'CSV pipeline queue is full.', True)
    except KeyError:
        return _error(404, 'not_found', 'Preparation or release not found.')
    except Exception as exc:
        logger.error('Prediction request could not be queued (%s)', type(exc).__name__)
        return _error(503, 'pipeline_unavailable', 'Prediction request could not be accepted.', True)
    return JSONResponse(status_code=202, content=receipt)


@router.get('/prediction-runs/{prediction_run_id}/predictions')
def get_predictions(prediction_run_id: str, request: Request, offset: int = 0, limit: int = 100):
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    if set(request.query_params) - {'offset', 'limit'}:
        return _error(422, 'invalid_request', 'Prediction query contains an unsupported field.')
    try:
        run = repository.get_prediction_request(prediction_run_id)
        if run is None:
            return _error(404, 'not_found', 'Prediction run not found.')
        page = repository.list_predictions(prediction_run_id, offset=offset, limit=limit)
    except RuntimeError:
        return _error(409, 'not_ready', 'Prediction publication is not complete.')
    except (ValueError, TypeError):
        return _error(422, 'invalid_request', 'Prediction page is invalid.')
    items = [{
        'prediction_id': row['prediction_id'], 'event_id': row['event_id'],
        'source_record_number': row['record_number'], 'occurred_at_utc': row['occurred_at_utc'],
        'raw_risk_score': row['raw_score'], 'calibrated_score': row['calibrated_score'],
        'calibration_status': row['calibration_status'], 'calibration_id': row['calibration_id'],
        'raw_threshold': row['raw_threshold'], 'review_status': row['review_status'],
        'model_id': run['model_id'], 'model_sha256': run['model_sha256'],
        'manifest_sha256': run['manifest_sha256'], 'feature_version': run['feature_version'],
        'feature_digest': run['feature_digest'], 'release_id': run['release_id'],
        'input_digest': run['source_digest'], 'config_digest': run['config_digest'],
        'code_digest': run['code_digest'], 'environment_digest': run['environment_digest'],
        'synthetic_data': True,
    } for row in page['items']]
    return {**page, 'items': items}


@router.get('/evaluations/{evaluation_id}')
def get_calibration_evaluation(evaluation_id: str, request: Request):
    """Expose completed aggregate-only evaluation reports; no labels or paths."""
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    if request.query_params:
        return _error(422, 'invalid_request', 'Evaluation query contains an unsupported field.')
    report = repository.get_calibration_evaluation_report(evaluation_id)
    if report is None:
        return _error(404, 'not_found', 'Calibration evaluation report was not found.')
    # Return only aggregate metrics and closed disposition. Authorization refs,
    # row identifiers, local paths and repository internals are not public.
    aggregate = dict(report['report'])
    for private_field in ('authorization_ref', 'base_hashes_before', 'base_hashes_after'):
        aggregate.pop(private_field, None)
    return {
        'evaluation_id': report['evaluation_id'],
        'protocol_id': report['protocol_id'],
        'candidate_eligible': report['candidate_eligible'],
        'status': report['status'],
        'created_at_utc': report['created_at_utc'],
        'report': aggregate,
    }


@router.get('/prediction-runs/{prediction_run_id}/lineage')
def get_prediction_lineage(prediction_run_id: str, request: Request):
    """Resolve path-free input, feature, model, release and history receipts."""
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    try:
        return resolve_prediction_lineage(repository, prediction_run_id)
    except KeyError:
        return _error(404, 'not_found', 'Prediction run lineage was not found.')
    except ValueError:
        return _error(409, 'lineage_unresolved', 'Prediction lineage could not be verified.')
    except OSError:
        return _error(409, 'artifact_integrity_failed', 'A referenced artifact failed integrity verification.')
    except Exception as exc:
        logger.error('Prediction lineage could not be resolved (%s)', type(exc).__name__)
        return _error(503, 'pipeline_unavailable', 'Prediction lineage is unavailable.', True)


@router.get('/prediction-runs/{prediction_run_id}/replay')
def replay_prediction(prediction_run_id: str, request: Request):
    """Verify stored prediction bytes and reproduce the semantic digest."""
    initialized = _enabled(request)
    if isinstance(initialized, JSONResponse):
        return initialized
    _, repository = initialized
    try:
        receipt = reproduce_prediction(repository, prediction_run_id)
        return receipt.safe_receipt()
    except KeyError:
        return _error(404, 'not_found', 'Completed prediction run was not found.')
    except ValueError:
        return _error(409, 'replay_mismatch', 'Stored prediction semantic digest does not match.')
    except OSError:
        return _error(409, 'artifact_integrity_failed', 'Stored prediction result failed integrity verification.')
    except Exception as exc:
        logger.error('Prediction replay failed safely (%s)', type(exc).__name__)
        return _error(503, 'pipeline_unavailable', 'Prediction replay is unavailable.', True)
