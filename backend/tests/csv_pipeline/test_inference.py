"""T022: frozen-vector and CSV namespace inference contracts (no model/labels)."""

from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from fraudlens.csv_pipeline.inference import (
    CalibrationStatus,
    InferenceBlocked,
    Prediction,
    score_prepared_batch,
)
from fraudlens.data.features import FEATURE_ORDER
from fraudlens.scoring.artifacts import TrustedArtifact
from fraudlens.scoring.model_scorer import (
    ARTIFACT_ID,
    MANIFEST_SHA256,
    MODEL_SHA256,
    PROTOCOL_SHA256,
    SOURCE_SHA256,
    THRESHOLD,
    FeatureTransaction,
    ModelScorer,
    ModelUnavailable,
)
from fraudlens.scoring.vector_predictor import VectorPredictionError, VerifiedVectorPredictor

HEX = "a" * 64
IBM_ID = f"ibm-hi-small:{SOURCE_SHA256}:row:1"
FEATURES = {
    "sender_out_count_24h": 2,
    "sender_distinct_receivers_24h": 1,
    "sender_paid_count_same_currency_24h": 2,
    "sender_paid_sum_same_currency_24h": "12.50",
    "receiver_in_count_24h": 1,
    "receiver_distinct_senders_24h": 1,
    "receiver_received_count_same_currency_24h": 1,
    "receiver_received_sum_same_currency_24h": "8.00",
    "current_amount_paid_log1p": 1.2,
    "current_payment_currency": "USD",
    "current_payment_format": "Wire",
}


class FakeVector:
    def __init__(self, score=THRESHOLD):
        self.score = score
        self.received = []

    def predict(self, features):
        self.received.append(features)
        if isinstance(self.score, Exception):
            raise self.score
        return self.score


def row(event_id: str, number: int, *, scoreable: bool = True):
    from fraudlens.csv_pipeline.preparation import PreparedFeature

    return PreparedFeature(
        event_id=event_id,
        record_number=number,
        occurred_at_utc=datetime(2024, 1, number, tzinfo=timezone.utc),
        feature_version="hi-small-temporal-v1",
        features=FEATURES,
        warmup=not scoreable,
        is_scoreable=scoreable,
    )


def batch(*rows, eligible=True):
    from fraudlens.csv_pipeline.preparation import PreparedBatch

    return PreparedBatch(
        coverage_start_utc=datetime(2024, 1, 1, tzinfo=timezone.utc),
        coverage_end_utc=datetime(2024, 1, 10, tzinfo=timezone.utc),
        continuous=eligible,
        synthetic=True,
        accepted_count=len(rows),
        rejected_count=0 if eligible else 1,
        duplicate_count=0,
        scoring_eligible=eligible,
        first_scoreable_at_utc=None,
        quality_rows=(),
        features=tuple(rows),
        feature_digest=HEX,
    )


def score(batch_value, vector=None):
    return score_prepared_batch(
        batch_value,
        vector or FakeVector(),
        dataset_sha256=HEX,
        model_id=ARTIFACT_ID,
        model_sha256=MODEL_SHA256,
        manifest_sha256=MANIFEST_SHA256,
        release_id="release-test",
    )


def test_csv_namespace_scores_only_eligible_rows_and_preserves_frozen_review_rule():
    predictions = score(batch(row("csv-001", 1, scoreable=False), row("csv-002", 2)))
    assert len(predictions) == 1
    prediction = predictions[0]
    assert prediction.event_id == "csv-002"
    assert prediction.record_number == 2
    assert prediction.raw_score == THRESHOLD
    assert prediction.raw_threshold == 0.2489517623052024
    assert prediction.review_status == "review_recommended"
    assert prediction.calibrated_score is None
    assert prediction.calibration_status is CalibrationStatus.UNAVAILABLE


def test_incomplete_batch_publishes_no_prediction():
    with pytest.raises(InferenceBlocked):
        score(batch(row("csv-001", 1), eligible=False))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.01, 1.01, True])
def test_nonfinite_or_out_of_range_vector_scores_fail_closed(value):
    with pytest.raises((InferenceBlocked, VectorPredictionError, ValueError)):
        score(batch(row("csv-001", 1)), FakeVector(value))


@pytest.mark.parametrize(
    "calibrated,status,valid",
    [
        (None, "unavailable", True),
        (0.25, "active", True),
        (None, "active", False),
        (0.25, "unavailable", False),
        (math.nan, "active", False),
        (1.01, "active", False),
    ],
)
def test_prediction_contract_calibration_nullability_and_score_bounds(calibrated, status, valid):
    values = dict(
        event_id="csv-001",
        record_number=1,
        raw_score=0.5,
        calibrated_score=calibrated,
        calibration_status=CalibrationStatus(status),
        raw_threshold=THRESHOLD,
        review_status="review_recommended",
        transaction_id=f"csv:{HEX}:event:csv-001",
        dataset_sha256=HEX,
        model_id=ARTIFACT_ID,
        model_sha256=MODEL_SHA256,
        manifest_sha256=MANIFEST_SHA256,
        release_id="release-test",
        occurred_at_utc=datetime(2024, 1, 1, tzinfo=timezone.utc),
        calibration_id=("calibrator-test" if status == "active" else None),
    )
    if valid:
        assert Prediction(**values)
    else:
        with pytest.raises((ValueError, TypeError)):
            Prediction(**values)


def test_vector_prediction_refuses_unverified_artifact_before_native_parser(monkeypatch, tmp_path):
    from fraudlens.scoring import vector_predictor

    parser_calls = []

    def unauthenticated(*_args, **_kwargs):
        raise vector_predictor.ArtifactError("manifest digest mismatch")

    monkeypatch.setattr(vector_predictor, "read_verified_artifact", unauthenticated)
    monkeypatch.setattr(vector_predictor, "_runtime_versions", lambda: None)
    monkeypatch.setattr(vector_predictor, "_lightgbm", lambda: SimpleNamespace(
        Booster=lambda **_kw: parser_calls.append(True)))
    with pytest.raises(VectorPredictionError):
        _load_vector(tmp_path)
    assert parser_calls == []


@pytest.mark.parametrize("violation", ["matrix_width", "matrix_order", "runtime", "model_hash"])
def test_verified_vector_rejects_integrity_and_compatibility_violations(monkeypatch, tmp_path, violation):
    from fraudlens.scoring import vector_predictor

    model_bytes = b"synthetic-native-model"
    currency = tuple(f"C{n:02}" for n in range(15)) + ("__UNKNOWN__",)
    formats = ("ACH", "Cash", "Cheque", "Credit Card", "Wire", "Other", "__UNKNOWN__")
    numeric = tuple(name for name in FEATURE_ORDER if name not in (
        "current_payment_currency", "current_payment_format"))
    matrix_order = [
        *numeric,
        *(f"current_payment_currency={value}" for value in currency),
        *(f"current_payment_format={value}" for value in formats),
    ]
    manifest = {
        "threshold": THRESHOLD,
        "currency_vocabulary": list(currency),
        "format_vocabulary": list(formats),
        "matrix_feature_order": matrix_order,
        "feature_order": list(FEATURE_ORDER),
    }
    monkeypatch.setattr(vector_predictor, "read_verified_artifact", lambda *_a, **_k: (
        model_bytes, manifest))
    monkeypatch.setattr(vector_predictor, "_runtime_versions", lambda: None)
    if violation == "runtime":
        monkeypatch.setattr(vector_predictor, "_runtime_versions", lambda: (_ for _ in ()).throw(
            vector_predictor.ArtifactError("runtime mismatch")))
    elif violation == "matrix_order":
        manifest["matrix_feature_order"] = list(reversed(matrix_order))
    else:
        class WrongWidthBooster:
            def __init__(self, **_kwargs): pass
            def num_feature(self): return 31
        monkeypatch.setattr(vector_predictor, "_lightgbm", lambda: SimpleNamespace(
            Booster=WrongWidthBooster))
    with pytest.raises(VectorPredictionError):
        _load_vector(tmp_path, expected_hash=("b" * 64 if violation == "model_hash"
                                               else hashlib.sha256(model_bytes).hexdigest()))


def test_old_ibm_model_scorer_keeps_its_namespace_gate():
    scorer = ModelScorer.__new__(ModelScorer)
    scorer.predictor = FakeVector()
    with pytest.raises(ModelUnavailable):
        scorer.score(FeatureTransaction("csv:" + HEX + ":event:x", "2024-01-01T00:00:00Z", FEATURES))


def test_authenticated_vector_uses_frozen_32_column_transform(monkeypatch, tmp_path):
    from fraudlens.scoring import vector_predictor

    model_bytes = b"synthetic-native-model"
    manifest = _synthetic_manifest()
    observed = {}

    class Booster:
        def __init__(self, **kwargs):
            observed["model_str"] = kwargs["model_str"]
        def num_feature(self): return 32
        def predict(self, matrix, **kwargs):
            observed["matrix"] = matrix
            observed["num_threads"] = kwargs["num_threads"]
            return [0.4]

    monkeypatch.setattr(vector_predictor, "_runtime_versions", lambda: None)
    monkeypatch.setattr(vector_predictor, "read_verified_artifact", lambda *_a, **_k: (
        model_bytes, manifest))
    monkeypatch.setattr(vector_predictor, "_lightgbm", lambda: SimpleNamespace(Booster=Booster))
    predictor = _load_vector(tmp_path)
    assert predictor.predict(FEATURES) == 0.4
    assert observed["model_str"] == model_bytes.decode()
    assert observed["matrix"].shape == (1, 32)
    assert observed["num_threads"] == 4


@pytest.mark.parametrize("model_output", [[float("nan")], [float("inf")], [-0.1], [1.1], [0.1, 0.2]])
def test_vector_rejects_nonfinite_range_and_shape_violations(model_output):
    from fraudlens.scoring.vector_predictor import VerifiedVectorPredictor
    from fraudlens.training.boundaries import TrainingPreprocessor

    class Booster:
        def predict(self, _matrix, **_kwargs): return model_output

    currency = tuple(f"C{n:02}" for n in range(15)) + ("__UNKNOWN__",)
    formats = ("ACH", "Cash", "Cheque", "Credit Card", "Other", "Wire", "__UNKNOWN__")
    predictor = VerifiedVectorPredictor(
        Booster(), TrainingPreprocessor(currency, formats))
    with pytest.raises(VectorPredictionError):
        predictor.predict(FEATURES)


def test_vector_rejects_feature_order_violation():
    from fraudlens.scoring.vector_predictor import VerifiedVectorPredictor
    from fraudlens.training.boundaries import TrainingPreprocessor

    class Booster:
        def predict(self, _matrix, **_kwargs): return [0.4]

    currency = tuple(f"C{n:02}" for n in range(15)) + ("__UNKNOWN__",)
    formats = ("ACH", "Cash", "Cheque", "Credit Card", "Other", "Wire", "__UNKNOWN__")
    predictor = VerifiedVectorPredictor(
        Booster(), TrainingPreprocessor(currency, formats))
    with pytest.raises(VectorPredictionError, match="order"):
        predictor.predict(dict(reversed(tuple(FEATURES.items()))))


def test_synthetic_artifact_is_authenticated_before_vector_parser(monkeypatch, tmp_path):
    from fraudlens.data.features import FEATURE_VERSION
    from fraudlens.scoring import vector_predictor
    from fraudlens.scoring.artifacts import ArtifactMetadata, write_artifact

    model_bytes = b"synthetic-native-model"
    root = tmp_path / "artifacts"
    root.mkdir()
    digest = write_artifact(root, "test-release", model_bytes, ArtifactMetadata(
        feature_version=FEATURE_VERSION,
        feature_order=FEATURE_ORDER,
        currency_vocabulary=tuple(f"C{n:02}" for n in range(15)) + ("__UNKNOWN__",),
        format_vocabulary=("ACH", "Cash", "Cheque", "Credit Card", "Other", "Wire", "__UNKNOWN__"),
        source_sha256=SOURCE_SHA256,
        protocol_sha256=PROTOCOL_SHA256,
        code_revision="abc1234",
        seed=42,
        threshold=THRESHOLD,
        threshold_method="validation-positive-f1-v1",
        validation_metrics={"f1": 0.5, "average_precision": 0.6},
    ))
    parsed = []

    class Booster:
        def __init__(self, *, model_str): parsed.append(model_str)
        def num_feature(self): return 32

    monkeypatch.setattr(vector_predictor, "_lightgbm", lambda: SimpleNamespace(Booster=Booster))
    trusted = TrustedArtifact(digest, SOURCE_SHA256, PROTOCOL_SHA256,
                             "hi-small-temporal-v1", FEATURE_ORDER)
    predictor = VerifiedVectorPredictor.load(
        root, "test-release", trusted,
        expected_model_sha256=hashlib.sha256(model_bytes).hexdigest(),
        expected_threshold=THRESHOLD,
    )
    assert predictor.preprocessor.currency_vocabulary[-1] == "__UNKNOWN__"
    assert parsed == [model_bytes.decode()]


def _synthetic_manifest():
    currency = tuple(f"C{n:02}" for n in range(15)) + ("__UNKNOWN__",)
    formats = ("ACH", "Cash", "Cheque", "Credit Card", "Wire", "Other", "__UNKNOWN__")
    numeric = tuple(name for name in FEATURE_ORDER if name not in (
        "current_payment_currency", "current_payment_format"))
    return {
        "threshold": THRESHOLD,
        "currency_vocabulary": list(currency),
        "format_vocabulary": list(formats),
        "matrix_feature_order": [
            *numeric,
            *(f"current_payment_currency={value}" for value in currency),
            *(f"current_payment_format={value}" for value in formats),
        ],
        "feature_order": list(FEATURE_ORDER),
    }


def _load_vector(path, *, expected_hash=None):
    return VerifiedVectorPredictor.load(
        path,
        ARTIFACT_ID,
        TrustedArtifact(MANIFEST_SHA256, SOURCE_SHA256, PROTOCOL_SHA256,
                        "hi-small-temporal-v1", FEATURE_ORDER),
        expected_model_sha256=expected_hash or hashlib.sha256(b"synthetic-native-model").hexdigest(),
        expected_threshold=THRESHOLD,
    )
