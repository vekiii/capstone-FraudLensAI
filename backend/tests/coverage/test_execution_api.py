"""Real upload/preparation/prediction storage with an invented predictor only."""
from backend.tests.coverage.helpers import HEADERS, expectation, upload

BASE = '/api/coverage/v1'


def test_period_counts_round_trip_actual_prediction_storage(client, monkeypatch, tmp_path):
    from backend.tests.csv_pipeline.test_prediction_api import _Predictor, _prepare

    from fraudlens.csv_pipeline.worker import _predict_preparation

    # Existing fixture helper registers invented model bytes, never a real detector.
    _, repo, store, release, worker = _prepare(client, monkeypatch, tmp_path)
    header = (b'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
              b'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n')
    rows = b''.join(f'{i},{at},b1,a1,b2,a2,1,USD,1,USD,TRANSFER\n'.encode()
                    for i, at in [('warm', '2025-12-31T00:00:00Z'),
                                  ('jan', '2026-01-01T00:00:00Z'),
                                  ('feb', '2026-02-01T00:00:00Z')])
    job = upload(client, key='period-upload', content=header + rows).json()['job_id']
    assert worker.run_once()
    dataset = repo.get_job_details(job)['dataset_id']
    preparation = client.post(f'/api/csv-pipeline/v1/datasets/{dataset}/preparations', json={
        'coverage_start_utc': '2025-12-31T00:00:00Z', 'coverage_end_utc': '2026-02-01T00:00:00Z',
        'continuous': True, 'synthetic': True,
    }, headers={**HEADERS, 'idempotency-key': 'period-prep'}).json()['run_id']
    assert worker.run_once()
    prediction = repo.submit_prediction(preparation, release_id=release.release_id, idempotency_key='period-predict')
    assert _predict_preparation(repo, store, repo.claim_next(), _Predictor())
    declared = expectation(period_end='2026-02-01T00:00:00Z')
    assert client.post(BASE + '/expectations', json=declared, headers=HEADERS).status_code == 200
    association = {k: v for k, v in declared.items() if k in {'entity', 'period_start', 'period_end'}}
    client.post(BASE + '/associations', json={**association, 'source': 'transactions',
                'document_id': 'csv:' + job}, headers=HEADERS)
    response = client.get(BASE + '/periods')
    assert response.status_code == 200
    period = response.json()['items'][0]
    assert period['screening'] == period['overall'] == 'complete'
    assert period['screening_percentage'] == 100
    assert period['executions'][0]['id'] == prediction['prediction_run_id']
    assert client.get(BASE + '/overview').json()['fully_screened_periods'] == 1
    # New relevant version preserves old execution and invalidates current coverage.
    newer = upload(client, key='replacement', content=header + rows.replace(b',1,USD,1,USD', b',2,USD,2,USD'), filename='revised.csv').json()['job_id']
    assert worker.run_once()
    client.post(BASE + '/associations', json={**association, 'source': 'transactions',
                'document_id': 'csv:' + newer}, headers=HEADERS)
    stale = client.get(BASE + '/periods').json()['items'][0]
    assert stale['screening'] == 'partial' and 'stale_screening' in stale['reasons']
    assert stale['executions'][0]['id'] == prediction['prediction_run_id']
