"""Label-free raw-score adapter for coverage-gated CSV feature batches."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from typing import Mapping, Protocol

from fraudlens.csv_pipeline.calibration import SigmoidCoefficients
from fraudlens.csv_pipeline.preparation import PreparedBatch
from fraudlens.scoring.model_scorer import THRESHOLD
from fraudlens.scoring.vector_predictor import VectorPredictionError, VerifiedVectorPredictor

_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_EVENT_ID = re.compile(r"[A-Za-z0-9._-]{1,64}\Z", re.ASCII)
_RELEASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z", re.ASCII)


class InferenceBlocked(ValueError):
    """The batch or score is ineligible for immutable publication."""


class CalibrationStatus(StrEnum):
    UNAVAILABLE = "unavailable"
    ACTIVE = "active"


@dataclass(frozen=True, slots=True)
class Prediction:
    """Immutable score contract; it contains no target or label fields."""

    event_id: str
    record_number: int
    raw_score: float
    calibrated_score: float | None
    calibration_status: CalibrationStatus
    raw_threshold: float
    review_status: str
    transaction_id: str
    dataset_sha256: str
    model_id: str
    model_sha256: str
    manifest_sha256: str
    release_id: str
    occurred_at_utc: datetime
    calibration_id: str | None = None

    def __post_init__(self) -> None:
        if (not isinstance(self.event_id, str) or _EVENT_ID.fullmatch(self.event_id) is None
                or type(self.record_number) is not int or self.record_number < 1):
            raise ValueError("prediction identity is invalid")
        for name, value in (("raw_score", self.raw_score),
                            ("raw_threshold", self.raw_threshold)):
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be finite and in [0,1]")
        if self.raw_threshold != THRESHOLD:
            raise ValueError("raw threshold differs from the frozen model policy")
        if self.calibration_status is CalibrationStatus.UNAVAILABLE:
            if self.calibrated_score is not None or self.calibration_id is not None:
                raise ValueError("unavailable calibration requires a null score")
        elif self.calibration_status is CalibrationStatus.ACTIVE:
            if (type(self.calibrated_score) not in (int, float)
                    or not math.isfinite(self.calibrated_score)
                    or not 0 <= self.calibrated_score <= 1):
                raise ValueError("active calibration requires a finite score in [0,1]")
            if not isinstance(self.calibration_id, str) or _RELEASE_ID.fullmatch(self.calibration_id) is None:
                raise ValueError("active calibration requires an artifact identity")
        else:
            raise ValueError("calibration status is invalid")
        expected_status = "review_recommended" if self.raw_score >= THRESHOLD else "below_threshold"
        if self.review_status != expected_status:
            raise ValueError("review status must use the frozen raw threshold")
        for name, digest in (("dataset", self.dataset_sha256), ("model", self.model_sha256),
                             ("manifest", self.manifest_sha256)):
            if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
                raise ValueError(f"{name} digest is invalid")
        if not isinstance(self.model_id, str) or _RELEASE_ID.fullmatch(self.model_id) is None:
            raise ValueError("model identity is invalid")
        if not isinstance(self.release_id, str) or _RELEASE_ID.fullmatch(self.release_id) is None:
            raise ValueError("release identity is invalid")
        expected_id = f"csv:{self.dataset_sha256}:event:{self.event_id}"
        if self.transaction_id != expected_id:
            raise ValueError("CSV transaction namespace mismatch")
        if (not isinstance(self.occurred_at_utc, datetime) or self.occurred_at_utc.tzinfo is None
                or self.occurred_at_utc.utcoffset() != timezone.utc.utcoffset(self.occurred_at_utc)):
            raise ValueError("prediction time must be explicit UTC")


class _Vector(Protocol):
    def predict(self, features: Mapping[str, object]) -> float: ...


def score_prepared_batch(
    batch: PreparedBatch,
    predictor: _Vector | VerifiedVectorPredictor,
    *,
    dataset_sha256: str,
    model_id: str,
    model_sha256: str,
    manifest_sha256: str,
    release_id: str,
    calibrator: SigmoidCoefficients | None = None,
    calibration_id: str | None = None,
) -> tuple[Prediction, ...]:
    """Score only eligible rows; warm-up rows and ineligible batches yield none."""
    if not isinstance(batch, PreparedBatch):
        raise TypeError("batch must be a prepared feature batch")
    if (not batch.scoring_eligible or not batch.continuous or batch.rejected_count != 0
            or batch.accepted_count <= 0):
        raise InferenceBlocked("batch is not eligible for model scoring")
    if not isinstance(dataset_sha256, str) or _SHA256.fullmatch(dataset_sha256) is None:
        raise InferenceBlocked("dataset identity is invalid")

    predictions = []
    try:
        for feature in batch.features:
            if not feature.is_scoreable or feature.warmup:
                continue
            raw_score = predictor.predict(feature.features)
            if (type(raw_score) not in (float, int) or not math.isfinite(raw_score)
                    or not 0 <= raw_score <= 1):
                raise InferenceBlocked("model returned an invalid score")
            raw_score = float(raw_score)
            calibrated_score = None if calibrator is None else calibrator.apply((raw_score,))[0]
            transaction_id = f"csv:{dataset_sha256}:event:{feature.event_id}"
            predictions.append(Prediction(
                event_id=feature.event_id,
                record_number=feature.record_number,
                raw_score=raw_score,
                calibrated_score=calibrated_score,
                calibration_status=(CalibrationStatus.UNAVAILABLE if calibrator is None
                                    else CalibrationStatus.ACTIVE),
                raw_threshold=THRESHOLD,
                review_status=("review_recommended" if raw_score >= THRESHOLD else "below_threshold"),
                transaction_id=transaction_id,
                dataset_sha256=dataset_sha256,
                model_id=model_id,
                model_sha256=model_sha256,
                manifest_sha256=manifest_sha256,
                release_id=release_id,
                occurred_at_utc=feature.occurred_at_utc.astimezone(timezone.utc),
                calibration_id=calibration_id,
            ))
    except VectorPredictionError as exc:
        raise InferenceBlocked("verified model scoring failed") from exc
    return tuple(predictions)
