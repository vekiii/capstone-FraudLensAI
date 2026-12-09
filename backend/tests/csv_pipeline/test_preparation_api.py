"""HTTP and durable-publication tests for the US2 preparation stage."""
from contextlib import contextmanager

from fastapi.testclient import TestClient

from fraudlens.main import create_app

HEADER = (
    b'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
    b'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n'
)


def _event(event_id: str, timestamp: str, *, amount='5', sender='ACCT-1') -> bytes:
    return (f'{event_id},{timestamp},BANK-A,{sender},BANK-B,ACCT-2,5,USD,{amount},USD,TRANSFER\n'
            .encode('ascii'))


def _headers(key: str) -> dict[str, str]:
    return {
        'content-type': 'text/csv', 'origin': 'http://127.0.0.1:5173',
        'x-fraudlens-client': 'csv-ui-v1', 'idempotency-key': key,
        'x-csv-schema': 'csv-transactions-v1', 'x-synthetic-data': 'true',
    }


@contextmanager
def _client(monkeypatch, tmp_path):
    monkeypatch.setenv('CSV_PIPELINE_ENABLED', 'true')
    monkeypatch.setenv('CSV_PIPELINE_DATABASE', str(tmp_path / 'pipeline.sqlite'))
    monkeypatch.setenv('CSV_PIPELINE_STORAGE_ROOT', str(tmp_path / 'blobs'))
    with TestClient(create_app()) as client:
        yield client


def _worker():
    from fraudlens.csv_pipeline.settings import load_settings
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker
    return CsvPipelineWorker.from_settings(load_settings())


def _publish_dataset(client, body: bytes, key: str):
    uploaded = client.post('/api/csv-pipeline/v1/uploads', content=body,
                           headers=_headers(key))
    assert uploaded.status_code == 202
    assert _worker().run_once()
    job = client.get(f"/api/csv-pipeline/v1/jobs/{uploaded.json()['job_id']}")
    assert job.status_code == 200 and job.json()['status'] == 'succeeded'
    return job.json()['dataset_id']


def _submit_preparation(client, dataset_id: str, *, key: str,
                        start='2024-01-01T00:00:00Z', end='2024-01-03T00:00:00Z',
                        continuous=True):
    return client.post(
        f'/api/csv-pipeline/v1/datasets/{dataset_id}/preparations',
        json={
            'coverage_start_utc': start, 'coverage_end_utc': end,
            'continuous': continuous, 'synthetic': True,
        },
        headers={**_headers(key), 'content-type': 'application/json'},
    )


def test_empty_dataset_cannot_queue_preparation(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(client, HEADER, 'empty-upload')

        response = _submit_preparation(client, dataset_id, key='empty-prep')

        assert response.status_code == 409
        assert response.json()['error']['code'] == 'empty_dataset'
        assert client.get('/api/csv-pipeline/v1/operations').json()['queue_size'] == 0


def test_clean_preparation_publishes_counts_coverage_and_warmup_rows(monkeypatch, tmp_path):
    body = HEADER + _event('warm', '2024-01-01T00:00:00Z') + _event(
        'ready', '2024-01-02T00:00:00Z')
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(client, body, 'clean-upload')
        queued = _submit_preparation(client, dataset_id, key='clean-prep',
                                     end='2024-01-02T00:00:00Z')
        assert queued.status_code == 202
        receipt = queued.json()
        assert receipt['job_id'] == receipt['run_id']

        before = client.get(f"/api/csv-pipeline/v1/runs/{receipt['run_id']}")
        assert before.status_code == 200 and before.json()['status'] == 'queued'
        assert client.get(f"/api/csv-pipeline/v1/runs/{receipt['run_id']}/features").status_code == 409
        assert _worker().run_once()

        run = client.get(f"/api/csv-pipeline/v1/runs/{receipt['run_id']}").json()
        page_response = client.get(f"/api/csv-pipeline/v1/runs/{receipt['run_id']}/features?limit=10")
        assert page_response.status_code == 200
        page = page_response.json()
        assert run['status'] == 'complete'
        assert run['counts'] == {'accepted_count': 2, 'rejected_count': 0,
                                 'duplicate_count': 0, 'feature_count': 2,
                                 'warmup_count': 1, 'scoreable_count': 1}
        assert run['scoring_eligible'] is True
        assert len(run['feature_digest']) == 64
        assert [item['event_id'] for item in page['items']] == ['warm', 'ready']
        assert [item['warmup'] for item in page['items']] == [True, False]
        assert [item['is_scoreable'] for item in page['items']] == [False, True]
        assert page['total'] == 2 and page['limit'] == 10
        assert tuple(page['items'][0]['features']) == (
            'sender_out_count_24h', 'sender_distinct_receivers_24h',
            'sender_paid_count_same_currency_24h', 'sender_paid_sum_same_currency_24h',
            'receiver_in_count_24h', 'receiver_distinct_senders_24h',
            'receiver_received_count_same_currency_24h',
            'receiver_received_sum_same_currency_24h', 'current_amount_paid_log1p',
            'current_payment_currency', 'current_payment_format',
        )
        assert client.get(
            f"/api/csv-pipeline/v1/runs/{receipt['run_id']}/features?label=true"
        ).status_code == 422


def test_preparation_request_rejects_unknown_fields_without_queueing(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(
            client, HEADER + _event('one', '2024-01-01T00:00:00Z'), 'closed-upload')
        response = client.post(
            f'/api/csv-pipeline/v1/datasets/{dataset_id}/preparations',
            json={
                'coverage_start_utc': '2024-01-01T00:00:00Z',
                'coverage_end_utc': '2024-01-02T00:00:00Z',
                'continuous': True, 'synthetic': True, 'label': False,
            },
            headers={**_headers('closed-prep'), 'content-type': 'application/json'},
        )
        assert response.status_code == 422
        assert client.get('/api/csv-pipeline/v1/operations').json()['queue_size'] == 0


def test_rejected_quality_rows_publish_inspectable_but_unscoreable_features(monkeypatch, tmp_path):
    body = (HEADER + _event('accepted-1', '2024-01-01T00:00:00Z')
            + _event('accepted-2', '2024-01-02T00:00:00Z')
            + _event('rejected', '2024-01-02T01:00:00Z', amount='not-a-number'))
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(client, body, 'partial-upload')
        queued = _submit_preparation(client, dataset_id, key='partial-prep',
                                     end='2024-01-02T00:00:00Z')
        assert queued.status_code == 202
        run_id = queued.json()['run_id']
        assert _worker().run_once()

        run = client.get(f'/api/csv-pipeline/v1/runs/{run_id}').json()
        feature_rows = client.get(f'/api/csv-pipeline/v1/runs/{run_id}/features').json()
        quality_rows = client.get(
            f'/api/csv-pipeline/v1/datasets/{dataset_id}/rows?outcome=rejected').json()
        assert run['status'] == 'incomplete'
        assert run['counts']['accepted_count'] == 2
        assert run['counts']['rejected_count'] == 1
        assert run['scoring_eligible'] is False
        assert feature_rows['total'] == 2
        assert [item['warmup'] for item in feature_rows['items']] == [True, False]
        assert all(not item['is_scoreable'] for item in feature_rows['items'])
        assert quality_rows['items'][0]['primary_reason'] == 'INVALID_AMOUNT_PAID'


def test_gap_declaration_publishes_features_but_blocks_all_scoring(monkeypatch, tmp_path):
    body = HEADER + _event('first', '2024-01-01T00:00:00Z') + _event(
        'last', '2024-01-02T00:00:00Z')
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(client, body, 'gap-upload')
        queued = _submit_preparation(client, dataset_id, key='gap-prep',
                                     end='2024-01-02T00:00:00Z', continuous=False)
        assert queued.status_code == 202
        run_id = queued.json()['run_id']
        assert _worker().run_once()

        run = client.get(f'/api/csv-pipeline/v1/runs/{run_id}').json()
        feature_rows = client.get(f'/api/csv-pipeline/v1/runs/{run_id}/features').json()
        assert run['status'] == 'incomplete'
        assert run['coverage']['continuous'] is False
        assert run['scoring_eligible'] is False
        assert feature_rows['total'] == 2
        assert all(not item['is_scoreable'] for item in feature_rows['items'])


def test_out_of_coverage_timestamp_fails_without_publishing_partial_features(monkeypatch, tmp_path):
    body = HEADER + _event('outside', '2024-01-02T00:00:00Z')
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(client, body, 'outside-upload')
        queued = _submit_preparation(client, dataset_id, key='outside-prep',
                                     start='2024-01-01T00:00:00Z',
                                     end='2024-01-01T23:59:59Z')
        assert queued.status_code == 202
        run_id = queued.json()['run_id']
        assert _worker().run_once()

        run = client.get(f'/api/csv-pipeline/v1/runs/{run_id}').json()
        assert run['status'] == 'failed'
        assert run['reason'] == 'COVERAGE_MISMATCH'
        assert client.get(f'/api/csv-pipeline/v1/runs/{run_id}/features').status_code == 409


def test_preparation_idempotency_binds_coverage_and_dataset(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        dataset_id = _publish_dataset(
            client, HEADER + _event('one', '2024-01-01T00:00:00Z'), 'idem-upload')
        first = _submit_preparation(client, dataset_id, key='prep-idem')
        same = _submit_preparation(client, dataset_id, key='prep-idem')
        changed = _submit_preparation(client, dataset_id, key='prep-idem', continuous=False)

        assert first.status_code == same.status_code == 202
        assert first.json() == same.json()
        assert changed.status_code == 409
        assert changed.json()['error']['code'] == 'idempotency_conflict'
