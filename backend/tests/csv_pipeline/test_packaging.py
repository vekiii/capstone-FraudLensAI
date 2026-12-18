"""T052 static serving is opt-in; API error and method contracts stay intact."""
import pytest
from fastapi.testclient import TestClient

from fraudlens.main import create_app


@pytest.fixture
def packaged(monkeypatch, tmp_path):
    root = tmp_path / 'dist'
    (root / 'assets').mkdir(parents=True)
    (root / 'data').mkdir()
    (root / 'index.html').write_text('<!doctype html><title>packaged-fixture-ui</title>')
    (root / 'assets/app.js').write_text('console.log("fixture-asset");')
    (root / 'data/metrics.json').write_text('{"status":"unavailable"}')
    (tmp_path / 'private.txt').write_text('private-sentinel')
    (root / '.env').write_text('private-sentinel')
    monkeypatch.setenv('CSV_PIPELINE_WEB_ROOT', str(root))
    monkeypatch.setenv('CSV_PIPELINE_ENABLED', 'false')
    with TestClient(create_app()) as client:
        yield client


@pytest.mark.parametrize('path', ['/', '/data', '/cases', '/dataset-overview', '/simulation'])
def test_packaged_spa_routes_reload_without_vite(packaged, path):
    response = packaged.get(path)
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert 'packaged-fixture-ui' in response.text


def test_packaged_public_assets_and_head(packaged):
    assert packaged.get('/assets/app.js').status_code == 200
    assert 'fixture-asset' in packaged.get('/assets/app.js').text
    assert packaged.get('/data/metrics.json').json() == {'status': 'unavailable'}
    response = packaged.head('/data')
    assert response.status_code == 200 and response.content == b''


@pytest.mark.parametrize('path', ['/api/not-a-route', '/api/csv-pipeline/v1/not-a-route',
    '/assets/missing.js', '/%2e%2e/private.txt', '/.env', '/backend/src/fraudlens/main.py'])
def test_packaging_never_converts_api_errors_or_private_assets_to_spa(packaged, path):
    response = packaged.get(path)
    assert response.status_code == 404
    assert response.headers['content-type'].startswith('application/json')
    assert 'packaged-fixture-ui' not in response.text
    assert 'private-sentinel' not in response.text


def test_existing_health_case_and_method_contracts_are_preserved(packaged):
    assert packaged.get('/api/health').json() == {'status': 'ok', 'mode': 'fixture'}
    assert packaged.get('/api/cases').status_code == 200
    assert packaged.post('/api/cases', json={}).status_code == 405
    assert packaged.post('/data').status_code == 404


def test_static_serving_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv('CSV_PIPELINE_WEB_ROOT', raising=False)
    with TestClient(create_app()) as client:
        assert client.get('/data').status_code == 404


def test_invalid_explicit_web_root_fails_startup(monkeypatch, tmp_path):
    monkeypatch.setenv('CSV_PIPELINE_WEB_ROOT', str(tmp_path))
    with pytest.raises((RuntimeError, ValueError)):
        create_app()
