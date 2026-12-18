"""T049 operator boundaries; invented features only, no real labels or models."""
import json
from uuid import uuid4

import pytest
from test_monitoring import VOCABULARIES, repo_api, seed_preparation

from fraudlens.csv_pipeline.cli import main


@pytest.fixture
def operator(monkeypatch, tmp_path):
    repo = repo_api(tmp_path)
    monkeypatch.setenv('CSV_PIPELINE_DATABASE', str(repo.database_path))
    monkeypatch.setenv('CSV_PIPELINE_STORAGE_ROOT', str(repo.blob_store.root))
    monkeypatch.setenv('CSV_PIPELINE_OPERATOR_ROOT', str(tmp_path))
    path = tmp_path / 'vocabulary.json'
    path.write_text(json.dumps(VOCABULARIES), encoding='utf-8')
    return repo, path


def test_register_reference_freezes_explicit_approved_source(operator, capsys):
    repo, path = operator
    prep = seed_preparation(repo)
    identifier = str(uuid4())
    args = ['register-reference', '--reference-id', identifier, '--preparation-id', prep,
            '--vocabulary-json', str(path), '--approval-ref', 'invented-owner-approval']
    assert main(args) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt['reference_id'] == identifier
    assert receipt['eligible_count'] == 1000
    assert receipt['policy_version'] == 'drift-policy-v1'
    assert str(path.parent) not in json.dumps(receipt)
    before = repo.get_monitoring_reference(identifier)
    assert main(args) == 2
    assert repo.get_monitoring_reference(identifier) == before
    assert repo.get_active_release() is None


def test_reference_rejects_unrestricted_or_label_bearing_vocabulary(operator, tmp_path, monkeypatch):
    repo, path = operator
    prep = seed_preparation(repo)
    args = ['register-reference', '--reference-id', str(uuid4()), '--preparation-id', prep,
            '--vocabulary-json', str(path), '--approval-ref', 'invented-approval']
    path.write_text(json.dumps({**VOCABULARIES, 'labels': ['private-sentinel']}))
    assert main(args) == 2
    monkeypatch.setenv('CSV_PIPELINE_OPERATOR_ROOT', str(tmp_path / 'absent'))
    assert main(args) == 2


def test_performance_never_opens_labels_fits_or_activates(operator, monkeypatch, capsys):
    repo, _ = operator
    from fraudlens.csv_pipeline import calibration, cli, evaluation

    def forbidden(*args, **kwargs):
        pytest.fail('monitoring crossed restricted label/fit/activation boundary')

    monkeypatch.setattr(cli, '_read_operator_json', forbidden)
    monkeypatch.setattr(calibration, 'fit_sigmoid_mapping', forbidden)
    monkeypatch.setattr(evaluation, 'evaluate_delayed_performance', forbidden)
    monkeypatch.setattr(type(repo), 'activate_release', forbidden)
    assert main(['performance', '--prediction-run-id', str(uuid4()),
                 '--authorization-json', 'C:/private/authorization.json',
                 '--labels-json', 'C:/private/labels.json']) == 2
    receipt = json.loads(capsys.readouterr().out)
    assert receipt == {'status': 'performance_unavailable',
                       'reason': 'b2_authorized_dataset_and_execution_receipt_unresolved',
                       'metrics': None, 'data_files_opened': False}
    assert 'C:/private' not in json.dumps(receipt)


@pytest.mark.parametrize('command', ['register-reference', 'performance'])
def test_operator_commands_are_documented(command):
    with pytest.raises(SystemExit) as result:
        main([command, '--help'])
    assert result.value.code == 0
