"""Aggregate-only evaluation and delayed-performance boundary tests."""

from __future__ import annotations

import pytest

from fraudlens.csv_pipeline.calibration_protocol import freeze_protocol
from fraudlens.csv_pipeline.evaluation import evaluate_delayed_performance


def _protocol():
    return freeze_protocol({
        "protocol_id": "delayed-fixture-v1",
        "algorithm": {
            "name": "sigmoid_on_logit", "epsilon": 1e-12, "C": 1e6,
            "solver": "lbfgs", "max_iter": 1000, "tol": 1e-8,
            "class_weight": None, "fit_intercept": True, "random_state": 42,
        },
        "minimum_support": {"eligible": 1000, "positive": 20, "negative": 20},
        "fit_end_utc": "2024-01-31T23:59:59Z",
        "eval_start_utc": "2024-02-01T00:00:00Z",
        "reliability_bins": 10,
        "raw_threshold": 0.2489517623052024,
        "acceptance": {
            "positive_slope": True, "brier_tolerance": 1e-12,
            "log_loss_tolerance": 1e-12,
            "activation": "explicit_operator_acceptance_new_release",
        },
        "authorization_ref": "invented-delayed-auth",
    })


def test_delayed_performance_uses_authorized_exact_join_and_returns_aggregates_only():
    protocol = _protocol()
    receipt = {
        "reference": "invented-delayed-auth", "status": "authorized",
        "protocol_digest": protocol.protocol_digest, "authorization_sha256": "f" * 64,
    }
    predictions = [
        {"event_id": f"fixture-{index:04d}", "raw_score": (index + 1) / 1001}
        for index in range(1000)
    ]
    labels = [
        {"event_id": item["event_id"], "label": int(index % 2 == 0)}
        for index, item in enumerate(predictions)
    ]
    report = evaluate_delayed_performance(
        protocol=protocol, predictions=predictions, labels=labels,
        authorization_record=receipt,
    )
    assert report["support"] == {"eligible": 1000, "positive": 500, "negative": 500}
    assert report["labels_included"] is False
    assert report["membership_ids_included"] is False
    assert report["calibrator_fit"] is False
    assert report["automatic_promotion"] is False
    assert "fixture-0000" not in str(report)


def test_delayed_performance_requires_authorization_exact_join_and_minimum_support():
    protocol = _protocol()
    with pytest.raises(PermissionError, match="authorization"):
        evaluate_delayed_performance(
            protocol=protocol, predictions=[], labels=[], authorization_record=None,
        )
    receipt = {
        "reference": "invented-delayed-auth", "status": "authorized",
        "protocol_digest": protocol.protocol_digest, "authorization_sha256": "f" * 64,
    }
    predictions = [{"event_id": "fixture-1", "raw_score": 0.5}]
    with pytest.raises(ValueError, match="exactly match"):
        evaluate_delayed_performance(
            protocol=protocol, predictions=predictions,
            labels=[{"event_id": "fixture-other", "label": 0}],
            authorization_record=receipt,
        )
    predictions = [
        {"event_id": f"small-{index}", "raw_score": 0.5}
        for index in range(2)
    ]
    labels = [{"event_id": item["event_id"], "label": i} for i, item in enumerate(predictions)]
    with pytest.raises(ValueError, match="support"):
        evaluate_delayed_performance(
            protocol=protocol, predictions=predictions, labels=labels,
            authorization_record=receipt,
        )
