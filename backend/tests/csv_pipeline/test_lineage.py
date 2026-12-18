"""T030 intended-RED semantic lineage and immutable release tests.

Only deterministic values and synthetic metadata are used here. The required
lineage API is intentionally resolved at test time so its current absence is
reported as missing behavior, rather than breaking collection with an import
error.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import sqlite3
from uuid import UUID

import pytest

from fraudlens.csv_pipeline.blobs import BlobIntegrityError, BlobStore
from fraudlens.csv_pipeline.registry import RegistryError, register_calibrator, rollback_release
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
    manifest_digest = hashlib.sha256((model_digest + "-manifest").encode()).hexdigest()
    repository.register_model_release(
        {
            "model_id": f"mock-model-{model_digest[:16]}",
            "model_sha256": model_digest,
            "manifest_sha256": manifest_digest,
            "model_blob_digest": model_digest,
            "manifest_blob_digest": manifest_digest,
            "artifact_key": hashlib.sha256((model_digest + "-artifact-key").encode()).hexdigest(),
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


def _persist_mock_prediction(repository, prediction_run_id: UUID, release_id: str, semantic):
    """Publish a relationally complete deterministic prediction fixture."""
    release = repository.get_release(release_id)
    assert release is not None
    store = repository.blob_store
    source_blob = store.put(b"mock source csv")
    prediction_blob = store.put(b'[{"event_id":"evt-1","raw_score":0.25}]')
    dataset_id = "00000000-0000-4000-8000-000000000022"
    job_id = "00000000-0000-4000-8000-000000000023"
    preparation_id = "00000000-0000-4000-8000-000000000024"
    timestamp = "2024-01-03T00:00:00Z"
    semantic_json = json.dumps(semantic, sort_keys=True, separators=(",", ":"))
    semantic_hash = _lineage_api().semantic_digest(semantic)
    with repository.connection() as connection:
        connection.execute(
            "INSERT INTO source_blobs VALUES (?,?,?,?)",
            (source_blob.digest, source_blob.size_bytes, source_blob.relative_path, timestamp),
        )
        connection.execute(
            "INSERT INTO datasets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (dataset_id, source_blob.digest, "csv-transactions-v1", "clean-v1", "2" * 64,
             "3" * 64, "4" * 64, 1, 1, 0, 0, 0, timestamp),
        )
        connection.execute(
            "INSERT INTO jobs (id,kind,request_fingerprint,idempotency_key,source_digest,status,"
            "stage,attempt,lease_generation,dataset_id,created_at_utc,updated_at_utc) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (job_id, "prediction", "5" * 64, f"mock-{prediction_run_id}", source_blob.digest,
             "succeeded", "prediction", 1, 1, dataset_id, timestamp, timestamp),
        )
        connection.execute(
            "INSERT INTO preparation_runs (id,dataset_id,coverage_start_utc,coverage_end_utc,"
            "continuous,synthetic,status,scoring_eligible,accepted_count,rejected_count,"
            "duplicate_count,feature_count,warmup_count,scoreable_count,feature_digest,"
            "config_digest,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (preparation_id, dataset_id, "2024-01-01T00:00:00Z", timestamp, 1, 1,
             "complete", 1, 1, 0, 0, 1, 0, 1, "3" * 64, "2" * 64, timestamp, timestamp),
        )
        connection.execute(
            "INSERT INTO prediction_runs (id,job_id,preparation_id,release_id,model_id,"
            "model_sha256,manifest_sha256,feature_digest,request_fingerprint,idempotency_key,"
            "status,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (str(prediction_run_id), job_id, preparation_id, release_id, release["model_id"],
             release["model_sha256"], release["manifest_sha256"], "3" * 64, "6" * 64,
             f"mock-{prediction_run_id}", "running", timestamp, timestamp),
        )
        connection.execute(
            "INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("00000000-0000-4000-8000-000000000025", str(prediction_run_id), "evt-1", 1,
             "2024-01-02T00:00:00Z", "mock:evt-1", 0.25, None, "unavailable",
             0.2489517623052024, "review_recommended", None),
        )
        connection.execute(
            "UPDATE prediction_runs SET status='succeeded',prediction_count=1,"
            "predictions_blob_digest=?,semantic_digest=?,semantic_json=? WHERE id=?",
            (prediction_blob.digest, semantic_hash, semantic_json, str(prediction_run_id)),
        )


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
    prediction_run_id = UUID("00000000-0000-4000-8000-000000000001")
    snapshot = _semantic_payload()
    _release(repository, "release-v1", hashlib.sha256(b"mock replay model").hexdigest())
    _persist_mock_prediction(repository, prediction_run_id, "release-v1", snapshot)
    replay = reproduce(repository, prediction_run_id)
    assert replay.semantic_digest == replay.original_semantic_digest
    assert replay.matches is True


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
    child_bytes = b"mock calibrator coefficients"
    child_digest = hashlib.sha256(child_bytes).hexdigest()
    _release(repository, "base-v1", base_digest)
    manifest = b'{"kind":"sigmoid-calibrator","version":1}'
    child = register_calibrator(
        repository,
        artifact_id="calibrator-v1",
        artifact_bytes=child_bytes,
        manifest_bytes=manifest,
        expected_artifact_sha256=child_digest,
        expected_manifest_sha256=hashlib.sha256(manifest).hexdigest(),
        parent_model_id=f"mock-model-{base_digest[:16]}",
        metadata={"a": "1.25", "b": "-0.5", "protocol_digest": "7" * 64},
    )
    with repository.connection() as connection:
        lineage = connection.execute(
            "SELECT artifact_kind,parent_artifact_id,artifact_sha256 FROM artifact_versions "
            "WHERE artifact_id='calibrator-v1'"
        ).fetchone()
    assert child["parent_artifact_id"] == f"mock-model-{base_digest[:16]}"
    assert tuple(lineage) == ("calibrator", f"mock-model-{base_digest[:16]}", child_digest)
    with pytest.raises(RegistryError, match="could not be verified"):
        register_calibrator(
            repository,
            artifact_id="calibrator-v1",
            artifact_bytes=b"tampered coefficients",
            manifest_bytes=manifest,
            expected_artifact_sha256=hashlib.sha256(b"tampered coefficients").hexdigest(),
            expected_manifest_sha256=hashlib.sha256(manifest).hexdigest(),
            parent_model_id=f"mock-model-{base_digest[:16]}",
            metadata={"a": "1.25", "b": "-0.5", "protocol_digest": "7" * 64},
        )


def test_stale_activation_revisions_are_rejected(tmp_path):
    repository, _ = _repository(tmp_path)
    first_digest = hashlib.sha256(b"model one").hexdigest()
    second_digest = first_digest
    _release(repository, "release-one", first_digest)
    _release(repository, "release-two", second_digest)
    assert repository.activate_release("release-one", expected_revision=0) == 1
    with pytest.raises(RepositoryError, match="revision conflict"):
        repository.activate_release("release-two", expected_revision=0)


def test_activation_and_rollback_keep_historical_prediction_release_snapshot(tmp_path):
    repository, _ = _repository(tmp_path)
    _release(repository, "release-one", hashlib.sha256(b"one").hexdigest())
    same_model = hashlib.sha256(b"one").hexdigest()
    _release(repository, "release-two", same_model)
    repository.activate_release("release-one", expected_revision=0)
    prediction_run_id = "00000000-0000-4000-8000-000000000011"
    _persist_mock_prediction(
        repository, UUID(prediction_run_id), "release-one", _semantic_payload()
    )
    before = repository.get_prediction_semantic_snapshot(prediction_run_id)
    assert repository.activate_release("release-two", expected_revision=1) == 2
    assert rollback_release(repository, "release-one", expected_revision=2) == 3
    assert repository.get_active_release()["release_id"] == "release-one"
    after = repository.get_prediction_semantic_snapshot(prediction_run_id)
    assert after == before
    assert [item["operation"] for item in repository.list_activation_history()] == [
        "activate", "activate", "rollback"
    ]


def test_prediction_semantic_digest_survives_repository_process_restart(tmp_path):
    repository, store = _repository(tmp_path)
    model_digest = hashlib.sha256(b"restart fixture model").hexdigest()
    _release(repository, "restart-release", model_digest)
    prediction_run_id = UUID("00000000-0000-4000-8000-000000000031")
    _persist_mock_prediction(repository, prediction_run_id, "restart-release", _semantic_payload())
    before = _lineage_api().reproduce_prediction(repository, prediction_run_id)

    reopened = CsvPipelineRepository(tmp_path / "pipeline.sqlite", store)
    reopened.initialize()
    after = _lineage_api().reproduce_prediction(reopened, prediction_run_id)
    assert after.semantic_digest == before.semantic_digest
    assert after.original_semantic_digest == before.original_semantic_digest
    assert after.matches is True


def test_activation_history_crash_rolls_back_pointer_and_revision(tmp_path):
    repository, _ = _repository(tmp_path)
    _release(repository, "crash-release", hashlib.sha256(b"activation crash model").hexdigest())
    with repository.connection() as connection:
        connection.execute(
            "CREATE TRIGGER injected_activation_crash BEFORE INSERT ON activation_history "
            "BEGIN SELECT RAISE(ABORT, 'injected activation crash'); END"
        )

    with pytest.raises(sqlite3.IntegrityError, match="injected activation crash"):
        repository.activate_release("crash-release", expected_revision=0)
    assert repository.get_active_release() is None
    assert repository.list_activation_history() == ()
