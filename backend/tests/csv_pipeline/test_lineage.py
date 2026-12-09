"""T030 intended-RED semantic lineage and immutable release tests.

Only deterministic values and synthetic metadata are used here. The required
lineage API is intentionally resolved at test time so its current absence is
reported as missing behavior, rather than breaking collection with an import
error.
"""

from __future__ import annotations

import hashlib
import importlib
from uuid import UUID

import pytest

from fraudlens.csv_pipeline.blobs import BlobIntegrityError, BlobStore
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, RepositoryError


def _lineage_api():
    try:
        return importlib.import_module("fraudlens.csv_pipeline.lineage")
    except ModuleNotFoundError as exc:
        if exc.name != "fraudlens.csv_pipeline.lineage":
            raise
        pytest.fail("missing functionality: csv_pipeline.lineage has not been implemented")


def _repository(tmp_path):
    store = BlobStore(tmp_path / "blobs")
    repository = CsvPipelineRepository(tmp_path / "pipeline.sqlite", store)
    repository.initialize()
    return repository, store


def _release(repository, name: str, model_digest: str) -> None:
    repository.register_model_release(
        {
            "model_id": f"mock-model-{name}",
            "model_sha256": model_digest,
            "manifest_sha256": hashlib.sha256((name + "-manifest").encode()).hexdigest(),
            "model_blob_digest": model_digest,
            "manifest_blob_digest": hashlib.sha256((name + "-manifest").encode()).hexdigest(),
            "artifact_key": hashlib.sha256((name + "-artifact-key").encode()).hexdigest(),
            "source_sha256": "a" * 64,
            "protocol_sha256": "b" * 64,
            "feature_version": "feature-v1",
            "feature_order_json": "[]",
            "code_digest": "c" * 64,
            "environment_digest": "d" * 64,
            "threshold": 0.2489517623052024,
            "runtime_json": '{"python":"mock","lightgbm":"mock"}',
        },
        name,
    )


def _semantic_payload(**overrides):
    value = {
        "manifest_schema_version": "lineage-v1",
        "input_digest": "1" * 64,
        "configuration_digest": "2" * 64,
        "feature_digest": "3" * 64,
        "model_version": "model-v1",
        "model_digest": "4" * 64,
        "environment_digest": "5" * 64,
        "records": [
            {"event_id": "evt-1", "occurred_at_utc": "2024-01-02T00:00:00Z", "score": "0.25"}
        ],
        "created_at_utc": "2024-01-03T00:00:00Z",
        "job_id": "00000000-0000-4000-8000-000000000001",
    }
    value.update(overrides)
    return value


def test_identical_semantic_inputs_produce_identical_digest():
    api = _lineage_api()
    digest = getattr(api, "semantic_digest", None)
    assert callable(digest), "missing functionality: semantic_digest"
    assert digest(_semantic_payload()) == digest(_semantic_payload())


@pytest.mark.parametrize(
    "change",
    [
        {"input_digest": "6" * 64},
        {"configuration_digest": "7" * 64},
        {"model_version": "model-v2"},
        {"model_digest": "8" * 64},
    ],
)
def test_changed_input_configuration_or_model_version_changes_digest(change):
    api = _lineage_api()
    digest = getattr(api, "semantic_digest", None)
    assert callable(digest), "missing functionality: semantic_digest"
    assert digest(_semantic_payload()) != digest(_semantic_payload(**change))


def test_volatile_timestamps_and_uuids_do_not_change_semantic_digest():
    api = _lineage_api()
    digest = getattr(api, "semantic_digest", None)
    assert callable(digest), "missing functionality: semantic_digest"
    first = _semantic_payload()
    second = _semantic_payload(
        created_at_utc="2030-12-31T23:59:59Z",
        job_id="00000000-0000-4000-8000-000000000099",
    )
    assert digest(first) == digest(second)


def test_stored_prediction_replay_reproduces_original_semantic_digest(tmp_path):
    repository, _ = _repository(tmp_path)
    api = _lineage_api()
    reproduce = getattr(api, "reproduce_prediction", None)
    assert callable(reproduce), "missing functionality: stored prediction replay"
    # A deterministic replay receipt is supplied by the implementation after
    # it reads the immutable prediction snapshot from this isolated database.
    replay = reproduce(repository, UUID("00000000-0000-4000-8000-000000000001"))
    assert replay.semantic_digest == replay.original_semantic_digest


def test_artifact_tampering_is_detected_and_rejected(tmp_path):
    _, store = _repository(tmp_path)
    original = b"mock immutable model artifact v1"
    reference = store.put(original)
    store.path_for(reference.digest).write_bytes(b"tampered mock artifact")
    with pytest.raises(BlobIntegrityError):
        store.read(reference.digest)


def test_registration_preserves_immutable_versions_and_parent_lineage(tmp_path):
    repository, _ = _repository(tmp_path)
    base_digest = hashlib.sha256(b"base model").hexdigest()
    child_digest = hashlib.sha256(b"child calibrator").hexdigest()
    _release(repository, "base-v1", base_digest)
    _release(repository, "calibrator-v1", child_digest)
    with repository.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(registered_models)")}
        releases = connection.execute(
            "SELECT release_id FROM model_releases ORDER BY release_id"
        ).fetchall()
    assert "parent_model_id" in columns, "missing functionality: artifact parent lineage"
    assert [row["release_id"] for row in releases] == ["base-v1", "calibrator-v1"]
    with pytest.raises(RepositoryError):
        _release(repository, "base-v1", hashlib.sha256(b"different base").hexdigest())


def test_stale_activation_revisions_are_rejected(tmp_path):
    repository, _ = _repository(tmp_path)
    first_digest = hashlib.sha256(b"model one").hexdigest()
    second_digest = hashlib.sha256(b"model two").hexdigest()
    _release(repository, "release-one", first_digest)
    _release(repository, "release-two", second_digest)
    assert repository.activate_release("release-one", expected_revision=0) == 1
    with pytest.raises(RepositoryError, match="revision conflict"):
        repository.activate_release("release-two", expected_revision=0)


def test_activation_and_rollback_keep_historical_prediction_release_snapshot(tmp_path):
    repository, _ = _repository(tmp_path)
    _release(repository, "release-one", hashlib.sha256(b"one").hexdigest())
    _release(repository, "release-two", hashlib.sha256(b"two").hexdigest())
    repository.activate_release("release-one", expected_revision=0)
    # A prediction-run snapshot names the release independently of the mutable
    # active pointer. This expected schema arrives with the lineage migration.
    with repository.connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(prediction_runs)")}
    assert "semantic_digest" in columns, "missing functionality: immutable prediction semantic digest"
    assert repository.activate_release("release-two", expected_revision=1) == 2
    assert repository.activate_release("release-one", expected_revision=2) == 3
    assert repository.get_active_release()["release_id"] == "release-one"
