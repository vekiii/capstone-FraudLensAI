"""Local operator-only registration of independently pinned model artifacts."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.repository import CsvPipelineRepository
from fraudlens.scoring.artifacts import TrustedArtifact, read_verified_artifact
from fraudlens.scoring.model_scorer import THRESHOLD
from fraudlens.scoring.vector_predictor import VerifiedVectorPredictor

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z", re.ASCII)


class RegistryError(ValueError):
    """An artifact/release could not be verified or registered safely."""


class RegistryConflict(RegistryError):
    """An immutable release identity or activation revision conflicts."""


@dataclass(frozen=True)
class RegisteredRelease:
    release_id: str
    model_id: str
    model_sha256: str
    manifest_sha256: str
    model_blob_digest: str
    manifest_blob_digest: str
    status: str = "verified"

    def safe_receipt(self) -> dict[str, str]:
        return {
            "release_id": self.release_id,
            "model_id": self.model_id,
            "model_sha256": self.model_sha256,
            "manifest_sha256": self.manifest_sha256,
            "status": self.status,
        }


def register_model(
    repository: CsvPipelineRepository,
    blobs: BlobStore,
    bundle: Path | str,
    *,
    release_id: str,
    trusted: TrustedArtifact,
    expected_model_sha256: str,
) -> RegisteredRelease:
    """Verify using external pins before immutable blob and SQLite publication."""
    if not isinstance(release_id, str) or _ID.fullmatch(release_id) is None:
        raise RegistryError("release identity is invalid")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_model_sha256):
        raise RegistryError("trusted model digest is invalid")
    root = Path(bundle).resolve()
    if not root.is_dir() or root.parent == root:
        raise RegistryError("artifact bundle is unavailable")
    artifact_id = root.name
    try:
        if repository.get_release(release_id) is not None:
            raise RegistryConflict("release identity already exists")
        model_bytes, manifest = read_verified_artifact(root.parent, artifact_id, trusted)
        if hashlib.sha256(model_bytes).hexdigest() != expected_model_sha256:
            raise RegistryError("model digest does not match independent pin")
        # Native deserialization is permitted only after all independent pins pass.
        VerifiedVectorPredictor.load(
            root.parent,
            artifact_id,
            trusted,
            expected_model_sha256=expected_model_sha256,
            expected_threshold=THRESHOLD,
        )
        manifest_bytes = (root / "manifest.json").read_bytes()
        model_blob = blobs.put(model_bytes)
        manifest_blob = blobs.put(manifest_bytes)
        model_digest = model_blob.digest
        manifest_digest = manifest_blob.digest
        manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
        model_id = f"{manifest.get('model_format', 'lightgbm')}-{expected_model_sha256[:16]}"
        # Store a stable, path-free artifact pair. Content blobs remain authoritative.
        artifact_key = manifest_sha
        destination = blobs.root / "models" / artifact_key
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            with tempfile.TemporaryDirectory(prefix=".model-", dir=destination.parent) as temp:
                staging = Path(temp) / "bundle"
                staging.mkdir()
                (staging / "model.txt").write_bytes(model_bytes)
                (staging / "manifest.json").write_bytes(manifest_bytes)
                try:
                    staging.replace(destination)
                except FileExistsError:
                    pass
        repository.register_model_release(
            {
                "model_id": model_id,
                "model_sha256": expected_model_sha256,
                "manifest_sha256": manifest_sha,
                "model_blob_digest": model_digest,
                "manifest_blob_digest": manifest_digest,
                "artifact_key": artifact_key,
                "source_sha256": manifest["source_sha256"],
                "protocol_sha256": manifest["protocol_sha256"],
                "feature_version": manifest["feature_version"],
                "feature_order_json": json.dumps(manifest["feature_order"], separators=(",", ":")),
                "code_digest": hashlib.sha256(manifest["code_revision"].encode("ascii")).hexdigest(),
                "environment_digest": hashlib.sha256(json.dumps({
                    "python": manifest["python_version"], "lightgbm": manifest["lightgbm_version"]
                }, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest(),
                "threshold": THRESHOLD,
                "runtime_json": json.dumps(
                    {
                        "python": manifest["python_version"],
                        "lightgbm": manifest["lightgbm_version"],
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            },
            release_id,
        )
        return RegisteredRelease(
            release_id, model_id, expected_model_sha256, manifest_sha, model_digest, manifest_digest
        )
    except RegistryError:
        raise
    except Exception as exc:
        if "release identity" in str(exc) or "immutable registration" in str(exc):
            raise RegistryConflict(
                "release identity conflicts with an immutable registration"
            ) from exc
        raise RegistryError("model artifact could not be registered") from exc


def activate_release(
    repository: CsvPipelineRepository, release_id: str, *, expected_revision: int
) -> int:
    """Compare-and-swap the local active-release pointer."""
    try:
        return repository.activate_release(release_id, expected_revision=expected_revision)
    except Exception as exc:
        raise RegistryConflict("active release revision or identity conflicts") from exc


def load_release_predictor(blobs: BlobStore, release: dict[str, object]):
    """Load only the repository's original externally pinned model release."""
    from fraudlens.scoring.model_scorer import (
        MANIFEST_SHA256,
        MODEL_SHA256,
        PROTOCOL_SHA256,
        SOURCE_SHA256,
    )

    if (
        release["manifest_sha256"] != MANIFEST_SHA256
        or release["model_sha256"] != MODEL_SHA256
        or release["source_sha256"] != SOURCE_SHA256
        or release["protocol_sha256"] != PROTOCOL_SHA256
    ):
        raise RegistryError("registered artifact is not the selected approved model")
    path = blobs.root / "models" / str(release["artifact_key"])
    trusted = TrustedArtifact(
        MANIFEST_SHA256,
        SOURCE_SHA256,
        PROTOCOL_SHA256,
        str(release["feature_version"]),
        tuple(json.loads(str(release["feature_order_json"]))),
    )
    return VerifiedVectorPredictor.load(
        path.parent,
        path.name,
        trusted,
        expected_model_sha256=MODEL_SHA256,
        expected_threshold=THRESHOLD,
    )
