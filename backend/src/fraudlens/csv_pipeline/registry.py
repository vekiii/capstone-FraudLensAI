"""Local operator-only registration of independently pinned model artifacts."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from fraudlens.csv_pipeline.blobs import BlobIntegrityError, BlobStore
from fraudlens.csv_pipeline.contracts import ReleaseReadinessContract
from fraudlens.csv_pipeline.repository import CsvPipelineRepository
from fraudlens.data.features import FEATURE_ORDER, FEATURE_VERSION
from fraudlens.scoring.artifacts import (
    LIGHTGBM_VERSION,
    MODEL_FORMAT,
    PYTHON_VERSION,
    ArtifactError,
    TrustedArtifact,
    read_verified_artifact,
)
from fraudlens.scoring.model_scorer import THRESHOLD
from fraudlens.scoring.vector_predictor import VerifiedVectorPredictor

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z", re.ASCII)


class RegistryError(ValueError):
    """An artifact/release could not be verified or registered safely."""


class RegistryConflict(RegistryError):
    """An immutable release identity or activation revision conflicts."""


def release_readiness(repository: CsvPipelineRepository) -> dict[str, object]:
    """Return safe release inventory and verify the active original artifact.

    This checks pinned metadata and content-addressed blobs without native model
    deserialization. The worker repeats full runtime/artifact checks immediately
    before scoring.
    """
    from fraudlens.scoring import model_scorer, vector_predictor

    rows = repository.list_releases()
    active = repository.get_active_release()
    active_id = None if active is None else str(active['release_id'])
    releases = [{
        'release_id': row['release_id'],
        'model_id': row['model_id'],
        'model_sha256': row['model_sha256'],
        'manifest_sha256': row['manifest_sha256'],
        'feature_version': row['feature_version'],
        'threshold': row['threshold'],
        'status': row['status'],
        'created_at_utc': row['created_at_utc'],
        'active': row['release_id'] == active_id,
    } for row in rows]
    base = {
        'releases': releases,
        'active_csv_release_id': active_id,
        'model_ready': False,
        'integrity_status': 'no_active_release',
        'reason': 'NO_ACTIVE_RELEASE',
    }
    if active is None:
        return ReleaseReadinessContract.model_validate(base).model_dump(mode='json')

    expected_order = json.dumps(list(FEATURE_ORDER), separators=(',', ':'))
    expected_runtime = json.dumps(
        {'python': PYTHON_VERSION, 'lightgbm': LIGHTGBM_VERSION},
        sort_keys=True,
        separators=(',', ':'),
    )
    if (
        active['status'] != 'verified'
        or active['model_id'] != f'{MODEL_FORMAT}-{model_scorer.MODEL_SHA256[:16]}'
        or active['model_sha256'] != model_scorer.MODEL_SHA256
        or active['manifest_sha256'] != model_scorer.MANIFEST_SHA256
        or active['source_sha256'] != model_scorer.SOURCE_SHA256
        or active['protocol_sha256'] != model_scorer.PROTOCOL_SHA256
        or active['feature_version'] != FEATURE_VERSION
        or active['feature_order_json'] != expected_order
        or active['threshold'] != THRESHOLD
        or active['runtime_json'] != expected_runtime
        or active['artifact_key'] != model_scorer.MANIFEST_SHA256
        or active['model_blob_digest'] != model_scorer.MODEL_SHA256
        or active['manifest_blob_digest'] != model_scorer.MANIFEST_SHA256
    ):
        return ReleaseReadinessContract.model_validate({
            **base, 'integrity_status': 'unapproved', 'reason': 'ACTIVE_RELEASE_UNAPPROVED'
        }).model_dump(mode='json')

    try:
        repository.blob_store.verify(model_scorer.MODEL_SHA256)
        repository.blob_store.verify(model_scorer.MANIFEST_SHA256)
    except (BlobIntegrityError, ValueError):
        return ReleaseReadinessContract.model_validate({
            **base, 'integrity_status': 'artifact_unavailable',
            'reason': 'APPROVED_ARTIFACT_UNAVAILABLE',
        }).model_dump(mode='json')
    try:
        vector_predictor._runtime_versions()
    except ArtifactError:
        return ReleaseReadinessContract.model_validate({
            **base, 'integrity_status': 'runtime_unavailable',
            'reason': 'APPROVED_MODEL_RUNTIME_UNAVAILABLE',
        }).model_dump(mode='json')
    return ReleaseReadinessContract.model_validate({
        **base, 'model_ready': True, 'integrity_status': 'verified', 'reason': None
    }).model_dump(mode='json')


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
        if destination.exists():
            try:
                if (
                    not destination.is_dir()
                    or (destination / "model.txt").read_bytes() != model_bytes
                    or (destination / "manifest.json").read_bytes() != manifest_bytes
                ):
                    raise RegistryError("published model bundle failed integrity verification")
            except OSError as exc:
                raise RegistryError("published model bundle is unavailable") from exc
        else:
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
        return repository.activate_release(
            release_id, expected_revision=expected_revision, operation="activate"
        )
    except Exception as exc:
        raise RegistryConflict("active release revision or identity conflicts") from exc


def rollback_release(
    repository: CsvPipelineRepository, release_id: str, *, expected_revision: int
) -> int:
    """Move the active pointer to a verified prior release as a new revision."""
    try:
        if repository.get_release(release_id) is None:
            raise KeyError("release_not_found")
        return repository.activate_release(
            release_id, expected_revision=expected_revision, operation="rollback"
        )
    except Exception as exc:
        raise RegistryConflict("rollback target or active revision conflicts") from exc


def register_calibrator(
    repository: CsvPipelineRepository,
    *,
    artifact_id: str,
    artifact_bytes: bytes,
    manifest_bytes: bytes,
    expected_artifact_sha256: str,
    expected_manifest_sha256: str,
    parent_model_id: str,
    metadata: dict[str, object],
) -> dict[str, object]:
    """Register an additive immutable calibrator version under its base model."""
    try:
        return repository.register_calibrator_version(
            artifact_id=artifact_id,
            artifact_bytes=artifact_bytes,
            manifest_bytes=manifest_bytes,
            expected_artifact_sha256=expected_artifact_sha256,
            expected_manifest_sha256=expected_manifest_sha256,
            parent_model_id=parent_model_id,
            metadata=metadata,
        )
    except Exception as exc:
        raise RegistryError("calibrator artifact could not be verified and registered") from exc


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
    try:
        blobs.verify(str(release["model_blob_digest"]))
        blobs.verify(str(release["manifest_blob_digest"]))
    except (BlobIntegrityError, ValueError) as exc:
        raise RegistryError("registered artifact integrity verification failed") from exc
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


def load_release_calibrator(blobs: BlobStore, repository: CsvPipelineRepository,
                            release: dict[str, object]):
    """Verify a release-pinned additive calibrator before parsing coefficients."""
    artifact_id = release.get('calibration_artifact_id')
    if artifact_id is None:
        return None, None
    from fraudlens.csv_pipeline.calibration import (
        CalibrationError,
        SigmoidCoefficients,
        parse_coefficients,
    )
    try:
        artifact = repository.get_calibrator_artifact(str(artifact_id))
        if artifact is None or artifact['parent_artifact_id'] != release['model_id']:
            raise RegistryError('calibrator parent lineage is invalid')
        coefficient_bytes = blobs.read(str(artifact['blob_digest']))
        manifest_bytes = blobs.read(str(artifact['manifest_blob_digest']))
        if hashlib.sha256(coefficient_bytes).hexdigest() != artifact['artifact_sha256']:
            raise RegistryError('calibrator artifact digest mismatch')
        if hashlib.sha256(manifest_bytes).hexdigest() != artifact['manifest_sha256']:
            raise RegistryError('calibrator manifest digest mismatch')
        manifest = json.loads(manifest_bytes.decode('ascii'))
        required = {
            'schema_version', 'algorithm', 'epsilon', 'a', 'b', 'parent_model_sha256',
            'parent_manifest_sha256', 'protocol_sha256', 'environment_sha256',
            'feature_version', 'serialization',
        }
        if (not isinstance(manifest, dict) or set(manifest) != required
                or manifest['schema_version'] != 'csv-sigmoid-calibrator-v1'
                or manifest['parent_model_sha256'] != release['model_sha256']
                or manifest['parent_manifest_sha256'] != release['manifest_sha256']
                or manifest['feature_version'] != release['feature_version']):
            raise RegistryError('calibrator manifest does not match its release parent')
        a, b = parse_coefficients(coefficient_bytes.decode('ascii'))
        if manifest['a'] != a or manifest['b'] != b:
            raise RegistryError('calibrator coefficients do not match the manifest')
        metadata = json.loads(str(artifact['metadata_json']))
        count = metadata.get('fit_count')
        if type(count) is not int or count < 1000:
            raise RegistryError('calibrator fit support receipt is invalid')
        return SigmoidCoefficients(a, b, True, count), str(artifact_id)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, CalibrationError) as exc:
        raise RegistryError('calibrator artifact integrity verification failed') from exc
