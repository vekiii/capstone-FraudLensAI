"""T039 intended-RED checks for the fixed sigmoid calibration contract.

Only invented scores, labels, hashes, and detector spies are used. These tests
do not open application artifacts or any real calibration/evaluation data.
"""

from __future__ import annotations

import importlib
import json
import math

import pytest


def _calibration_api():
    try:
        return importlib.import_module("fraudlens.csv_pipeline.calibration")
    except ModuleNotFoundError as exc:
        if exc.name != "fraudlens.csv_pipeline.calibration":
            raise
        pytest.fail("missing functionality: fixed sigmoid calibration is not implemented")


def _require(api, name):
    value = getattr(api, name, None)
    assert callable(value), f"missing calibration behavior: {name}"
    return value


def test_fixed_logit_sigmoid_clips_endpoints_and_is_stable():
    api = _calibration_api()
    logit = _require(api, "score_logit")
    sigmoid = _require(api, "stable_sigmoid")
    assert logit(0.0) == pytest.approx(math.log(1e-12 / (1 - 1e-12)))
    assert logit(1.0) == pytest.approx(math.log((1 - 1e-12) / 1e-12))
    assert sigmoid(10000.0) == 1.0
    assert sigmoid(-10000.0) == 0.0
    assert sigmoid(0.0) == 0.5
    for invalid in (-0.1, 1.1, float("nan"), float("inf")):
        with pytest.raises((TypeError, ValueError)):
            logit(invalid)


def test_coefficients_are_finite_positive_slope_and_canonical_data_only_json():
    api = _calibration_api()
    serialize = _require(api, "serialize_coefficients")
    parse = _require(api, "parse_coefficients")
    encoded = serialize(a=1.25, b=-0.75)
    document = json.loads(encoded)
    assert document == {
        "algorithm": "sigmoid_on_logit-v1",
        "a": 1.25,
        "b": -0.75,
        "epsilon": 1e-12,
    }
    assert serialize(a=1.25, b=-0.75) == encoded
    assert parse(encoded) == (1.25, -0.75)
    for a, b in ((0.0, 0.0), (-0.1, 0.0), (float("nan"), 0.0), (1.0, float("inf"))):
        with pytest.raises((TypeError, ValueError)):
            serialize(a=a, b=b)
    with pytest.raises((TypeError, ValueError)):
        parse('{"algorithm":"pickle","payload":"not executable"}')


def test_calibrator_manifest_is_finite_canonical_json_with_independent_digest():
    api = _calibration_api()
    build = _require(api, "build_calibrator_manifest")
    values = {
        "a": 1.2, "b": -0.25, "parent_model_sha256": "a" * 64,
        "parent_manifest_sha256": "b" * 64, "protocol_sha256": "c" * 64,
        "environment_sha256": "d" * 64, "feature_version": "fixture-feature-v1",
    }
    payload, digest = build(**values)
    assert len(digest) == 64
    assert build(**values) == (payload, digest)
    assert b'"a":1.2' in payload and b'"epsilon":1e-12' in payload
    assert b"pickle" not in payload and b"NaN" not in payload


class _DetectorFitSpy:
    def __init__(self):
        self.fit_calls = 0

    def fit(self, *_args, **_kwargs):
        self.fit_calls += 1
        raise AssertionError("detector fit must never be invoked by calibration")


def test_fit_uses_only_fit_partition_and_never_fits_detector_or_eval_data():
    api = _calibration_api()
    fit = _require(api, "fit_sigmoid_mapping")
    detector = _DetectorFitSpy()
    fit_scores = [0.001 + (i / 999) * 0.998 for i in range(1000)]
    fit_labels = [int((i % 100) < (10 + int(i / 100) * 8)) for i in range(1000)]
    eval_scores = [0.91, 0.92, 0.93, 0.94]
    eval_labels = [1, 1, 0, 1]
    result = fit(
        fit_scores,
        fit_labels,
        detector=detector,
        eval_scores=eval_scores,
        eval_labels=eval_labels,
    )
    assert math.isfinite(result.a) and result.a > 0 and math.isfinite(result.b)
    assert result.converged is True
    assert detector.fit_calls == 0
    assert result.fit_count == 1000
    assert result.eval_count == 0


def test_fit_uses_frozen_estimator_settings_and_only_the_fit_partition():
    fit = _require(_calibration_api(), "fit_sigmoid_mapping")
    captured = {}

    class Estimator:
        def __init__(self, **kwargs):
            captured["configuration"] = kwargs

        def fit(self, matrix, labels):
            captured["matrix"] = matrix
            captured["labels"] = labels
            self.coef_ = [[1.1]]
            self.intercept_ = [-0.2]
            self.n_iter_ = [9]
            return self

    fit_scores = [i / 999 for i in range(1000)]
    fit_labels = [int(i % 2 == 0) for i in range(1000)]
    result = fit(fit_scores, fit_labels, estimator_factory=Estimator,
                 eval_scores=[0.99], eval_labels=[1])
    assert captured["configuration"] == {
        "C": 1e6, "solver": "lbfgs", "max_iter": 1000, "tol": 1e-8,
        "class_weight": None, "fit_intercept": True, "random_state": 42,
    }
    assert len(captured["matrix"]) == len(captured["labels"]) == 1000
    assert result.eval_count == 0


def test_nonconvergence_and_single_class_fit_are_rejected():
    fit = _require(_calibration_api(), "fit_sigmoid_mapping")
    scores = [0.001 + (i / 999) * 0.998 for i in range(1000)]
    with pytest.raises((TypeError, ValueError), match="class|support|positive|converg"):
        fit(scores, [0] * 1000)

    class NonConvergingEstimator:
        def __init__(self, **_kwargs):
            pass

        def fit(self, _features, _labels):
            self.coef_ = [[1.0]]
            self.intercept_ = [0.0]
            self.n_iter_ = [1000]
            return self

    with pytest.raises((TypeError, ValueError), match="converg|fit|coefficient"):
        fit(scores, [int(i % 2 == 0) for i in range(1000)],
            estimator_factory=NonConvergingEstimator)


def test_raw_review_policy_is_unchanged_by_calibrated_probability():
    api = _calibration_api()
    decide = _require(api, "raw_review_decision")
    threshold = 0.2489517623052024
    assert decide(threshold, calibrated_score=0.01) == "review_recommended"
    assert decide(threshold - 1e-9, calibrated_score=0.99) == "below_threshold"
    assert decide(threshold, calibrated_score=None) == "review_recommended"


def test_metric_report_has_denominators_and_explicit_undefined_reasons():
    evaluate = _require(_calibration_api(), "compare_scores")
    report = evaluate(
        labels=[0, 1, 0, 1],
        raw_scores=[0.1, 0.8, 0.2, 0.7],
        calibrated_scores=[0.08, 0.9, 0.25, 0.75],
        threshold=0.2489517623052024,
    )
    assert report["eligible_count"] == 4
    assert report["positive_count"] == report["negative_count"] == 2
    for score_name in ("raw", "calibrated"):
        for metric_name in ("brier", "log_loss", "average_precision", "roc_auc", "precision", "recall", "f1"):
            assert metric_name in report[score_name]
        assert report[score_name]["confusion"] == {
            "true_positive": 2, "false_positive": 0,
            "true_negative": 2, "false_negative": 0,
        }

    undefined = evaluate(
        labels=[1, 1], raw_scores=[0.2, 0.3], calibrated_scores=[0.4, 0.5],
        threshold=0.2489517623052024,
    )
    assert undefined["raw"]["roc_auc"] is None
    assert undefined["raw"]["roc_auc_undefined_reason"]


def test_reliability_bins_are_fixed_inclusive_at_one_and_empty_bins_are_null():
    bins = _require(_calibration_api(), "reliability_bins")
    result = bins([0.0, 0.05, 0.95, 1.0], [0, 1, 0, 1])
    assert len(result) == 10
    assert result[0]["count"] == 2
    assert result[9]["count"] == 2
    assert all(item["count"] > 0 for item in (result[0], result[9]))
    assert all(item["mean_predicted"] is None and item["observed_positive_rate"] is None
               for item in result[1:9])


def test_candidate_acceptance_requires_integrity_convergence_positive_slope_and_both_metrics():
    accept = _require(_calibration_api(), "candidate_eligibility")
    baseline = {
        "integrity_verified": True,
        "isolation_verified": True,
        "converged": True,
        "a": 1.0,
        "raw_brier": 0.2,
        "calibrated_brier": 0.2 + 1e-12,
        "raw_log_loss": 0.6,
        "calibrated_log_loss": 0.6 + 1e-12,
    }
    assert accept(baseline)["eligible"] is True
    for changed in (
        {"integrity_verified": False},
        {"isolation_verified": False},
        {"converged": False},
        {"a": 0.0},
        {"calibrated_brier": 0.2001},
        {"calibrated_log_loss": 0.6001},
    ):
        assert accept({**baseline, **changed})["eligible"] is False


def test_evaluation_report_cannot_promote_or_mutate_base_hashes():
    api = _calibration_api()
    evaluate = _require(api, "evaluate_frozen_predictions")
    base_hashes = {"model": "a" * 64, "manifest": "b" * 64}
    result = evaluate(
        labels=[0, 1], raw_scores=[0.1, 0.8], calibrated_scores=[0.1, 0.8],
        base_hashes_before=base_hashes,
        base_hashes_after={**base_hashes},
    )
    assert result["base_hashes_before"] == result["base_hashes_after"] == base_hashes
    assert result["auto_promoted"] is False
    assert result["activation_required"] == "explicit_operator_acceptance_new_release"
