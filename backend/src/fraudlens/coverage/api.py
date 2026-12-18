"""Local-workspace coverage API. All responses are metadata-only."""
import csv
import io
import json
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import Response

from fraudlens.coverage.models import Association, Expectation
from fraudlens.coverage.service import HISTORY_FILTERS, PERIOD_FILTERS, CoverageService
from fraudlens.csv_pipeline.api import _error, _mutation_guard
from fraudlens.investigation.api import RouteFailure, local_guard

router = APIRouter(prefix='/api/coverage/v1', tags=['coverage'])


def _service(request, mutation=False):
    local_guard(request, mutation=False)
    settings = request.app.state.csv_pipeline_settings
    if not settings.enabled:
        raise RouteFailure(404, 'pipeline_disabled')
    if mutation:
        blocked = _mutation_guard(request, settings)
        if blocked:
            raise RouteFailure(403, 'forbidden_scope')
    # Scope and identities never come from caller-supplied headers/query data.
    for header in ('x-user-id', 'x-uploader-id', 'x-tenant-id'):
        if header in request.headers:
            raise RouteFailure(403, 'forbidden_scope')
    from fraudlens.investigation.knowledge import KnowledgeStore
    from fraudlens.investigation.settings import load_settings
    knowledge = None
    try:
        config = load_settings()
        if config.enabled and config.store.is_file():
            knowledge = KnowledgeStore(config.store, initialize=False)
    except (ValueError, OSError):
        pass
    return CoverageService(request.app.state.csv_pipeline_repository, knowledge)


def _query(request, allowed):
    if set(request.query_params) - allowed or any(len(request.query_params.getlist(k)) != 1 for k in request.query_params):
        raise ValueError('invalid query')
    return dict(request.query_params)


def failure(exc):
    if isinstance(exc, RouteFailure):
        return _error(exc.status, exc.code, 'Coverage is disabled.' if exc.code == 'pipeline_disabled'
                      else 'Request is outside the local workspace scope.')
    if isinstance(exc, KeyError):
        return _error(404, 'not_found', 'Coverage record was not found.')
    if isinstance(exc, (ValueError, TypeError)):
        return _error(422, 'invalid_request', 'Coverage request is invalid.')
    if isinstance(exc, RuntimeError) and str(exc) == 'expectation_conflict':
        return _error(409, 'expectation_conflict', 'This calendar overlaps or conflicts with an existing expectation.')
    return _error(503, 'coverage_unavailable', 'Coverage metadata is temporarily unavailable.', True)


def _read(request, operation, allowed):
    try:
        service = _service(request)
        query = _query(request, allowed)
        return getattr(service, operation)(query)
    except (RouteFailure, ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError) as exc:
        return failure(exc)


@router.get('/uploads')
def uploads(request: Request):
    return _read(request, 'uploads', HISTORY_FILTERS)


@router.get('/overview')
def overview(request: Request):
    return _read(request, 'overview', HISTORY_FILTERS - {'offset', 'limit'})


@router.get('/periods')
def periods(request: Request):
    return _read(request, 'periods', PERIOD_FILTERS)


@router.get('/expectations')
def expectations(request: Request):
    return _read(request, 'periods', PERIOD_FILTERS)


def _csv_text(value):
    text = '' if value is None else str(value)
    if text.lstrip().startswith(('=', '+', '-', '@', '\t', '\r', '\n')):
        text = "'" + text
    return text


def _export(request, periods=False):
    try:
        service = _service(request)
        allowed = PERIOD_FILTERS if periods else HISTORY_FILTERS
        query = _query(request, allowed - {'offset', 'limit'})
        if periods:
            rows = service.periods(query, export=True)['items']
            columns = ['entity', 'label', 'period_start', 'period_end', 'availability', 'processing',
                       'rag', 'screening', 'overall', 'screening_percentage', 'last_screening_at', 'missing_requirements']
        else:
            rows = service.uploads(query, export=True)['items']
            columns = ['document_id', 'filename', 'category', 'document_type', 'uploaded_by',
                       'actor_kind', 'uploaded_at', 'size_bytes', 'status', 'completed_at',
                       'source_count', 'accepted_count', 'rejected_count', 'duplicate_count', 'version',
                       'entities', 'sources', 'reporting_periods', 'last_processing_at',
                       'chunk_count', 'retrieval_available', 'last_indexed_at']
            for row in rows:
                row['entities'] = [a['entity'] for a in row['associations']]
                row['sources'] = [a['source'] for a in row['associations']]
                row['reporting_periods'] = [a['period_start'] + ' to ' + a['period_end'] for a in row['associations']]
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_csv_text('; '.join(row[c]) if isinstance(row[c], list) else row[c]) for c in columns])
        filename = 'coverage-periods.csv' if periods else 'upload-history.csv'
        return Response(output.getvalue(), media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{filename}"',
                                 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
    except (RouteFailure, ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError) as exc:
        return failure(exc)


@router.get('/uploads.csv')
def export_uploads(request: Request):
    return _export(request)


@router.get('/periods.csv')
def export_periods(request: Request):
    return _export(request, periods=True)


@router.get('/uploads/{document_id}')
def detail(document_id: str, request: Request):
    try:
        service = _service(request)
        _query(request, set())
        if len(document_id) > 300:
            raise ValueError('oversized identifier')
        return service.detail(document_id)
    except (RouteFailure, ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError) as exc:
        return failure(exc)


async def _write(request, model, operation):
    try:
        service = _service(request, mutation=True)
        _query(request, set())
        if request.headers.get('content-type', '').split(';')[0] != 'application/json':
            raise ValueError('JSON required')
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 32768:
                raise ValueError('request too large')
            body.extend(chunk)
        declaration = model.model_validate(json.loads(body))
        return getattr(service, operation)(declaration)
    except (RouteFailure, ValueError, KeyError, TypeError, OSError, sqlite3.Error, RuntimeError) as exc:
        return failure(exc)


@router.post('/expectations')
async def configure(request: Request):
    return await _write(request, Expectation, 'configure')


@router.post('/associations')
async def associate(request: Request):
    return await _write(request, Association, 'associate')
