"""Delivery audit rules use invented paths/content, never private files."""
import importlib.util
from pathlib import Path

import pytest


def audit_module():
    path = Path(__file__).resolve().parents[3] / 'infra/csv-pipeline/audit.py'
    assert path.is_file(), 'missing delivery leakage/generated-file audit'
    spec = importlib.util.spec_from_file_location('csv_delivery_audit', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('path', ['data/raw/source.csv', 'data/eval/labels.csv',
    'data/processed/pipeline.sqlite', '.cache/private.json', 'web/dist/index.html',
    'web/node_modules/a.js', '.env', 'backend/.env.local', 'secrets/key.json',
    'models/detector.bin', 'backend/__pycache__/main.pyc'])
def test_audit_rejects_tracked_private_or_generated_paths(path):
    assert audit_module().forbidden_path(path)


@pytest.mark.parametrize('path', ['.env.example', 'web/src/pages/Data.tsx',
    'data/fixtures/cases.json', 'backend/tests/csv_pipeline/test_packaging.py',
    'evidence/tasks/csv-mlops-m5-monitoring.md'])
def test_audit_preserves_reviewed_source_fixtures_and_evidence(path):
    assert not audit_module().forbidden_path(path)


def test_audit_detects_private_key_material_without_printing_it():
    module = audit_module()
    assert module.private_key_material(b'-----BEGIN PRIVATE KEY-----\nprivate-sentinel')
    assert not module.private_key_material(b'Validation rejects labels; OPENAI_API_KEY is optional.')
