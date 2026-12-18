"""Frozen, label-restricted calibration protocol validation.

This module validates declarations and invented/test records only. Label access
and calibration execution belong to a later explicitly authorized offline task.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping, Sequence

_DIGEST = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_EVENT_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z", re.ASCII)
_PROTOCOL_FIELDS = {
    "protocol_id", "algorithm", "minimum_support", "fit_end_utc",
    "eval_start_utc", "reliability_bins", "raw_threshold", "acceptance",
    "authorization_ref",
}
_ALGORITHM = {
    "name": "sigmoid_on_logit", "epsilon": 1e-12, "C": 1e6,
    "solver": "lbfgs", "max_iter": 1000, "tol": 1e-8,
    "class_weight": None, "fit_intercept": True, "random_state": 42,
}
_ACCEPTANCE = {
    "positive_slope": True, "brier_tolerance": 1e-12,
    "log_loss_tolerance": 1e-12,
    "activation": "explicit_operator_acceptance_new_release",
}
_SUPPORT = {"eligible": 1000, "positive": 20, "negative": 20}


class CalibrationProtocolError(ValueError):
    """A protocol, dataset, join, or authorization declaration is invalid."""


@dataclass(frozen=True)
class FrozenCalibrationProtocol:
    protocol_id: str
    protocol_digest: str
    _canonical_json: str

    def to_document(self) -> dict[str, object]:
        return json.loads(self._canonical_json)


@dataclass(frozen=True)
class JoinedLabel:
    event_id: str
    label: int


def freeze_protocol(document: Mapping[str, object]) -> FrozenCalibrationProtocol:
    """Validate and canonically freeze the exact, method-level v1 protocol."""
    if not isinstance(document, Mapping) or set(document) != _PROTOCOL_FIELDS:
        raise CalibrationProtocolError("protocol fields are incomplete or unknown")
    if not isinstance(document["protocol_id"], str) or not _EVENT_ID.fullmatch(document["protocol_id"]):
        raise CalibrationProtocolError("protocol identity is invalid")
    if document["algorithm"] != _ALGORITHM:
        raise CalibrationProtocolError("algorithm does not match frozen sigmoid protocol")
    if document["minimum_support"] != _SUPPORT:
        raise CalibrationProtocolError("minimum support does not match frozen protocol")
    if document["reliability_bins"] != 10 or type(document["reliability_bins"]) is not int:
        raise CalibrationProtocolError("reliability bins must be the frozen 10 bins")
    threshold = document["raw_threshold"]
    if type(threshold) not in (int, float) or threshold != 0.2489517623052024:
        raise CalibrationProtocolError("raw threshold differs from the frozen review policy")
    if document["acceptance"] != _ACCEPTANCE:
        raise CalibrationProtocolError("acceptance policy differs from frozen protocol")
    authorization_ref = document["authorization_ref"]
    if not isinstance(authorization_ref, str) or not authorization_ref.strip():
        raise CalibrationProtocolError("protocol authorization reference is required")
    fit_end = _utc_instant(document["fit_end_utc"], "fit_end_utc")
    eval_start = _utc_instant(document["eval_start_utc"], "eval_start_utc")
    if fit_end >= eval_start:
        raise CalibrationProtocolError("fit cutoff must precede evaluation start chronologically")
    normalized = dict(document)
    normalized["fit_end_utc"] = _utc_text(fit_end)
    normalized["eval_start_utc"] = _utc_text(eval_start)
    canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    digest = hashlib.sha256(canonical.encode("ascii")).hexdigest()
    return FrozenCalibrationProtocol(str(document["protocol_id"]), digest, canonical)


def validate_partition_ids(
    *, fit_target_ids: Sequence[str] | set[str],
    eval_target_ids: Sequence[str] | set[str],
    base_fit_selection_ids: Sequence[str] | set[str],
) -> None:
    """Reject target overlap within/between new partitions and base selection."""
    fit = _validated_ids(fit_target_ids, "fit")
    evaluation = _validated_ids(eval_target_ids, "evaluation")
    base = _validated_ids(base_fit_selection_ids, "base fit/selection")
    if fit & evaluation or fit & base or evaluation & base:
        raise CalibrationProtocolError("partition targets must be disjoint from each other and base fit/selection")


def reject_consumed_targets(
    *, target_ids: Sequence[str] | set[str],
    consumed_target_ids: Sequence[str] | set[str],
    reused_validation_ids: Sequence[str] | set[str],
) -> None:
    targets = _validated_ids(target_ids, "target")
    consumed = _validated_ids(consumed_target_ids, "consumed target")
    reused = _validated_ids(reused_validation_ids, "reused validation")
    if targets & (consumed | reused):
        raise CalibrationProtocolError("consumed holdout or reused validation target is ineligible")


def join_labels(
    predictions: Sequence[Mapping[str, object]],
    labels: Sequence[Mapping[str, object]],
) -> tuple[JoinedLabel, ...]:
    """Perform an exact, one-to-one restricted join without returning label rows."""
    expected: list[str] = []
    for prediction in predictions:
        if not isinstance(prediction, Mapping) or set(prediction) != {"event_id", "raw_score"}:
            raise CalibrationProtocolError("prediction join input schema is invalid")
        event_id = prediction["event_id"]
        score = prediction["raw_score"]
        if not isinstance(event_id, str) or not _EVENT_ID.fullmatch(event_id):
            raise CalibrationProtocolError("prediction event identity is invalid")
        if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
            raise CalibrationProtocolError("prediction raw score is invalid")
        expected.append(event_id)
    if len(set(expected)) != len(expected):
        raise CalibrationProtocolError("prediction event identities must be unique")

    joined: dict[str, int] = {}
    for row in labels:
        if not isinstance(row, Mapping) or set(row) != {"event_id", "label"}:
            raise CalibrationProtocolError("restricted label schema must be exactly event_id,label")
        event_id, label = row["event_id"], row["label"]
        if not isinstance(event_id, str) or not _EVENT_ID.fullmatch(event_id):
            raise CalibrationProtocolError("label event identity is invalid")
        if event_id in joined:
            raise CalibrationProtocolError("duplicate label event identity")
        if type(label) is not int or label not in (0, 1):
            raise CalibrationProtocolError("label must be integer zero or one")
        joined[event_id] = label
    if set(joined) != set(expected):
        raise CalibrationProtocolError("label join must exactly match eligible prediction identities")
    return tuple(JoinedLabel(event_id, joined[event_id]) for event_id in expected)


def validate_support(
    labels: Sequence[Mapping[str, object] | JoinedLabel], *,
    minimum_eligible: int = 1000, minimum_positive: int = 20,
    minimum_negative: int = 20,
) -> dict[str, int]:
    """Enforce independent minimum support while preserving natural prevalence."""
    if any(type(value) is not int or value < 1 for value in
           (minimum_eligible, minimum_positive, minimum_negative)):
        raise CalibrationProtocolError("support limits must be positive integers")
    values: list[int] = []
    for row in labels:
        label = row.label if isinstance(row, JoinedLabel) else row.get("label") if isinstance(row, Mapping) else None
        if type(label) is not int or label not in (0, 1):
            raise CalibrationProtocolError("support input contains an invalid binary label")
        values.append(label)
    positive = sum(values)
    negative = len(values) - positive
    if len(values) < minimum_eligible or positive < minimum_positive or negative < minimum_negative:
        raise CalibrationProtocolError("eligible, positive, and negative class support is insufficient")
    return {"eligible": len(values), "positive": positive, "negative": negative}


def require_execution_authorization(
    protocol: FrozenCalibrationProtocol, authorization_record: Mapping[str, object] | None,
) -> None:
    """Fail closed unless an explicit receipt binds this frozen protocol."""
    if not isinstance(protocol, FrozenCalibrationProtocol):
        raise CalibrationProtocolError("a frozen protocol is required")
    if not isinstance(authorization_record, Mapping):
        raise PermissionError("written evaluation authorization is required")
    required = {"reference", "status", "protocol_digest", "authorization_sha256"}
    if set(authorization_record) != required:
        raise PermissionError("evaluation authorization receipt is incomplete or unknown")
    if (authorization_record["reference"] != protocol.to_document()["authorization_ref"]
            or authorization_record["status"] != "authorized"
            or authorization_record["protocol_digest"] != protocol.protocol_digest
            or not isinstance(authorization_record["authorization_sha256"], str)
            or not _DIGEST.fullmatch(authorization_record["authorization_sha256"])):
        raise PermissionError("evaluation authorization does not bind the frozen protocol")


def validate_dataset_receipt(receipt: Mapping[str, object]) -> None:
    """Validate declared provenance/exclusion digests without opening any data."""
    required = {
        "dataset_sha256", "label_manifest_sha256", "prediction_sha256",
        "target_ids_sha256", "base_exclusion_sha256", "permission_ref",
        "provenance_ref", "coverage_start_utc", "coverage_end_utc",
    }
    if not isinstance(receipt, Mapping) or set(receipt) != required:
        raise CalibrationProtocolError("dataset receipt is incomplete or has unknown fields")
    for name in ("dataset_sha256", "label_manifest_sha256", "prediction_sha256",
                 "target_ids_sha256", "base_exclusion_sha256"):
        value = receipt[name]
        if not isinstance(value, str) or not _DIGEST.fullmatch(value):
            raise CalibrationProtocolError(f"dataset receipt {name} must be lowercase SHA-256")
    for name in ("permission_ref", "provenance_ref"):
        if not isinstance(receipt[name], str) or not receipt[name].strip():
            raise CalibrationProtocolError(f"dataset receipt {name} is required")
    start = _utc_instant(receipt["coverage_start_utc"], "coverage_start_utc")
    end = _utc_instant(receipt["coverage_end_utc"], "coverage_end_utc")
    if start > end:
        raise CalibrationProtocolError("dataset coverage is reversed")


def _validated_ids(values: Sequence[str] | set[str], label: str) -> set[str]:
    if isinstance(values, (str, bytes)):
        raise CalibrationProtocolError(f"{label} IDs must be a collection of identities")
    result = list(values)
    if any(not isinstance(value, str) or not _EVENT_ID.fullmatch(value) for value in result):
        raise CalibrationProtocolError(f"{label} identity is invalid")
    if len(set(result)) != len(result):
        raise CalibrationProtocolError(f"{label} identities contain duplicates")
    return set(result)


def _utc_instant(value: object, name: str) -> datetime:
    if not isinstance(value, str):
        raise CalibrationProtocolError(f"{name} must be an explicit UTC ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CalibrationProtocolError(f"{name} must be an explicit UTC ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise CalibrationProtocolError(f"{name} must use explicit UTC")
    return parsed.astimezone(timezone.utc)


def _utc_text(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")
