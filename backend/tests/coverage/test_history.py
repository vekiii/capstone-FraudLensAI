from backend.tests.coverage.helpers import HEADERS, upload

BASE = '/api/coverage/v1'


def test_upload_history_preserves_filename_server_time_and_unknown_actor(client):
    receipt = upload(client)
    assert receipt.status_code == 202
    result = client.get(BASE + '/uploads').json()
    assert result['total'] == 1
    item = result['items'][0]
    assert item['document_id'] == 'csv:' + receipt.json()['job_id']
    assert item['filename'] == 'transactions.csv'
    assert item['uploaded_by'] is None and item['actor_kind'] == 'unknown'
    assert item['uploaded_at'].endswith('Z') and item['status'] == 'pending'
    assert item['accepted_count'] is None and item['completed_at'] is None


def test_idempotent_replay_does_not_rewrite_filename_or_duplicate_history(client):
    first = upload(client)
    again = upload(client, filename='replacement.csv')
    assert first.json()['job_id'] == again.json()['job_id']
    result = client.get(BASE + '/uploads').json()
    assert result['total'] == 1 and result['items'][0]['filename'] == 'transactions.csv'


def test_processed_quality_details_and_audit_are_safe(client):
    from fraudlens.csv_pipeline.settings import load_settings
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker
    job_id = upload(client).json()['job_id']
    CsvPipelineWorker.from_settings(load_settings()).run_once()
    response = client.get(BASE + '/uploads/csv:' + job_id)
    assert response.status_code == 200
    detail = response.json()
    assert detail['document']['status'] == 'complete'
    assert detail['document']['accepted_count'] == 1
    assert detail['audit'][0]['new_status'] == 'queued'
    assert any(event['new_status'] == 'succeeded' for event in detail['audit'])
    assert 'sender_account' not in response.text and 'relative_path' not in response.text


def test_legacy_upload_metadata_remains_unknown(client):
    repository = client.app.state.csv_pipeline_repository
    repository.submit_upload(b'legacy', idempotency_key='legacy')
    item = client.get(BASE + '/uploads').json()['items'][0]
    assert item['filename'] is None and item['uploaded_by'] is None


def test_server_filter_sort_page_and_overview_reconcile(client):
    upload(client, key='a', filename='alpha.csv')
    upload(client, key='b', filename='beta.csv')
    page = client.get(BASE + '/uploads?sort=filename&direction=asc&limit=1').json()
    assert page['total'] == 2 and len(page['items']) == 1
    assert page['items'][0]['filename'] == 'alpha.csv'
    assert client.get(BASE + '/uploads?q=beta').json()['total'] == 1
    assert client.get(BASE + '/uploads?offset=1&limit=1').json()['total'] == 2
    overview = client.get(BASE + '/overview?q=alpha').json()
    assert overview['total_documents'] == overview['csv_imports'] == overview['pending_documents'] == 1
    assert overview['rag_documents'] is None
    assert overview['coverage_percentage'] is None


def test_associations_are_explicit_and_idempotent(client):
    document_id = 'csv:' + upload(client).json()['job_id']
    body = {'document_id': document_id, 'entity': 'Demo', 'source': 'transactions',
            'period_start': '2026-01-01T00:00:00Z', 'period_end': '2026-02-01T00:00:00Z'}
    for _ in range(2):
        assert client.post(BASE + '/associations', json=body, headers=HEADERS).status_code == 200
    assert client.get(BASE + '/uploads?entity=Demo').json()['total'] == 1
    assert len(client.get(BASE + '/uploads/' + document_id).json()['associations']) == 1


def test_partial_csv_quality_counts_rejected_and_duplicate_rows(client):
    from backend.tests.coverage.helpers import CSV

    from fraudlens.csv_pipeline.settings import load_settings
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker
    row = CSV.splitlines(keepends=True)[1]
    invalid = row.replace(b'coverage-1', b'invalid').replace(b'2026-01-01T00:00:00Z', b'not-a-date')
    upload(client, content=CSV + row + invalid)
    assert CsvPipelineWorker.from_settings(load_settings()).run_once()
    item = client.get(BASE + '/uploads').json()['items'][0]
    assert item['status'] == 'partial'
    assert (item['source_count'], item['accepted_count'], item['rejected_count'], item['duplicate_count']) == (3, 1, 1, 1)
