"""Offline, frozen-input operator execution. Never imported by inference or retrieval.

One durable claim precedes label decoding. A checkpoint may be republished after
interruption; an interrupted computation without a checkpoint stays consumed.
This deliberately cannot grant another evaluation look or fit another mapping.
"""

from __future__ import annotations

import hashlib
import json
import platform
import sqlite3
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from fraudlens.csv_pipeline.calibration import (
    build_calibrator_manifest,
    fit_sigmoid_mapping,
    parse_coefficients,
    serialize_coefficients,
)
from fraudlens.csv_pipeline.calibration_protocol import (
    freeze_protocol,
    join_labels,
    reject_consumed_targets,
    require_execution_authorization,
    validate_dataset_receipt,
    validate_partition_ids,
    validate_support,
)
from fraudlens.csv_pipeline.evaluation import candidate_eligibility, compare_scores
from fraudlens.csv_pipeline.repository import CsvPipelineRepository
from fraudlens.scoring.model_scorer import FEATURE_MANIFEST_SHA256


def encoded(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def environment_digest() -> str:
    """Include calibration's actual locked numeric runtime, beyond model runtime."""
    return digest(
        {
            "python": platform.python_version(),
            **{name: version(name) for name in ("lightgbm", "scikit-learn", "numpy", "scipy")},
        }
    )


def _closed(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("restricted execution fields are incomplete or unknown")


def _sha(value):
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise ValueError("restricted input digest is invalid")


def _protocol(repo, identifier):
    row = repo.get_calibration_protocol(identifier)
    if row is None:
        raise ValueError("frozen protocol is unavailable")
    protocol = freeze_protocol(json.loads(row["protocol_json"]))
    if protocol.protocol_digest != row["protocol_digest"]:
        raise ValueError("protocol digest mismatch")
    return row, protocol


def freeze_execution(repo: CsvPipelineRepository, plan: dict) -> dict:
    """Bind full restricted-file hashes before execution; no label file access."""
    _closed(
        plan,
        {
            "protocol_id",
            "parent_model_id",
            "base_hashes",
            "purpose",
            "prediction_run_id",
            "fit",
            "evaluation",
            "base_fit_selection_ids",
            "consumed_target_ids",
            "reused_validation_ids",
        },
    )
    row, protocol = _protocol(repo, plan["protocol_id"])
    _closed(plan["base_hashes"], {"model", "manifest", "feature", "environment"})
    for value in plan["base_hashes"].values():
        _sha(value)
    for key, prefix in [("fit", "fit"), ("evaluation", "eval")]:
        part = plan[key]
        _closed(part, {"data_sha256", "receipt"})
        _sha(part["data_sha256"])
        validate_dataset_receipt(part["receipt"])
        receipt = part["receipt"]
        if (
            receipt["prediction_sha256"] != row[prefix + "_prediction_sha256"]
            or receipt["target_ids_sha256"] != row[prefix + "_target_ids_sha256"]
            or receipt["base_exclusion_sha256"] != row["base_exclusion_sha256"]
        ):
            raise ValueError("partition does not match frozen prediction/identity receipts")

        def instant(text):
            return datetime.fromisoformat(text.replace("Z", "+00:00"))

        doc = protocol.to_document()
        if (
            key == "fit" and instant(receipt["coverage_end_utc"]) > instant(doc["fit_end_utc"])
        ) or (
            key == "evaluation"
            and instant(receipt["coverage_start_utc"]) < instant(doc["eval_start_utc"])
        ):
            raise ValueError("dataset chronology differs from the frozen protocol")
    for key in ("base_fit_selection_ids", "consumed_target_ids", "reused_validation_ids"):
        validate_partition_ids(
            fit_target_ids=[], eval_target_ids=[], base_fit_selection_ids=plan[key]
        )
    if digest(sorted(plan["base_fit_selection_ids"])) != row["base_exclusion_sha256"]:
        raise ValueError("base exclusions differ from frozen protocol")
    _base_hashes(repo, plan)
    if plan["purpose"] == "performance":
        _verify_stored_predictions(repo, plan["prediction_run_id"], plan["evaluation"], plan)
    elif plan["purpose"] != "calibration" or plan["prediction_run_id"] is not None:
        raise ValueError("execution purpose or prediction binding is invalid")
    try:
        with repo.connection() as connection:
            connection.execute(
                "INSERT INTO operator_execution_plans VALUES (?,?,?)",
                (plan["protocol_id"], digest(plan), encoded(plan)),
            )
            connection.commit()
    except sqlite3.IntegrityError:
        raise ValueError("execution plan is already frozen") from None
    return {"protocol_id": plan["protocol_id"], "plan_digest": digest(plan), "status": "frozen"}


def _base_hashes(repo, plan):
    if plan["base_hashes"]["feature"] != FEATURE_MANIFEST_SHA256:
        raise ValueError("feature provenance differs from the pinned original manifest")
    with repo.connection() as connection:
        parent = connection.execute(
            "SELECT * FROM registered_models WHERE model_id=?", (plan["parent_model_id"],)
        ).fetchone()
    if parent is None:
        raise ValueError("base model is unavailable")
    for key in ("model", "manifest"):
        if parent[key + "_sha256"] != plan["base_hashes"][key]:
            raise ValueError("base model binding mismatch")
        repo.blob_store.verify(parent[key + "_blob_digest"])
        if parent[key + "_blob_digest"] != plan["base_hashes"][key]:
            raise ValueError("base artifact mismatch")
    if environment_digest() != plan["base_hashes"]["environment"]:
        raise ValueError("execution environment differs from frozen plan")
    return dict(plan["base_hashes"])


def decode_input(raw: bytes, part: dict, plan: dict) -> tuple[list, list]:
    """Called only after authorization, full-file hashing and durable consumption."""
    value = json.loads(raw)
    _closed(value, {"receipt", "predictions", "labels", "label_manifest"})
    if value["receipt"] != part["receipt"]:
        raise ValueError("dataset receipt differs from frozen input")
    predictions, labels = value["predictions"], value["labels"]
    if (
        not isinstance(predictions, list)
        or not isinstance(labels, list)
        or len(predictions) > 100000
    ):
        raise ValueError("restricted records exceed bounded schema")
    receipt = part["receipt"]
    manifest = value["label_manifest"]
    _closed(
        manifest,
        {"schema_version", "labels_sha256", "dataset_sha256", "target_ids_sha256", "count"},
    )
    if (
        manifest["schema_version"] != "csv-restricted-labels-v1"
        or type(manifest["count"]) is not int
        or manifest["count"] != len(labels)
        or manifest["labels_sha256"] != digest(labels)
        or manifest["dataset_sha256"] != receipt["dataset_sha256"]
        or manifest["target_ids_sha256"] != receipt["target_ids_sha256"]
        or digest(predictions) != receipt["prediction_sha256"]
        or digest(manifest) != receipt["label_manifest_sha256"]
    ):
        raise ValueError("prediction or label content digest mismatch")
    joined = join_labels(predictions, labels)
    validate_support(joined)
    ids = [row.event_id for row in joined]
    if digest(sorted(ids)) != receipt["target_ids_sha256"]:
        raise ValueError("target identity digest mismatch")
    validate_partition_ids(
        fit_target_ids=ids,
        eval_target_ids=[],
        base_fit_selection_ids=plan["base_fit_selection_ids"],
    )
    reject_consumed_targets(
        target_ids=ids,
        consumed_target_ids=plan["consumed_target_ids"],
        reused_validation_ids=plan["reused_validation_ids"],
    )
    return predictions, [row.label for row in joined]


def isolation_receipt(predictions, part, plan):
    """Derive the proof from validated identities, rather than a caller boolean."""
    ids = {row["event_id"] for row in predictions}
    excluded = (
        set(plan["base_fit_selection_ids"])
        | set(plan["consumed_target_ids"])
        | set(plan["reused_validation_ids"])
    )
    return {
        "target_ids_sha256": digest(sorted(ids)),
        "exclusions_sha256": digest(sorted(excluded)),
        "verified": (
            len(ids) == len(predictions)
            and digest(sorted(ids)) == part["receipt"]["target_ids_sha256"]
            and not ids.intersection(excluded)
        ),
    }


def _attempt(repo, identifier, phase):
    with repo.connection() as connection:
        row = connection.execute(
            "SELECT * FROM operator_execution_attempts WHERE protocol_id=? AND phase=?",
            (identifier, phase),
        ).fetchone()
    return None if row is None else dict(row)


def _checkpoint(repo, identifier, phase, result):
    with repo.connection() as connection:
        connection.execute(
            "UPDATE operator_execution_attempts SET result_json=? "
            "WHERE protocol_id=? AND phase=? AND result_json IS NULL",
            (encoded(result), identifier, phase),
        )
        connection.commit()


def execute(
    repo: CsvPipelineRepository,
    phase: str,
    identifier: str,
    authorization: dict,
    data_path: Path,
    *,
    prediction_run_id: str | None = None,
) -> dict:
    if phase not in {"calibrate", "evaluate", "performance"}:
        raise ValueError("unknown restricted execution phase")
    _, protocol = _protocol(repo, identifier)
    require_execution_authorization(protocol, authorization)
    with repo.connection() as connection:
        row = connection.execute(
            "SELECT * FROM operator_execution_plans WHERE protocol_id=?", (identifier,)
        ).fetchone()
    if row is None:
        raise ValueError("dataset-bound execution plan is required")
    plan = json.loads(row["plan_json"])
    if digest(plan) != row["plan_digest"]:
        raise ValueError("execution plan digest mismatch")
    before = _base_hashes(repo, plan)
    if (phase == "performance") != (plan["purpose"] == "performance"):
        raise ValueError("authorization is frozen for a different execution purpose")
    if phase == "performance" and prediction_run_id != plan["prediction_run_id"]:
        raise ValueError("prediction run differs from frozen performance plan")
    part = plan["fit" if phase == "calibrate" else "evaluation"]
    # Read as opaque bounded bytes and hash before JSON/label decoding.
    from fraudlens.csv_pipeline.cli import _read_operator_bytes

    raw = _read_operator_bytes(data_path)
    if hashlib.sha256(raw).hexdigest() != part["data_sha256"]:
        raise ValueError("restricted input differs from frozen file hash")
    existing = _attempt(repo, identifier, phase)
    if existing is not None:
        if existing["authorization_sha256"] != authorization["authorization_sha256"]:
            raise PermissionError("attempt authorization differs")
        if existing["result_json"] is None:
            raise ValueError("attempt consumed without checkpoint; another execution is forbidden")
        return finalize(repo, identifier, phase, json.loads(existing["result_json"]))
    fit = _attempt(repo, identifier, "calibrate")
    if phase == "evaluate" and (fit is None or fit["result_json"] is None):
        raise ValueError("evaluation requires a completed frozen fit")
    if phase == "evaluate":
        # Reverify/recover the exact coefficient and manifest blobs before any
        # evaluation labels are decoded. Corrupted candidates cannot be accepted.
        finalize(repo, identifier, "calibrate", json.loads(fit["result_json"]))
    if phase == "performance":
        _verify_stored_predictions(repo, prediction_run_id, part, plan)
    # All phases share one auth identity; evaluate and performance are mutually
    # exclusive, so a protocol cannot be used for another look under a new name.
    with repo.connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        opposite = "performance" if phase == "evaluate" else "evaluate"
        if (
            phase != "calibrate"
            and connection.execute(
                "SELECT 1 FROM operator_execution_attempts WHERE protocol_id=? AND phase=?",
                (identifier, opposite),
            ).fetchone()
        ):
            raise ValueError("evaluation authorization already consumed for another purpose")
        other = connection.execute(
            "SELECT authorization_sha256 FROM operator_execution_attempts WHERE protocol_id=?",
            (identifier,),
        ).fetchall()
        if any(item[0] != authorization["authorization_sha256"] for item in other):
            raise PermissionError("authorization changed between phases")
        try:
            connection.execute(
                "INSERT INTO operator_execution_attempts VALUES (?,?,?,NULL)",
                (identifier, phase, authorization["authorization_sha256"]),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            raise ValueError("attempt already claimed") from None
    evaluation_attempt = None
    if phase == "evaluate":
        repo.authorize_calibration_evaluation(protocol, authorization)
        evaluation_attempt = repo.begin_calibration_evaluation(
            protocol_id=identifier, authorization_ref=authorization["reference"]
        )
    predictions, labels = decode_input(raw, part, plan)
    isolation = isolation_receipt(predictions, part, plan)
    scores = [float(p["raw_score"]) for p in predictions]
    if phase == "calibrate":
        coefficients = fit_sigmoid_mapping(scores, labels)
        result = {
            "a": coefficients.a,
            "b": coefficients.b,
            "converged": coefficients.converged,
            "fit_count": coefficients.fit_count,
            "base_hashes": before,
            "isolation": isolation,
        }
    elif phase == "evaluate":
        fitted = json.loads(fit["result_json"])
        from fraudlens.csv_pipeline.calibration import apply_sigmoid

        calibrated = [apply_sigmoid(score, fitted["a"], fitted["b"]) for score in scores]
        metrics = compare_scores(labels=labels, raw_scores=scores, calibrated_scores=calibrated)
        after = _base_hashes(repo, plan)
        candidate = candidate_eligibility(
            {
                "integrity_verified": before == after == fitted["base_hashes"],
                "isolation_verified": (
                    fitted["isolation"]["verified"]
                    and isolation["verified"]
                    and fitted["isolation"]["exclusions_sha256"] == isolation["exclusions_sha256"]
                    and fitted["isolation"]["target_ids_sha256"] != isolation["target_ids_sha256"]
                ),
                "converged": fitted["converged"],
                "a": fitted["a"],
                "raw_brier": metrics["raw"]["brier"],
                "calibrated_brier": metrics["calibrated"]["brier"],
                "raw_log_loss": metrics["raw"]["log_loss"],
                "calibrated_log_loss": metrics["calibrated"]["log_loss"],
            }
        )
        result = {
            "attempt_id": evaluation_attempt["attempt_id"],
            "report": {
                **metrics,
                "base_hashes_before": before,
                "base_hashes_after": after,
                "candidate": candidate,
                "auto_promoted": False,
                "activation_required": "explicit_operator_acceptance_new_release",
            },
        }
    else:
        metrics = compare_scores(labels=labels, raw_scores=scores, calibrated_scores=scores)
        result = {
            "prediction_run_id": prediction_run_id,
            "metrics": metrics,
            "calibrator_fit": False,
            "automatic_promotion": False,
        }
    if _base_hashes(repo, plan) != before:
        raise ValueError("base artifact changed during execution")
    _checkpoint(repo, identifier, phase, result)
    return finalize(repo, identifier, phase, result)


def _verify_stored_predictions(repo, run_id, part, plan):
    run = repo.get_prediction_request(run_id)
    if (
        run is None
        or run["status"] != "succeeded"
        or run["model_id"] != plan["parent_model_id"]
        or run["model_sha256"] != plan["base_hashes"]["model"]
        or run["manifest_sha256"] != plan["base_hashes"]["manifest"]
        or run["source_digest"] != part["receipt"]["dataset_sha256"]
    ):
        raise ValueError("performance requires the frozen completed prediction run")
    predictions = []
    offset = 0
    while True:
        page = repo.list_predictions(run_id, offset=offset, limit=500)
        if not page["items"]:
            break
        predictions.extend(
            {"event_id": row["event_id"], "raw_score": row["raw_score"]} for row in page["items"]
        )
        offset += len(page["items"])
        if offset > 100000:
            raise ValueError("prediction run exceeds bounded record limit")
    if digest(predictions) != part["receipt"]["prediction_sha256"]:
        raise ValueError("performance predictions differ from stored frozen run")


def finalize(repo, identifier, phase, result):
    """Idempotent recovery of checkpointed results; no label decode or computation."""
    if phase == "performance":
        return {"status": "completed", "report_type": "delayed_performance", **result}
    with repo.connection() as connection:
        plan = json.loads(
            connection.execute(
                "SELECT plan_json FROM operator_execution_plans WHERE protocol_id=?", (identifier,)
            ).fetchone()[0]
        )
    if phase == "calibrate":
        artifact_id = "sigmoid-" + digest({"protocol": identifier, "fit": result})[:32]
        payload = serialize_coefficients(a=result["a"], b=result["b"]).encode()
        parse_coefficients(payload.decode())
        manifest, manifest_hash = build_calibrator_manifest(
            a=result["a"],
            b=result["b"],
            parent_model_sha256=plan["base_hashes"]["model"],
            parent_manifest_sha256=plan["base_hashes"]["manifest"],
            protocol_sha256=_protocol(repo, identifier)[1].protocol_digest,
            environment_sha256=plan["base_hashes"]["environment"],
            feature_version="hi-small-temporal-v1",
        )
        repo.register_calibrator_version(
            artifact_id=artifact_id,
            artifact_bytes=payload,
            manifest_bytes=manifest,
            expected_artifact_sha256=hashlib.sha256(payload).hexdigest(),
            expected_manifest_sha256=manifest_hash,
            parent_model_id=plan["parent_model_id"],
            metadata={"fit_count": result["fit_count"]},
        )
        with repo.connection() as connection:
            old = connection.execute(
                "SELECT fit_report_sha256 FROM calibration_candidates WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
        if old is None:
            repo.register_calibration_candidate(
                artifact_id=artifact_id, protocol_id=identifier, fit_report_sha256=digest(result)
            )
        elif old[0] != digest(result):
            raise ValueError("candidate fit checkpoint mismatch")
        return {"status": "fitted", "artifact_id": artifact_id, "protocol_id": identifier}
    evaluation_id = "evaluation-" + digest(identifier)[:32]
    old = repo.get_calibration_evaluation_report(evaluation_id)
    if old is not None:
        if old["report"] != result["report"]:
            raise ValueError("evaluation checkpoint mismatch")
        return {
            "evaluation_id": evaluation_id,
            "report_sha256": old["report_sha256"],
            "candidate_eligible": old["candidate_eligible"],
            "status": "completed",
        }
    return repo.complete_calibration_evaluation(
        attempt_id=result["attempt_id"], evaluation_id=evaluation_id, report=result["report"]
    )
