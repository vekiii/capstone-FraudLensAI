import pytest
from fastapi.testclient import TestClient

from fraudlens.main import create_app


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('CSV_PIPELINE_ENABLED', 'true')
    monkeypatch.setenv('CSV_PIPELINE_DATABASE', str(tmp_path / 'pipeline.sqlite'))
    monkeypatch.setenv('CSV_PIPELINE_STORAGE_ROOT', str(tmp_path / 'blobs'))
    monkeypatch.setenv('INVESTIGATION_ENABLED', 'false')
    with TestClient(create_app()) as instance:
        yield instance
