"""Frozen aggregate score comparison and reliability reporting."""

from __future__ import annotations

import math
from typing import Sequence

from fraudlens.csv_pipeline.calibration_protocol import (
    FrozenCalibrationProtocol,
    join_labels,
    require_execution_authorization,
    validate_support,
)

RAW_THRESHOLD = 0.2489517623052024


class EvaluationError(ValueError):
    """An aggregate evaluation input or candidate decision is invalid."""


def reliability_bins(scores: Sequence[float], labels: Sequence[int]) -> list[dict[str, object]]:
    _validate_pairs(scores, labels)
    bins: list[list[tuple[float, int]]] = [[] for _ in range(10)]
    for score, label in zip(scores, labels, strict=True):
        index = min(9, int(float(score) * 10))
        bins[index].append((float(score), int(label)))
    result = []
    for index, members in enumerate(bins):
        result.append({
            "bin_index": index,
            "lower_inclusive": index / 10,
            "upper_exclusive": (index + 1) / 10 if index < 9 else None,
            "count": len(members),
            "mean_predicted": None if not members else sum(score for score, _ in members) / len(members),
            "observed_positive_rate": None if not members else sum(label for _, label in members) / len(members),
        })
    return result


def compare_scores(
    *, labels: Sequence[int], raw_scores: Sequence[float],
    calibrated_scores: Sequence[float], threshold: float = RAW_THRESHOLD,
) -> dict[str, object]:
    _validate_pairs(raw_scores, labels)
    _validate_pairs(calibrated_scores, labels)
    if type(threshold) not in (int, float) or threshold != RAW_THRESHOLD:
        raise EvaluationError("threshold must remain the frozen raw review policy")
    positives = sum(labels)
    negatives = len(labels) - positives
    report = {
        "eligible_count": len(labels),
        "positive_count": positives,
        "negative_count": negatives,
        "prevalence": positives / len(labels) if labels else None,
        "raw_threshold": RAW_THRESHOLD,
        "classification_policy": "raw_threshold_preserved_for_both_score_reports",
        "raw": _score_metrics(labels, raw_scores, threshold, raw_scores),
        "calibrated": _score_metrics(labels, calibrated_scores, threshold, raw_scores),
    }
    report["raw"]["reliability_bins"] = reliability_bins(raw_scores, labels)
    report["calibrated"]["reliability_bins"] = reliability_bins(calibrated_scores, labels)
    return report


def candidate_eligibility(candidate: dict[str, object]) -> dict[str, object]:
    required = {
        "integrity_verified", "isolation_verified", "converged", "a",
        "raw_brier", "calibrated_brier", "raw_log_loss", "calibrated_log_loss",
    }
    if not isinstance(candidate, dict) or set(candidate) != required:
        raise EvaluationError("candidate acceptance input is incomplete or has unknown fields")
    reasons: list[str] = []
    if candidate["integrity_verified"] is not True:
        reasons.append("integrity_unverified")
    if candidate["isolation_verified"] is not True:
        reasons.append("isolation_unverified")
    if candidate["converged"] is not True:
        reasons.append("not_converged")
    if type(candidate["a"]) not in (int, float) or not math.isfinite(candidate["a"]) or candidate["a"] <= 0:
        reasons.append("nonpositive_or_nonfinite_slope")
    for metric in ("raw_brier", "calibrated_brier", "raw_log_loss", "calibrated_log_loss"):
        value = candidate[metric]
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            reasons.append(f"invalid_{metric}")
    if not reasons:
        if candidate["calibrated_brier"] > candidate["raw_brier"] + 1e-12:
            reasons.append("brier_acceptance_failed")
        if candidate["calibrated_log_loss"] > candidate["raw_log_loss"] + 1e-12:
            reasons.append("log_loss_acceptance_failed")
    return {
        "eligible": not reasons,
        "reasons": reasons,
        "automatic_promotion": False,
        "activation_required": "explicit_operator_acceptance_new_release",
    }


def evaluate_frozen_predictions(
    *, labels: Sequence[int], raw_scores: Sequence[float], calibrated_scores: Sequence[float],
    base_hashes_before: dict[str, str], base_hashes_after: dict[str, str],
) -> dict[str, object]:
    if not isinstance(base_hashes_before, dict) or not base_hashes_before:
        raise EvaluationError("base model hash receipt is required")
    if base_hashes_after != base_hashes_before:
        raise EvaluationError("base detector hashes changed during calibration/evaluation")
    metrics = compare_scores(
        labels=labels, raw_scores=raw_scores, calibrated_scores=calibrated_scores,
        threshold=RAW_THRESHOLD,
    )
    candidate = candidate_eligibility({
        "integrity_verified": True,
        "isolation_verified": True,
        "converged": True,
        "a": 1.0,
        "raw_brier": metrics["raw"]["brier"],
        "calibrated_brier": metrics["calibrated"]["brier"],
        "raw_log_loss": metrics["raw"]["log_loss"],
        "calibrated_log_loss": metrics["calibrated"]["log_loss"],
    })
    return {
        **metrics,
        "base_hashes_before": dict(base_hashes_before),
        "base_hashes_after": dict(base_hashes_after),
        "candidate": candidate,
        "auto_promoted": False,
        "activation_required": "explicit_operator_acceptance_new_release",
    }


def evaluate_delayed_performance(
    *, protocol: FrozenCalibrationProtocol,
    predictions: Sequence[dict[str, object]],
    labels: Sequence[dict[str, object]],
    authorization_record: dict[str, object],
) -> dict[str, object]:
    """Produce an authorized aggregate-only delayed-label report.

    This does not fit a calibrator, expose membership IDs, or promote a release.
    Callers load restricted records only after verifying the written receipt.
    """
    require_execution_authorization(protocol, authorization_record)
    joined = join_labels(predictions, labels)
    counts = validate_support(
        joined,
        minimum_eligible=1000,
        minimum_positive=20,
        minimum_negative=20,
    )
    raw_scores = [float(item["raw_score"]) for item in predictions]
    binary_labels = [row.label for row in joined]
    report = compare_scores(
        labels=binary_labels,
        raw_scores=raw_scores,
        calibrated_scores=raw_scores,
        threshold=RAW_THRESHOLD,
    )
    return {
        "report_type": "delayed_performance",
        "protocol_id": protocol.protocol_id,
        "authorization_ref": authorization_record["reference"],
        "support": counts,
        "metrics": report,
        "labels_included": False,
        "membership_ids_included": False,
        "calibrator_fit": False,
        "automatic_promotion": False,
    }


def _score_metrics(
    labels: Sequence[int], scores: Sequence[float], threshold: float,
    decision_scores: Sequence[float],
) -> dict[str, object]:
    positives = sum(labels)
    negatives = len(labels) - positives
    clipped = [min(1 - 1e-12, max(1e-12, float(score))) for score in scores]
    brier = sum((score - label) ** 2 for score, label in zip(clipped, labels, strict=True)) / len(labels)
    log_loss = -sum(
        label * math.log(score) + (1 - label) * math.log(1 - score)
        for score, label in zip(clipped, labels, strict=True)
    ) / len(labels)
    decisions = [float(score) >= threshold for score in decision_scores]
    tp = sum(decision and label == 1 for decision, label in zip(decisions, labels, strict=True))
    fp = sum(decision and label == 0 for decision, label in zip(decisions, labels, strict=True))
    tn = sum(not decision and label == 0 for decision, label in zip(decisions, labels, strict=True))
    fn = sum(not decision and label == 1 for decision, label in zip(decisions, labels, strict=True))
    precision = _ratio(tp, tp + fp, "no_positive_decisions")
    recall = _ratio(tp, tp + fn, "no_positive_labels")
    f1 = _ratio(2 * tp, 2 * tp + fp + fn, "no_positive_decisions_or_labels")
    ap = _average_precision(labels, scores) if positives and negatives else None
    auc = _roc_auc(labels, scores) if positives and negatives else None
    return {
        "brier": brier,
        "log_loss": log_loss,
        "average_precision": ap,
        "average_precision_undefined_reason": None if ap is not None else "single_class_partition",
        "roc_auc": auc,
        "roc_auc_undefined_reason": None if auc is not None else "single_class_partition",
        "precision": precision[0], "precision_undefined_reason": precision[1],
        "recall": recall[0], "recall_undefined_reason": recall[1],
        "f1": f1[0], "f1_undefined_reason": f1[1],
        "confusion": {"true_positive": tp, "false_positive": fp,
                      "true_negative": tn, "false_negative": fn},
        "decision_threshold": threshold,
        "decision_source": "raw_score_for_both_score_reports",
    }


def _average_precision(labels: Sequence[int], scores: Sequence[float]) -> float:
    from sklearn.metrics import average_precision_score

    return float(average_precision_score(labels, scores))


def _roc_auc(labels: Sequence[int], scores: Sequence[float]) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(labels, scores))


def _ratio(numerator: int, denominator: int, reason: str) -> tuple[float | None, str | None]:
    return (None, reason) if denominator == 0 else (numerator / denominator, None)


def _validate_pairs(scores: Sequence[float], labels: Sequence[int]) -> None:
    if not scores or len(scores) != len(labels):
        raise EvaluationError("score and label partitions must be nonempty and have equal length")
    if any(type(label) is not int or label not in (0, 1) for label in labels):
        raise EvaluationError("evaluation labels must be integer zero or one")
    if any(type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1
           for score in scores):
        raise EvaluationError("score values must be finite in [0,1]")
