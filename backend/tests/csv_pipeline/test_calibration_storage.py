"""T040 SQLite protocol and single-authorization persistence tests (invented receipts)."""

from __future__ import annotations

import sqlite3

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.calibration_protocol import freeze_protocol, validate_dataset_receipt
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, RepositoryError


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
