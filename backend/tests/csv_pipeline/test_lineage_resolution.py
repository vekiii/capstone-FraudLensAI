"""T032 safe lineage resolution and read-only endpoint checks."""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

from fastapi.testclient import TestClient

from fraudlens.csv_pipeline.lineage import resolve_prediction_lineage, semantic_digest
from fraudlens.main import create_app

RUN_ID = UUID("00000000-0000-4000-8000-000000000041")


class _Blobs:
    def verify(self, digest: str) -> int:
        assert len(digest) == 64
        return 1


class _Repository:
    blob_store = _Blobs()

    def __init__(self):
        self.semantic = {
            "manifest_schema_version": "csv-prediction-semantic-v1",
            "input_digest": "1" * 64,
            "configuration_digest": "2" * 64,
            "feature_digest": "3" * 64,
            "model_version": "model-v1",
            "model_digest": "4" * 64,
            "manifest_digest": "5" * 64,
            "release_id": "release-v1",
            "code_digest": "6" * 64,
            "environment_digest": "7" * 64,
            "records": [],
        }

    def get_prediction_semantic_snapshot(self, _prediction_run_id):
        return {
            "semantic_json": json.dumps(self.semantic),
            "semantic_digest": semantic_digest(self.semantic),
            "predictions_blob_digest": "8" * 64,
        }

    def get_prediction_lineage(self, _prediction_run_id):
        return {
            "run": {
                "prediction_run_id": str(RUN_ID),
                "release_id": "release-v1",
                "model_id": "model-v1",
                "model_sha256": "4" * 64,
                "manifest_sha256": "5" * 64,
                "feature_digest": "3" * 64,
                "status": "succeeded",
                "semantic_digest": semantic_digest(self.semantic),
                "predictions_blob_digest": "8" * 64,
                "created_at_utc": "2024-01-03T00:00:00Z",
                "release_status": "verified",
                "release_created_at_utc": "2024-01-01T00:00:00Z",
                "feature_version": "features-v1",
                "code_digest": "6" * 64,
                "environment_digest": "7" * 64,
                "synthetic_data": 1,
                "artifact_kind": "base_detector",
                "artifact_sha256": "4" * 64,
                "artifact_manifest_sha256": "5" * 64,
                "blob_digest": "4" * 64,
                "manifest_blob_digest": "5" * 64,
            },
            "calibrators": [],
            "activation_history": [],
        }


def test_resolved_lineage_is_path_free_and_does_not_claim_original_model_parity():
    receipt = resolve_prediction_lineage(_Repository(), RUN_ID)
    encoded = json.dumps(receipt, sort_keys=True)
    assert receipt["status"] == "resolved"
    assert receipt["verification_scope"] == "synthetic_fixture"
    assert receipt["actual_model_parity"] == "not_verified"
    assert receipt["references"]["calibration"]["status"] == "unresolved"
    assert "C:\\" not in encoded
    assert "/home/" not in encoded


def test_lineage_http_endpoint_returns_safe_receipt_without_local_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    monkeypatch.setattr(
        "fraudlens.csv_pipeline.api.resolve_prediction_lineage",
        lambda _repository, _run_id: {
            "prediction_run_id": str(RUN_ID),
            "status": "resolved",
            "verification_scope": "synthetic_fixture",
            "actual_model_parity": "not_verified",
            "references": {"calibration": {"status": "unresolved"}},
        },
    )
    with TestClient(create_app()) as client:
        response = client.get(f"/api/csv-pipeline/v1/prediction-runs/{RUN_ID}/lineage")
    assert response.status_code == 200
    assert response.json()["verification_scope"] == "synthetic_fixture"
    assert "C:\\" not in response.text


def test_replay_http_endpoint_returns_only_semantic_receipt(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))

    class Receipt:
        def safe_receipt(self):
            return {
                "prediction_run_id": str(RUN_ID),
                "original_semantic_digest": hashlib.sha256(b"x").hexdigest(),
                "semantic_digest": hashlib.sha256(b"x").hexdigest(),
                "matches": True,
            }

    monkeypatch.setattr(
        "fraudlens.csv_pipeline.api.reproduce_prediction",
        lambda _repository, _run_id: Receipt(),
    )
    with TestClient(create_app()) as client:
        response = client.get(f"/api/csv-pipeline/v1/prediction-runs/{RUN_ID}/replay")
    assert response.status_code == 200
    assert response.json()["matches"] is True
    assert "C:\\" not in response.text


def test_reproduce_cli_prints_safe_lineage_receipt(monkeypatch, capsys, tmp_path):
    from fraudlens.csv_pipeline import cli

    class Settings:
        database_path = tmp_path / "pipeline.sqlite"
        storage_root = tmp_path / "blobs"

    class Repository:
        def __init__(self, *_args):
            pass

        def initialize(self):
            pass

    monkeypatch.setattr(cli, "load_settings", lambda: Settings())
    monkeypatch.setattr(cli, "BlobStore", lambda _root: object())
    monkeypatch.setattr(cli, "CsvPipelineRepository", Repository)
    monkeypatch.setattr(
        cli,
        "resolve_prediction_lineage",
        lambda _repository, run_id: {
            "prediction_run_id": str(run_id),
            "status": "resolved",
            "actual_model_parity": "not_verified",
        },
    )
    assert cli.main(["reproduce", "--prediction-run-id", str(RUN_ID)]) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["status"] == "resolved"
    assert "C:\\" not in output
