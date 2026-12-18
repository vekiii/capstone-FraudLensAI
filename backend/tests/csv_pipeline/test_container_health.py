"""T053 bounded heartbeat readiness uses invented timestamps and temp files."""
import importlib
import json

import pytest


def health():
    try:
        return importlib.import_module('fraudlens.csv_pipeline.health')
    except ModuleNotFoundError:
        pytest.fail('missing bounded container readiness')


def test_worker_heartbeat_is_atomic_safe_and_expires(tmp_path):
    module = health()
    path = tmp_path / 'state/worker-heartbeat.json'
    assert module.worker_ready(path, now=1000) is False
    module.write_worker_heartbeat(path, now=1000)
    assert module.worker_ready(path, now=1149) is True
    assert module.worker_ready(path, now=1151) is False
    assert module.worker_ready(path, now=999) is False
    assert json.loads(path.read_text()) == {'schema': 'csv-worker-heartbeat-v1', 'updated_at_unix': 1000}
    assert not list(path.parent.glob('*.tmp'))


@pytest.mark.parametrize('value', [float('nan'), float('inf'), -1, True])
def test_heartbeat_rejects_invalid_times(tmp_path, value):
    with pytest.raises(ValueError):
        health().write_worker_heartbeat(tmp_path / 'heartbeat.json', now=value)


@pytest.mark.parametrize('value', [b'private-sentinel', b'{}', b'x' * 1025,
    b'{"schema":"csv-worker-heartbeat-v1","updated_at_unix":true}',
    b'{"schema":"csv-worker-heartbeat-v1","updated_at_unix":1000,"labels":[]}'])
def test_readiness_rejects_invalid_or_unbounded_receipts(tmp_path, value):
    path = tmp_path / 'heartbeat.json'
    path.write_bytes(value)
    assert health().worker_ready(path, now=1000) is False
