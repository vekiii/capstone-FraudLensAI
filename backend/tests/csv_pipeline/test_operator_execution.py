"""Restricted executor acceptance tests. All data and artifacts are invented."""

import copy
import hashlib
import json

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.calibration_protocol import freeze_protocol
from fraudlens.csv_pipeline.repository import CsvPipelineRepository


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


@pytest.fixture
def execution(tmp_path, monkeypatch, request):
    from fraudlens.csv_pipeline import operator

    repo = CsvPipelineRepository(tmp_path / "pipeline.sqlite", BlobStore(tmp_path / "blobs"))
    repo.initialize()
    monkeypatch.setenv("CSV_PIPELINE_OPERATOR_ROOT", str(tmp_path))
    model = repo.blob_store.put(b"invented detector")
    manifest = repo.blob_store.put(b"invented manifest")
    base = {
        "model": model.digest,
        "manifest": manifest.digest,
        "feature": operator.FEATURE_MANIFEST_SHA256,
        "environment": operator.environment_digest(),
    }
    repo.register_model_release(
        {
            "model_id": "invented-base",
            "model_sha256": model.digest,
            "manifest_sha256": manifest.digest,
            "model_blob_digest": model.digest,
            "manifest_blob_digest": manifest.digest,
            "artifact_key": manifest.digest,
            "source_sha256": "a" * 64,
            "protocol_sha256": "b" * 64,
            "feature_version": "hi-small-temporal-v1",
            "feature_order_json": "[]",
            "code_digest": "e" * 64,
            "environment_digest": base["environment"],
            "threshold": 0.2489517623052024,
            "runtime_json": "{}",
        },
        "invented-release",
    )
    protocol = freeze_protocol(
        {
            "protocol_id": "invented-operator",
            "algorithm": {
                "name": "sigmoid_on_logit",
                "epsilon": 1e-12,
                "C": 1e6,
                "solver": "lbfgs",
                "max_iter": 1000,
                "tol": 1e-8,
                "class_weight": None,
                "fit_intercept": True,
                "random_state": 42,
            },
            "minimum_support": {"eligible": 1000, "positive": 20, "negative": 20},
            "fit_end_utc": "2024-01-31T23:59:59Z",
            "eval_start_utc": "2024-02-01T00:00:00Z",
            "reliability_bins": 10,
            "raw_threshold": 0.2489517623052024,
            "acceptance": {
                "positive_slope": True,
                "brier_tolerance": 1e-12,
                "log_loss_tolerance": 1e-12,
                "activation": "explicit_operator_acceptance_new_release",
            },
            "authorization_ref": "invented-owner",
        }
    )
    excluded = {
        "base_fit_selection_ids": ["base-used"],
        "consumed_target_ids": ["test-used"],
        "reused_validation_ids": ["validation-used"],
    }
    parts, files, ids = {}, {}, {}
    for key, start, end in [
        ("fit", "2024-01-01T00:00:00Z", "2024-01-31T00:00:00Z"),
        ("evaluation", "2024-02-01T00:00:00Z", "2024-02-29T00:00:00Z"),
    ]:
        predictions = [
            {"event_id": f"{key}-{i}", "raw_score": 0.15 if i % 2 == 0 else 0.7}
            for i in range(1000)
        ]
        labels = [{"event_id": p["event_id"], "label": i % 2} for i, p in enumerate(predictions)]
        ids[key] = [p["event_id"] for p in predictions]
        label_manifest = {
            "schema_version": "csv-restricted-labels-v1",
            "labels_sha256": digest(labels),
            "dataset_sha256": digest(key),
            "target_ids_sha256": digest(sorted(ids[key])),
            "count": len(labels),
        }
        receipt = {
            "dataset_sha256": digest(key),
            "label_manifest_sha256": digest(label_manifest),
            "prediction_sha256": digest(predictions),
            "target_ids_sha256": digest(sorted(ids[key])),
            "base_exclusion_sha256": digest(sorted(excluded["base_fit_selection_ids"])),
            "permission_ref": "invented-owner",
            "provenance_ref": "invented-only",
            "coverage_start_utc": start,
            "coverage_end_utc": end,
        }
        payload = {
            "receipt": receipt,
            "predictions": predictions,
            "labels": labels,
            "label_manifest": label_manifest,
        }
        path = tmp_path / (key + ".json")
        path.write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")))
        files[key] = path
        parts[key] = {
            "data_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "receipt": receipt,
        }
    repo.freeze_calibration_protocol(
        protocol,
        fit_prediction_sha256=parts["fit"]["receipt"]["prediction_sha256"],
        eval_prediction_sha256=parts["evaluation"]["receipt"]["prediction_sha256"],
        fit_target_ids=ids["fit"],
        eval_target_ids=ids["evaluation"],
        **excluded,
    )
    purpose = getattr(request, "param", "calibration")
    run_id = "00000000-0000-4000-8000-000000000061" if purpose == "performance" else None
    if run_id:
        values = json.loads(files["evaluation"].read_text())["predictions"]
        monkeypatch.setattr(
            repo,
            "get_prediction_request",
            lambda run: {
                "status": "succeeded",
                "model_id": "invented-base",
                "model_sha256": base["model"],
                "manifest_sha256": base["manifest"],
                "source_digest": parts["evaluation"]["receipt"]["dataset_sha256"],
            },
        )
        monkeypatch.setattr(
            repo,
            "list_predictions",
            lambda run, offset=0, limit=500: {
                "items": values[offset : offset + limit],
                "total": len(values),
            },
        )
    plan = {
        "protocol_id": protocol.protocol_id,
        "parent_model_id": "invented-base",
        "purpose": purpose,
        "prediction_run_id": run_id,
        "base_hashes": base,
        **parts,
        **excluded,
    }
    operator.freeze_execution(repo, plan)
    authorization = {
        "reference": "invented-owner",
        "status": "authorized",
        "protocol_digest": protocol.protocol_digest,
        "authorization_sha256": "f" * 64,
    }
    return repo, plan, files, authorization


def test_calibrate_evaluate_persist_real_coefficients_and_same_attempt_recovery(
    execution, monkeypatch
):
    from fraudlens.csv_pipeline import operator

    repo, plan, files, auth = execution
    fit = operator.execute(repo, "calibrate", plan["protocol_id"], auth, files["fit"])
    assert fit["status"] == "fitted"
    artifact = repo.get_calibrator_artifact(fit["artifact_id"])
    assert artifact is not None
    assert repo.get_active_release() is None

    def no_second_fit(*args, **kwargs):
        pytest.fail("completed attempt fitted again")

    monkeypatch.setattr(operator, "fit_sigmoid_mapping", no_second_fit)
    assert operator.execute(repo, "calibrate", plan["protocol_id"], auth, files["fit"]) == fit
    result = operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"])
    assert result["status"] == "completed"
    report = repo.get_calibration_evaluation_report(result["evaluation_id"])["report"]
    assert report["candidate"]["eligible"] is True
    assert report["base_hashes_before"] == report["base_hashes_after"]
    assert "event_id" not in json.dumps(report) and "labels" not in json.dumps(report)
    assert (
        operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"]) == result
    )
    assert repo.get_active_release() is None

    from fraudlens.csv_pipeline.registry import load_release_calibrator

    revision = repo.activate_calibrated_release(
        artifact_id=fit["artifact_id"],
        release_id="accepted-invented-calibration",
        evaluation_id=result["evaluation_id"],
        expected_revision=0,
    )
    assert revision == 1
    coefficients, artifact_id = load_release_calibrator(
        repo.blob_store, repo, repo.get_active_release()
    )
    assert artifact_id == fit["artifact_id"] and coefficients.fit_count == 1000


@pytest.mark.parametrize(
    "change", ["unauthorized", "protocol", "payload", "path", "base", "environment"]
)
def test_rejects_before_label_read_or_fit(execution, monkeypatch, tmp_path, change):
    from fraudlens.csv_pipeline import operator

    repo, plan, files, auth = execution
    auth = dict(auth)
    path = files["fit"]
    if change == "unauthorized":
        auth["status"] = "absent"
    if change == "protocol":
        auth["protocol_digest"] = "0" * 64
    if change == "payload":
        path.write_bytes(path.read_bytes() + b" ")
    if change == "path":
        path = tmp_path.parent / "not-under-root.json"
    if change == "base":
        repo.blob_store.path_for(plan["base_hashes"]["model"]).write_bytes(b"tampered")
    if change == "environment":
        monkeypatch.setattr(operator, "environment_digest", lambda: "0" * 64)
    monkeypatch.setattr(
        operator, "decode_input", lambda *a: pytest.fail("labels opened before validation")
    )
    with pytest.raises((ValueError, PermissionError, OSError)):
        operator.execute(repo, "calibrate", plan["protocol_id"], auth, path)


def test_frozen_execution_is_immutable(execution):
    from fraudlens.csv_pipeline import operator

    repo, plan, _, _ = execution
    altered = copy.deepcopy(plan)
    altered["evaluation"]["data_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        operator.freeze_execution(repo, altered)


def test_evaluation_cannot_precede_fit(execution):
    from fraudlens.csv_pipeline import operator

    repo, plan, files, auth = execution
    with pytest.raises(ValueError):
        operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"])


def test_checkpoint_recovery_does_not_recompute_evaluation(execution, monkeypatch):
    from fraudlens.csv_pipeline import operator

    repo, plan, files, auth = execution
    operator.execute(repo, "calibrate", plan["protocol_id"], auth, files["fit"])
    finalize = operator.finalize

    def interrupted(repo, identifier, phase, result):
        if phase == "evaluate":
            raise RuntimeError("interrupted")
        return finalize(repo, identifier, phase, result)

    monkeypatch.setattr(operator, "finalize", interrupted)
    with pytest.raises(RuntimeError):
        operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"])
    monkeypatch.setattr(operator, "finalize", finalize)
    monkeypatch.setattr(
        operator, "compare_scores", lambda **args: pytest.fail("second evaluation look")
    )
    result = operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"])
    assert result["status"] == "completed"


def test_consumed_attempt_without_checkpoint_stays_blocked(execution, monkeypatch):
    from fraudlens.csv_pipeline import operator

    repo, plan, files, auth = execution
    monkeypatch.setattr(
        operator, "decode_input", lambda *args: (_ for _ in ()).throw(ValueError("invalid labels"))
    )
    with pytest.raises(ValueError):
        operator.execute(repo, "calibrate", plan["protocol_id"], auth, files["fit"])

    with pytest.raises(ValueError, match="consumed"):
        operator.execute(repo, "calibrate", plan["protocol_id"], auth, files["fit"])


@pytest.mark.parametrize("execution", ["performance"], indirect=True)
def test_delayed_performance_is_persisted_aggregate_only_without_fitting(execution, monkeypatch):
    from fraudlens.csv_pipeline import operator

    repo, plan, files, auth = execution
    monkeypatch.setattr(
        operator, "fit_sigmoid_mapping", lambda *a: pytest.fail("performance fitted")
    )
    result = operator.execute(
        repo,
        "performance",
        plan["protocol_id"],
        auth,
        files["evaluation"],
        prediction_run_id=plan["prediction_run_id"],
    )
    assert result["metrics"]["eligible_count"] == 1000
    assert result["calibrator_fit"] is False and result["automatic_promotion"] is False
    assert "event_id" not in json.dumps(result) and "labels" not in json.dumps(result)
    assert repo.get_active_release() is None
    with repo.connection() as connection:
        stored = connection.execute(
            "SELECT result_json FROM operator_execution_attempts WHERE phase=?", ("performance",)
        ).fetchone()[0]
    assert json.loads(stored)["metrics"] == result["metrics"]
    assert (
        operator.execute(
            repo,
            "performance",
            plan["protocol_id"],
            auth,
            files["evaluation"],
            prediction_run_id=plan["prediction_run_id"],
        )
        == result
    )
    with pytest.raises(ValueError):
        operator.execute(
            repo,
            "performance",
            plan["protocol_id"],
            auth,
            files["evaluation"],
            prediction_run_id="different-run",
        )
    with pytest.raises(ValueError):
        operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"])


@pytest.mark.parametrize(
    "change",
    ["extra_label", "missing_label", "duplicate", "boolean", "support", "overlap", "unknown"],
)
def test_restricted_join_support_exclusions_and_schema_are_enforced(execution, change):
    from fraudlens.csv_pipeline import operator

    _, plan, files, _ = execution
    payload = json.loads(files["fit"].read_text())
    if change == "extra_label":
        payload["labels"].append({"event_id": "unexpected", "label": 1})
    elif change == "missing_label":
        payload["labels"].pop()
    elif change == "duplicate":
        payload["labels"][1] = payload["labels"][0]
    elif change == "boolean":
        payload["labels"][0]["label"] = True
    elif change == "support":
        for row in payload["labels"]:
            row["label"] = 0
    elif change == "overlap":
        plan["consumed_target_ids"].append(payload["predictions"][0]["event_id"])
    else:
        payload["private_path"] = "never-echo-this"
    part = copy.deepcopy(plan["fit"])
    payload["label_manifest"]["labels_sha256"] = digest(payload["labels"])
    payload["label_manifest"]["count"] = len(payload["labels"])
    part["receipt"]["label_manifest_sha256"] = digest(payload["label_manifest"])
    payload["receipt"] = part["receipt"]
    with pytest.raises(ValueError):
        operator.decode_input(json.dumps(payload).encode(), part, plan)


def test_cli_executes_only_bounded_operator_files(execution, monkeypatch, capsys, tmp_path):
    from fraudlens.csv_pipeline.cli import main

    repo, plan, files, auth = execution
    monkeypatch.setenv("CSV_PIPELINE_DATABASE", str(repo.database_path))
    monkeypatch.setenv("CSV_PIPELINE_STORAGE_ROOT", str(repo.blob_store.root))
    path = tmp_path / "authorization.json"
    path.write_text(json.dumps(auth))
    assert (
        main(
            [
                "calibrate",
                "--protocol-id",
                plan["protocol_id"],
                "--authorization-json",
                str(path),
                "--fit-data-json",
                str(files["fit"]),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "fitted"
    assert (
        main(
            [
                "evaluate",
                "--protocol-id",
                plan["protocol_id"],
                "--authorization-json",
                str(path),
                "--eval-data-json",
                str(files["evaluation"]),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "completed"


def test_tampered_calibrator_refuses_evaluation_before_label_decode(execution, monkeypatch):
    from fraudlens.csv_pipeline import operator
    from fraudlens.csv_pipeline.blobs import BlobIntegrityError

    repo, plan, files, auth = execution
    fit = operator.execute(repo, "calibrate", plan["protocol_id"], auth, files["fit"])
    artifact = repo.get_calibrator_artifact(fit["artifact_id"])
    repo.blob_store.path_for(artifact["blob_digest"]).write_bytes(b"tampered")
    monkeypatch.setattr(
        operator, "decode_input", lambda *a: pytest.fail("tampered fit opened labels")
    )
    with pytest.raises(BlobIntegrityError):
        operator.execute(repo, "evaluate", plan["protocol_id"], auth, files["evaluation"])


def test_operator_input_limits_and_sql_immutability(execution, tmp_path):
    import sqlite3

    from fraudlens.csv_pipeline.cli import _read_operator_bytes

    repo, _, _, _ = execution
    path = tmp_path / "oversized.json"
    path.write_bytes(b" " * 1_048_577)
    with pytest.raises(ValueError):
        _read_operator_bytes(path)
    with repo.connection() as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("UPDATE operator_execution_plans SET plan_json='{}'")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("DELETE FROM operator_execution_plans")
