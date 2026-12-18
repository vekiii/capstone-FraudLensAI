"""Fixed sigmoid-on-logit mapping for CSV score calibration.

Only the separate calibration mapping is fitted. The base detector is never
accepted by the estimator and evaluation samples are not inputs to fitting.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Callable, Sequence

from fraudlens.csv_pipeline import evaluation as _evaluation

candidate_eligibility = _evaluation.candidate_eligibility
compare_scores = _evaluation.compare_scores
evaluate_frozen_predictions = _evaluation.evaluate_frozen_predictions
reliability_bins = _evaluation.reliability_bins

EPSILON = 1e-12
RAW_THRESHOLD = 0.2489517623052024
_COEFFICIENT_KEYS = {"algorithm", "a", "b", "epsilon"}


class CalibrationError(ValueError):
    """A calibration coefficient, score, or fit is invalid or ineligible."""


@dataclass(frozen=True)
class SigmoidCoefficients:
    a: float
    b: float
    converged: bool
    fit_count: int
    eval_count: int = 0

    def apply(self, raw_scores: Sequence[float]) -> tuple[float, ...]:
        return tuple(apply_sigmoid(score, self.a, self.b) for score in raw_scores)


def score_logit(raw_score: float) -> float:
    """Return logit(clip(score, epsilon, 1-epsilon)) for one finite score."""
    value = _probability(raw_score, "raw score")
    clipped = min(1.0 - EPSILON, max(EPSILON, value))
    return math.log(clipped / (1.0 - clipped))


def stable_sigmoid(value: float) -> float:
    """Evaluate sigmoid without overflow for finite positive or negative input."""
    if type(value) not in (int, float) or not math.isfinite(value):
        raise CalibrationError("sigmoid input must be finite")
    if value >= 0:
        exp_value = math.exp(-value) if value < 746 else 0.0
        return 1.0 / (1.0 + exp_value)
    exp_value = math.exp(value) if value > -746 else 0.0
    return exp_value / (1.0 + exp_value)


def apply_sigmoid(raw_score: float, a: float, b: float) -> float:
    slope, intercept = _coefficients(a, b)
    return stable_sigmoid(slope * score_logit(raw_score) + intercept)


def serialize_coefficients(*, a: float, b: float) -> str:
    slope, intercept = _coefficients(a, b)
    document = {
        "algorithm": "sigmoid_on_logit-v1",
        "a": slope,
        "b": intercept,
        "epsilon": EPSILON,
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":"), allow_nan=False)


def build_calibrator_manifest(
    *, a: float, b: float, parent_model_sha256: str,
    parent_manifest_sha256: str, protocol_sha256: str,
    environment_sha256: str, feature_version: str,
) -> tuple[bytes, str]:
    """Build canonical finite JSON and its independent SHA-256 receipt."""
    slope, intercept = _coefficients(a, b)
    hashes = {
        "parent_model_sha256": parent_model_sha256,
        "parent_manifest_sha256": parent_manifest_sha256,
        "protocol_sha256": protocol_sha256,
        "environment_sha256": environment_sha256,
    }
    if any(not isinstance(value, str) or len(value) != 64
           or any(char not in "0123456789abcdef" for char in value) for value in hashes.values()):
        raise CalibrationError("calibrator manifest hashes must be lowercase SHA-256")
    if not isinstance(feature_version, str) or not feature_version:
        raise CalibrationError("calibrator manifest feature version is required")
    document = {
        "schema_version": "csv-sigmoid-calibrator-v1",
        "algorithm": "sigmoid_on_logit-v1",
        "epsilon": EPSILON,
        "a": slope,
        "b": intercept,
        **hashes,
        "feature_version": feature_version,
        "serialization": "canonical-json-no-executable-payload-v1",
    }
    manifest_bytes = json.dumps(
        document, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")
    return manifest_bytes, hashlib.sha256(manifest_bytes).hexdigest()


def parse_coefficients(serialized: str) -> tuple[float, float]:
    if not isinstance(serialized, str):
        raise CalibrationError("coefficient manifest must be JSON text")
    try:
        document = json.loads(serialized, parse_constant=lambda value: (_ for _ in ()).throw(
            CalibrationError(f"nonfinite JSON constant {value} is forbidden")))
    except (json.JSONDecodeError, TypeError) as exc:
        raise CalibrationError("coefficient manifest is invalid JSON") from exc
    if not isinstance(document, dict) or set(document) != _COEFFICIENT_KEYS:
        raise CalibrationError("coefficient manifest fields are unknown or incomplete")
    if document["algorithm"] != "sigmoid_on_logit-v1" or document["epsilon"] != EPSILON:
        raise CalibrationError("coefficient manifest algorithm or epsilon is unsupported")
    return _coefficients(document["a"], document["b"])


def fit_sigmoid_mapping(
    fit_scores: Sequence[float],
    fit_labels: Sequence[int],
    *,
    detector: object | None = None,
    eval_scores: Sequence[float] | None = None,
    eval_labels: Sequence[int] | None = None,
    estimator_factory: Callable[..., object] | None = None,
) -> SigmoidCoefficients:
    """Fit only a fixed sklearn logistic mapping on eligible fit rows.

    ``detector`` and evaluation arguments are accepted only to make forbidden
    inputs observable in boundary tests; they are never inspected or passed to
    an estimator. The production caller should omit them.
    """
    del detector, eval_scores, eval_labels
    if len(fit_scores) != len(fit_labels):
        raise CalibrationError("fit scores and labels must have equal length")
    if len(fit_scores) < 1000:
        raise CalibrationError("fit support requires at least 1000 eligible rows")
    scores = tuple(_probability(item, "fit score") for item in fit_scores)
    if any(type(label) is not int or label not in (0, 1) for label in fit_labels):
        raise CalibrationError("fit labels must be integer zero or one")
    positives = sum(fit_labels)
    negatives = len(fit_labels) - positives
    if positives < 20 or negatives < 20:
        raise CalibrationError("fit support requires at least 20 positive and 20 negative labels")

    if estimator_factory is None:
        from sklearn.linear_model import LogisticRegression

        estimator_factory = LogisticRegression
    estimator = estimator_factory(
        C=1e6,
        solver="lbfgs",
        max_iter=1000,
        tol=1e-8,
        class_weight=None,
        fit_intercept=True,
        random_state=42,
    )
    matrix = [[score_logit(score)] for score in scores]
    estimator.fit(matrix, list(fit_labels))
    n_iter = getattr(estimator, "n_iter_", None)
    if (n_iter is None or len(n_iter) != 1 or int(n_iter[0]) >= 1000):
        raise CalibrationError("sigmoid optimizer did not converge")
    try:
        slope = float(estimator.coef_[0][0])
        intercept = float(estimator.intercept_[0])
    except (AttributeError, IndexError, TypeError, ValueError) as exc:
        raise CalibrationError("sigmoid optimizer did not return coefficients") from exc
    slope, intercept = _coefficients(slope, intercept)
    if slope <= 0:
        raise CalibrationError("calibration slope must be positive")
    return SigmoidCoefficients(slope, intercept, True, len(scores), 0)


def raw_review_decision(raw_score: float, *, calibrated_score: float | None = None) -> str:
    score = _probability(raw_score, "raw score")
    if calibrated_score is not None:
        _probability(calibrated_score, "calibrated score")
    return "review_recommended" if score >= RAW_THRESHOLD else "below_threshold"


def _coefficients(a: object, b: object) -> tuple[float, float]:
    if type(a) not in (int, float) or type(b) not in (int, float):
        raise CalibrationError("coefficients must be finite numbers")
    slope, intercept = float(a), float(b)
    if not math.isfinite(slope) or not math.isfinite(intercept) or slope <= 0:
        raise CalibrationError("coefficients must be finite with positive slope a")
    return slope, intercept


def _probability(value: object, name: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
        raise CalibrationError(f"{name} must be finite and in [0,1]")
    return float(value)
