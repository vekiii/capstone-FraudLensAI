import pytest
from fastapi.testclient import TestClient

from fraudlens.main import create_app

CSV = (
    b'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
    b'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n'
    b'coverage-1,2026-01-01T00:00:00Z,b1,a1,b2,a2,1,EUR,1,EUR,SEPA\n'
)
HEADERS = {'origin': 'http://127.0.0.1:5173', 'x-fraudlens-client': 'csv-ui-v1'}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('CSV_PIPELINE_ENABLED', 'true')
    monkeypatch.setenv('CSV_PIPELINE_DATABASE', str(tmp_path / 'pipeline.sqlite'))
    monkeypatch.setenv('CSV_PIPELINE_STORAGE_ROOT', str(tmp_path / 'blobs'))
    monkeypatch.setenv('INVESTIGATION_ENABLED', 'false')
    with TestClient(create_app()) as instance:
        yield instance


def upload(client, key='coverage-001', filename='transactions.csv', content=CSV):
    from urllib.parse import quote
    return client.post('/api/csv-pipeline/v1/uploads', content=content, headers={
        **HEADERS, 'content-type': 'text/csv', 'idempotency-key': key,
        'x-csv-schema': 'csv-transactions-v1', 'x-synthetic-data': 'true',
        'x-upload-filename': quote(filename, safe=''),
    })


def expectation(**overrides):
    return {'entity': 'Demo', 'label': 'Monthly transactions', 'frequency': 'monthly',
            'period_start': '2026-01-01T00:00:00Z', 'period_end': '2026-04-01T00:00:00Z',
            'required_sources': [{'source': 'transactions', 'category': 'csv'}],
            'operations': ['prediction'], **overrides}
