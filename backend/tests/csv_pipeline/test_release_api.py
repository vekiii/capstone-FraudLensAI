"""T027a active CSV release readiness API tests."""

from __future__ import annotations

import hashlib
import json

from fastapi.testclient import TestClient

from fraudlens.csv_pipeline.registry import activate_release, register_model
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION
from fraudlens.main import create_app
from fraudlens.scoring.artifacts import (
    ArtifactError,
    ArtifactMetadata,
    TrustedArtifact,
    write_artifact,
)

SOURCE = "a" * 64
PROTOCOL = "b" * 64
MODEL = b"synthetic test bytes; native loader must not be invoked"


def _client(monkeypatch, tmp_path):
    monkeypatch.setenv("CSV_PIPELINE_ENABLED", "true")
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(tmp_path / "pipeline.sqlite"))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(tmp_path / "blobs"))
    return TestClient(create_app())


def _register(monkeypatch, tmp_path, client, *, release_id="release-test"):
    source = tmp_path / "incoming"
    source.mkdir()
    manifest_sha = write_artifact(
        source,
        "candidate",
        MODEL,
        ArtifactMetadata(
            feature_version=FEATURE_VERSION,
            feature_order=FEATURE_ORDER,
            currency_vocabulary=("USD", "__UNKNOWN__"),
            format_vocabulary=("TRANSFER", "__UNKNOWN__"),
            source_sha256=SOURCE,
            protocol_sha256=PROTOCOL,
            code_revision="abc1234",
            seed=42,
            threshold=0.2489517623052024,
            threshold_method="validation-positive-f1-v1",
            validation_metrics={"f1": 0.5, "average_precision": 0.6},
        ),
    )
    monkeypatch.setattr(
        "fraudlens.csv_pipeline.registry.VerifiedVectorPredictor.load",
        lambda *_args, **_kwargs: object(),
    )
    register_model(
        client.app.state.csv_pipeline_repository,
        client.app.state.csv_pipeline_repository.blob_store,
        source / "candidate",
        release_id=release_id,
        trusted=TrustedArtifact(manifest_sha, SOURCE, PROTOCOL, FEATURE_VERSION, FEATURE_ORDER),
        expected_model_sha256=hashlib.sha256(MODEL).hexdigest(),
    )
    activate_release(client.app.state.csv_pipeline_repository, release_id, expected_revision=0)
    return manifest_sha


def test_releases_reports_no_active_release_without_loading_model(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "fraudlens.scoring.vector_predictor._lightgbm",
        lambda: (_ for _ in ()).throw(AssertionError("must not load native model")),
    )
    with _client(monkeypatch, tmp_path) as client:
        response = client.get("/api/csv-pipeline/v1/releases")

    assert response.status_code == 200
    assert response.json() == {
        "releases": [],
        "active_csv_release_id": None,
        "integrity_status": "no_active_release",
        "model_ready": False,
        "reason": "NO_ACTIVE_RELEASE",
    }


def test_releases_exposes_safe_registration_and_blocks_unapproved_active_model(
    monkeypatch, tmp_path
):
    with _client(monkeypatch, tmp_path) as client:
        manifest_sha = _register(monkeypatch, tmp_path, client)
        response = client.get("/api/csv-pipeline/v1/releases")

    assert response.status_code == 200
    body = response.json()
    assert body["active_csv_release_id"] == "release-test"
    assert body["integrity_status"] == "unapproved"
    assert body["model_ready"] is False
    assert body["reason"] == "ACTIVE_RELEASE_UNAPPROVED"
    assert body["releases"] == [{
        "release_id": "release-test",
        "model_id": f"lightgbm-native-text-{hashlib.sha256(MODEL).hexdigest()[:16]}",
        "model_sha256": hashlib.sha256(MODEL).hexdigest(),
        "manifest_sha256": manifest_sha,
        "feature_version": FEATURE_VERSION,
        "threshold": 0.2489517623052024,
        "status": "verified",
        "created_at_utc": body["releases"][0]["created_at_utc"],
        "active": True,
    }]
    assert str(tmp_path) not in json.dumps(body)
    assert "artifact_key" not in json.dumps(body)
    assert "model_blob_digest" not in json.dumps(body)


def test_releases_reports_verified_original_identity_and_blob_integrity_without_deserializing(
    monkeypatch, tmp_path
):
    from fraudlens.scoring import model_scorer, vector_predictor

    monkeypatch.setattr(model_scorer, "MODEL_SHA256", hashlib.sha256(MODEL).hexdigest())
    monkeypatch.setattr(model_scorer, "SOURCE_SHA256", SOURCE)
    monkeypatch.setattr(model_scorer, "PROTOCOL_SHA256", PROTOCOL)
    monkeypatch.setattr(vector_predictor, "_runtime_versions", lambda: None)
    monkeypatch.setattr(
        vector_predictor,
        "_lightgbm",
        lambda: (_ for _ in ()).throw(AssertionError("must not deserialize model")),
    )
    with _client(monkeypatch, tmp_path) as client:
        manifest_sha = _register(monkeypatch, tmp_path, client)
        monkeypatch.setattr(model_scorer, "MANIFEST_SHA256", manifest_sha)
        response = client.get("/api/csv-pipeline/v1/releases")
        assert response.status_code == 200
        assert response.json()["active_csv_release_id"] == "release-test"
        assert response.json()["integrity_status"] == "verified"
        assert response.json()["model_ready"] is True
        assert response.json()["reason"] is None

        store = client.app.state.csv_pipeline_repository.blob_store
        model_digest = hashlib.sha256(MODEL).hexdigest()
        store.path_for(model_digest).write_bytes(b"tampered model bytes")
        response = client.get("/api/csv-pipeline/v1/releases")
        assert response.json()["integrity_status"] == "artifact_unavailable"
        assert response.json()["model_ready"] is False

        store.path_for(model_digest).write_bytes(MODEL)
        monkeypatch.setattr(
            vector_predictor,
            "_runtime_versions",
            lambda: (_ for _ in ()).throw(ArtifactError("mismatch")),
        )
        response = client.get("/api/csv-pipeline/v1/releases")
        assert response.json()["integrity_status"] == "runtime_unavailable"
        assert response.json()["model_ready"] is False
