"""Authenticated shared adapter for the frozen Feature 2 vector model."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from fraudlens.data.features import FEATURE_ORDER
from fraudlens.scoring.artifacts import (
    ArtifactError,
    TrustedArtifact,
    _runtime_versions,
    read_verified_artifact,
)
from fraudlens.training.boundaries import TrainingPreprocessor, _validate_row

_CATEGORICAL = ("current_payment_currency", "current_payment_format")
_NUMERIC = tuple(name for name in FEATURE_ORDER if name not in _CATEGORICAL)
_MODEL_FEATURES = 32


class VectorPredictionError(ValueError):
    """A verified model, matrix, or score could not be trusted."""


def _lightgbm():
    try:
        import lightgbm
    except ImportError as exc:
        raise VectorPredictionError("model runtime unavailable") from exc
    return lightgbm


def _expected_matrix_order(currency: tuple[str, ...], payment_format: tuple[str, ...]) -> list[str]:
    return [
        *_NUMERIC,
        *(f"{_CATEGORICAL[0]}={value}" for value in currency),
        *(f"{_CATEGORICAL[1]}={value}" for value in payment_format),
    ]


def _validate_features(features: Mapping[str, object]) -> None:
    if not isinstance(features, Mapping) or tuple(features) != FEATURE_ORDER:
        raise VectorPredictionError("feature order or schema mismatch")
    try:
        _validate_row({"transaction_id": "vector-input", **features})
    except (TypeError, ValueError, OverflowError) as exc:
        raise VectorPredictionError("feature values are incompatible") from exc


@dataclass(frozen=True)
class VerifiedVectorPredictor:
    """Predict one frozen 11-feature row from authenticated native model bytes.

    Construction must go through ``load`` so the pinned manifest/model hashes,
    Python/LightGBM runtime, feature order, matrix order and width are checked
    before native deserialization.
    """

    booster: object
    preprocessor: TrainingPreprocessor
    manifest: Mapping[str, object] | None = None

    @classmethod
    def load(
        cls,
        artifact_root: Path,
        artifact_id: str,
        trusted: TrustedArtifact,
        *,
        expected_model_sha256: str,
        expected_threshold: float,
    ) -> VerifiedVectorPredictor:
        try:
            _runtime_versions()
            model_bytes, manifest = read_verified_artifact(artifact_root, artifact_id, trusted)
            if hashlib.sha256(model_bytes).hexdigest() != expected_model_sha256:
                raise ArtifactError("selected model hash mismatch")
            if manifest.get("threshold") != expected_threshold:
                raise ArtifactError("selected model threshold mismatch")
            if manifest.get("feature_order") != list(FEATURE_ORDER):
                raise ArtifactError("selected model feature order mismatch")
            currency = tuple(manifest["currency_vocabulary"])
            payment_format = tuple(manifest["format_vocabulary"])
            if (manifest.get("matrix_feature_order") != _expected_matrix_order(currency, payment_format)
                    or len(_expected_matrix_order(currency, payment_format)) != _MODEL_FEATURES):
                raise ArtifactError("selected model matrix order mismatch")

            lgb = _lightgbm()
            booster = lgb.Booster(model_str=model_bytes.decode("utf-8"))
            if booster.num_feature() != _MODEL_FEATURES:
                raise ArtifactError("selected model matrix width mismatch")
            preprocessor = TrainingPreprocessor(currency, payment_format)
            return cls(booster=booster, preprocessor=preprocessor, manifest=manifest)
        except Exception as exc:
            raise VectorPredictionError("model artifact unavailable or incompatible") from exc

    def predict(self, features: Mapping[str, object]) -> float:
        try:
            import numpy as np

            _validate_features(features)
            row = {"transaction_id": "vector-input", **features}
            transformed = self.preprocessor.transform((row,))
            matrix = self.preprocessor.matrix(transformed)
            if matrix.shape != (1, _MODEL_FEATURES) or not np.isfinite(matrix).all():
                raise ValueError("model matrix is invalid")
            prediction = np.asarray(self.booster.predict(matrix, num_threads=4), dtype=np.float64)
            if prediction.shape != (1,):
                raise ValueError("model output shape mismatch")
            value = float(prediction[0])
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError("model score outside [0,1]")
            return value
        except VectorPredictionError:
            raise
        except Exception as exc:
            # Keep native/model details out of caller-visible failures.
            raise VectorPredictionError("feature vector could not be scored") from exc
