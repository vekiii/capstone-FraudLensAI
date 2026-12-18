from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from fraudlens.main import create_app

client = TestClient(create_app())


def test_disabled_pipeline_routes_return_closed_disabled_error():
    response = client.get('/api/csv-pipeline/v1/jobs/00000000-0000-0000-0000-000000000001')
    assert response.status_code == 404
    assert response.json() == {'error': {'code': 'pipeline_disabled', 'message': 'CSV pipeline is disabled.', 'retryable': False}}


def test_disabled_upload_does_not_create_storage_even_for_invalid_envelope():
    response = client.post('/api/csv-pipeline/v1/uploads', content=b'a,b\n1,2\n', headers={'content-type': 'text/csv'})
    assert response.status_code == 404
    assert response.json()['error']['code'] == 'pipeline_disabled'


def test_enabled_upload_contract_is_raw_csv_only():
    # The endpoint is intentionally disabled until T011; this assertion freezes its envelope.
    response = client.post('/api/csv-pipeline/v1/uploads', json={'csv': 'a,b'})
    assert response.status_code in {404, 415, 422}
    assert 'a,b' not in response.text


def test_unknown_job_does_not_leak_paths_or_debug_details():
    response = client.get('/api/csv-pipeline/v1/jobs/not-a-uuid')
    assert response.status_code == 404
    assert 'Traceback' not in response.text
    assert 'OneDrive' not in response.text


def test_disabled_routes_cover_jobs_rows_and_operations():
    for path in (
        '/api/csv-pipeline/v1/jobs/00000000-0000-0000-0000-000000000001',
        '/api/csv-pipeline/v1/datasets/00000000-0000-0000-0000-000000000001/quality',
        '/api/csv-pipeline/v1/datasets/00000000-0000-0000-0000-000000000001/rows',
        '/api/csv-pipeline/v1/operations',
    ):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()['error']['code'] == 'pipeline_disabled'

# Enabled-lane contracts are intentionally RED until T011 wires the router.
CSV = (
    b'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
    b'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n'
    b'api-1,2026-01-01T00:00:00Z,b1,a1,b2,a2,1,EUR,1,EUR,SEPA\n'
)


@contextmanager
def enabled_client(monkeypatch, tmp_path):
    monkeypatch.setenv('CSV_PIPELINE_ENABLED', 'true')
    monkeypatch.setenv('CSV_PIPELINE_DATABASE', str(tmp_path / 'pipeline.sqlite'))
    monkeypatch.setenv('CSV_PIPELINE_STORAGE_ROOT', str(tmp_path / 'blobs'))
    with TestClient(create_app()) as test_client:
        yield test_client


def upload_headers(**overrides):
    headers = {
        'content-type': 'text/csv', 'origin': 'http://127.0.0.1:5173',
        'x-fraudlens-client': 'csv-ui-v1', 'idempotency-key': 'quality-001',
        'x-csv-schema': 'csv-transactions-v1', 'x-synthetic-data': 'true',
    }
    headers.update(overrides)
    return headers


def test_mutations_reject_disallowed_origin_and_custom_client(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        response = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV,
                                headers=upload_headers(origin='https://example.com'))
        assert response.status_code == 403
        assert response.json()['error']['code'] == 'origin_not_allowed'
        missing_client = enabled.post(
            '/api/csv-pipeline/v1/uploads', content=CSV,
            headers=upload_headers(**{'x-fraudlens-client': ''}),
        )
        assert missing_client.status_code == 403


@pytest.mark.parametrize('key', ['', 'a' * 129, 'line\nbreak', '\u00e9'])
def test_upload_rejects_invalid_idempotency_keys(monkeypatch, tmp_path, key):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        wire_key = key.encode('latin-1') if key == '\u00e9' else key
        response = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV,
                                headers=upload_headers(**{'idempotency-key': wire_key}))
        assert response.status_code == 422
        assert 'error' in response.json()


def test_upload_requires_raw_csv_and_enforces_byte_cap(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        unsupported = enabled.post('/api/csv-pipeline/v1/uploads', json={'csv': 'not raw'},
                                  headers=upload_headers(**{'content-type': 'application/json'}))
        oversized = enabled.post('/api/csv-pipeline/v1/uploads', content=b'x' * 10_485_761,
                                 headers=upload_headers())
        assert unsupported.status_code == 415
        assert oversized.status_code == 413
        assert 'not raw' not in unsupported.text
        empty = enabled.post('/api/csv-pipeline/v1/uploads', content=b'', headers=upload_headers())
        assert empty.status_code == 422


def test_identical_upload_retry_returns_original_receipt_and_conflict(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        first = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV, headers=upload_headers())
        again = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV, headers=upload_headers())
        conflict = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV + b'\n', headers=upload_headers())
        assert first.status_code == 202
        assert again.status_code == 200
        assert first.json()['job_id'] == again.json()['job_id']
        assert conflict.status_code == 409


def test_unpublished_job_totals_are_null_and_pagination_is_bounded(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        receipt = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV, headers=upload_headers())
        job = enabled.get(f"/api/csv-pipeline/v1/jobs/{receipt.json()['job_id']}")
        assert job.status_code == 200 and job.json()['counts'] is None
        invalid = enabled.get('/api/csv-pipeline/v1/datasets/00000000-0000-0000-0000-000000000001/rows?limit=501')
        assert invalid.status_code == 422
        malformed = enabled.get('/api/csv-pipeline/v1/datasets/00000000-0000-0000-0000-000000000001/rows?limit=not-a-number')
        assert malformed.status_code == 422
        assert malformed.json() == {'error': {
            'code': 'invalid_request', 'message': 'Request is invalid.', 'retryable': False,
        }}


def test_pending_retry_is_idempotent_and_unknown_resources_are_safe(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        receipt = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV, headers=upload_headers())
        job_id = receipt.json()['job_id']
        retry = enabled.post(
            f'/api/csv-pipeline/v1/jobs/{job_id}/retry', json={},
            headers={**upload_headers(), 'idempotency-key': 'retry-001'},
        )
        assert retry.status_code == 200
        assert retry.json()['job_id'] == job_id
        unknown = enabled.get('/api/csv-pipeline/v1/jobs/00000000-0000-0000-0000-000000000000')
        assert unknown.status_code == 404
        assert unknown.json()['error']['code'] == 'not_found'
        assert 'OneDrive' not in unknown.text and 'Traceback' not in unknown.text


def test_pending_queue_enforces_ten_job_capacity(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        statuses = []
        for index in range(11):
            headers = upload_headers(**{'idempotency-key': f'capacity-{index:02d}'})
            response = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV, headers=headers)
            statuses.append(response.status_code)
        assert statuses[:10] == [202] * 10
        assert statuses[10] == 429


def test_failed_job_state_is_pollable_and_does_not_publish_dataset(monkeypatch, tmp_path):
    with enabled_client(monkeypatch, tmp_path) as enabled:
        receipt = enabled.post('/api/csv-pipeline/v1/uploads', content=b'not,a,valid,header\n',
                               headers=upload_headers())
        assert receipt.status_code == 202
        from fraudlens.csv_pipeline.settings import load_settings
        from fraudlens.csv_pipeline.worker import CsvPipelineWorker
        worker = CsvPipelineWorker.from_settings(load_settings())
        assert worker.run_once()
        job = enabled.get(f"/api/csv-pipeline/v1/jobs/{receipt.json()['job_id']}")
        assert job.status_code == 200
        assert job.json()['status'] == 'failed'
        assert job.json()['reason'] == 'INVALID_HEADER'
        assert job.json()['dataset_id'] is None


def test_empty_and_committed_rows_are_queryable_in_stable_pages(monkeypatch, tmp_path):
    header = CSV.splitlines(keepends=True)[0]
    duplicate = CSV.splitlines(keepends=True)[1]
    with enabled_client(monkeypatch, tmp_path) as enabled:
        empty = enabled.post('/api/csv-pipeline/v1/uploads', content=header, headers=upload_headers())
        from fraudlens.csv_pipeline.settings import load_settings
        from fraudlens.csv_pipeline.worker import CsvPipelineWorker
        worker = CsvPipelineWorker.from_settings(load_settings())
        assert worker.run_once()
        empty_job = enabled.get(f"/api/csv-pipeline/v1/jobs/{empty.json()['job_id']}").json()
        report = enabled.get(f"/api/csv-pipeline/v1/datasets/{empty_job['dataset_id']}/quality")
        assert report.status_code == 200 and report.json()['empty'] is True

        mixed = enabled.post('/api/csv-pipeline/v1/uploads', content=CSV + duplicate,
                             headers=upload_headers(**{'idempotency-key': 'mixed-pages'}))
        assert worker.run_once()
        mixed_job = enabled.get(f"/api/csv-pipeline/v1/jobs/{mixed.json()['job_id']}").json()
        base = f"/api/csv-pipeline/v1/datasets/{mixed_job['dataset_id']}/rows"
        accepted = enabled.get(base + '?outcome=accepted&offset=0&limit=1').json()
        duplicates = enabled.get(base + '?outcome=duplicate&offset=0&limit=1').json()
        assert accepted['total'] == duplicates['total'] == 1
        assert accepted['items'][0]['record_number'] == 1
        assert duplicates['items'][0]['record_number'] == 2


