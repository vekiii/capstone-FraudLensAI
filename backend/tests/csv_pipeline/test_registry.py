"""T024 intended-RED registry and immutable verified-release tests."""

from __future__ import annotations

import hashlib
import json

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.registry import (
    RegistryConflict,
    RegistryError,
    activate_release,
    register_model,
)
from fraudlens.csv_pipeline.repository import CsvPipelineRepository
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION
from fraudlens.scoring.artifacts import ArtifactMetadata, TrustedArtifact, write_artifact

MODEL = b"synthetic LightGBM text; parser is replaced in this test"
SOURCE = "a" * 64
PROTOCOL = "b" * 64


@pytest.fixture
def store(tmp_path):
    return BlobStore(tmp_path / "blobs")


@pytest.fixture
def repository(tmp_path, store):
    result = CsvPipelineRepository(tmp_path / "pipeline.sqlite", store)
    result.initialize()
    return result


def bundle(tmp_path, *, model_bytes=MODEL):
    root = tmp_path / f"incoming-{len(list(tmp_path.iterdir()))}"
    root.mkdir()
    digest = write_artifact(
        root,
        "candidate",
        model_bytes,
        ArtifactMetadata(
            feature_version=FEATURE_VERSION,
            feature_order=FEATURE_ORDER,
            currency_vocabulary=("USD", "__UNKNOWN__"),
            format_vocabulary=("Wire", "__UNKNOWN__"),
            source_sha256=SOURCE,
            protocol_sha256=PROTOCOL,
            code_revision="abc1234",
            seed=42,
            threshold=0.2489517623052024,
            threshold_method="validation-positive-f1-v1",
            validation_metrics={"f1": 0.5, "average_precision": 0.6},
        ),
    )
    trusted = TrustedArtifact(digest, SOURCE, PROTOCOL, FEATURE_VERSION, FEATURE_ORDER)
    return root / "candidate", trusted


def register(
    monkeypatch,
    tmp_path,
    repository,
    store,
    *,
    release_id="base-test",
    path=None,
    trusted=None,
    expected_model_sha256=None,
):
    bundle_path, receipt = bundle(tmp_path) if path is None else (path, trusted)
    monkeypatch.setattr(
        "fraudlens.csv_pipeline.registry.VerifiedVectorPredictor.load",
        lambda *_args, **_kwargs: object(),
    )
    return register_model(
        repository,
        store,
        bundle_path,
        release_id=release_id,
        trusted=receipt,
        expected_model_sha256=expected_model_sha256 or hashlib.sha256(MODEL).hexdigest(),
    )


def test_verified_synthetic_base_release_is_content_addressed_and_selectable(
    monkeypatch,
    tmp_path,
    repository,
    store,
):
    result = register(monkeypatch, tmp_path, repository, store)

    assert result.release_id == "base-test"
    assert result.status == "verified"
    assert store.read(result.model_blob_digest) == MODEL
    assert store.read(result.manifest_blob_digest)
    assert repository.get_release("base-test")["model_sha256"] == hashlib.sha256(MODEL).hexdigest()
    assert activate_release(repository, "base-test", expected_revision=0) == 1
    assert repository.get_active_release()["release_id"] == "base-test"


def test_untrusted_manifest_or_model_hash_fails_before_registry_publication(
    monkeypatch,
    tmp_path,
    repository,
    store,
):
    bundle_path, trusted = bundle(tmp_path)
    tampered = bundle_path / "model.txt"
    tampered.write_bytes(b"different model bytes")
    with pytest.raises(RegistryError):
        register(monkeypatch, tmp_path, repository, store, path=bundle_path, trusted=trusted)
    assert repository.get_release("base-test") is None

    with pytest.raises(RegistryError):
        register(
            monkeypatch,
            tmp_path,
            repository,
            store,
            release_id="wrong-pin",
            expected_model_sha256="c" * 64,
        )
    assert repository.get_release("wrong-pin") is None


def test_release_identity_is_immutable_and_activation_uses_compare_and_swap(
    monkeypatch,
    tmp_path,
    repository,
    store,
):
    register(monkeypatch, tmp_path, repository, store)
    with pytest.raises(RegistryConflict):
        register(monkeypatch, tmp_path, repository, store, release_id="base-test")

    assert activate_release(repository, "base-test", expected_revision=0) == 1
    with pytest.raises(RegistryConflict):
        activate_release(repository, "base-test", expected_revision=0)
    with repository.connection() as connection:
        with pytest.raises(Exception):
            connection.execute(
                "UPDATE model_releases SET status='invalid' WHERE release_id='base-test'"
            )


def test_registry_has_no_browser_route_or_app_mode_side_effect(monkeypatch, tmp_path):
    from fraudlens.csv_pipeline.api import router

    monkeypatch.setenv("APP_MODE", "fixture")
    assert not any(
        "model" in route.path.lower() and "POST" in getattr(route, "methods", set())
        for route in router.routes
    )
    assert __import__("os").environ["APP_MODE"] == "fixture"


def test_receipt_contains_digests_and_relative_key_only(monkeypatch, tmp_path, repository, store):
    result = register(monkeypatch, tmp_path, repository, store)
    receipt = result.safe_receipt()
    encoded = json.dumps(receipt)
    assert result.model_sha256 == hashlib.sha256(MODEL).hexdigest()
    assert result.manifest_sha256 == result.manifest_blob_digest
    assert str(tmp_path) not in encoded
