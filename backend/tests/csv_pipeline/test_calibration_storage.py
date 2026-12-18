"""T040 SQLite protocol and single-authorization persistence tests (invented receipts)."""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.calibration_protocol import freeze_protocol, validate_dataset_receipt
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, RepositoryError


def _aggregate_report(rejected=False):
    from fraudlens.csv_pipeline.evaluation import evaluate_frozen_predictions

    return evaluate_frozen_predictions(
        labels=[0, 1] * 500, raw_scores=[0.1, 0.8] * 500,
        calibrated_scores=([0.9, 0.2] if rejected else [0.1, 0.8]) * 500,
        base_hashes_before={"model": "c" * 64, "manifest": "d" * 64},
        base_hashes_after={"model": "c" * 64, "manifest": "d" * 64},
    )


@pytest.mark.parametrize('rejected', [False, True])
def test_full_evaluator_report_publishes_once_and_survives_reopen_and_api(
    repository, monkeypatch, tmp_path, rejected,
):
    from fastapi.testclient import TestClient

    from fraudlens.main import create_app

    protocol = _protocol()
    _freeze(repository)
    authorization = {
        "reference": "invented-storage-auth", "status": "authorized",
        "protocol_digest": protocol.protocol_digest, "authorization_sha256": "f" * 64,
    }
    repository.authorize_calibration_evaluation(protocol, authorization)
    attempt = repository.begin_calibration_evaluation(
        protocol_id=protocol.protocol_id, authorization_ref=authorization["reference"])
    report = _aggregate_report(rejected)
    assert report['candidate']['eligible'] is not rejected
    receipt = repository.complete_calibration_evaluation(
        attempt_id=attempt["attempt_id"], evaluation_id="invented-roundtrip", report=report)
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert receipt["report_sha256"] == hashlib.sha256(encoded.encode()).hexdigest()
    with pytest.raises(RepositoryError, match="already completed"):
        repository.complete_calibration_evaluation(
            attempt_id=attempt["attempt_id"], evaluation_id="second-look", report=report)
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    with TestClient(create_app()) as client:
        reopened = client.app.state.csv_pipeline_repository
        assert reopened.get_calibration_evaluation_report("invented-roundtrip")["report"] == report
        response = client.get("/api/csv-pipeline/v1/evaluations/invented-roundtrip")
        assert response.status_code == 200
        expected = {k: v for k, v in report.items() if not k.startswith("base_hashes_")}
        assert response.json()["report"] == expected
        assert response.json()["candidate_eligible"] == report["candidate"]["eligible"]
        assert "invented-storage-auth" not in response.text
        assert "c" * 64 not in response.text
        assert "d" * 64 not in response.text
    assert "label" not in encoded and "event_id" not in encoded


@pytest.mark.parametrize("location,key,value", [
    ((), "event_id", "private-event"),
    (("raw",), "labels_path", "C:/private/labels.csv"),
    (("raw", "confusion"), "model", "a" * 64),
    (("base_hashes_before",), "event_id", "private-event"),
    (("base_hashes_before",), "model", "C:/private/model.txt"),
    (("candidate",), "reasons", ["C:/private/labels.csv"]),
    (("raw",), "decision_source", "private-label-sentinel"),
    ((), "auto_promoted", True),
    (("raw",), "brier", float("nan")),
    (("raw",), "brier", {"eligible_count": 1000}),
    (("candidate",), "eligible", "true"),
    (("base_hashes_after",), "model", "e" * 64),
    ((), "auto_promoted", 0),
    ((), "positive_count", 1),
    ((), "eligible_count", 999),
    ((), "prevalence", 0.9),
    (("candidate",), "automatic_promotion", 0),
    (("candidate",), "reasons", ["brier_acceptance_failed"]),
    (("raw", "confusion"), "true_positive", 1),
    (("raw",), "average_precision", None),
    (("raw", "reliability_bins", 0), "event_id", "private-event"),
    (("raw", "reliability_bins", 0), "count", 9),
    (("raw", "reliability_bins", 0), "lower_inclusive", 0.3),
])
def test_full_aggregate_contract_rejects_unknown_misplaced_and_private_values(location, key, value):
    from fraudlens.csv_pipeline.repository import _safe_evaluation_json

    report = copy.deepcopy(_aggregate_report())
    target = report
    for part in location:
        target = target[part]
    target[key] = value
    with pytest.raises(ValueError):
        _safe_evaluation_json(report)


def test_new_publication_requires_full_report_not_only_eligibility():
    from fraudlens.csv_pipeline.repository import _safe_evaluation_json

    with pytest.raises(ValueError):
        _safe_evaluation_json({"candidate": {"eligible": True}, "metrics": {"eligible_count": 1000}})


def _protocol():
    return freeze_protocol({
        "protocol_id": "storage-fixture-v1",
        "algorithm": {
            "name": "sigmoid_on_logit", "epsilon": 1e-12, "C": 1e6,
            "solver": "lbfgs", "max_iter": 1000, "tol": 1e-8,
            "class_weight": None, "fit_intercept": True, "random_state": 42,
        },
        "minimum_support": {"eligible": 1000, "positive": 20, "negative": 20},
        "fit_end_utc": "2024-01-31T23:59:59Z",
        "eval_start_utc": "2024-02-01T00:00:00Z",
        "reliability_bins": 10,
        "raw_threshold": 0.2489517623052024,
        "acceptance": {
            "positive_slope": True, "brier_tolerance": 1e-12,
            "log_loss_tolerance": 1e-12,
            "activation": "explicit_operator_acceptance_new_release",
        },
        "authorization_ref": "invented-storage-auth",
    })


@pytest.fixture
def repository(tmp_path):
    repo = CsvPipelineRepository(tmp_path / "pipeline.sqlite", BlobStore(tmp_path / "blobs"))
    repo.initialize()
    return repo


def _freeze(repo):
    return repo.freeze_calibration_protocol(
        _protocol(), fit_prediction_sha256="a" * 64,
        eval_prediction_sha256="b" * 64,
        fit_target_ids=["fixture-fit-a", "fixture-fit-b"],
        eval_target_ids=["fixture-eval-a", "fixture-eval-b"],
        base_fit_selection_ids=["fixture-base-x"],
    )


def test_v004_protocol_tables_are_scoped_and_frozen_prediction_hashes_precede_auth(repository):
    result = _freeze(repository)
    assert result["state"] == "frozen"
    assert result["fit_prediction_sha256"] == "a" * 64
    assert result["eval_prediction_sha256"] == "b" * 64
    assert "label" not in str(result).lower()

    with repository.connection() as connection:
        migrations = {row[0] for row in connection.execute(
            "SELECT version FROM csv_pipeline_schema_migrations")}
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert "V004__evaluation.sql" in migrations
        assert {
            "calibration_protocols", "calibration_evaluation_authorizations",
            "calibration_evaluation_attempts",
        } <= tables
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute(
                "UPDATE calibration_protocols SET protocol_json='{}' WHERE protocol_id=?",
                ("storage-fixture-v1",),
            )


def test_authorized_evaluation_consumes_once_and_uses_the_frozen_prediction_hashes(repository):
    protocol = _protocol()
    _freeze(repository)
    authorization = {
        "reference": "invented-storage-auth",
        "status": "authorized",
        "protocol_digest": protocol.protocol_digest,
        "authorization_sha256": "f" * 64,
    }
    receipt = repository.authorize_calibration_evaluation(protocol, authorization)
    assert receipt["status"] == "authorized"
    attempt = repository.begin_calibration_evaluation(
        protocol_id=protocol.protocol_id, authorization_ref=receipt["authorization_ref"])
    assert attempt["fit_prediction_sha256"] == "a" * 64
    assert attempt["eval_prediction_sha256"] == "b" * 64
    assert attempt["state"] == "started"
    with pytest.raises(RepositoryError, match="consumed"):
        repository.begin_calibration_evaluation(
            protocol_id=protocol.protocol_id, authorization_ref=receipt["authorization_ref"])


def test_protocol_or_authorization_cannot_be_replaced(repository):
    protocol = _protocol()
    _freeze(repository)
    with pytest.raises(RepositoryError, match="immutable|conflicts"):
        _freeze(repository)
    with pytest.raises(PermissionError, match="authorization"):
        repository.authorize_calibration_evaluation(protocol, None)


def test_mismatched_protocol_or_prediction_receipt_is_rejected(repository):
    protocol = _protocol()
    with pytest.raises(ValueError, match="distinct"):
        repository.freeze_calibration_protocol(
            protocol, fit_prediction_sha256="a" * 64,
            eval_prediction_sha256="a" * 64,
            fit_target_ids=["fixture-fit"], eval_target_ids=["fixture-eval"],
            base_fit_selection_ids=["fixture-base"],
        )
    with pytest.raises(ValueError, match="SHA-256"):
        repository.freeze_calibration_protocol(
            protocol, fit_prediction_sha256="not-a-digest",
            eval_prediction_sha256="b" * 64,
            fit_target_ids=["fixture-fit"], eval_target_ids=["fixture-eval"],
            base_fit_selection_ids=["fixture-base"],
        )


def test_protocol_storage_rejects_overlap_with_each_other_base_and_consumed_targets(repository):
    cases = [
        {"fit_target_ids": ["fixture-shared"], "eval_target_ids": ["fixture-shared"],
         "base_fit_selection_ids": []},
        {"fit_target_ids": ["fixture-base"], "eval_target_ids": ["fixture-eval"],
         "base_fit_selection_ids": ["fixture-base"]},
        {"fit_target_ids": ["fixture-consumed"], "eval_target_ids": ["fixture-eval"],
         "base_fit_selection_ids": [], "consumed_target_ids": ["fixture-consumed"]},
        {"fit_target_ids": ["fixture-reused"], "eval_target_ids": ["fixture-eval"],
         "base_fit_selection_ids": [], "reused_validation_ids": ["fixture-reused"]},
    ]
    for ids in cases:
        with pytest.raises(ValueError, match="overlap|disjoint|consumed|validation|ineligible"):
            repository.freeze_calibration_protocol(
                _protocol(), fit_prediction_sha256="a" * 64,
                eval_prediction_sha256="b" * 64, **ids,
            )


def test_dataset_receipt_requires_provenance_permission_and_ordered_utc_coverage():
    receipt = {
        "dataset_sha256": "1" * 64,
        "label_manifest_sha256": "2" * 64,
        "prediction_sha256": "3" * 64,
        "target_ids_sha256": "4" * 64,
        "base_exclusion_sha256": "5" * 64,
        "permission_ref": "invented-permission-receipt",
        "provenance_ref": "invented-provenance-receipt",
        "coverage_start_utc": "2024-01-01T00:00:00Z",
        "coverage_end_utc": "2024-02-01T00:00:00Z",
    }
    validate_dataset_receipt(receipt)
    for invalid in (
        {**receipt, "dataset_sha256": "not-a-digest"},
        {key: value for key, value in receipt.items() if key != "permission_ref"},
        {**receipt, "coverage_start_utc": "2024-02-01T00:00:00Z",
         "coverage_end_utc": "2024-01-01T00:00:00Z"},
    ):
        with pytest.raises(ValueError, match="receipt|coverage|SHA-256"):
            validate_dataset_receipt(invalid)
