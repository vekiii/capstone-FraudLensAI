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
