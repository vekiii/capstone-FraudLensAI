"""Single-process supervisor for bounded, fenced CSV quality execution."""
from __future__ import annotations

import ctypes
import hashlib
import multiprocessing
import os
import shutil
import time
from ctypes import wintypes
from typing import Any, Callable

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.contracts import (
    HEARTBEAT_INTERVAL_SECONDS,
    MAX_SOURCE_BYTES,
    STAGE_DEADLINE_SECONDS,
)
from fraudlens.csv_pipeline.ingestion import ingest_and_publish
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, ExecutionLease
from fraudlens.csv_pipeline.settings import PipelineSettings, load_settings

MINIMUM_FREE_BYTES = 512 * 1024 * 1024
SUPERVISOR_MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024


def _stage_process(database_path: str, storage_root: str, lease: ExecutionLease,
                   config_digest: str, send: Any, memory_limit_bytes: int) -> None:
    """Child entry point: no model, labels, or browser-provided paths are loaded."""
    try:
        if os.name != 'nt':
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (memory_limit_bytes, memory_limit_bytes))
        blobs = BlobStore(storage_root)
        repository = CsvPipelineRepository(database_path, blobs)
        repository.initialize()
        details = repository.get_job_details(lease.job_id)
        if details is None:
            send.send(('failed', 'JOB_UNAVAILABLE'))
            return
        source_digest = details['source_digest']
        source_path = blobs.path_for(source_digest)
        if not source_path.is_file() or source_path.stat().st_size > MAX_SOURCE_BYTES:
            repository.fail_execution(lease, reason='SOURCE_UNAVAILABLE')
            send.send(('failed', 'SOURCE_UNAVAILABLE'))
            return
        source = blobs.read(source_digest)
        ingest_and_publish(repository, lease, source, config_digest=config_digest)
        send.send(('succeeded', None))
    except Exception as exc:
        # Only stable exception classes are sent to the supervisor, never messages/data.
        try:
            send.send(('exception', type(exc).__name__))
        except (BrokenPipeError, OSError):
            pass
    finally:
        send.close()


class CsvPipelineWorker:
    """Acquire one SQLite lease and supervise one isolated quality-stage process."""

    def __init__(self, repository: CsvPipelineRepository, *, config_digest: str,
                 stage_deadline_seconds: int = STAGE_DEADLINE_SECONDS,
                 minimum_free_bytes: int = MINIMUM_FREE_BYTES,
                 memory_limit_bytes: int = SUPERVISOR_MEMORY_LIMIT_BYTES,
                 stage_target: Callable[..., None] = _stage_process) -> None:
        self.repository = repository
        self.config_digest = config_digest
        self.stage_deadline_seconds = stage_deadline_seconds
        self.minimum_free_bytes = minimum_free_bytes
        self.memory_limit_bytes = memory_limit_bytes
        self._stage_target = stage_target

    @classmethod
    def from_settings(cls, settings: PipelineSettings | None = None) -> CsvPipelineWorker:
        config = settings or load_settings()
        if not config.enabled:
            raise RuntimeError('CSV pipeline is disabled')
        blobs = BlobStore(config.storage_root)
        repository = CsvPipelineRepository(config.database_path, blobs)
        repository.initialize()
        digest = hashlib.sha256(b'csv-transactions-v1|csv-cleaning-v1|quality-worker-v1').hexdigest()
        return cls(repository, config_digest=digest)

    def run_once(self) -> bool:
        """Run one queued job; false means no lease was available."""
        if self.stage_deadline_seconds <= 0:
            # A zero deadline is an explicit operator/test value; still acquire and
            # durably fail a job rather than leaving it invisible.
            lease = self.repository.claim_next()
            if lease is None:
                return False
            self.repository.fail_execution(lease, reason='STAGE_TIMEOUT')
            return True
        lease = self.repository.claim_next()
        if lease is None:
            return False
        try:
            free = shutil.disk_usage(self.repository.database_path.parent).free
            if free < self.minimum_free_bytes:
                self.repository.fail_execution(lease, reason='INSUFFICIENT_STORAGE')
                return True
        except OSError:
            self.repository.fail_execution(lease, reason='STORAGE_PREFLIGHT_FAILED')
            return True

        context = multiprocessing.get_context('spawn')
        parent, child = context.Pipe(duplex=False)
        process = context.Process(
            target=self._stage_target,
            args=(str(self.repository.database_path), str(self.repository.blob_store.root),
                  lease, self.config_digest, child, self.memory_limit_bytes),
            daemon=True,
        )
        process.start()
        child.close()
        job_handle = None
        if os.name == 'nt':
            try:
                job_handle = _assign_windows_memory_limit(process, self.memory_limit_bytes)
            except OSError:
                process.terminate()
                process.join(timeout=5)
                self.repository.fail_execution(lease, reason='RESOURCE_LIMIT_UNAVAILABLE')
                parent.close()
                process.close()
                raise RuntimeError('Windows worker memory limit could not be enforced') from None
        started = time.monotonic()
        last_heartbeat = 0.0
        current_lease = lease
        result: tuple[str, str | None] | None = None
        try:
            while process.is_alive():
                elapsed = time.monotonic() - started
                if elapsed >= self.stage_deadline_seconds:
                    process.terminate()
                    process.join(timeout=5)
                    self.repository.fail_execution(current_lease, reason='STAGE_TIMEOUT')
                    return True
                if parent.poll(0.2):
                    try:
                        result = parent.recv()
                    except EOFError:
                        # Poll reports EOF as readable after a hard child exit.
                        result = None
                    break
                if elapsed - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                    current_lease = self.repository.heartbeat(current_lease)
                    last_heartbeat = elapsed
            process.join(timeout=5)
            if result is None:
                # A hard process exit leaves the lease fenced and reclaimable at
                # expiry; if it exited after commit, SQLite already records success.
                return True
            if result[0] == 'exception':
                details = self.repository.get_job_details(lease.job_id)
                if details and details['status'] == 'running':
                    self.repository.fail_execution(current_lease, reason='STAGE_FAILED')
            return True
        finally:
            parent.close()
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
            if process.exitcode is None:
                process.close()
            else:
                process.close()
            if job_handle:
                ctypes.windll.kernel32.CloseHandle(job_handle)


def safe_receipt(worker: CsvPipelineWorker, *, once: bool = False) -> dict[str, object]:
    """Return only aggregate queue state and whether one job was claimed."""
    ran = worker.run_once()
    with worker.repository.connection() as connection:
        queued = connection.execute("SELECT count(*) FROM jobs WHERE status='queued'").fetchone()[0]
        running = connection.execute("SELECT count(*) FROM jobs WHERE status='running'").fetchone()[0]
    return {'claimed': ran, 'queued': queued, 'running': running}


def _assign_windows_memory_limit(process: multiprocessing.Process, limit: int) -> int:
    """Place the child in a Windows Job Object with a hard per-process memory cap."""
    class IoCounters(ctypes.Structure):
        _fields_ = [('ReadOperationCount', ctypes.c_ulonglong), ('WriteOperationCount', ctypes.c_ulonglong),
                    ('OtherOperationCount', ctypes.c_ulonglong), ('ReadTransferCount', ctypes.c_ulonglong),
                    ('WriteTransferCount', ctypes.c_ulonglong), ('OtherTransferCount', ctypes.c_ulonglong)]

    class BasicLimit(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_longlong), ('PerJobUserTimeLimit', ctypes.c_longlong),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD),
                    ('SchedulingClass', wintypes.DWORD)]

    class ExtendedLimit(ctypes.Structure):
        _fields_ = [('BasicLimitInformation', BasicLimit), ('IoInfo', IoCounters),
                    ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                    ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

    kernel = ctypes.windll.kernel32
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        raise OSError('CreateJobObjectW failed')
    information = ExtendedLimit()
    information.BasicLimitInformation.LimitFlags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    information.ProcessMemoryLimit = limit
    if not kernel.SetInformationJobObject(handle, 9, ctypes.byref(information), ctypes.sizeof(information)):
        kernel.CloseHandle(handle)
        raise OSError('SetInformationJobObject failed')
    process_handle = process._popen._handle
    if not kernel.AssignProcessToJobObject(handle, wintypes.HANDLE(process_handle)):
        kernel.CloseHandle(handle)
        raise OSError('AssignProcessToJobObject failed')
    return int(handle)
