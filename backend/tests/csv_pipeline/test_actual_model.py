"""Required original-artifact parity lane; deliberately excluded from fixture CI."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fraudlens.csv_pipeline.inference import score_prepared_batch
from fraudlens.csv_pipeline.ingestion import parse_csv
from fraudlens.csv_pipeline.preparation import prepare
from fraudlens.csv_pipeline.quality import assess_records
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
)
from fraudlens.scoring.vector_predictor import VerifiedVectorPredictor
from fraudlens.training.boundaries import TrainingPreprocessor

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data" / "fixtures" / "csv_pipeline" / "clean.csv"
ARTIFACT_ROOT = ROOT / "data" / "eval" / "ibm-day-lightgbm-unweighted-freeze-001" / "artifacts"


def test_original_artifact_direct_and_batch_features_matrix_and_native_scores():
    """Verify one authenticated original model through per-row and batch paths.

    This uses only the label-free synthetic clean fixture. It does not evaluate
    effectiveness, inspect labels, or train/tune any model.
    """
    bundle = ARTIFACT_ROOT / ARTIFACT_ID
    if not (bundle / "model.txt").is_file() or not (bundle / "manifest.json").is_file():
        pytest.fail(
            "REQUIRED actual-model lane blocked: original selected model/manifest are absent. "
            f"Expected {ARTIFACT_ID}/model.txt SHA-256 {MODEL_SHA256} and "
            f"manifest.json SHA-256 {MANIFEST_SHA256} under {ARTIFACT_ROOT}. "
            "Supply the custodian-approved original bundle and rerun this module; "
            "do not substitute the local aml_lgbm_model.txt."
        )

    parsed = parse_csv(FIXTURE.read_bytes())
    report = assess_records(parsed.records, parsed.source_sha256)
    batch = prepare(
        report,
        coverage_start_utc="2024-01-01T00:00:00Z",
        coverage_end_utc="2024-01-03T00:00:00Z",
        continuous=True,
        synthetic=True,
    )
    assert batch.scoring_eligible
    assert batch.accepted_count == 3 and batch.rejected_count == 0
    assert [row.event_id for row in batch.features if row.warmup] == ["clean-001", "clean-002"]
    scoreable = tuple(row for row in batch.features if row.is_scoreable and not row.warmup)
    assert len(scoreable) == 1

    trusted = TrustedArtifact(
        MANIFEST_SHA256, SOURCE_SHA256, PROTOCOL_SHA256,
        "hi-small-temporal-v1", FEATURE_ORDER,
    )
    predictor = VerifiedVectorPredictor.load(
        ARTIFACT_ROOT,
        ARTIFACT_ID,
        trusted,
        expected_model_sha256=MODEL_SHA256,
        expected_threshold=THRESHOLD,
    )
    assert tuple(predictor.preprocessor.currency_vocabulary)
    assert predictor.booster.num_feature() == 32

    direct_rows = tuple(
        {"transaction_id": f"direct:{row.event_id}", **dict(row.features)}
        for row in scoreable
    )
    batch_rows = tuple(
        {"transaction_id": f"batch:{row.event_id}", **dict(row.features)}
        for row in scoreable
    )
    assert all(tuple(row) == ("transaction_id", *FEATURE_ORDER) for row in direct_rows)
    assert [row["transaction_id"] for row in direct_rows] == [
        f"direct:{row.event_id}" for row in scoreable
    ]
    assert [dict(row.features) for row in scoreable] == [dict(row.features) for row in batch_rows]

    preprocessor: TrainingPreprocessor = predictor.preprocessor
    direct_matrix = np.vstack([
        preprocessor.matrix(preprocessor.transform((row,)))[0] for row in direct_rows
    ])
    batch_matrix = preprocessor.matrix(preprocessor.transform(batch_rows))
    assert direct_matrix.shape == batch_matrix.shape == (len(scoreable), 32)
    assert np.isfinite(direct_matrix).all() and np.isfinite(batch_matrix).all()
    np.testing.assert_array_equal(direct_matrix, batch_matrix)

    direct_scores = np.asarray(
        [predictor.booster.predict(direct_matrix[index:index + 1], num_threads=4)[0]
         for index in range(len(scoreable))],
        dtype=np.float64,
    )
    batch_predictions = score_prepared_batch(
        batch,
        predictor,
        dataset_sha256=parsed.source_sha256,
        model_id=f"lightgbm-{MODEL_SHA256[:16]}",
        model_sha256=MODEL_SHA256,
        manifest_sha256=MANIFEST_SHA256,
        release_id="approved-original-model",
    )
    batch_scores = np.asarray([prediction.raw_score for prediction in batch_predictions])
    assert batch_scores.shape == direct_scores.shape
    assert np.isfinite(direct_scores).all() and np.isfinite(batch_scores).all()
    assert np.all((direct_scores >= 0) & (direct_scores <= 1))
    assert np.all((batch_scores >= 0) & (batch_scores <= 1))
    assert np.max(np.abs(direct_scores - batch_scores)) <= 1e-12

    # Exercise the existing Feature 2 scoring API and its canonical IBM ID
    # guard against the same frozen CSV feature row and independently loaded pin.
    feature = scoreable[0]
    direct_prediction = ModelScorer(ARTIFACT_ROOT).score(FeatureTransaction(
        transaction_id=f"ibm-hi-small:{SOURCE_SHA256}:row:1",
        occurred_at_utc=feature.occurred_at_utc.isoformat(
            timespec="microseconds"
        ).replace("+00:00", "Z"),
        features=dict(feature.features),
    ))
    assert abs(float(direct_prediction.risk_score) - batch_predictions[0].raw_score) <= 1e-12
