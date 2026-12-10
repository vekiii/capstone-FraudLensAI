import csv
import io

import pytest
from backend.tests.coverage.helpers import HEADERS, expectation, upload
from fastapi.testclient import TestClient

from fraudlens.csv_pipeline.settings import PipelineSettings
from fraudlens.main import create_app

BASE = '/api/coverage/v1'


@pytest.mark.parametrize('path', ['/uploads', '/overview', '/periods', '/expectations',
                                  '/uploads.csv', '/periods.csv', '/uploads/csv:missing'])
def test_every_read_rejects_remote_host(client, path):
    response = client.get(BASE + path, headers={'host': 'attacker.example'})
    assert response.status_code == 403


@pytest.mark.parametrize('query', ['tenant_id=foreign', 'user_id=other', 'limit=0',
                                 'limit=101', 'offset=-1', 'sort=filename;DROP',
                                 'q=a&q=b', 'uploaded_from=2026-01-01', 'status=screened'])
def test_invalid_or_forged_history_filters_are_rejected(client, query):
    assert client.get(BASE + '/uploads?' + query).status_code == 422


def test_write_guards_and_forged_identity(client):
    assert client.post(BASE + '/expectations', json=expectation()).status_code == 403
    assert client.post(BASE + '/expectations', json=expectation(), headers={**HEADERS, 'origin': 'https://attacker.example'}).status_code == 403
    assert client.post(BASE + '/expectations', json=expectation(user_id='forged'), headers=HEADERS).status_code == 422
    assert client.get(BASE + '/uploads', headers={'x-user-id': 'forged'}).status_code == 403
    assert client.post(BASE + '/expectations', content=b'x' * 32769, headers={**HEADERS, 'content-type': 'application/json'}).status_code == 422


def test_disabled_feature_never_creates_storage(tmp_path):
    settings = PipelineSettings(enabled=False, database_path=tmp_path / 'unused.sqlite', storage_root=tmp_path / 'blobs')
    with TestClient(create_app(csv_pipeline_settings=settings)) as client:
        assert client.get(BASE + '/uploads').status_code == 404
    assert not settings.database_path.exists()


def test_formula_safe_exports_match_server_filters(client):
    upload(client, key='formula', filename='=formula.csv')
    upload(client, key='second', filename='ordinary.csv')
    response = client.get(BASE + '/uploads.csv?q=formula')
    assert response.status_code == 200 and 'attachment' in response.headers['content-disposition']
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 1 and rows[0]['filename'] == "'=formula.csv"
    assert rows[0]['uploaded_by'] == ''


def test_failed_processing_is_visible_without_private_exception(client):
    from fraudlens.csv_pipeline.settings import load_settings
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker
    job_id = upload(client, content=b'bad,header\n').json()['job_id']
    CsvPipelineWorker.from_settings(load_settings()).run_once()
    response = client.get(BASE + '/uploads/csv:' + job_id)
    assert response.json()['document']['status'] == 'failed'
    assert response.json()['document']['error'] == 'INVALID_HEADER'
    assert 'OneDrive' not in response.text and 'Traceback' not in response.text


def test_migration_reopen_preserves_history_and_blocks_audit_edits(client):
    import sqlite3

    from fraudlens.csv_pipeline.repository import CsvPipelineRepository
    upload(client)
    repo = client.app.state.csv_pipeline_repository
    reopened = CsvPipelineRepository(repo.database_path, repo.blob_store)
    reopened.initialize()
    with reopened.connection() as db:
        assert db.execute('SELECT count(*) FROM coverage_upload_metadata').fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE coverage_audit_events SET actor_kind='human'")


def test_date_period_entity_filters_and_unknowns_do_not_cross_scopes(client):
    from backend.tests.coverage.helpers import expectation
    a = upload(client, key='entity-a').json()['job_id']
    upload(client, key='entity-b')
    body = {k: v for k, v in expectation().items() if k in {'entity', 'period_start', 'period_end'}}
    client.post(BASE + '/associations', json={**body, 'source': 'transactions', 'document_id': 'csv:' + a}, headers=HEADERS)
    assert client.get(BASE + '/uploads?entity=Demo').json()['total'] == 1
    assert client.get(BASE + '/uploads?entity=Foreign').json()['total'] == 0
    assert client.get(BASE + '/uploads?uploaded_from=2099-01-01T00:00:00Z').json()['total'] == 0
    assert client.get(BASE + '/uploads?uploader=unknown').json()['total'] == 2


def test_history_uses_constant_bulk_select_count(client, monkeypatch):
    from contextlib import contextmanager

    from fraudlens.coverage.service import CoverageService
    repo = client.app.state.csv_pipeline_repository
    upload(client)
    original = repo.connection
    statements = []

    @contextmanager
    def trace():
        with original() as db:
            db.set_trace_callback(statements.append)
            yield db

    monkeypatch.setattr(repo, 'connection', trace)
    service = CoverageService(repo)
    service.uploads({})
    first_count = sum(s.lstrip().upper().startswith('SELECT') for s in statements)
    for index in range(8):
        upload(client, key=f'bulk-{index}')
    statements.clear()
    assert service.uploads({})['total'] == 9
    assert sum(s.lstrip().upper().startswith('SELECT') for s in statements) == first_count <= 4
