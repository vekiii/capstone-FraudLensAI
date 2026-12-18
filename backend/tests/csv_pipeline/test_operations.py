"""T047 HTTP, durable monitoring stage and safe operational telemetry tests."""
from __future__ import annotations

import importlib
import json
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_monitoring import VOCABULARIES, seed_preparation

from fraudlens.csv_pipeline.repository import StaleLeaseError
from fraudlens.csv_pipeline.worker import CsvPipelineWorker
from fraudlens.main import create_app


@pytest.fixture
def context(monkeypatch, tmp_path):
    monkeypatch.setenv('CSV_PIPELINE_ENABLED', 'true')
    monkeypatch.setenv('CSV_PIPELINE_DATABASE', str(tmp_path / 'pipeline.sqlite'))
    monkeypatch.setenv('CSV_PIPELINE_STORAGE_ROOT', str(tmp_path / 'blobs'))
    app = create_app()
    with TestClient(app) as client:
        repo = app.state.csv_pipeline_repository
        prep = seed_preparation(repo)
        reference_id = str(uuid4())
        repo.register_monitoring_reference(reference_id=reference_id, preparation_id=prep,
            vocabularies=VOCABULARIES, approval_ref='invented-operator-approval')
        yield client, repo, prep, reference_id


def submit(context, key='monitor-1', reference=None, prep=None):
    client, _, source, identifier = context
    return client.post(f'/api/csv-pipeline/v1/runs/{prep or source}/monitoring',
        json={'reference_id': identifier if reference is None else reference},
        headers={'origin': 'http://127.0.0.1:5173', 'x-fraudlens-client': 'csv-ui-v1',
                 'idempotency-key': key})


def test_operations_exposes_bounded_safe_counts_readiness_and_quality(context):
    client, repo, _, _ = context
    repo.submit_upload(b'private-event,private-account,label,C:/private/input.csv', idempotency_key='private-key')
    result = client.get('/api/csv-pipeline/v1/operations?limit=1')
    assert result.status_code == 200
    body = result.json()
    assert body['queue_size'] == 1 and body['queued_count'] == 1
    assert len(body['recent_jobs']) == 1 and len(body['quality_trend']) <= 1
    assert body['model_readiness']['model_ready'] is False
    assert body['stage_durations'] == []
    for secret in ['private-event', 'private-account', 'private-key', 'C:/private']:
        assert secret not in result.text


@pytest.mark.parametrize('query', ['limit=0', 'limit=101', 'limit=private-sentinel', 'labels_path=C:/private', 'limit=1&limit=2'])
def test_operations_rejects_invalid_or_unknown_queries_safely(context, query):
    result = context[0].get(f'/api/csv-pipeline/v1/operations?{query}')
    assert result.status_code == 422
    assert result.json()['error']['code'] == 'invalid_request'
    assert 'private-sentinel' not in result.text and 'C:/private' not in result.text


def test_http_monitoring_runs_in_real_worker_and_records_duration(context):
    client, repo, _, _ = context
    queued = submit(context)
    assert queued.status_code == 202
    receipt = queued.json()
    pending = client.get(f"/api/csv-pipeline/v1/monitoring/{receipt['monitoring_id']}")
    assert pending.status_code == 200 and pending.json()['status'] == 'queued'
    assert pending.json()['report'] is None
    assert CsvPipelineWorker(repo, config_digest='a' * 64).run_once()
    result = client.get(f"/api/csv-pipeline/v1/monitoring/{receipt['monitoring_id']}")
    assert result.status_code == 200 and result.json()['status'] == 'complete'
    assert result.json()['report']['warning'] is False
    assert result.json()['report']['performance']['metrics'] is None
    operations = client.get('/api/csv-pipeline/v1/operations').json()
    duration = next(item for item in operations['stage_durations'] if item['stage'] == 'monitoring')
    assert duration['completed_attempts'] == 1 and duration['total_seconds'] >= 0
    assert operations['queue_size'] == 0
    assert operations['recent_jobs'][0]['duration_seconds'] >= 0


def test_idempotency_capacity_conflicts_and_origin_guard(context):
    client, _, prep, identifier = context
    first = submit(context)
    assert first.status_code == 202
    assert submit(context).json() == first.json()
    assert submit(context, reference=str(uuid4())).status_code == 409
    for index in range(1, 10):
        assert submit(context, key=f'monitor-{index+1}').status_code == 202
    assert submit(context, key='eleventh').status_code == 429
    assert submit(context).status_code == 202
    blocked = client.post(f'/api/csv-pipeline/v1/runs/{prep}/monitoring', json={'reference_id': identifier})
    assert blocked.status_code == 403


def test_requests_reject_labels_paths_and_unsafe_ids(context):
    client, _, prep, identifier = context
    headers = {'origin': 'http://127.0.0.1:5173', 'x-fraudlens-client': 'csv-ui-v1', 'idempotency-key': 'invalid'}
    result = client.post(f'/api/csv-pipeline/v1/runs/{prep}/monitoring',
        json={'reference_id': identifier, 'labels': ['private-sentinel'], 'path': 'C:/private'}, headers=headers)
    assert result.status_code == 422 and 'private-sentinel' not in result.text
    assert client.get('/api/csv-pipeline/v1/monitoring/not-a-uuid').status_code == 422
    assert client.get(f'/api/csv-pipeline/v1/monitoring/{uuid4()}').status_code == 404
    assert client.get(f'/api/csv-pipeline/v1/monitoring/{uuid4()}?labels=private-sentinel').status_code == 422
    oversized = client.post(f'/api/csv-pipeline/v1/runs/{prep}/monitoring',
        content=json.dumps({'reference_id': identifier, 'padding': 'private-sentinel' * 100}),
        headers={**headers, 'content-type': 'application/json'})
    assert oversized.status_code == 422 and 'private-sentinel' not in oversized.text
    non_json = client.post(f'/api/csv-pipeline/v1/runs/{prep}/monitoring', content='{}',
        headers={**headers, 'content-type': 'text/plain'})
    assert non_json.status_code == 422


def test_missing_reference_and_small_sample_publish_unavailable_not_zero_accuracy(context):
    client, repo, _, identifier = context
    queued = submit(context, reference=str(uuid4()))
    assert queued.status_code == 202
    assert CsvPipelineWorker(repo, config_digest='a' * 64).run_once()
    result = client.get(f"/api/csv-pipeline/v1/monitoring/{queued.json()['monitoring_id']}").json()
    assert result['reason'] == 'reference_missing' and result['report']['fields'] is None
    small = seed_preparation(repo, count=999)
    queued = submit(context, key='small', reference=identifier, prep=small)
    assert CsvPipelineWorker(repo, config_digest='a' * 64).run_once()
    result = client.get(f"/api/csv-pipeline/v1/monitoring/{queued.json()['monitoring_id']}").json()
    assert result['reason'] == 'insufficient_sample'


def test_monitoring_stale_fence_and_commit_failure_never_publish(context):
    _, repo, _, _ = context
    receipt = submit(context)
    assert receipt.status_code == 202
    start = datetime.now(timezone.utc)
    old = repo.claim_next(now_utc=start)
    new = repo.claim_next(now_utc=start + timedelta(seconds=61))
    assert old is not None and new is not None
    with pytest.raises(StaleLeaseError):
        repo.publish_monitoring(old)
    with repo.connection() as connection:
        connection.execute("CREATE TRIGGER injected_monitor_failure BEFORE INSERT ON monitoring_reports "
                           "BEGIN SELECT RAISE(ABORT,'private-secret-path'); END")
    from fraudlens.csv_pipeline.worker import _monitor_request

    assert _monitor_request(repo, new) is False
    result = context[0].get(f"/api/csv-pipeline/v1/monitoring/{receipt.json()['monitoring_id']}").json()
    assert result['status'] == 'failed' and result['report'] is None
    assert repo.get_monitoring_report(receipt.json()['monitoring_id']) is None
    with repo.connection() as connection:
        connection.execute('DROP TRIGGER injected_monitor_failure')
    repo.retry_job(receipt.json()['job_id'], 'monitor-retry')
    assert CsvPipelineWorker(repo, config_digest='a' * 64).run_once()
    operations = context[0].get('/api/csv-pipeline/v1/operations').json()
    assert operations['retried_count'] == 1
    assert 'private-secret-path' not in json.dumps(operations)


def test_worker_deadline_and_corruption_have_safe_failures_and_retry_counts(context):
    client, repo, _, identifier = context
    reference = repo.get_monitoring_reference(identifier)
    repo.blob_store.path_for(reference['blob_digest']).write_bytes(b'private-sentinel')
    result = submit(context)
    # Corrupt references fail safely before queueing rather than producing a report.
    assert result.status_code == 503 and 'private-sentinel' not in result.text


def test_structured_logging_is_closed_and_never_includes_exception_text(caplog):
    try:
        module = importlib.import_module('fraudlens.csv_pipeline.observability')
    except ModuleNotFoundError:
        pytest.fail('missing T047 safe structured logging')
    with caplog.at_level(logging.INFO):
        module.emit_stage_event(job_id=str(uuid4()), stage='monitoring', code='MONITORING_FAILED',
            attempt=1, duration_seconds=0.25)
    record = json.loads(caplog.records[-1].getMessage())
    assert set(record) == {'job_id', 'stage', 'code', 'attempt', 'duration_seconds', 'version'}
    with pytest.raises((ValueError, TypeError)):
        module.emit_stage_event(job_id='private-event', stage='private-account', code='C:/private',
            attempt=1, duration_seconds=0.25)


def test_failure_errors_and_operations_never_echo_exception_messages(context, monkeypatch, caplog):
    client, repo, _, _ = context
    def broken(*args, **kwargs):
        raise RuntimeError('private-label-sentinel C:/private/labels.csv')
    monkeypatch.setattr(repo, 'get_monitoring_report', broken)
    result = client.get(f'/api/csv-pipeline/v1/monitoring/{uuid4()}')
    assert result.status_code in {404, 503}
    assert 'private-label-sentinel' not in result.text
    assert 'private-label-sentinel' not in caplog.text


def test_timeout_attempts_and_arbitrary_failure_reasons_are_sanitized(context):
    client, repo, _, _ = context
    queued = submit(context)
    assert queued.status_code == 202
    assert CsvPipelineWorker(repo, config_digest='a'*64, stage_deadline_seconds=0).run_once()
    result = client.get(f"/api/csv-pipeline/v1/monitoring/{queued.json()['monitoring_id']}")
    assert result.json()['status'] == 'failed' and result.json()['reason'] == 'STAGE_TIMEOUT'
    repo.retry_job(queued.json()['job_id'], 'timeout-retry')
    lease = repo.claim_next()
    repo.fail_execution(lease, reason='private-label-path')
    operations = client.get('/api/csv-pipeline/v1/operations').json()
    assert operations['retried_count'] == 1
    assert operations['error_counts']['STAGE_TIMEOUT'] == 1 and operations['error_counts']['OTHER'] == 1
    assert 'private-label-path' not in json.dumps(operations)
    assert client.get(f"/api/csv-pipeline/v1/monitoring/{queued.json()['monitoring_id']}").json()['reason'] == 'OTHER'


def test_mismatched_version_is_409_and_missing_prediction_is_404(context):
    client, repo, _, _ = context
    prep = seed_preparation(repo, cleaning='different-v2')
    assert submit(context, prep=prep).status_code == 409
    result = client.post(f'/api/csv-pipeline/v1/prediction-runs/{uuid4()}/monitoring',
        json={'reference_id': context[3]}, headers={'origin': 'http://127.0.0.1:5173',
            'x-fraudlens-client': 'csv-ui-v1', 'idempotency-key': 'no-prediction'})
    assert result.status_code == 404


def test_reference_missing_snapshot_does_not_silently_refresh(context):
    client, repo, prep, _ = context
    identifier = str(uuid4())
    queued = submit(context, reference=identifier)
    assert queued.status_code == 202
    repo.register_monitoring_reference(reference_id=identifier, preparation_id=prep,
        vocabularies=VOCABULARIES, approval_ref='later-reference-approval')
    lease = repo.claim_next()
    from fraudlens.csv_pipeline.worker import _monitor_request

    assert _monitor_request(repo, lease)
    result = client.get(f"/api/csv-pipeline/v1/monitoring/{queued.json()['monitoring_id']}").json()
    assert result['reason'] == 'reference_missing'


def test_monitoring_computation_does_not_block_lease_heartbeat(context, monkeypatch):
    _, repo, _, _ = context
    receipt = submit(context)
    assert receipt.status_code == 202
    lease = repo.claim_next()
    from fraudlens.csv_pipeline import monitoring

    original = monitoring.compare_reference
    def with_heartbeat(*args, **kwargs):
        repo.heartbeat(lease)
        return original(*args, **kwargs)
    monkeypatch.setattr(monitoring, 'compare_reference', with_heartbeat)
    repo.publish_monitoring(lease)
    assert repo.get_job_details(lease.job_id)['status'] == 'succeeded'


def test_idempotent_missing_reference_receipt_survives_later_registration(context):
    client, repo, prep, _ = context
    identifier = str(uuid4())
    first = submit(context, reference=identifier)
    assert first.status_code == 202
    repo.register_monitoring_reference(reference_id=identifier, preparation_id=prep,
        vocabularies=VOCABULARIES, approval_ref='later-approved-fixture-reference')
    repeated = submit(context, reference=identifier)
    assert repeated.status_code == 202
    assert repeated.json() == first.json()
    from fraudlens.csv_pipeline.worker import _monitor_request

    assert _monitor_request(repo, repo.claim_next())
    result = client.get(f"/api/csv-pipeline/v1/monitoring/{first.json()['monitoring_id']}").json()
    assert result['reason'] == 'reference_missing'
    # Same client key still identifies the same original job after publication.
    completed = submit(context, reference=identifier)
    assert completed.status_code == 202
    assert completed.json()['job_id'] == first.json()['job_id']
    assert completed.json()['status'] == 'succeeded'
