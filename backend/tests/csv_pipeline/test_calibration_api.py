"""T042 intended-RED operator/API/calibrated-release workflow tests.

All protocol, artifact and report values here are synthetic. No actual labels,
model artifacts or calibration datasets are read.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.evaluation import evaluate_frozen_predictions
from fraudlens.csv_pipeline.inference import score_prepared_batch
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, RepositoryError
from fraudlens.main import create_app


@pytest.mark.parametrize("command", [
    "freeze-calibration", "calibrate", "evaluate", "activate-calibration",
])
def test_cli_exposes_operator_calibration_workflows(command):
    from fraudlens.csv_pipeline.cli import main

    with pytest.raises(SystemExit) as result:
        main([command, "--help"])
    assert result.value.code == 0


def test_unknown_evaluation_uses_safe_pipeline_error_envelope(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    with TestClient(create_app()) as client:
        response = client.get("/api/csv-pipeline/v1/evaluations/unknown-evaluation")
    assert response.status_code == 404
    assert response.json().get("error", {}).get("code") == "not_found"


def test_evaluation_endpoint_rejects_path_or_label_query_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    with TestClient(create_app()) as client:
        response = client.get(
            "/api/csv-pipeline/v1/evaluations/unknown-evaluation",
            params={"labels_path": "C:/private/labels.csv", "event_id": "label-sentinel"},
        )
    assert response.status_code == 422
    assert "label-sentinel" not in response.text
    assert "C:/private" not in response.text


def test_browser_cannot_upload_labels_or_mutate_calibration_release(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/csv-pipeline/v1/calibrations/activate",
            json={"labels": [{"event_id": "private-label-sentinel", "label": 1}],
                  "path": "C:/private/model.json"},
            headers={"origin": "http://127.0.0.1:5173", "x-fraudlens-client": "csv-ui-v1"},
        )
        readiness = client.get("/api/csv-pipeline/v1/releases")
    assert response.status_code == 404
    assert "private-label-sentinel" not in response.text
    assert "C:/private" not in response.text
    assert readiness.status_code == 200
    assert readiness.json()["active_csv_release_id"] is None


def test_calibrated_release_requires_completed_eligible_evaluation_and_explicit_revision():
    method = getattr(CsvPipelineRepository, "activate_calibrated_release", None)
    assert callable(method), "missing calibrated-release activation gate"


def test_calibration_release_activation_and_rollback_are_revisioned(tmp_path):
    import hashlib

    store = BlobStore(tmp_path / "blobs")
    repository = CsvPipelineRepository(tmp_path / "pipeline.sqlite", store)
    repository.initialize()
    model_digest = hashlib.sha256(b"invented base detector").hexdigest()
    manifest_digest = hashlib.sha256(b"invented base manifest").hexdigest()
    repository.register_model_release({
        "model_id": "base-calibration-test", "model_sha256": model_digest,
        "manifest_sha256": manifest_digest, "model_blob_digest": model_digest,
        "manifest_blob_digest": manifest_digest, "artifact_key": "1" * 64,
        "source_sha256": "a" * 64, "protocol_sha256": "b" * 64,
        "feature_version": "feature-test-v1", "feature_order_json": "[]",
        "code_digest": "c" * 64, "environment_digest": "d" * 64,
        "threshold": 0.2489517623052024, "runtime_json": "{}",
    }, "base-release")
    assert repository.activate_release("base-release", expected_revision=0) == 1

    from fraudlens.csv_pipeline.calibration_protocol import freeze_protocol

    protocol = freeze_protocol({
        "protocol_id": "t042-activation-protocol",
        "algorithm": {"name": "sigmoid_on_logit", "epsilon": 1e-12, "C": 1e6,
                      "solver": "lbfgs", "max_iter": 1000, "tol": 1e-8,
                      "class_weight": None, "fit_intercept": True, "random_state": 42},
        "minimum_support": {"eligible": 1000, "positive": 20, "negative": 20},
        "fit_end_utc": "2024-01-31T23:59:59Z", "eval_start_utc": "2024-02-01T00:00:00Z",
        "reliability_bins": 10, "raw_threshold": 0.2489517623052024,
        "acceptance": {"positive_slope": True, "brier_tolerance": 1e-12,
                       "log_loss_tolerance": 1e-12,
                       "activation": "explicit_operator_acceptance_new_release"},
        "authorization_ref": "t042-invented-auth",
    })
    repository.freeze_calibration_protocol(
        protocol, fit_prediction_sha256="e" * 64, eval_prediction_sha256="f" * 64,
        fit_target_ids=["fit-a"], eval_target_ids=["eval-a"], base_fit_selection_ids=["base-a"],
    )
    authorization = {"reference": "t042-invented-auth", "status": "authorized",
                     "protocol_digest": protocol.protocol_digest, "authorization_sha256": "9" * 64}
    repository.authorize_calibration_evaluation(protocol, authorization)
    attempt = repository.begin_calibration_evaluation(
        protocol_id=protocol.protocol_id, authorization_ref=authorization["reference"])
    repository.complete_calibration_evaluation(
        attempt_id=attempt["attempt_id"], evaluation_id="t042-evaluation",
        report=evaluate_frozen_predictions(
            labels=[0, 1] * 500, raw_scores=[0.1, 0.8] * 500,
            calibrated_scores=[0.1, 0.8] * 500,
            base_hashes_before={"model": model_digest, "manifest": manifest_digest},
            base_hashes_after={"model": model_digest, "manifest": manifest_digest},
        ),
    )

    coefficient_bytes, coefficient_manifest = b'{"synthetic":"coefficients"}', b'{"synthetic":"manifest"}'
    artifact_digest = hashlib.sha256(coefficient_bytes).hexdigest()
    artifact_manifest_digest = hashlib.sha256(coefficient_manifest).hexdigest()
    repository.register_calibrator_version(
        artifact_id="t042-calibrator", artifact_bytes=coefficient_bytes,
        manifest_bytes=coefficient_manifest, expected_artifact_sha256=artifact_digest,
        expected_manifest_sha256=artifact_manifest_digest, parent_model_id="base-calibration-test",
        metadata={"fit_count": 1000},
    )
    repository.register_calibration_candidate(
        artifact_id="t042-calibrator", protocol_id=protocol.protocol_id,
        fit_report_sha256="8" * 64,
    )

    with pytest.raises(RepositoryError, match="revision conflict"):
        repository.activate_calibrated_release(
            artifact_id="t042-calibrator", release_id="stale-release",
            evaluation_id="t042-evaluation", expected_revision=0,
        )
    assert repository.activate_calibrated_release(
        artifact_id="t042-calibrator", release_id="calibrated-release",
        evaluation_id="t042-evaluation", expected_revision=1,
    ) == 2
    calibrated = repository.get_active_release()
    assert calibrated["release_id"] == "calibrated-release"
    assert calibrated["calibration_artifact_id"] == "t042-calibrator"
    assert repository.activate_release("base-release", expected_revision=2, operation="rollback") == 3
    assert repository.get_active_release()["release_id"] == "base-release"
    assert repository.get_release("calibrated-release")["calibration_artifact_id"] == "t042-calibrator"


def test_operator_json_reader_rejects_paths_outside_explicit_root(monkeypatch, tmp_path):
    from fraudlens.csv_pipeline.cli import _read_operator_json

    root = tmp_path / "operator"
    root.mkdir()
    outside = tmp_path / "private-labels.json"
    outside.write_text('{"label":"private-sentinel"}', encoding="utf-8")
    monkeypatch.setenv("CSV_PIPELINE_OPERATOR_ROOT", str(root))
    with pytest.raises(ValueError, match="beneath"):
        _read_operator_json(outside)


@pytest.mark.parametrize("command", ["calibrate", "evaluate"])
def test_unready_operator_data_commands_return_blocked_without_opening_files(
    command, monkeypatch, tmp_path, capsys
):
    from fraudlens.csv_pipeline.cli import main

    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    data_path = tmp_path / "private-input-must-not-open.json"
    args = [command, "--protocol-id", "unknown-protocol", "--authorization-json", str(data_path)]
    args += (["--fit-data-json", str(data_path)] if command == "calibrate"
             else ["--eval-data-json", str(data_path)])
    assert main(args) == 2
    output = capsys.readouterr().out
    assert '"status":"blocked"' in output
    assert '"data_files_opened":false' in output
    assert str(data_path) not in output
    assert not data_path.exists()


def test_aggregate_report_serializer_rejects_row_level_or_path_fields():
    from fraudlens.csv_pipeline.repository import _safe_evaluation_json

    with pytest.raises(ValueError, match="unapproved field"):
        _safe_evaluation_json({"event_id": "private-label-sentinel", "label": 1})
    with pytest.raises(ValueError, match="unapproved field"):
        _safe_evaluation_json({"labels_path": "C:/private/labels.csv"})


def test_evaluation_api_returns_only_completed_aggregate_projection(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    app = create_app()
    with TestClient(app) as client:
        monkeypatch.setattr(app.state.csv_pipeline_repository, "get_calibration_evaluation_report", lambda _id: {
            "evaluation_id": "eval-1", "protocol_id": "protocol-1", "authorization_ref": "private-auth",
            "candidate_eligible": False, "status": "completed", "created_at_utc": "2024-01-01T00:00:00Z",
            "report": {"authorization_ref": "private-auth", "metrics": {"eligible_count": 1000},
                       "base_hashes_before": {"model": "a" * 64}},
        })
        response = client.get("/api/csv-pipeline/v1/evaluations/eval-1")
    assert response.status_code == 200
    assert response.json()["report"] == {"metrics": {"eligible_count": 1000}}
    assert "private-auth" not in response.text


def test_inference_applies_calibrator_but_preserves_raw_threshold_decision():
    from fraudlens.csv_pipeline.calibration import SigmoidCoefficients
    from fraudlens.csv_pipeline.inference import CalibrationStatus
    from fraudlens.csv_pipeline.preparation import PreparedBatch, PreparedFeature
    from fraudlens.scoring.model_scorer import ARTIFACT_ID, MANIFEST_SHA256, MODEL_SHA256

    class FakeVector:
        def predict(self, _features):
            return 0.2

    prepared = PreparedBatch(
        coverage_start_utc=datetime(2024, 1, 1, tzinfo=timezone.utc),
        coverage_end_utc=datetime(2024, 1, 3, tzinfo=timezone.utc),
        continuous=True, synthetic=True, accepted_count=1, rejected_count=0,
        duplicate_count=0, scoring_eligible=True, first_scoreable_at_utc=None,
        quality_rows=(), feature_digest="a" * 64,
        features=(PreparedFeature(
            event_id="csv-calibrated", record_number=1,
            occurred_at_utc=datetime(2024, 1, 2, tzinfo=timezone.utc),
            feature_version="hi-small-temporal-v1", features={}, warmup=False,
            is_scoreable=True,
        ),),
    )

    values = score_prepared_batch(
        prepared, FakeVector(),
        dataset_sha256="a" * 64, model_id=ARTIFACT_ID,
        model_sha256=MODEL_SHA256, manifest_sha256=MANIFEST_SHA256,
        release_id="calibrated-release",
        calibrator=SigmoidCoefficients(a=1.0, b=2.0, converged=True, fit_count=1000),
        calibration_id="calibrator-fixture-v1",
    )
    assert len(values) == 1
    assert values[0].raw_score == 0.2
    assert values[0].review_status == "below_threshold"
    assert values[0].calibration_status is CalibrationStatus.ACTIVE
    assert values[0].calibrated_score is not None
    assert values[0].calibration_id == "calibrator-fixture-v1"
