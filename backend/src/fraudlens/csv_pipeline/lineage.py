"""Deterministic semantic digest primitives for immutable CSV pipeline outputs."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping
from uuid import UUID

_VOLATILE_KEYS = frozenset(
    {
        "created_at",
        "created_at_utc",
        "updated_at",
        "updated_at_utc",
        "job_id",
        "run_id",
        "prediction_run_id",
        "request_id",
        "attempt_id",
        "retry_id",
        "attempt",
        "duration_ms",
        "elapsed_ms",
        "execution_uuid",
        "retry_uuid",
    }
)


def _normalise(value: Any, *, key: str | None = None) -> Any:
    if key in _VOLATILE_KEYS:
        return _DROP
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("semantic timestamps must have an explicit timezone")
        value = value.astimezone(timezone.utc)
        return value.isoformat(timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("semantic decimals must be finite")
        return format(value, "f")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("semantic numbers must be finite")
    if isinstance(value, str) and key is not None and key.endswith("_utc"):
        try:
            instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("semantic UTC timestamp is invalid") from exc
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("semantic timestamps must have an explicit timezone")
        return instant.astimezone(timezone.utc).isoformat(timespec="microseconds").replace(
            "+00:00", "Z"
        )
    if isinstance(value, Mapping):
        result = {}
        for child_key, child_value in value.items():
            if not isinstance(child_key, str):
                raise TypeError("semantic object keys must be strings")
            normalized = _normalise(child_value, key=child_key)
            if normalized is not _DROP:
                if child_key == "records" and isinstance(normalized, list):
                    normalized.sort(key=lambda item: (
                        item.get("record_number", 0) if isinstance(item, dict) else 0,
                        item.get("event_id", "") if isinstance(item, dict) else "",
                    ))
                result[child_key] = normalized
        return result
    if isinstance(value, (list, tuple)):
        return [_normalise(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise TypeError(f"unsupported semantic value: {type(value).__name__}")


class _Drop:
    pass


_DROP = _Drop()


def semantic_digest(document: Mapping[str, Any]) -> str:
    """Hash canonical JSON after excluding execution-only metadata.

    Semantic input and ordered record values remain in the digest. Dictionary
    keys are sorted, decimals use fixed-point text and UTC instants are
    normalized. Callers must provide records in stable event/source order.
    """
    normalized = _normalise(document)
    if not isinstance(normalized, dict):
        raise TypeError("semantic document must be an object")
    encoded = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class ReplayReceipt:
    prediction_run_id: UUID
    original_semantic_digest: str
    semantic_digest: str
    matches: bool

    def safe_receipt(self) -> dict[str, object]:
        """Project only stable identifiers and digests; never expose local paths."""
        return {
            "prediction_run_id": str(self.prediction_run_id),
            "original_semantic_digest": self.original_semantic_digest,
            "semantic_digest": self.semantic_digest,
            "matches": self.matches,
        }


def reproduce_prediction(repository, prediction_run_id: UUID) -> ReplayReceipt:
    """Re-hash a stored immutable prediction semantic snapshot and verify blobs."""
    snapshot = repository.get_prediction_semantic_snapshot(prediction_run_id)
    if snapshot is None:
        raise KeyError("prediction_run_not_found")
    repository.blob_store.verify(snapshot["predictions_blob_digest"])
    computed = semantic_digest(json.loads(snapshot["semantic_json"]))
    expected = snapshot["semantic_digest"]
    if computed != expected:
        raise ValueError("stored prediction semantic digest does not match its snapshot")
    return ReplayReceipt(UUID(str(prediction_run_id)), expected, computed, computed == expected)


def resolve_prediction_lineage(repository, prediction_run_id: UUID | str) -> dict[str, object]:
    """Resolve immutable prediction references into a path-free operator receipt.

    Blob hashes establish stored-byte integrity. They do not claim that the
    original model artifact or its native score parity has been approved.
    """
    try:
        normalized_id = UUID(str(prediction_run_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("prediction run id must be a UUID") from exc
    resolved = repository.get_prediction_lineage(normalized_id)
    if resolved is None:
        raise KeyError("prediction_run_not_found")
    replay = reproduce_prediction(repository, normalized_id)
    run = resolved["run"]
    snapshot = repository.get_prediction_semantic_snapshot(normalized_id)
    semantic = json.loads(snapshot["semantic_json"])
    expected_references = {
        "release_id": run["release_id"],
        "model_version": run["model_id"],
        "model_digest": run["model_sha256"],
        "manifest_digest": run["manifest_sha256"],
        "feature_digest": run["feature_digest"],
        "code_digest": run["code_digest"],
        "environment_digest": run["environment_digest"],
    }
    if any(semantic.get(key) != value for key, value in expected_references.items()):
        raise ValueError("prediction semantic snapshot conflicts with persisted lineage")

    if (
        run["artifact_kind"] != "base_detector"
        or run["artifact_sha256"] != run["model_sha256"]
        or run["artifact_manifest_sha256"] != run["manifest_sha256"]
        or run["blob_digest"] != run["model_sha256"]
        or run["manifest_blob_digest"] != run["manifest_sha256"]
    ):
        raise ValueError("registered model artifact lineage is unresolved")
    repository.blob_store.verify(run["blob_digest"])
    repository.blob_store.verify(run["manifest_blob_digest"])

    activation_history = [
        {
            "revision": item["revision"],
            "prior_release_id": item["prior_release_id"],
            "active_release_id": item["active_release_id"],
            "operation": item["operation"],
            "created_at_utc": item["created_at_utc"],
        }
        for item in resolved["activation_history"]
    ]
    return {
        "prediction_run_id": str(normalized_id),
        "status": "resolved",
        "semantic_digest": replay.semantic_digest,
        "replay_matches": replay.matches,
        "verification_scope": (
            "synthetic_fixture" if run["synthetic_data"] else "registered_bytes_only"
        ),
        "actual_model_parity": "not_verified",
        "references": {
            "input": {"digest": semantic["input_digest"], "status": "resolved"},
            "configuration": {"digest": semantic["configuration_digest"], "status": "resolved"},
            "features": {"digest": semantic["feature_digest"], "status": "resolved"},
            "model": {
                "model_id": run["model_id"],
                "sha256": run["model_sha256"],
                "artifact_kind": run["artifact_kind"],
                "status": "content_verified",
            },
            "manifest": {"sha256": run["manifest_sha256"], "status": "content_verified"},
            "release": {
                "release_id": run["release_id"],
                "status": run["release_status"],
                "created_at_utc": run["release_created_at_utc"],
            },
            "code": {"digest": run["code_digest"], "status": "resolved"},
            "environment": {"digest": run["environment_digest"], "status": "resolved"},
            "calibration": {
                "status": "unresolved",
                "reason": "prediction_snapshot_has_no_calibrator_reference",
            },
        },
        "calibrator_versions": [
            {
                "artifact_id": item["artifact_id"],
                "sha256": item["artifact_sha256"],
                "manifest_sha256": item["manifest_sha256"],
                "parent_artifact_id": item["parent_artifact_id"],
                "status": "registered_not_snapshotted",
            }
            for item in resolved["calibrators"]
        ],
        "activation_history": activation_history,
    }
