"""Single-process supervisor for bounded, fenced CSV quality/preparation stages."""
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
    JobKind,
)
from fraudlens.csv_pipeline.ingestion import FileFailure, ingest_and_publish, parse_csv
from fraudlens.csv_pipeline.observability import emit_service_event, emit_stage_event, safe_code
from fraudlens.csv_pipeline.quality import assess_records
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, ExecutionLease, StaleLeaseError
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
        if details['kind'] == JobKind.MONITORING.value:
            succeeded = _monitor_request(repository, lease)
            send.send(('succeeded', None) if succeeded else ('failed', 'MONITORING_FAILED'))
            return
        source_digest = details['source_digest']
        source_path = blobs.path_for(source_digest)
        if not source_path.is_file() or source_path.stat().st_size > MAX_SOURCE_BYTES:
            repository.fail_execution(lease, reason='SOURCE_UNAVAILABLE')
            send.send(('failed', 'SOURCE_UNAVAILABLE'))
            return
        source = blobs.read(source_digest)
        if details['kind'] == JobKind.QUALITY.value:
            ingest_and_publish(repository, lease, source, config_digest=config_digest)
        elif details['kind'] == JobKind.PREPARATION.value:
            if not _prepare_dataset(repository, lease, details, source, config_digest):
                send.send(('failed', 'PREPARATION_FAILED'))
                return
        elif details['kind'] == JobKind.PREDICTION.value:
            if not _predict_preparation(repository, blobs, lease):
                send.send(('failed', 'MODEL_UNAVAILABLE'))
                return
        else:
            repository.fail_execution(lease, reason='UNSUPPORTED_STAGE')
            send.send(('failed', 'UNSUPPORTED_STAGE'))
            return
        send.send(('succeeded', None))
    except Exception as exc:
        # Only stable exception classes are sent to the supervisor, never messages/data.
        try:
            send.send(('exception', type(exc).__name__))
        except (BrokenPipeError, OSError):
            pass
    finally:
        send.close()


def _prepare_dataset(repository: CsvPipelineRepository, lease: ExecutionLease,
                     job: dict[str, object], source: bytes, config_digest: str) -> bool:
    """Re-verify the immutable source and quality ledger before feature publication."""
    import json

    from fraudlens.csv_pipeline.preparation import CoverageError, prepare

    dataset_id = job['dataset_id']
    dataset = repository.get_dataset(dataset_id)
    if dataset is None or dataset['source_digest'] != job['source_digest']:
        repository.fail_execution(lease, reason='DATASET_UNAVAILABLE')
        return False
    try:
        parsed = parse_csv(source)
    except FileFailure:
        repository.fail_execution(lease, reason='DATASET_INTEGRITY_MISMATCH')
        return False
    report = assess_records(parsed.records, parsed.source_sha256)
    canonical_bytes = json.dumps(
        [record.canonical_payload() for record in report.accepted],
        sort_keys=True, separators=(',', ':'), ensure_ascii=False,
    ).encode('utf-8')
    quality_payload = {
        'counts': report.counts.model_dump(mode='json'),
        'rows': [row.__dict__ for row in report.rows],
        'reason_counts': report.reason_counts,
        'empty': report.empty,
    }
    quality_bytes = json.dumps(
        quality_payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
    ).encode('utf-8')
    if (
        parsed.source_sha256 != dataset['source_digest']
        or hashlib.sha256(canonical_bytes).hexdigest() != dataset['canonical_digest']
        or hashlib.sha256(quality_bytes).hexdigest() != dataset['quality_digest']
        or report.counts.source_count != dataset['source_count']
        or report.counts.accepted_count != dataset['accepted_count']
        or report.counts.rejected_count != dataset['rejected_count']
        or report.counts.duplicate_count != dataset['duplicate_count']
    ):
        repository.fail_execution(lease, reason='DATASET_INTEGRITY_MISMATCH')
        return False
    declaration = repository.get_preparation_request(lease.job_id)
    if declaration is None:
        repository.fail_execution(lease, reason='PREPARATION_UNAVAILABLE')
        return False
    try:
        prepared = prepare(
            report,
            coverage_start_utc=declaration['coverage_start_utc'],
            coverage_end_utc=declaration['coverage_end_utc'],
            continuous=bool(declaration['continuous']),
            synthetic=bool(declaration['synthetic']),
        )
    except CoverageError:
        repository.fail_execution(lease, reason='COVERAGE_MISMATCH')
        return False
    repository.publish_preparation(
        lease, prepared, config_digest=config_digest,
    )
    return True


def _predict_preparation(repository: CsvPipelineRepository, blobs: BlobStore,
                         lease: ExecutionLease, predictor: Any | None = None) -> bool:
    """Score the frozen feature snapshot with a selected verified release."""
    from datetime import datetime
    from types import MappingProxyType

    from fraudlens.csv_pipeline.inference import score_prepared_batch
    from fraudlens.csv_pipeline.preparation import PreparedBatch, PreparedFeature
    from fraudlens.csv_pipeline.registry import load_release_calibrator, load_release_predictor

    request = repository.get_prediction_request(lease.job_id)
    if request is None:
        repository.fail_execution(lease, reason='PREDICTION_UNAVAILABLE')
        return False
    try:
        release = repository.get_release(str(request['release_id']))
        if release is None:
            raise ValueError('release unavailable')
        active = predictor or load_release_predictor(blobs, release)
        calibrator, calibration_id = load_release_calibrator(blobs, repository, release)
        prep = repository.get_preparation_request(request['preparation_id'])
        if prep is None:
            raise ValueError('preparation unavailable')
        features: list[PreparedFeature] = []
        offset = 0
        while offset < int(prep['feature_count']):
            page = repository.list_feature_records(request['preparation_id'], offset=offset, limit=500)
            if not page['items']:
                break
            for row in page['items']:
                features.append(PreparedFeature(row['event_id'], row['record_number'],
                    datetime.fromisoformat(row['occurred_at_utc'].replace('Z', '+00:00')),
                    row['feature_version'], MappingProxyType(row['features']),
                    row['warmup'], row['is_scoreable']))
            offset += len(page['items'])
        batch = PreparedBatch(
            datetime.fromisoformat(str(prep['coverage_start_utc']).replace('Z', '+00:00')),
            datetime.fromisoformat(str(prep['coverage_end_utc']).replace('Z', '+00:00')),
            bool(prep['continuous']), bool(prep['synthetic']), int(prep['accepted_count']),
            int(prep['rejected_count']), int(prep['duplicate_count']), bool(prep['scoring_eligible']),
            None if prep['first_scoreable_at_utc'] is None else datetime.fromisoformat(
                str(prep['first_scoreable_at_utc']).replace('Z', '+00:00')),
            (), tuple(features), str(prep['feature_digest']))
        predictions = score_prepared_batch(batch, active, dataset_sha256=str(request['source_digest']),
              model_id=str(request['model_id']), model_sha256=str(request['model_sha256']),
              manifest_sha256=str(request['manifest_sha256']), release_id=str(request['release_id']),
              calibrator=calibrator, calibration_id=calibration_id)
        repository.publish_predictions(lease, predictions)
        return True
    except Exception:
        repository.fail_execution(lease, reason='MODEL_UNAVAILABLE')
        return False


def _monitor_request(repository: CsvPipelineRepository, lease: ExecutionLease) -> bool:
    """Publish the report and job success atomically under the current fence."""
    from fraudlens.csv_pipeline.repository import StaleLeaseError

    try:
        repository.publish_monitoring(lease)
        return True
    except StaleLeaseError:
        return False
    except Exception:
        # Never log traceback, paths, report contents or exception messages.
        repository.fail_execution(lease, reason='MONITORING_FAILED')
        return False


class CsvPipelineWorker:
    """Acquire one SQLite lease and supervise one isolated pipeline-stage process."""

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
        digest = hashlib.sha256(
            b'csv-transactions-v1|csv-cleaning-v1|quality-worker-v1|'
            b'csv-preparation-v1|hi-small-temporal-v1'
        ).hexdigest()
        return cls(repository, config_digest=digest)

    def run_once(self) -> bool:
        """Run one queued job; false means no lease was available."""
        # Reconcile any already-published quality jobs before claiming new work.
        # This recovers the crash window between Feature 008 publication and the
        # incremental ledger transaction without changing the quality worker.
        from fraudlens.csv_pipeline.incremental import IncrementalIngestionService
        incremental = IncrementalIngestionService(self.repository)
        try:
            incremental.advance_active_runs()
        except Exception:
            emit_service_event('OPERATIONS_UNAVAILABLE')
        lease = self.repository.claim_next()
        if lease is None:
            return False
        started = time.monotonic()
        details = self.repository.get_job_details(lease.job_id)
        emit_stage_event(job_id=str(lease.job_id), stage=details['stage'], code='STARTED',
                         attempt=details['attempt'], duration_seconds=0.0)
        try:
            result = self._execute_claimed(lease)
            try:
                incremental.advance_active_runs()
            except Exception:
                emit_service_event('OPERATIONS_UNAVAILABLE')
            return result
        finally:
            latest = self.repository.get_job_details(lease.job_id)
            status_code = {'succeeded': 'SUCCEEDED', 'failed': 'FAILED'}.get(latest['status'], 'LEASE_ACTIVE')
            emit_stage_event(job_id=str(lease.job_id), stage=details['stage'],
                code=safe_code(latest['reason']) or status_code,
                attempt=details['attempt'], duration_seconds=max(0.0, time.monotonic() - started))

    def _execute_claimed(self, lease: ExecutionLease) -> bool:
        if self.stage_deadline_seconds <= 0:
            # A zero deadline is an explicit operator/test value; still acquire and
            # durably fail a job rather than leaving it invisible.
            self.repository.fail_execution(lease, reason='STAGE_TIMEOUT')
            return True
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
                    try:
                        current_lease = self.repository.heartbeat(current_lease)
                    except StaleLeaseError:
                        # The child may have committed and removed its lease just
                        # before the parent's next heartbeat. A matching terminal
                        # generation is complete; any other stale fence still fails.
                        latest = self.repository.get_job_details(current_lease.job_id)
                        if (latest is not None
                                and latest['lease_generation'] == current_lease.generation
                                and latest['status'] in ('succeeded', 'failed')):
                            return True
                        raise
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
