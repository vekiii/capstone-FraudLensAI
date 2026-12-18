"""Closed aggregate storage contract v1; no row, path or free-text payloads."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from fraudlens.csv_pipeline.contracts import NonNegativeInt, Sha256
from fraudlens.csv_pipeline.evaluation import RAW_THRESHOLD

Probability = Annotated[float, Field(strict=True, ge=0, le=1, allow_inf_nan=False)]
Loss = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
Activation = Literal['explicit_operator_acceptance_new_release']
Reason = Literal[
    'integrity_unverified', 'isolation_unverified', 'not_converged',
    'nonpositive_or_nonfinite_slope', 'invalid_raw_brier', 'invalid_calibrated_brier',
    'invalid_raw_log_loss', 'invalid_calibrated_log_loss',
    'brier_acceptance_failed', 'log_loss_acceptance_failed',
]


class _Closed(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class _Hashes(_Closed):
    model: Sha256
    manifest: Sha256 | None = None
    feature: Sha256 | None = None
    environment: Sha256 | None = None


class _Candidate(_Closed):
    eligible: bool
    reasons: Annotated[list[Reason], Field(max_length=10)]
    automatic_promotion: Literal[False]
    activation_required: Activation

    @field_validator('automatic_promotion', mode='before')
    @classmethod
    def no_promotion(cls, value):
        if value is not False:
            raise ValueError('automatic promotion is forbidden')
        return value

    @model_validator(mode='after')
    def consistent_disposition(self):
        if self.eligible != (not self.reasons):
            raise ValueError('candidate disposition is inconsistent')
        return self


class _Confusion(_Closed):
    true_positive: NonNegativeInt
    false_positive: NonNegativeInt
    true_negative: NonNegativeInt
    false_negative: NonNegativeInt


class _Bin(_Closed):
    bin_index: Annotated[int, Field(strict=True, ge=0, le=9)]
    lower_inclusive: Probability
    upper_exclusive: Probability | None
    count: NonNegativeInt
    mean_predicted: Probability | None
    observed_positive_rate: Probability | None


class _Metrics(_Closed):
    brier: Probability
    log_loss: Loss
    average_precision: Probability | None
    average_precision_undefined_reason: Literal['single_class_partition'] | None
    roc_auc: Probability | None
    roc_auc_undefined_reason: Literal['single_class_partition'] | None
    precision: Probability | None
    precision_undefined_reason: Literal['no_positive_decisions'] | None
    recall: Probability | None
    recall_undefined_reason: Literal['no_positive_labels'] | None
    f1: Probability | None
    f1_undefined_reason: Literal['no_positive_decisions_or_labels'] | None
    confusion: _Confusion
    decision_threshold: Literal[RAW_THRESHOLD]
    decision_source: Literal['raw_score_for_both_score_reports']
    reliability_bins: Annotated[list[_Bin], Field(min_length=10, max_length=10)]


class FrozenEvaluationReportV1(_Closed):
    """Full evaluator output under calibration-and-monitoring-v1.

    The contract version belongs to the code/API, preserving existing report
    hashes. Legacy stored reports are readable; new publication requires the
    complete shape rather than an operator-supplied eligibility flag alone.
    Validation verifies structure, not independent dataset/fit authorization.
    """

    eligible_count: Annotated[int, Field(strict=True, ge=1000)]
    positive_count: Annotated[int, Field(strict=True, ge=20)]
    negative_count: Annotated[int, Field(strict=True, ge=20)]
    prevalence: Probability
    raw_threshold: Literal[RAW_THRESHOLD]
    classification_policy: Literal['raw_threshold_preserved_for_both_score_reports']
    raw: _Metrics
    calibrated: _Metrics
    base_hashes_before: _Hashes
    base_hashes_after: _Hashes
    candidate: _Candidate
    auto_promoted: Literal[False]
    activation_required: Activation

    @field_validator('auto_promoted', mode='before')
    @classmethod
    def no_promotion(cls, value):
        if value is not False:
            raise ValueError('automatic promotion is forbidden')
        return value

    @model_validator(mode='after')
    def consistent_receipts(self):
        if self.base_hashes_before != self.base_hashes_after:
            raise ValueError('base detector hashes changed')
        if (self.eligible_count != self.positive_count + self.negative_count
                or self.prevalence != self.positive_count / self.eligible_count):
            raise ValueError('aggregate support is inconsistent')
        for metrics in (self.raw, self.calibrated):
            confusion = metrics.confusion
            if (confusion.true_positive + confusion.false_negative != self.positive_count
                    or confusion.true_negative + confusion.false_positive != self.negative_count
                    or sum(item.count for item in metrics.reliability_bins) != self.eligible_count):
                raise ValueError('aggregate metric denominators are inconsistent')
            for index, item in enumerate(metrics.reliability_bins):
                if (item.bin_index != index or item.lower_inclusive != index / 10
                        or item.upper_exclusive != ((index + 1) / 10 if index < 9 else None)
                        or (item.mean_predicted is None) != (item.count == 0)
                        or (item.observed_positive_rate is None) != (item.count == 0)):
                    raise ValueError('fixed reliability bins are inconsistent')
            for metric in ('average_precision', 'roc_auc', 'precision', 'recall', 'f1'):
                if ((getattr(metrics, metric) is None)
                        != (getattr(metrics, metric + '_undefined_reason') is not None)):
                    raise ValueError('undefined metric reason is inconsistent')
        if self.raw.confusion != self.calibrated.confusion:
            raise ValueError('raw review decisions must be preserved')
        return self
