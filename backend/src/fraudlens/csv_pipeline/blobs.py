"""Immutable, content-addressed local blob storage."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

_WRITE_LOCKS_GUARD = threading.Lock()
_WRITE_LOCKS: dict[str, threading.Lock] = {}


def _write_lock(root: Path) -> threading.Lock:
    key = str(root)
    with _WRITE_LOCKS_GUARD:
        return _WRITE_LOCKS.setdefault(key, threading.Lock())


class BlobWriteError(OSError):
    """A blob could not be safely written and atomically published."""


class BlobIntegrityError(OSError):
    """A content-addressed path is missing or its bytes do not match its digest."""


@dataclass(frozen=True)
class BlobReference:
    digest: str
    size_bytes: int
    relative_path: str


class BlobStore:
    """Write immutable blobs via staging and same-volume atomic rename."""

    _DIGEST = re.compile(r'^[0-9a-f]{64}$')

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        self._write_lock = _write_lock(self.root)

    def path_for(self, digest: str) -> Path:
        if not isinstance(digest, str) or not self._DIGEST.fullmatch(digest):
            raise ValueError('digest must be lowercase SHA-256')
        return self.root / 'sha256' / digest[:2] / digest

    def put(self, data: bytes) -> BlobReference:
        if not isinstance(data, bytes):
            raise TypeError('blob data must be bytes')
        with self._write_lock:
            return self._put_locked(data)

    def _put_locked(self, data: bytes) -> BlobReference:
        digest = hashlib.sha256(data).hexdigest()
        target = self.path_for(digest)
        relative = target.relative_to(self.root).as_posix()
        staging = self.root / '.staging'
        temporary: Path | None = None

        try:
            if target.is_symlink():
                raise BlobIntegrityError('blob target must not be a symlink')
            if target.exists():
                existing = self.read(digest)
                if existing != data:
                    raise BlobIntegrityError('existing blob content does not match its address')
                return BlobReference(digest, len(data), relative)

            staging.mkdir(parents=True, exist_ok=True)
            target.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temp_name = tempfile.mkstemp(prefix='blob-', dir=staging)
            temporary = Path(temp_name)
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name != 'nt':
                for directory in (staging, target.parent):
                    try:
                        os.chmod(directory, 0o700)
                    except OSError:
                        pass
                try:
                    os.chmod(temporary, 0o600)
                except OSError:
                    pass
            try:
                os.replace(temporary, target)
            except OSError:
                # On Windows another writer may have atomically created the same
                # address after our existence check; accept only verified bytes.
                if target.exists() and self.read(digest) == data:
                    return BlobReference(digest, len(data), relative)
                raise
            temporary = None
            self._fsync_directory(target.parent)
            return BlobReference(digest, len(data), relative)
        except BlobIntegrityError:
            raise
        except OSError as exc:
            raise BlobWriteError('blob could not be safely published') from exc
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def read(self, digest: str) -> bytes:
        path = self.path_for(digest)
        try:
            if path.is_symlink():
                raise BlobIntegrityError('blob is unavailable')
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(self.root) or not resolved.is_file():
                raise BlobIntegrityError('blob is unavailable')
            value = resolved.read_bytes()
        except BlobIntegrityError:
            raise
        except (OSError, RuntimeError) as exc:
            raise BlobIntegrityError('blob is unavailable') from exc
        if hashlib.sha256(value).hexdigest() != digest:
            raise BlobIntegrityError('blob bytes do not match their address')
        return value

    def verify(self, digest: str) -> int:
        """Stream-check a content-addressed blob without loading it into memory."""
        path = self.path_for(digest)
        try:
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(self.root) or not resolved.is_file():
                raise BlobIntegrityError('blob is unavailable')
            hasher = hashlib.sha256()
            size = 0
            with resolved.open('rb') as stream:
                while chunk := stream.read(1024 * 1024):
                    hasher.update(chunk)
                    size += len(chunk)
        except BlobIntegrityError:
            raise
        except (OSError, RuntimeError) as exc:
            raise BlobIntegrityError('blob is unavailable') from exc
        if hasher.hexdigest() != digest:
            raise BlobIntegrityError('blob bytes do not match their address')
        return size

    @staticmethod
    def _fsync_directory(directory: Path) -> None:
        if os.name == 'nt':
            return
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
