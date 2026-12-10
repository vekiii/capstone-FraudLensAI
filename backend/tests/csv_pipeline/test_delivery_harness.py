"""Isolated delivery controls and failure cleanup; no Docker or private inputs."""
import importlib.util
from pathlib import Path

import pytest


def harness():
    path = Path(__file__).resolve().parents[3] / 'infra/csv-pipeline/verify_compose.py'
    spec = importlib.util.spec_from_file_location('csv_compose_check', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_failed_journey_stops_only_its_verification_project(monkeypatch):
    module = harness()
    calls = []
    monkeypatch.setattr('sys.argv', ['verify_compose.py'])
    for name in ('CSV_PIPELINE_PORT', 'CSV_PIPELINE_IMAGE'):
        monkeypatch.setenv(name, 'fixture-before-verification')

    def command(args):
        calls.append(args)
        if 'config' in args:
            raise RuntimeError('invented journey failure')
        return ''

    monkeypatch.setattr(module, 'command', command)
    with pytest.raises(RuntimeError, match='invented journey failure'):
        module.main()
    assert calls[-1][-1] == 'stop'
    assert all('csv-t051-t053' in args for args in calls)
    assert not any(arg in {'down', '--volumes', '-v', 'prune'} for args in calls for arg in args)


@pytest.mark.parametrize('args', [
    ['--project', 'user-project'], ['--port', '0'], ['--port', '65536'],
    ['--output', 'data/fixtures/overwrite.json'],
])
def test_invalid_verification_scope_fails_before_any_docker_command(monkeypatch, args):
    module = harness()
    assert callable(getattr(module, 'configure', None)), 'missing verification scope validation'
    calls = []
    monkeypatch.setattr(module, 'command', lambda command: calls.append(command) or '')
    with pytest.raises(SystemExit):
        module.main(args)
    assert calls == []


def test_required_model_lane_fixture_vectors_without_reading_any_artifact(monkeypatch):
    path = Path(__file__).with_name('test_actual_model.py')
    spec = importlib.util.spec_from_file_location('csv_actual_lane_preflight', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    read_bytes = Path.read_bytes

    def fixture_only(path):
        assert path.resolve() == module.FIXTURE.resolve(), 'artifact access forbidden in fixture CI'
        return read_bytes(path)

    monkeypatch.setattr(Path, 'read_bytes', fixture_only)
    _, batch, scoreable, direct, batched = module.fixture_vectors()
    assert batch.accepted_count == 3
    assert [row.event_id for row in scoreable] == ['clean-002', 'clean-003']
    assert [row['transaction_id'] for row in direct] == ['direct:clean-002', 'direct:clean-003']
    assert [row['transaction_id'] for row in batched] == ['batch:clean-002', 'batch:clean-003']
