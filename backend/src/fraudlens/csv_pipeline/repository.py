"""Dedicated SQLite metadata and fenced quality publication repository."""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Sequence
from uuid import UUID, uuid4

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.contracts import (
    LEASE_TTL_SECONDS,
    MAX_ATTEMPTS,
    MAX_QUEUED_JOBS,
    MAX_SOURCE_BYTES,
    SQLITE_BUSY_TIMEOUT_SECONDS,
    IdempotencyRequest,
    JobContract,
    JobKind,
    JobStatus,
    QualityCounts,
    RowOutcomeContract,
    RowOutcomeKind,
    UploadLimits,
)

_MIGRATIONS = Path(__file__).resolve().parents[3] / 'migrations' / 'csv_pipeline'
_DIGEST_RE = re.compile(r'^[0-9a-f]{64}$')


class RepositoryError(RuntimeError):
    """Base class for safe pipeline repository errors."""


class IdempotencyConflict(RepositoryError):
    """An idempotency key was already used for different request content."""


class QueueCapacityError(RepositoryError):
    """The bounded queued/running job capacity has been reached."""


class StaleLeaseError(RepositoryError):
    """A worker tried to publish with an expired or superseded fence."""


class EmptyDatasetError(RepositoryError):
    """An empty or unavailable quality dataset cannot be prepared."""


@dataclass(frozen=True)
class ExecutionLease:
    job_id: UUID
    generation: int
    lease_until_utc: datetime


@dataclass(frozen=True)
class RowOutcomePage:
    items: tuple[RowOutcomeContract, ...]
    total: int
    offset: int
    limit: int


class CsvPipelineRepository:
    """Own only the CSV pipeline database and its versioned migration scope."""

    def __init__(self, database_path: Path | str, blob_store: BlobStore) -> None:
        self.database_path = Path(database_path).resolve()
        self.blob_store = blob_store
        self._initialized = False

    def initialize(self) -> None:
        if self._initialized:
            return
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.execute('PRAGMA journal_mode=WAL')
            connection.execute(
                "CREATE TABLE IF NOT EXISTS csv_pipeline_schema_migrations ("
                "version TEXT PRIMARY KEY, applied_at_utc TEXT NOT NULL)"
            )
            applied = {
                row[0]
                for row in connection.execute(
                    'SELECT version FROM csv_pipeline_schema_migrations'
                )
            }
            migrations = sorted(
                _MIGRATIONS.glob('V*__*.sql'),
                key=lambda path: (
                    path.name[:4],
                    0 if path.name == 'V003__model_registry_predictions.sql' else 1,
                    path.name,
                ),
            )
            for migration in migrations:
                if migration.name in applied:
                    continue
                script = migration.read_text(encoding='utf-8')
                version = migration.name.replace("'", "''")
                try:
                    connection.executescript(
                        'BEGIN IMMEDIATE;\n'
                        + script
                        + '\nINSERT INTO csv_pipeline_schema_migrations '
                        + f"(version, applied_at_utc) VALUES ('{version}', "
                        + "strftime('%Y-%m-%dT%H:%M:%fZ', 'now'));\nCOMMIT;"
                    )
                except sqlite3.Error:
                    if connection.in_transaction:
                        connection.rollback()
                    raise
        self._initialized = True

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Return one configured handle and always close it on context exit."""
        connection = sqlite3.connect(
            self.database_path,
            timeout=SQLITE_BUSY_TIMEOUT_SECONDS,
            isolation_level=None,
        )
        try:
            connection.row_factory = sqlite3.Row
            connection.execute('PRAGMA foreign_keys=ON')
            connection.execute(f'PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_SECONDS * 1000}')
            yield connection
        finally:
            connection.close()

    def close(self) -> None:
        """Compatibility no-op: repository methods do not retain connections."""

    def submit_upload(
        self,
        source_bytes: bytes,
        *,
        idempotency_key: str,
        schema_version: str = 'csv-transactions-v1',
        cleaning_version: str = 'csv-cleaning-v1',
        now_utc: datetime | None = None,
    ) -> JobContract:
        self._require_initialized()
        if not isinstance(source_bytes, bytes):
            raise TypeError('source input must be bytes')
        UploadLimits(source_bytes=len(source_bytes), source_records=0, fields=())
        source_digest = hashlib.sha256(source_bytes).hexdigest()
        request_fingerprint = hashlib.sha256(
            json.dumps(
                {
                    'cleaning_version': cleaning_version,
                    'schema_version': schema_version,
                    'source_digest': source_digest,
                },
                ensure_ascii=True,
                separators=(',', ':'),
                sort_keys=True,
            ).encode('ascii')
        ).hexdigest()
        IdempotencyRequest(
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        now = _utc_datetime(now_utc)
        created = _utc_text(now)

        existing = self._find_idempotency(JobKind.QUALITY, idempotency_key)
        if existing is not None:
            if existing['request_fingerprint'] != request_fingerprint:
                raise IdempotencyConflict('idempotency key is bound to a different request')
            return _job_contract(existing)

        if self._queued_or_running_count() >= MAX_QUEUED_JOBS:
            raise QueueCapacityError('CSV pipeline queue is full')

        blob = self.blob_store.put(source_bytes)
        job_id = uuid4()
        try:
            with self.connection() as connection:
                connection.execute('BEGIN IMMEDIATE')
                existing_row = connection.execute(
                    'SELECT * FROM jobs WHERE kind=? AND idempotency_key=?',
                    (JobKind.QUALITY.value, idempotency_key),
                ).fetchone()
                if existing_row is not None:
                    connection.rollback()
                    if existing_row['request_fingerprint'] != request_fingerprint:
                        raise IdempotencyConflict('idempotency key is bound to a different request')
                    return _job_contract(existing_row)
                queued = connection.execute(
                    "SELECT count(*) FROM jobs WHERE status IN ('queued', 'running')"
                ).fetchone()[0]
                if queued >= MAX_QUEUED_JOBS:
                    connection.rollback()
                    raise QueueCapacityError('CSV pipeline queue is full')
                connection.execute(
                    'INSERT INTO source_blobs (digest, size_bytes, relative_path, created_at_utc) '
                    'VALUES (?, ?, ?, ?) ON CONFLICT(digest) DO NOTHING',
                    (blob.digest, blob.size_bytes, blob.relative_path, created),
                )
                stored_blob = connection.execute(
                    'SELECT size_bytes, relative_path FROM source_blobs WHERE digest=?',
                    (blob.digest,),
                ).fetchone()
                if stored_blob is None or stored_blob['size_bytes'] != blob.size_bytes:
                    raise RepositoryError('source blob metadata is inconsistent')
                connection.execute(
                    'INSERT INTO jobs '
                    '(id, kind, request_fingerprint, idempotency_key, source_digest, status, '
                    'stage, attempt, lease_generation, created_at_utc, updated_at_utc) '
                    'VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)',
                    (
                        str(job_id),
                        JobKind.QUALITY.value,
                        request_fingerprint,
                        idempotency_key,
                        blob.digest,
                        JobStatus.QUEUED.value,
                        JobKind.QUALITY.value,
                        created,
                        created,
                    ),
                )
                connection.commit()
        except sqlite3.IntegrityError:
            raced = self._find_idempotency(JobKind.QUALITY, idempotency_key)
            if raced is not None:
                if raced['request_fingerprint'] == request_fingerprint:
                    return _job_contract(raced)
                raise IdempotencyConflict('idempotency key is bound to a different request')
            raise
        result = self.get_job(job_id)
        if result is None:
            raise RepositoryError('committed upload job is unavailable')
        return result

    def upload_exists_for_content(self, source_bytes: bytes, idempotency_key: str) -> bool:
        """Check whether an identical durable request already exists, without mutation."""
        self._require_initialized()
        source_digest = hashlib.sha256(source_bytes).hexdigest()
        fingerprint = hashlib.sha256(json.dumps(
            {'cleaning_version': 'csv-cleaning-v1', 'schema_version': 'csv-transactions-v1',
             'source_digest': source_digest}, ensure_ascii=True, separators=(',', ':'), sort_keys=True,
        ).encode('ascii')).hexdigest()
        with self.connection() as connection:
            row = connection.execute(
                'SELECT request_fingerprint FROM jobs WHERE kind=? AND idempotency_key=?',
                (JobKind.QUALITY.value, idempotency_key),
            ).fetchone()
        return row is not None and row['request_fingerprint'] == fingerprint

    def claim_next(self, *, now_utc: datetime | None = None) -> ExecutionLease | None:
        self._require_initialized()
        now = _utc_datetime(now_utc)
        now_text = _utc_text(now)
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            active = connection.execute(
                'SELECT singleton, job_id, generation, lease_until_utc FROM execution_lease '
                'WHERE singleton=1'
            ).fetchone()
            if active is not None:
                lease_until = _parse_utc_text(active['lease_until_utc'])
                if lease_until > now:
                    connection.rollback()
                    return None
                old_job = connection.execute(
                    'SELECT status, attempt, kind FROM jobs WHERE id=?', (active['job_id'],)
                ).fetchone()
                connection.execute('DELETE FROM execution_lease WHERE singleton=1')
                if old_job is not None and old_job['status'] == JobStatus.RUNNING.value:
                    if old_job['attempt'] >= MAX_ATTEMPTS:
                        connection.execute(
                            "UPDATE jobs SET status='failed', reason='LEASE_EXPIRED', updated_at_utc=? "
                            'WHERE id=?',
                            (now_text, active['job_id']),
                        )
                    else:
                        connection.execute(
                            "UPDATE jobs SET status='queued', reason=NULL, updated_at_utc=? WHERE id=?",
                            (now_text, active['job_id']),
                        )
                    if old_job['kind'] == JobKind.PREPARATION.value:
                        retry_status = 'failed' if old_job['attempt'] >= MAX_ATTEMPTS else 'queued'
                        connection.execute(
                            'UPDATE preparation_runs SET status=?, reason=?, updated_at_utc=? WHERE id=?',
                            (retry_status, 'LEASE_EXPIRED' if retry_status == 'failed' else None,
                             now_text, active['job_id']),
                        )
                    elif old_job['kind'] == JobKind.PREDICTION.value:
                        retry_status = 'failed' if old_job['attempt'] >= MAX_ATTEMPTS else 'queued'
                        connection.execute('UPDATE prediction_runs SET status=?,reason=?,updated_at_utc=? WHERE job_id=?',
                            (retry_status, 'LEASE_EXPIRED' if retry_status == 'failed' else None, now_text, active['job_id']))

            job = connection.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at_utc, id LIMIT 1"
            ).fetchone()
            if job is None:
                connection.commit()
                return None
            if job['attempt'] >= MAX_ATTEMPTS:
                connection.execute(
                    "UPDATE jobs SET status='failed', reason='ATTEMPT_LIMIT', updated_at_utc=? WHERE id=?",
                    (now_text, job['id']),
                )
                connection.commit()
                return None

            generation = job['lease_generation'] + 1
            attempt = job['attempt'] + 1
            expires = now + timedelta(seconds=LEASE_TTL_SECONDS)
            expires_text = _utc_text(expires)
            connection.execute(
                "UPDATE jobs SET status='running', attempt=?, lease_generation=?, reason=NULL, "
                'updated_at_utc=? WHERE id=? AND status=?',
                (attempt, generation, now_text, job['id'], JobStatus.QUEUED.value),
            )
            if job['kind'] == JobKind.PREPARATION.value:
                connection.execute(
                    "UPDATE preparation_runs SET status='running', reason=NULL, updated_at_utc=? "
                    "WHERE id=? AND status IN ('queued', 'running')",
                    (now_text, job['id']),
                )
            elif job['kind'] == JobKind.PREDICTION.value:
                connection.execute(
                    "UPDATE prediction_runs SET status='running', reason=NULL, updated_at_utc=? "
                    "WHERE job_id=? AND status IN ('queued', 'running')",
                    (now_text, job['id']),
                )
            connection.execute(
                'INSERT INTO execution_lease (singleton, job_id, generation, lease_until_utc) '
                'VALUES (1, ?, ?, ?)',
                (job['id'], generation, expires_text),
            )
            connection.commit()
            return ExecutionLease(UUID(job['id']), generation, expires)

    def heartbeat(
        self,
        lease: ExecutionLease,
        *,
        now_utc: datetime | None = None,
    ) -> ExecutionLease:
        self._require_initialized()
        now = _utc_datetime(now_utc)
        now_text = _utc_text(now)
        expires = now + timedelta(seconds=LEASE_TTL_SECONDS)
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            self._check_fence(connection, lease, now)
            cursor = connection.execute(
                'UPDATE execution_lease SET lease_until_utc=? WHERE singleton=1 AND job_id=? AND generation=?',
                (_utc_text(expires), str(lease.job_id), lease.generation),
            )
            if cursor.rowcount != 1:
                raise StaleLeaseError('execution lease is no longer current')
            connection.execute(
                'UPDATE jobs SET updated_at_utc=? WHERE id=? AND lease_generation=?',
                (now_text, str(lease.job_id), lease.generation),
            )
            connection.commit()
        return ExecutionLease(lease.job_id, lease.generation, expires)

    def publish_quality(
        self,
        lease: ExecutionLease,
        *,
        dataset_id: UUID,
        schema_version: str,
        cleaning_version: str,
        config_digest: str,
        canonical_digest: str,
        quality_digest: str,
        counts: QualityCounts,
        rows: Sequence[RowOutcomeContract],
        empty: bool,
        now_utc: datetime | None = None,
    ) -> UUID:
        self._require_initialized()
        for digest in (config_digest, canonical_digest, quality_digest):
            if not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest):
                raise ValueError('dataset digests must be lowercase SHA-256')
        if len(rows) != counts.source_count:
            raise ValueError('one row outcome is required per source record')
        if empty is not (counts.source_count == 0):
            raise ValueError('empty must agree with source_count')
        outcome_counts = Counter(row.outcome for row in rows)
        if (
            outcome_counts[RowOutcomeKind.ACCEPTED] != counts.accepted_count
            or outcome_counts[RowOutcomeKind.REJECTED] != counts.rejected_count
            or outcome_counts[RowOutcomeKind.DUPLICATE] != counts.duplicate_count
        ):
            raise ValueError('row outcomes do not reconcile with quality counts')
        if any(row.dataset_id != dataset_id for row in rows):
            raise ValueError('row outcome dataset IDs do not match publication')
        now = _utc_datetime(now_utc)
        timestamp = _utc_text(now)

        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            self._check_fence(connection, lease, now)
            job = connection.execute(
                'SELECT source_digest FROM jobs WHERE id=?', (str(lease.job_id),)
            ).fetchone()
            if job is None:
                raise StaleLeaseError('execution job is unavailable')
            source = connection.execute(
                'SELECT size_bytes FROM source_blobs WHERE digest=?', (job['source_digest'],)
            ).fetchone()
            if source is None or source['size_bytes'] > MAX_SOURCE_BYTES:
                raise RepositoryError('source blob metadata is unavailable')
            connection.execute(
                'INSERT INTO datasets '
                '(id, source_digest, schema_version, cleaning_version, config_digest, '
                'canonical_digest, quality_digest, source_count, accepted_count, rejected_count, '
                'duplicate_count, empty, created_at_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    str(dataset_id),
                    job['source_digest'],
                    schema_version,
                    cleaning_version,
                    config_digest,
                    canonical_digest,
                    quality_digest,
                    counts.source_count,
                    counts.accepted_count,
                    counts.rejected_count,
                    counts.duplicate_count,
                    int(empty),
                    timestamp,
                ),
            )
            connection.executemany(
                'INSERT INTO row_outcomes '
                '(dataset_id, record_number, event_id, outcome, primary_reason, warnings_json) '
                'VALUES (?, ?, ?, ?, ?, ?)',
                [
                    (
                        str(row.dataset_id),
                        row.record_number,
                        row.event_id,
                        row.outcome.value,
                        row.primary_reason,
                        '[]',
                    )
                    for row in rows
                ],
            )
            updated = connection.execute(
                "UPDATE jobs SET status='succeeded', dataset_id=?, reason=NULL, updated_at_utc=? "
                'WHERE id=? AND status=? AND lease_generation=?',
                (
                    str(dataset_id),
                    timestamp,
                    str(lease.job_id),
                    JobStatus.RUNNING.value,
                    lease.generation,
                ),
            )
            if updated.rowcount != 1:
                raise StaleLeaseError('execution fence changed before quality completion')
            removed = connection.execute(
                'DELETE FROM execution_lease WHERE singleton=1 AND job_id=? AND generation=?',
                (str(lease.job_id), lease.generation),
            )
            if removed.rowcount != 1:
                raise StaleLeaseError('execution lease changed before quality completion')
            connection.commit()
        return dataset_id

    def fail_execution(
        self,
        lease: ExecutionLease,
        *,
        reason: str,
        now_utc: datetime | None = None,
    ) -> None:
        """Fence and durably fail a stage without publishing partial results."""
        self._require_initialized()
        if not reason or len(reason) > 64 or not reason.isascii():
            raise ValueError('failure reason must be a short stable ASCII code')
        now = _utc_datetime(now_utc)
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            self._check_fence(connection, lease, now)
            changed = connection.execute(
                "UPDATE jobs SET status='failed', reason=?, updated_at_utc=? "
                "WHERE id=? AND status='running' AND lease_generation=?",
                (reason, _utc_text(now), str(lease.job_id), lease.generation),
            )
            if changed.rowcount != 1:
                raise StaleLeaseError('execution fence changed before failure publication')
            removed = connection.execute(
                'DELETE FROM execution_lease WHERE singleton=1 AND job_id=? AND generation=?',
                (str(lease.job_id), lease.generation),
            )
            if removed.rowcount != 1:
                raise StaleLeaseError('execution lease changed before failure publication')
            connection.execute(
                "UPDATE preparation_runs SET status='failed', reason=?, updated_at_utc=? WHERE id=?",
                (reason, _utc_text(now), str(lease.job_id)),
            )
            connection.execute(
                "UPDATE prediction_runs SET status='failed', reason=?, updated_at_utc=? WHERE job_id=?",
                (reason, _utc_text(now), str(lease.job_id)),
            )
            connection.commit()

    def submit_preparation(
        self,
        dataset_id: UUID | str,
        *,
        idempotency_key: str,
        coverage_start_utc: str,
        coverage_end_utc: str,
        continuous: bool,
        synthetic: bool,
        config_digest: str,
    ) -> JobContract:
        """Durably queue an immutable coverage declaration for a quality dataset."""
        self._require_initialized()
        normalized_dataset = str(UUID(str(dataset_id)))
        for digest in (config_digest,):
            if not isinstance(digest, str) or not _DIGEST_RE.fullmatch(digest):
                raise ValueError('preparation config digest must be lowercase SHA-256')
        request_payload = {
            'dataset_id': normalized_dataset,
            'coverage_start_utc': coverage_start_utc,
            'coverage_end_utc': coverage_end_utc,
            'continuous': continuous,
            'synthetic': synthetic,
            'config_digest': config_digest,
            'feature_version': 'hi-small-temporal-v1',
        }
        fingerprint = hashlib.sha256(json.dumps(
            request_payload, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
        ).encode('ascii')).hexdigest()
        IdempotencyRequest(idempotency_key=idempotency_key, request_fingerprint=fingerprint)
        now = _utc_text(datetime.now(timezone.utc))
        job_id = uuid4()
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            existing = connection.execute(
                'SELECT * FROM jobs WHERE kind=? AND idempotency_key=?',
                (JobKind.PREPARATION.value, idempotency_key),
            ).fetchone()
            if existing is not None:
                connection.rollback()
                if existing['request_fingerprint'] != fingerprint:
                    raise IdempotencyConflict('idempotency key is bound to a different request')
                return _job_contract(existing)
            dataset = connection.execute(
                'SELECT * FROM datasets WHERE id=?', (normalized_dataset,),
            ).fetchone()
            if dataset is None:
                connection.rollback()
                raise KeyError('not_found')
            if dataset['empty'] or dataset['accepted_count'] == 0:
                connection.rollback()
                raise EmptyDatasetError('dataset has no accepted rows')
            if connection.execute(
                "SELECT count(*) FROM jobs WHERE status IN ('queued','running')"
            ).fetchone()[0] >= MAX_QUEUED_JOBS:
                connection.rollback()
                raise QueueCapacityError('CSV pipeline queue is full')
            connection.execute(
                'INSERT INTO jobs '
                '(id, kind, request_fingerprint, idempotency_key, source_digest, status, stage, '
                'attempt, lease_generation, dataset_id, created_at_utc, updated_at_utc) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?)',
                (str(job_id), JobKind.PREPARATION.value, fingerprint, idempotency_key,
                 dataset['source_digest'], JobStatus.QUEUED.value, JobKind.PREPARATION.value,
                 normalized_dataset, now, now),
            )
            connection.execute(
                'INSERT INTO preparation_runs '
                '(id, dataset_id, coverage_start_utc, coverage_end_utc, continuous, synthetic, '
                'status, accepted_count, rejected_count, duplicate_count, config_digest, '
                'created_at_utc, updated_at_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (str(job_id), normalized_dataset, coverage_start_utc, coverage_end_utc,
                 int(continuous), int(synthetic), 'queued', dataset['accepted_count'],
                 dataset['rejected_count'], dataset['duplicate_count'], config_digest, now, now),
            )
            connection.commit()
            row = connection.execute('SELECT * FROM jobs WHERE id=?', (str(job_id),)).fetchone()
        return _job_contract(row)

    def get_preparation_request(self, preparation_id: UUID | str) -> dict[str, object] | None:
        self._require_initialized()
        try:
            normalized = str(UUID(str(preparation_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            row = connection.execute(
                'SELECT p.*, j.status AS job_status, j.reason AS job_reason, '
                'j.attempt, j.updated_at_utc AS job_updated_at_utc '
                'FROM preparation_runs AS p JOIN jobs AS j ON j.id=p.id WHERE p.id=?',
                (normalized,),
            ).fetchone()
        return None if row is None else dict(row)

    def publish_preparation(
        self,
        lease: ExecutionLease,
        preparation: object,
        *,
        config_digest: str,
        now_utc: datetime | None = None,
    ) -> UUID:
        """Atomically publish feature rows and complete the fenced preparation job."""
        from fraudlens.csv_pipeline.preparation import PreparedBatch

        self._require_initialized()
        if not isinstance(preparation, PreparedBatch):
            raise TypeError('preparation must be a prepared feature batch')
        if not _DIGEST_RE.fullmatch(config_digest) or not _DIGEST_RE.fullmatch(preparation.feature_digest):
            raise ValueError('preparation digests must be lowercase SHA-256')
        now = _utc_datetime(now_utc)
        timestamp = _utc_text(now)
        run_id = str(lease.job_id)
        feature_rows = preparation.features
        warmup_count = sum(row.warmup for row in feature_rows)
        scoreable_count = sum(row.is_scoreable for row in feature_rows)
        status = 'complete' if preparation.scoring_eligible else 'incomplete'
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            self._check_fence(connection, lease, now)
            run = connection.execute(
                'SELECT dataset_id, status, accepted_count, rejected_count, duplicate_count '
                'FROM preparation_runs WHERE id=?', (run_id,),
            ).fetchone()
            if run is None or run['status'] != 'running':
                raise StaleLeaseError('preparation run is unavailable')
            if (run['accepted_count'] != preparation.accepted_count
                    or run['rejected_count'] != preparation.rejected_count
                    or run['duplicate_count'] != preparation.duplicate_count
                    or len(feature_rows) != preparation.accepted_count):
                raise RepositoryError('prepared feature counts do not match the dataset')
            for row in feature_rows:
                connection.execute(
                    'INSERT INTO feature_records '
                    '(preparation_id, event_id, record_number, occurred_at_utc, feature_version, '
                    'feature_json, warmup, is_scoreable) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                    (run_id, row.event_id, row.record_number,
                     _utc_text(row.occurred_at_utc), row.feature_version,
                     json.dumps(dict(row.features), separators=(',', ':'),
                                ensure_ascii=False, allow_nan=False),
                     int(row.warmup), int(row.is_scoreable)),
                )
            connection.execute(
                'UPDATE preparation_runs SET status=?, scoring_eligible=?, feature_count=?, '
                'warmup_count=?, scoreable_count=?, first_scoreable_at_utc=?, feature_digest=?, '
                'config_digest=?, reason=NULL, updated_at_utc=? WHERE id=?',
                (status, int(preparation.scoring_eligible), len(feature_rows), warmup_count,
                 scoreable_count,
                 None if preparation.first_scoreable_at_utc is None else _utc_text(preparation.first_scoreable_at_utc),
                 preparation.feature_digest, config_digest, timestamp, run_id),
            )
            changed = connection.execute(
                "UPDATE jobs SET status='succeeded', reason=NULL, updated_at_utc=? "
                'WHERE id=? AND status=? AND lease_generation=?',
                (timestamp, run_id, JobStatus.RUNNING.value, lease.generation),
            )
            if changed.rowcount != 1:
                raise StaleLeaseError('preparation fence changed before publication')
            removed = connection.execute(
                'DELETE FROM execution_lease WHERE singleton=1 AND job_id=? AND generation=?',
                (run_id, lease.generation),
            )
            if removed.rowcount != 1:
                raise StaleLeaseError('preparation lease changed before publication')
            connection.commit()
        return lease.job_id

    def list_feature_records(
        self, preparation_id: UUID | str, *, offset: int = 0, limit: int = 100,
    ) -> dict[str, object]:
        self._require_initialized()
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError('offset must be a nonnegative integer')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError('limit must be an integer from 1 through 500')
        normalized = str(UUID(str(preparation_id)))
        with self.connection() as connection:
            total = connection.execute(
                'SELECT feature_count FROM preparation_runs WHERE id=?', (normalized,),
            ).fetchone()
            if total is None:
                raise KeyError('not_found')
            if total['feature_count'] == 0 and connection.execute(
                "SELECT status FROM preparation_runs WHERE id=?", (normalized,),
            ).fetchone()['status'] not in {'complete', 'incomplete'}:
                raise RuntimeError('feature publication is not complete')
            rows = connection.execute(
                'SELECT event_id, record_number, occurred_at_utc, feature_version, feature_json, '
                'warmup, is_scoreable FROM feature_records WHERE preparation_id=? '
                'ORDER BY occurred_at_utc, record_number LIMIT ? OFFSET ?',
                (normalized, limit, offset),
            ).fetchall()
        return {
            'items': [{
                'event_id': row['event_id'], 'record_number': row['record_number'],
                'occurred_at_utc': row['occurred_at_utc'],
                'feature_version': row['feature_version'],
                'features': json.loads(row['feature_json']),
                'warmup': bool(row['warmup']), 'is_scoreable': bool(row['is_scoreable']),
            } for row in rows],
            'total': total['feature_count'], 'offset': offset, 'limit': limit,
        }

    def get_job(self, job_id: UUID | str) -> JobContract | None:
        self._require_initialized()
        try:
            normalized = str(UUID(str(job_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            row = connection.execute('SELECT * FROM jobs WHERE id=?', (normalized,)).fetchone()
        return None if row is None else _job_contract(row)

    def get_job_details(self, job_id: UUID | str) -> dict[str, object] | None:
        self._require_initialized()
        try:
            normalized = str(UUID(str(job_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            row = connection.execute('SELECT * FROM jobs WHERE id=?', (normalized,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            if row['dataset_id'] is not None:
                dataset = connection.execute(
                    'SELECT source_count, accepted_count, rejected_count, duplicate_count, empty '
                    'FROM datasets WHERE id=?', (row['dataset_id'],),
                ).fetchone()
                result['counts'] = None if dataset is None else {
                    'source_count': dataset['source_count'],
                    'accepted_count': dataset['accepted_count'],
                    'rejected_count': dataset['rejected_count'],
                    'duplicate_count': dataset['duplicate_count'],
                }
            else:
                result['counts'] = None
        return result

    def retry_job(self, job_id: UUID | str, idempotency_key: str) -> tuple[dict[str, object], bool]:
        """Queue a failed stage once per retry key; return existing active/success receipt."""
        self._require_initialized()
        IdempotencyRequest(idempotency_key=idempotency_key, request_fingerprint='0' * 64)
        try:
            normalized = str(UUID(str(job_id)))
        except (ValueError, TypeError, AttributeError):
            raise KeyError('not_found') from None
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute('SELECT * FROM jobs WHERE id=?', (normalized,)).fetchone()
            if row is None:
                connection.rollback()
                raise KeyError('not_found')
            prior = connection.execute(
                'SELECT job_id FROM retry_operations WHERE idempotency_key=?',
                (idempotency_key,),
            ).fetchone()
            if prior is not None:
                if prior['job_id'] != normalized:
                    connection.rollback()
                    raise IdempotencyConflict('retry key is already bound')
                connection.rollback()
                return self.get_job_details(normalized) or {}, False
            if idempotency_key == row['idempotency_key']:
                connection.rollback()
                raise IdempotencyConflict('retry key cannot replace the upload key')
            connection.execute(
                'INSERT INTO retry_operations (idempotency_key, job_id, created_at_utc) VALUES (?, ?, ?)',
                (idempotency_key, normalized, now),
            )
            if row['status'] in {'queued', 'running', 'succeeded'}:
                connection.commit()
                return self.get_job_details(normalized) or {}, False
            if row['status'] not in {'failed', 'blocked'} or row['attempt'] >= MAX_ATTEMPTS:
                connection.rollback()
                raise ValueError('job is not retryable')
            connection.execute(
                'UPDATE jobs SET status=?, reason=NULL, updated_at_utc=? WHERE id=?',
                (JobStatus.QUEUED.value, now, normalized),
            )
            connection.execute(
                "UPDATE preparation_runs SET status='queued', reason=NULL, updated_at_utc=? WHERE id=?",
                (now, normalized),
            )
            connection.execute("UPDATE prediction_runs SET status='queued',reason=NULL,updated_at_utc=? WHERE job_id=?",
                               (now, normalized))
            connection.commit()
        return self.get_job_details(normalized) or {}, True

    def get_dataset(self, dataset_id: UUID | str) -> dict[str, object] | None:
        self._require_initialized()
        try:
            normalized = str(UUID(str(dataset_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            row = connection.execute('SELECT * FROM datasets WHERE id=?', (normalized,)).fetchone()
        return None if row is None else dict(row)

    def register_model_release(self, model: dict[str, object], release_id: str) -> None:
        """Insert one verified immutable model/release pair."""
        now = _utc_text(datetime.now(timezone.utc))
        artifact_kind = str(model.get('artifact_kind', 'base_detector'))
        parent_model_id = model.get('parent_model_id')
        if artifact_kind != 'base_detector' or parent_model_id is not None:
            raise RepositoryError('model releases may reference only the immutable base detector')
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute('SELECT 1 FROM model_releases WHERE release_id=?', (release_id,)).fetchone():
                connection.rollback()
                raise RepositoryError('release identity already exists')
            connection.execute(
                'INSERT OR IGNORE INTO registered_models '
                '(model_id,model_sha256,manifest_sha256,model_blob_digest,manifest_blob_digest,artifact_key,'
                'source_sha256,protocol_sha256,feature_version,feature_order_json,code_digest,environment_digest,'
                'threshold,runtime_json,created_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (model['model_id'], model['model_sha256'], model['manifest_sha256'],
                 model['model_blob_digest'], model['manifest_blob_digest'], model['artifact_key'],
                 model['source_sha256'], model['protocol_sha256'], model['feature_version'],
                 model['feature_order_json'], model['code_digest'], model['environment_digest'],
                 model['threshold'], model['runtime_json'], now),
            )
            existing = connection.execute('SELECT * FROM registered_models WHERE model_id=?',
                                           (model['model_id'],)).fetchone()
            if existing is None or any(existing[key] != model[key] for key in model):
                connection.rollback()
                raise RepositoryError('model identity conflicts with immutable registration')
            artifact_metadata = json.dumps({
                'feature_version': model['feature_version'],
                'feature_order_json': model['feature_order_json'],
                'source_sha256': model['source_sha256'],
                'protocol_sha256': model['protocol_sha256'],
                'code_digest': model['code_digest'],
                'environment_digest': model['environment_digest'],
                'threshold': model['threshold'],
                'runtime_json': model['runtime_json'],
            }, sort_keys=True, separators=(',', ':'))
            connection.execute(
                'INSERT OR IGNORE INTO artifact_versions '
                '(artifact_id,artifact_kind,artifact_sha256,manifest_sha256,blob_digest,'
                'manifest_blob_digest,parent_artifact_id,metadata_json,created_at_utc) '
                'VALUES (?,?,?,?,?,?,?,?,?)',
                (model['model_id'], 'base_detector', model['model_sha256'],
                 model['manifest_sha256'], model['model_blob_digest'],
                 model['manifest_blob_digest'], None, artifact_metadata, now),
            )
            connection.execute(
                'INSERT INTO model_releases '
                '(release_id,model_id,status,created_at_utc) VALUES (?,?,?,?)',
                (release_id, model['model_id'], 'verified', now),
            )
            connection.commit()

    def register_calibrator_version(
        self,
        *,
        artifact_id: str,
        artifact_bytes: bytes,
        manifest_bytes: bytes,
        expected_artifact_sha256: str,
        expected_manifest_sha256: str,
        parent_model_id: str,
        metadata: dict[str, object],
    ) -> dict[str, object]:
        """Persist a content-verified immutable calibrator linked to the base model.

        This records only caller-verified bytes and metadata. It never deserializes
        an executable artifact or reads labels; fit/evaluation authorization is
        enforced by the later calibration workflow.
        """
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', artifact_id, re.ASCII):
            raise RepositoryError('artifact identity is invalid')
        actual_artifact = hashlib.sha256(artifact_bytes).hexdigest()
        actual_manifest = hashlib.sha256(manifest_bytes).hexdigest()
        if actual_artifact != expected_artifact_sha256 or actual_manifest != expected_manifest_sha256:
            raise RepositoryError('calibrator artifact integrity verification failed')
        if not isinstance(metadata, dict):
            raise RepositoryError('calibrator metadata is invalid')
        try:
            metadata_json = json.dumps(metadata, sort_keys=True, separators=(',', ':'), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise RepositoryError('calibrator metadata is invalid') from exc
        blob = self.blob_store.put(artifact_bytes)
        manifest_blob = self.blob_store.put(manifest_bytes)
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            parent = connection.execute(
                "SELECT model_id FROM registered_models WHERE model_id=? AND artifact_kind='base_detector'",
                (parent_model_id,),
            ).fetchone()
            if parent is None:
                connection.rollback()
                raise RepositoryError('calibrator parent base model is unavailable')
            old = connection.execute(
                'SELECT * FROM artifact_versions WHERE artifact_id=? OR artifact_sha256=?',
                (artifact_id, actual_artifact),
            ).fetchone()
            if old is not None:
                expected = (artifact_id, actual_artifact, actual_manifest, blob.digest,
                            manifest_blob.digest, parent_model_id, metadata_json)
                actual = (old['artifact_id'], old['artifact_sha256'], old['manifest_sha256'],
                          old['blob_digest'], old['manifest_blob_digest'], old['parent_artifact_id'],
                          old['metadata_json'])
                if actual != expected or old['artifact_kind'] != 'calibrator':
                    connection.rollback()
                    raise RepositoryError('artifact identity conflicts with immutable registration')
                connection.rollback()
                return dict(old)
            connection.execute(
                'INSERT INTO artifact_versions '
                '(artifact_id,artifact_kind,artifact_sha256,manifest_sha256,blob_digest,'
                'manifest_blob_digest,parent_artifact_id,metadata_json,created_at_utc) '
                'VALUES (?,?,?,?,?,?,?,?,?)',
                (artifact_id, 'calibrator', actual_artifact, actual_manifest, blob.digest,
                 manifest_blob.digest, parent_model_id, metadata_json, now),
            )
            connection.commit()
        return {
            'artifact_id': artifact_id,
            'artifact_kind': 'calibrator',
            'artifact_sha256': actual_artifact,
            'manifest_sha256': actual_manifest,
            'blob_digest': blob.digest,
            'manifest_blob_digest': manifest_blob.digest,
            'parent_artifact_id': parent_model_id,
            'metadata_json': metadata_json,
            'created_at_utc': now,
        }

    def get_release(self, release_id: str) -> dict[str, object] | None:
        with self.connection() as connection:
            row = connection.execute(
                'SELECT r.release_id,r.status,r.created_at_utc,r.calibration_artifact_id,m.* '
                'FROM model_releases r '
                'JOIN registered_models m ON m.model_id=r.model_id WHERE r.release_id=?', (release_id,),
            ).fetchone()
        return None if row is None else dict(row)

    def list_releases(self) -> tuple[dict[str, object], ...]:
        """Return registry metadata for safe API projection; never include paths."""
        with self.connection() as connection:
            rows = connection.execute(
                'SELECT r.release_id,r.status,r.created_at_utc,m.model_id,m.model_sha256,'
                'm.manifest_sha256,m.model_blob_digest,m.manifest_blob_digest,m.artifact_key,'
                'm.source_sha256,m.protocol_sha256,m.feature_version,m.feature_order_json,'
                'm.threshold,m.runtime_json,r.calibration_artifact_id FROM model_releases r '
                'JOIN registered_models m ON m.model_id=r.model_id '
                'ORDER BY r.created_at_utc DESC,r.release_id'
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def activate_release(
        self, release_id: str, *, expected_revision: int, operation: str = 'activate'
    ) -> int:
        if operation not in {'activate', 'rollback'}:
            raise ValueError('activation operation is invalid')
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute("SELECT 1 FROM model_releases WHERE release_id=? AND status='verified'",
                                  (release_id,)).fetchone() is None:
                connection.rollback()
                raise KeyError('release_not_found')
            current = connection.execute('SELECT revision FROM active_csv_release WHERE singleton=1').fetchone()
            revision = 0 if current is None else current['revision']
            prior_release_id = None if current is None else connection.execute(
                'SELECT release_id FROM active_csv_release WHERE singleton=1'
            ).fetchone()['release_id']
            if type(expected_revision) is not int or revision != expected_revision:
                connection.rollback()
                raise RepositoryError('active release revision conflict')
            if operation == 'rollback' and connection.execute(
                'SELECT 1 FROM activation_history WHERE active_release_id=? LIMIT 1',
                (release_id,),
            ).fetchone() is None:
                connection.rollback()
                raise RepositoryError('rollback target was not previously active')
            new_revision = revision + 1
            connection.execute(
                'INSERT INTO activation_history '
                '(revision,prior_release_id,active_release_id,operation,created_at_utc) '
                'VALUES (?,?,?,?,?)',
                (new_revision, prior_release_id, release_id, operation, now),
            )
            connection.execute('INSERT INTO active_csv_release VALUES (1,?,?,?) '
                'ON CONFLICT(singleton) DO UPDATE SET release_id=excluded.release_id,'
                'revision=excluded.revision,updated_at_utc=excluded.updated_at_utc',
                (release_id, new_revision, now))
            connection.commit()
            return new_revision

    def list_activation_history(self) -> tuple[dict[str, object], ...]:
        with self.connection() as connection:
            rows = connection.execute(
                'SELECT revision,prior_release_id,active_release_id,operation,created_at_utc '
                'FROM activation_history ORDER BY revision'
            ).fetchall()
        return tuple(dict(row) for row in rows)

    def freeze_calibration_protocol(
        self,
        protocol: object,
        *,
        fit_prediction_sha256: str,
        eval_prediction_sha256: str,
        fit_target_ids: Sequence[str] | set[str],
        eval_target_ids: Sequence[str] | set[str],
        base_fit_selection_ids: Sequence[str] | set[str],
        consumed_target_ids: Sequence[str] | set[str] = (),
        reused_validation_ids: Sequence[str] | set[str] = (),
    ) -> dict[str, object]:
        """Persist a method-level protocol and pre-label prediction receipts.

        This stores only caller-supplied digests and the label-free protocol
        document. It never opens prediction or label files.
        """
        self._require_initialized()
        from fraudlens.csv_pipeline.calibration_protocol import (
            FrozenCalibrationProtocol,
            reject_consumed_targets,
            validate_partition_ids,
        )

        if not isinstance(protocol, FrozenCalibrationProtocol):
            raise TypeError('a frozen calibration protocol is required')
        validate_partition_ids(
            fit_target_ids=fit_target_ids,
            eval_target_ids=eval_target_ids,
            base_fit_selection_ids=base_fit_selection_ids,
        )
        reject_consumed_targets(
            target_ids=set(fit_target_ids) | set(eval_target_ids),
            consumed_target_ids=consumed_target_ids,
            reused_validation_ids=reused_validation_ids,
        )

        def _identity_digest(values: Sequence[str] | set[str]) -> str:
            payload = json.dumps(sorted(values), ensure_ascii=True, separators=(',', ':'))
            return hashlib.sha256(payload.encode('ascii')).hexdigest()

        fit_ids_digest = _identity_digest(fit_target_ids)
        eval_ids_digest = _identity_digest(eval_target_ids)
        exclusion_digest = _identity_digest(base_fit_selection_ids)
        digests = {
            'fit_prediction_sha256': fit_prediction_sha256,
            'eval_prediction_sha256': eval_prediction_sha256,
            'fit_target_ids_sha256': fit_ids_digest,
            'eval_target_ids_sha256': eval_ids_digest,
            'base_exclusion_sha256': exclusion_digest,
        }
        if any(not isinstance(value, str) or _DIGEST_RE.fullmatch(value) is None
               for value in digests.values()):
            raise ValueError('calibration receipt digests must be lowercase SHA-256')
        if fit_prediction_sha256 == eval_prediction_sha256:
            raise ValueError('fit and evaluation prediction receipts must be distinct')
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            try:
                connection.execute(
                    'INSERT INTO calibration_protocols '
                    '(protocol_id,protocol_digest,protocol_json,fit_prediction_sha256,'
                    'eval_prediction_sha256,fit_target_ids_sha256,eval_target_ids_sha256,'
                    'base_exclusion_sha256,state,created_at_utc) '
                    "VALUES (?,?,?,?,?,?,?,?, 'frozen',?)",
                    (protocol.protocol_id, protocol.protocol_digest,
                     json.dumps(protocol.to_document(), sort_keys=True, separators=(',', ':')),
                     fit_prediction_sha256, eval_prediction_sha256,
                     fit_ids_digest, eval_ids_digest, exclusion_digest, now),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                connection.rollback()
                raise RepositoryError('calibration protocol is immutable or conflicts') from exc
        return {
            'protocol_id': protocol.protocol_id,
            'protocol_digest': protocol.protocol_digest,
            **digests,
            'state': 'frozen',
        }

    def authorize_calibration_evaluation(
        self, protocol: object, authorization_record: dict[str, object]
    ) -> dict[str, str]:
        """Record one explicit authorization receipt bound to the frozen inputs."""
        self._require_initialized()
        from fraudlens.csv_pipeline.calibration_protocol import (
            FrozenCalibrationProtocol,
            require_execution_authorization,
        )

        if not isinstance(protocol, FrozenCalibrationProtocol):
            raise TypeError('a frozen calibration protocol is required')
        require_execution_authorization(protocol, authorization_record)
        reference = authorization_record['reference']
        authorization_sha256 = authorization_record['authorization_sha256']
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            frozen = connection.execute(
                'SELECT protocol_digest,fit_prediction_sha256,eval_prediction_sha256 '
                'FROM calibration_protocols WHERE protocol_id=?',
                (protocol.protocol_id,),
            ).fetchone()
            if (frozen is None or frozen['protocol_digest'] != protocol.protocol_digest
                    or not frozen['fit_prediction_sha256'] or not frozen['eval_prediction_sha256']):
                connection.rollback()
                raise RepositoryError('protocol or frozen prediction receipts are unavailable')
            try:
                connection.execute(
                    'INSERT INTO calibration_evaluation_authorizations '
                    '(authorization_ref,protocol_id,authorization_sha256,status,authorized_at_utc) '
                    "VALUES (?,?,?,'authorized',?)",
                    (reference, protocol.protocol_id, authorization_sha256, now),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                connection.rollback()
                raise RepositoryError('an evaluation authorization already exists or conflicts') from exc
        return {'protocol_id': protocol.protocol_id, 'authorization_ref': reference,
                'status': 'authorized'}

    def begin_calibration_evaluation(
        self, *, protocol_id: str, authorization_ref: str
    ) -> dict[str, str]:
        """Consume the sole authorization and snapshot digests for one attempt.

        This transition does not read labels or start evaluation. A failed or
        interrupted attempt is not retryable under the same frozen protocol.
        """
        self._require_initialized()
        attempt_id = str(uuid4())
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            row = connection.execute(
                'SELECT p.fit_prediction_sha256,p.eval_prediction_sha256,a.status '
                'FROM calibration_protocols p JOIN calibration_evaluation_authorizations a '
                'ON a.protocol_id=p.protocol_id WHERE p.protocol_id=? AND a.authorization_ref=?',
                (protocol_id, authorization_ref),
            ).fetchone()
            if row is None or row['status'] != 'authorized':
                connection.rollback()
                raise RepositoryError('evaluation authorization is missing, consumed, or mismatched')
            connection.execute(
                "UPDATE calibration_evaluation_authorizations SET status='consumed',consumed_at_utc=? "
                "WHERE authorization_ref=? AND status='authorized'",
                (now, authorization_ref),
            )
            connection.execute(
                "INSERT INTO calibration_evaluation_attempts "
                "(attempt_id,protocol_id,authorization_ref,fit_prediction_sha256,"
                "eval_prediction_sha256,state,started_at_utc) VALUES (?,?,?,?,?,'started',?)",
                (attempt_id, protocol_id, authorization_ref,
                 row['fit_prediction_sha256'], row['eval_prediction_sha256'], now),
            )
            connection.commit()
        return {
            'attempt_id': attempt_id,
            'protocol_id': protocol_id,
            'fit_prediction_sha256': row['fit_prediction_sha256'],
            'eval_prediction_sha256': row['eval_prediction_sha256'],
            'state': 'started',
        }

    def get_calibration_protocol(self, protocol_id: str) -> dict[str, object] | None:
        self._require_initialized()
        with self.connection() as connection:
            row = connection.execute(
                'SELECT protocol_id,protocol_digest,protocol_json,fit_prediction_sha256,'
                'eval_prediction_sha256,fit_target_ids_sha256,eval_target_ids_sha256,'
                'base_exclusion_sha256,state,created_at_utc '
                'FROM calibration_protocols WHERE protocol_id=?', (protocol_id,),
            ).fetchone()
        return None if row is None else dict(row)

    def complete_calibration_evaluation(
        self, *, attempt_id: str, evaluation_id: str, report: dict[str, object],
    ) -> dict[str, object]:
        """Commit one sanitized aggregate report for a consumed authorization."""
        self._require_initialized()
        encoded = _safe_evaluation_json(report)
        report_digest = hashlib.sha256(encoded.encode('utf-8')).hexdigest()
        candidate = report.get('candidate')
        eligible = candidate.get('eligible') if isinstance(candidate, dict) else None
        if type(eligible) is not bool:
            raise ValueError('evaluation report must include a closed candidate eligibility result')
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            attempt = connection.execute(
                'SELECT protocol_id,authorization_ref,state FROM calibration_evaluation_attempts '
                'WHERE attempt_id=?', (attempt_id,),
            ).fetchone()
            if attempt is None or attempt['state'] != 'started':
                connection.rollback()
                raise RepositoryError('evaluation attempt is unavailable or already completed')
            try:
                connection.execute(
                    'INSERT INTO calibration_evaluation_reports '
                    '(evaluation_id,protocol_id,authorization_ref,report_sha256,report_json,'
                    'candidate_eligible,status,created_at_utc) '
                    "VALUES (?,?,?,?,?,?,'completed',?)",
                    (evaluation_id, attempt['protocol_id'], attempt['authorization_ref'],
                     report_digest, encoded, int(eligible), now),
                )
                connection.execute(
                    "UPDATE calibration_evaluation_attempts SET state='completed',finished_at_utc=? "
                    "WHERE attempt_id=? AND state='started'", (now, attempt_id),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                connection.rollback()
                raise RepositoryError('evaluation report is immutable or conflicts') from exc
        return {'evaluation_id': evaluation_id, 'report_sha256': report_digest,
                'candidate_eligible': eligible, 'status': 'completed'}

    def get_calibration_evaluation_report(self, evaluation_id: str) -> dict[str, object] | None:
        self._require_initialized()
        with self.connection() as connection:
            row = connection.execute(
                "SELECT evaluation_id,protocol_id,authorization_ref,report_sha256,report_json,"
                "candidate_eligible,status,created_at_utc FROM calibration_evaluation_reports "
                "WHERE evaluation_id=? AND status='completed'", (evaluation_id,),
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['report'] = json.loads(result.pop('report_json'))
        result['candidate_eligible'] = bool(result['candidate_eligible'])
        return result

    def register_calibration_candidate(
        self, *, artifact_id: str, protocol_id: str, fit_report_sha256: str,
    ) -> None:
        """Link a content-verified calibrator to the immutable fit protocol."""
        if _DIGEST_RE.fullmatch(fit_report_sha256) is None:
            raise ValueError('fit receipt must be lowercase SHA-256')
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            try:
                connection.execute(
                    'INSERT INTO calibration_candidates VALUES (?,?,?,?)',
                    (artifact_id, protocol_id, fit_report_sha256, now),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                connection.rollback()
                raise RepositoryError('calibration candidate identity conflicts') from exc

    def activate_calibrated_release(
        self, *, artifact_id: str, release_id: str, evaluation_id: str,
        expected_revision: int,
    ) -> int:
        """Create and activate a new calibrator release only after explicit acceptance."""
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', release_id, re.ASCII):
            raise ValueError('release identity is invalid')
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            candidate = connection.execute(
                'SELECT c.protocol_id,a.parent_artifact_id FROM calibration_candidates c '
                'JOIN artifact_versions a ON a.artifact_id=c.artifact_id '
                'JOIN calibration_evaluation_reports e ON e.protocol_id=c.protocol_id '
                'WHERE c.artifact_id=? AND e.evaluation_id=? AND e.status=\'completed\' '
                'AND e.candidate_eligible=1', (artifact_id, evaluation_id),
            ).fetchone()
            if candidate is None or candidate['parent_artifact_id'] is None:
                connection.rollback()
                raise RepositoryError('calibrator has no accepted independent evaluation')
            parent_id = candidate['parent_artifact_id']
            if connection.execute(
                "SELECT 1 FROM registered_models WHERE model_id=? AND artifact_kind='base_detector'",
                (parent_id,),
            ).fetchone() is None:
                connection.rollback()
                raise RepositoryError('calibrator parent detector is unavailable')
            if connection.execute('SELECT 1 FROM model_releases WHERE release_id=?',
                                  (release_id,)).fetchone() is not None:
                connection.rollback()
                raise RepositoryError('release identity is immutable and already exists')
            current = connection.execute(
                'SELECT revision,release_id FROM active_csv_release WHERE singleton=1'
            ).fetchone()
            revision = 0 if current is None else current['revision']
            if type(expected_revision) is not int or expected_revision != revision:
                connection.rollback()
                raise RepositoryError('active release revision conflict')
            connection.execute(
                'INSERT INTO model_releases '
                '(release_id,model_id,status,created_at_utc,calibration_artifact_id) '
                "VALUES (?,?, 'verified',?,?)", (release_id, parent_id, now, artifact_id),
            )
            new_revision = revision + 1
            prior = None if current is None else current['release_id']
            connection.execute(
                'INSERT INTO activation_history '
                '(revision,prior_release_id,active_release_id,operation,created_at_utc) '
                "VALUES (?,?,?,'activate',?)", (new_revision, prior, release_id, now),
            )
            connection.execute(
                'INSERT INTO active_csv_release VALUES (1,?,?,?) '
                'ON CONFLICT(singleton) DO UPDATE SET release_id=excluded.release_id,'
                'revision=excluded.revision,updated_at_utc=excluded.updated_at_utc',
                (release_id, new_revision, now),
            )
            connection.commit()
        return new_revision

    def get_calibrator_artifact(self, artifact_id: str) -> dict[str, object] | None:
        self._require_initialized()
        with self.connection() as connection:
            row = connection.execute(
                "SELECT a.*,m.model_sha256 AS parent_model_sha256,"
                "m.manifest_sha256 AS parent_manifest_sha256 "
                "FROM artifact_versions a JOIN registered_models m "
                "ON m.model_id=a.parent_artifact_id "
                "WHERE a.artifact_id=? AND a.artifact_kind='calibrator'", (artifact_id,),
            ).fetchone()
        return None if row is None else dict(row)

    def _monitoring_source(self, connection: sqlite3.Connection, preparation_id: str,
                           prediction_run_id: str | None = None) -> dict[str, object]:
        """Read only committed eligible feature rows and optional frozen scores."""
        prep = connection.execute(
            'SELECT p.*,d.schema_version,d.cleaning_version,d.source_count,d.source_digest '
            'FROM preparation_runs p JOIN datasets d ON d.id=p.dataset_id WHERE p.id=?',
            (preparation_id,),
        ).fetchone()
        if prep is None or prep['status'] not in {'complete', 'incomplete'}:
            raise RepositoryError('monitoring preparation source is not published')
        features = connection.execute(
            'SELECT event_id,feature_version,feature_json FROM feature_records '
            'WHERE preparation_id=? AND is_scoreable=1 AND warmup=0 '
            'ORDER BY occurred_at_utc,record_number', (preparation_id,),
        ).fetchall()
        if len(features) != prep['scoreable_count']:
            raise RepositoryError('monitoring source count is inconsistent')
        feature_versions = {row['feature_version'] for row in features}
        if len(feature_versions) > 1:
            raise RepositoryError('monitoring source mixes feature versions')
        if not feature_versions:
            version = connection.execute(
                'SELECT feature_version FROM feature_records WHERE preparation_id=? LIMIT 1',
                (preparation_id,),
            ).fetchone()
            from fraudlens.data.features import FEATURE_VERSION

            feature_versions = {FEATURE_VERSION if version is None else version['feature_version']}
        versions = {
            'schema_version': prep['schema_version'], 'cleaning_version': prep['cleaning_version'],
            'feature_version': next(iter(feature_versions)), 'model_id': None, 'model_sha256': None,
            'calibration_id': None, 'calibration_sha256': None,
        }
        values = [json.loads(row['feature_json']) for row in features]
        digest = prep['feature_digest']
        if prediction_run_id is not None:
            prediction = connection.execute(
                'SELECT * FROM prediction_runs WHERE id=? AND preparation_id=? AND status=\'succeeded\'',
                (prediction_run_id, preparation_id),
            ).fetchone()
            if prediction is None or prediction['semantic_digest'] is None:
                raise RepositoryError('monitoring prediction source is not published')
            release = self.get_release(prediction['release_id'])
            if (release is None or release['model_sha256'] != prediction['model_sha256']
                    or release['manifest_sha256'] != prediction['manifest_sha256']
                    or release['model_id'] != prediction['model_id']):
                raise RepositoryError('monitoring prediction release is unresolved')
            from fraudlens.scoring.model_scorer import MANIFEST_SHA256, MODEL_SHA256

            if (prediction['model_sha256'] != MODEL_SHA256 or prediction['manifest_sha256'] != MANIFEST_SHA256
                    or release['model_blob_digest'] != MODEL_SHA256
                    or release['manifest_blob_digest'] != MANIFEST_SHA256):
                raise RepositoryError('monitoring score source is not the approved base detector')
            self.blob_store.verify(release['model_blob_digest'])
            self.blob_store.verify(release['manifest_blob_digest'])
            self.blob_store.verify(prediction['predictions_blob_digest'])
            scores = connection.execute(
                'SELECT event_id,raw_score,calibrated_score,calibration_id FROM predictions '
                'WHERE prediction_run_id=?', (prediction_run_id,),
            ).fetchall()
            by_id = {score['event_id']: score for score in scores}
            if len(by_id) != len(values) or len(scores) != prediction['prediction_count']:
                raise RepositoryError('monitoring scores do not match the eligible feature source')
            versions['model_id'], versions['model_sha256'] = prediction['model_id'], prediction['model_sha256']
            calibration_id = prediction['calibration_artifact_id']
            if calibration_id:
                calibrator = self.get_calibrator_artifact(calibration_id)
                if calibrator is None:
                    raise RepositoryError('monitoring calibrator source is unresolved')
                self.blob_store.verify(calibrator['blob_digest'])
                self.blob_store.verify(calibrator['manifest_blob_digest'])
                versions['calibration_id'] = calibration_id
                versions['calibration_sha256'] = calibrator['artifact_sha256']
            for feature, value in zip(features, values, strict=True):
                score = by_id.get(feature['event_id'])
                if score is None or score['calibration_id'] != calibration_id:
                    raise RepositoryError('monitoring score snapshot is inconsistent')
                value['raw_score'] = score['raw_score']
                if calibration_id is not None:
                    value['calibrated_score'] = score['calibrated_score']
            digest = prediction['semantic_digest']
        return {'rows': values, 'versions': versions, 'source_digest': digest,
                'source_count': prep['source_count'], 'rejected_count': prep['rejected_count'],
                'status': prep['status']}

    def submit_monitoring(self, *, preparation_id: UUID | str, reference_id: UUID | str | None,
                          idempotency_key: str, prediction_run_id: UUID | str | None = None) -> dict[str, str]:
        self._require_initialized()
        from fraudlens.csv_pipeline.monitoring import document_digest

        preparation = str(UUID(str(preparation_id)))
        prediction = None if prediction_run_id is None else str(UUID(str(prediction_run_id)))
        reference = None if reference_id is None else str(UUID(str(reference_id)))
        IdempotencyRequest(idempotency_key=idempotency_key, request_fingerprint='0' * 64)
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            # Resolve a repeated client request from its frozen snapshot before
            # consulting a reference that may have been registered since then.
            old = connection.execute(
                'SELECT j.id,j.status,m.id AS monitoring_id,m.preparation_id,'
                'm.prediction_run_id,m.reference_id FROM jobs j '
                'JOIN monitoring_requests m ON m.job_id=j.id '
                'WHERE j.kind=\'monitoring\' AND j.idempotency_key=?',
                (idempotency_key,),
            ).fetchone()
            if old is not None:
                if (old['preparation_id'], old['prediction_run_id'], old['reference_id']) != (
                        preparation, prediction, reference):
                    raise IdempotencyConflict('monitoring key conflicts')
                return {'job_id': old['id'], 'monitoring_id': old['monitoring_id'], 'status': old['status']}
            baseline = None if reference is None else self.get_monitoring_reference(reference)
            source = connection.execute(
                'SELECT p.*,d.source_digest,d.schema_version,d.cleaning_version,'
                '(SELECT feature_version FROM feature_records WHERE preparation_id=p.id LIMIT 1) AS feature_version '
                'FROM preparation_runs p JOIN datasets d ON d.id=p.dataset_id WHERE p.id=?',
                (preparation,),
            ).fetchone()
            if source is None:
                raise KeyError('monitoring_source_not_found')
            if source['status'] not in {'complete', 'incomplete'}:
                raise ValueError('monitoring_source_not_ready')
            target_digest = source['feature_digest']
            model_id, model_digest, calibration_id, calibration_digest = None, None, None, None
            if prediction is not None:
                run = connection.execute(
                    'SELECT * FROM prediction_runs WHERE id=? AND preparation_id=? AND status=\'succeeded\'',
                    (prediction, preparation),
                ).fetchone()
                if run is None or run['semantic_digest'] is None:
                    raise ValueError('monitoring_source_not_ready')
                target_digest = run['semantic_digest']
                model_id, model_digest, calibration_id = run['model_id'], run['model_sha256'], run['calibration_artifact_id']
                if calibration_id is not None:
                    artifact = connection.execute('SELECT artifact_sha256 FROM artifact_versions WHERE artifact_id=?',
                                                  (calibration_id,)).fetchone()
                    if artifact is None:
                        raise ValueError('monitoring_source_not_ready')
                    calibration_digest = artifact['artifact_sha256']
            versions = {'schema_version': source['schema_version'], 'cleaning_version': source['cleaning_version'],
                        'feature_version': source['feature_version'], 'model_id': model_id, 'model_sha256': model_digest,
                        'calibration_id': calibration_id, 'calibration_sha256': calibration_digest}
            if baseline is not None:
                pinned = baseline['profile']['versions']
                keys = versions if pinned['model_id'] is not None else ('schema_version', 'cleaning_version', 'feature_version')
                if any(pinned[key] != versions[key] for key in keys):
                    raise ValueError('monitoring_version_mismatch')
            ref_digest = None if baseline is None else baseline['profile_digest']
            fingerprint = document_digest({'preparation_id': preparation, 'prediction_id': prediction,
                'reference_id': reference, 'reference_digest': ref_digest, 'target_digest': target_digest,
                'versions': versions, 'config_digest': source['config_digest']})
            if connection.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] >= MAX_QUEUED_JOBS:
                raise QueueCapacityError('CSV pipeline queue is full')
            job_id, identifier = str(uuid4()), str(uuid4())
            stamp = _utc_text(datetime.now(timezone.utc))
            connection.execute(
                'INSERT INTO jobs(id,kind,request_fingerprint,idempotency_key,source_digest,status,stage,attempt,'
                'lease_generation,dataset_id,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                (job_id, 'monitoring', fingerprint, idempotency_key, source['source_digest'], 'queued', 'monitoring',
                 0, 0, source['dataset_id'], stamp, stamp),
            )
            connection.execute('INSERT INTO monitoring_requests VALUES (?,?,?,?,?,?,?,?)',
                (identifier, job_id, preparation, prediction, reference, ref_digest, target_digest, fingerprint))
            connection.commit()
        return {'job_id': job_id, 'monitoring_id': identifier, 'status': 'queued'}

    def get_monitoring_request(self, identifier: UUID | str) -> dict[str, object] | None:
        self._require_initialized()
        normalized = str(UUID(str(identifier)))
        with self.connection() as connection:
            row = connection.execute(
                'SELECT m.*,j.status,j.reason,j.attempt FROM monitoring_requests m JOIN jobs j ON j.id=m.job_id '
                'WHERE m.id=? OR m.job_id=?', (normalized, normalized),
            ).fetchone()
        return None if row is None else dict(row)

    def publish_monitoring(self, lease: ExecutionLease) -> dict[str, object]:
        request = self.get_monitoring_request(lease.job_id)
        if request is None:
            raise RepositoryError('monitoring request is unavailable')
        return self.create_monitoring_report(
            report_id=request['id'], target_preparation_id=request['preparation_id'],
            reference_id=request['reference_id'], target_prediction_run_id=request['prediction_run_id'],
            _lease=lease, _reference_missing=request['reference_digest'] is None,
        )

    def register_monitoring_reference(self, *, reference_id: UUID | str,
                                      preparation_id: UUID | str,
                                      vocabularies: dict[str, list[str]], approval_ref: str,
                                      prediction_run_id: UUID | str | None = None) -> dict[str, object]:
        """Explicitly approve and freeze a sufficient, clean, completed baseline."""
        self._require_initialized()
        from fraudlens.csv_pipeline.monitoring import build_reference_profile, canonical_json

        identifier, preparation = str(UUID(str(reference_id))), str(UUID(str(preparation_id)))
        prediction = None if prediction_run_id is None else str(UUID(str(prediction_run_id)))
        if not isinstance(approval_ref, str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}', approval_ref):
            raise ValueError('explicit operator approval receipt is required')
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute('SELECT 1 FROM monitoring_references WHERE id=?', (identifier,)).fetchone():
                raise RepositoryError('monitoring reference identity is immutable')
            source = self._monitoring_source(connection, preparation, prediction)
            if source['status'] != 'complete' or source['rejected_count'] or len(source['rows']) < 1000:
                raise RepositoryError('reference requires a completed clean source with 1000 eligible records')
            profile = build_reference_profile(
                source['rows'], versions=source['versions'], vocabularies=vocabularies,
                source_digest=source['source_digest'], source_count=source['source_count'], rejected_count=0,
            )
            blob = self.blob_store.put(canonical_json(profile).encode('ascii'))
            connection.execute(
                'INSERT INTO monitoring_references '
                '(id,preparation_id,prediction_run_id,approval_ref,profile_digest,blob_digest,created_at_utc) '
                'VALUES (?,?,?,?,?,?,?)',
                (identifier, preparation, prediction, approval_ref, profile['profile_digest'], blob.digest, now),
            )
            connection.commit()
        return self.get_monitoring_reference(identifier)

    def get_monitoring_reference(self, reference_id: UUID | str) -> dict[str, object] | None:
        self._require_initialized()
        from fraudlens.csv_pipeline.monitoring import document_digest

        with self.connection() as connection:
            row = connection.execute('SELECT * FROM monitoring_references WHERE id=?',
                                     (str(UUID(str(reference_id))),)).fetchone()
        if row is None:
            return None
        profile = json.loads(self.blob_store.read(row['blob_digest']))
        digest = document_digest({key: value for key, value in profile.items() if key != 'profile_digest'})
        if digest != row['profile_digest'] or profile['profile_digest'] != digest:
            raise RepositoryError('monitoring profile semantic integrity failed')
        return {**dict(row), 'profile': profile}

    def create_monitoring_report(self, *, report_id: UUID | str,
                                 target_preparation_id: UUID | str,
                                 reference_id: UUID | str | None,
                                 target_prediction_run_id: UUID | str | None = None,
                                 _lease: ExecutionLease | None = None,
                                 _reference_missing: bool = False) -> dict[str, object]:
        """Publish a complete immutable aggregate report against an explicit baseline."""
        self._require_initialized()
        from fraudlens.csv_pipeline.monitoring import canonical_json, compare_reference

        identifier = str(UUID(str(report_id)))
        preparation = str(UUID(str(target_preparation_id)))
        prediction = None if target_prediction_run_id is None else str(UUID(str(target_prediction_run_id)))
        requested = None if reference_id is None else str(UUID(str(reference_id)))
        reference = None if requested is None or _reference_missing else self.get_monitoring_reference(requested)
        now = _utc_text(datetime.now(timezone.utc))
        with self.connection() as connection:
            # WAL read snapshot leaves supervisor heartbeat writes available.
            connection.execute('BEGIN')
            if _lease is not None:
                self._check_fence(connection, _lease, datetime.now(timezone.utc))
            if connection.execute('SELECT 1 FROM monitoring_reports WHERE id=?', (identifier,)).fetchone():
                raise RepositoryError('monitoring report identity is immutable')
            source = self._monitoring_source(connection, preparation, prediction)
            if _lease is not None:
                snapshot = connection.execute('SELECT * FROM monitoring_requests WHERE job_id=?',
                                              (str(_lease.job_id),)).fetchone()
                current_ref = None if reference is None else reference['profile_digest']
                if (snapshot is None or snapshot['id'] != identifier or snapshot['target_digest'] != source['source_digest']
                        or snapshot['reference_digest'] != current_ref):
                    raise RepositoryError('monitoring source snapshot changed')
        report = compare_reference(
            None if reference is None else reference['profile'], source['rows'],
            versions=source['versions'], source_digest=source['source_digest'],
            source_count=source['source_count'], rejected_count=source['rejected_count'],
        )
        blob = self.blob_store.put(canonical_json(report).encode('ascii'))
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            if _lease is not None:
                self._check_fence(connection, _lease, datetime.now(timezone.utc))
            connection.execute(
                'INSERT INTO monitoring_reports '
                '(id,reference_id,requested_reference_id,preparation_id,prediction_run_id,status,reason,'
                'semantic_digest,blob_digest,created_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?)',
                (identifier, None if reference is None else requested, requested, preparation, prediction,
                 report['status'], report['reason'], report['semantic_digest'], blob.digest, now),
            )
            if _lease is not None:
                self._check_fence(connection, _lease, datetime.now(timezone.utc))
                connection.execute("UPDATE jobs SET status='succeeded',reason=NULL,updated_at_utc=? WHERE id=?",
                                   (_utc_text(datetime.now(timezone.utc)), str(_lease.job_id)))
                connection.execute('DELETE FROM execution_lease WHERE job_id=? AND generation=?',
                                   (str(_lease.job_id), _lease.generation))
            connection.commit()
        return self.get_monitoring_report(identifier)

    def get_monitoring_report(self, report_id: UUID | str) -> dict[str, object] | None:
        self._require_initialized()
        from fraudlens.csv_pipeline.monitoring import document_digest

        with self.connection() as connection:
            row = connection.execute('SELECT * FROM monitoring_reports WHERE id=?',
                                     (str(UUID(str(report_id))),)).fetchone()
        if row is None:
            return None
        report = json.loads(self.blob_store.read(row['blob_digest']))
        digest = document_digest({key: value for key, value in report.items() if key != 'semantic_digest'})
        if digest != row['semantic_digest'] or report['semantic_digest'] != digest:
            raise RepositoryError('monitoring report semantic integrity failed')
        return {**dict(row), 'report': report}

    def get_prediction_semantic_snapshot(
        self, prediction_run_id: UUID | str
    ) -> dict[str, object] | None:
        try:
            normalized = str(UUID(str(prediction_run_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            row = connection.execute(
                "SELECT semantic_digest,semantic_json,predictions_blob_digest FROM prediction_runs "
                "WHERE id=? AND status='succeeded' AND semantic_digest IS NOT NULL",
                (normalized,),
            ).fetchone()
        return None if row is None else dict(row)

    def get_prediction_lineage(self, prediction_run_id: UUID | str) -> dict[str, object] | None:
        """Return path-free immutable lineage references for a completed prediction."""
        try:
            normalized = str(UUID(str(prediction_run_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            run = connection.execute(
                'SELECT p.id AS prediction_run_id,p.release_id,p.model_id,p.model_sha256,'
                'p.manifest_sha256,p.feature_digest,p.status,p.semantic_digest,'
                'p.predictions_blob_digest,p.created_at_utc,r.status AS release_status,'
                'r.created_at_utc AS release_created_at_utc,m.feature_version,'
                'm.code_digest,m.environment_digest,pr.synthetic AS synthetic_data,'
                'a.artifact_kind,a.artifact_sha256,'
                'a.manifest_sha256 AS artifact_manifest_sha256,a.blob_digest,'
                'a.manifest_blob_digest,a.parent_artifact_id,a.metadata_json '
                'FROM prediction_runs p JOIN model_releases r ON r.release_id=p.release_id '
                'JOIN registered_models m ON m.model_id=p.model_id '
                'JOIN preparation_runs pr ON pr.id=p.preparation_id '
                'LEFT JOIN artifact_versions a ON a.artifact_id=p.model_id '
                "WHERE p.id=? AND p.status='succeeded' AND p.semantic_digest IS NOT NULL",
                (normalized,),
            ).fetchone()
            if run is None:
                return None
            calibrators = connection.execute(
                'SELECT artifact_id,artifact_kind,artifact_sha256,manifest_sha256,'
                'blob_digest,manifest_blob_digest,parent_artifact_id,created_at_utc '
                'FROM artifact_versions WHERE parent_artifact_id=? ORDER BY artifact_id',
                (run['model_id'],),
            ).fetchall()
            activations = connection.execute(
                'SELECT revision,prior_release_id,active_release_id,operation,created_at_utc '
                'FROM activation_history WHERE active_release_id=? OR prior_release_id=? '
                'ORDER BY revision',
                (run['release_id'], run['release_id']),
            ).fetchall()
        return {
            'run': dict(run),
            'calibrators': [dict(row) for row in calibrators],
            'activation_history': [dict(row) for row in activations],
        }

    def get_active_release(self) -> dict[str, object] | None:
        with self.connection() as connection:
            row = connection.execute(
                'SELECT a.revision,a.updated_at_utc,r.release_id,r.status,r.created_at_utc,'
                'm.model_id,m.model_sha256,m.manifest_sha256,m.model_blob_digest,'
                'm.manifest_blob_digest,m.artifact_key,m.source_sha256,m.protocol_sha256,'
                'm.feature_version,m.feature_order_json,m.threshold,m.runtime_json,'
                'r.calibration_artifact_id '
                'FROM active_csv_release a JOIN model_releases r ON r.release_id=a.release_id '
                'JOIN registered_models m ON m.model_id=r.model_id WHERE a.singleton=1'
            ).fetchone()
        return None if row is None else dict(row)

    def submit_prediction(self, preparation_id: UUID | str, *, release_id: str,
                          idempotency_key: str) -> dict[str, str]:
        normalized = str(UUID(str(preparation_id)))
        IdempotencyRequest(idempotency_key=idempotency_key, request_fingerprint='0'*64)
        now = _utc_text(datetime.now(timezone.utc))
        job_id, prediction_id = uuid4(), uuid4()
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            prep = connection.execute('SELECT * FROM preparation_runs WHERE id=?', (normalized,)).fetchone()
            if prep is None:
                connection.rollback()
                raise KeyError('not_found')
            if (prep['status'] != 'complete' or not prep['scoring_eligible'] or prep['rejected_count'] != 0
                    or prep['accepted_count'] <= 0):
                connection.rollback()
                raise ValueError('preparation_ineligible')
            release = connection.execute("SELECT * FROM model_releases WHERE release_id=? AND status='verified'",
                                         (release_id,)).fetchone()
            if release is None:
                connection.rollback()
                raise KeyError('release_not_found')
            model = connection.execute('SELECT * FROM registered_models WHERE model_id=?',
                                        (release['model_id'],)).fetchone()
            if connection.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0] >= MAX_QUEUED_JOBS:
                connection.rollback()
                raise QueueCapacityError('CSV pipeline queue is full')
            calibration_artifact_id = release['calibration_artifact_id']
            fingerprint = hashlib.sha256(
                f"{normalized}|{prep['feature_digest']}|{release_id}|{model['model_sha256']}|"
                f"{calibration_artifact_id or ''}".encode()
            ).hexdigest()
            old = connection.execute('SELECT * FROM prediction_runs WHERE preparation_id=? AND idempotency_key=?',
                                     (normalized, idempotency_key)).fetchone()
            if old:
                if old['request_fingerprint'] != fingerprint:
                    connection.rollback()
                    raise IdempotencyConflict('prediction key conflicts')
                connection.rollback()
                return {'job_id': old['job_id'], 'run_id': old['preparation_id'],
                        'prediction_run_id': old['id'], 'status': old['status']}
            source = connection.execute('SELECT source_digest FROM datasets WHERE id=?',
                                        (prep['dataset_id'],)).fetchone()[0]
            connection.execute('INSERT INTO jobs '
                '(id,kind,request_fingerprint,idempotency_key,source_digest,status,stage,attempt,lease_generation,'
                'dataset_id,created_at_utc,updated_at_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                (str(job_id), 'prediction', fingerprint, idempotency_key, source, 'queued', 'prediction',
                 0, 0, prep['dataset_id'], now, now))
            connection.execute('INSERT INTO prediction_runs '
                '(id,job_id,preparation_id,release_id,model_id,model_sha256,manifest_sha256,feature_digest,'
                'request_fingerprint,idempotency_key,status,created_at_utc,updated_at_utc,calibration_artifact_id) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (str(prediction_id), str(job_id), normalized, release_id, model['model_id'], model['model_sha256'],
                 model['manifest_sha256'], prep['feature_digest'], fingerprint, idempotency_key,
                 'queued', now, now, calibration_artifact_id))
            connection.commit()
        return {'job_id': str(job_id), 'run_id': normalized,
                'prediction_run_id': str(prediction_id), 'status': 'queued'}

    def get_prediction_request(self, prediction_run_id: UUID | str) -> dict[str, object] | None:
        try:
            normalized = str(UUID(str(prediction_run_id)))
        except (ValueError, TypeError, AttributeError):
            return None
        with self.connection() as connection:
            row = connection.execute('SELECT p.*,j.status AS job_status,d.source_digest,pr.config_digest,'
                '(SELECT feature_version FROM feature_records WHERE preparation_id=pr.id LIMIT 1) AS feature_version,'
                'm.code_digest,m.environment_digest FROM prediction_runs p '
                'JOIN jobs j ON j.id=p.job_id JOIN preparation_runs pr ON pr.id=p.preparation_id '
                'JOIN datasets d ON d.id=pr.dataset_id JOIN registered_models m ON m.model_id=p.model_id '
                'WHERE p.id=? OR p.job_id=?',
                (normalized, normalized)).fetchone()
        return None if row is None else dict(row)

    def list_predictions(self, prediction_run_id: UUID | str, *, offset: int = 0,
                         limit: int = 100) -> dict[str, object]:
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError('offset must be a nonnegative integer')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError('limit must be between 1 and 500')
        normalized = str(UUID(str(prediction_run_id)))
        with self.connection() as connection:
            run = connection.execute('SELECT * FROM prediction_runs WHERE id=?', (normalized,)).fetchone()
            if run is None:
                raise KeyError('not_found')
            if run['status'] != 'succeeded':
                raise RuntimeError('prediction publication is not complete')
            total = run['prediction_count']
            rows = connection.execute('SELECT * FROM predictions WHERE prediction_run_id=? '
                'ORDER BY occurred_at_utc,record_number LIMIT ? OFFSET ?',
                (normalized, limit, offset)).fetchall()
        return {'items': [dict(row) for row in rows], 'total': total, 'offset': offset, 'limit': limit}

    def publish_predictions(self, lease: ExecutionLease, predictions: Sequence[object], *,
                            now_utc: datetime | None = None) -> None:
        from fraudlens.csv_pipeline.inference import Prediction
        now = _utc_datetime(now_utc)
        timestamp = _utc_text(now)
        run_id = str(lease.job_id)
        with self.connection() as connection:
            row = connection.execute('SELECT id FROM prediction_runs WHERE job_id=?', (run_id,)).fetchone()
            if row is None:
                raise RepositoryError('prediction run unavailable')
            prediction_run_id = row['id']
        payload = json.dumps([{'event_id': item.event_id, 'record_number': item.record_number,
            'occurred_at_utc': _utc_text(item.occurred_at_utc), 'raw_score': item.raw_score,
            'calibrated_score': item.calibrated_score, 'calibration_status': item.calibration_status.value,
            'calibration_id': item.calibration_id,
            'raw_threshold': item.raw_threshold, 'review_status': item.review_status,
            'transaction_id': item.transaction_id, 'dataset_sha256': item.dataset_sha256,
            'model_id': item.model_id, 'model_sha256': item.model_sha256,
            'manifest_sha256': item.manifest_sha256, 'release_id': item.release_id}
            for item in predictions], sort_keys=True, separators=(',', ':')).encode()
        blob_digest = self.blob_store.put(payload).digest
        with self.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            self._check_fence(connection, lease, now)
            run = connection.execute("SELECT * FROM prediction_runs WHERE id=? AND status='running'",
                                     (prediction_run_id,)).fetchone()
            if run is None:
                raise StaleLeaseError('prediction run is not running')
            prep = connection.execute('SELECT p.*,d.source_digest FROM preparation_runs p '
                'JOIN datasets d ON d.id=p.dataset_id WHERE p.id=?', (run['preparation_id'],)).fetchone()
            scoreable = {item['event_id']: item['record_number'] for item in connection.execute(
                'SELECT event_id,record_number FROM feature_records WHERE preparation_id=? AND is_scoreable=1',
                (run['preparation_id'],)).fetchall()}
            if len(predictions) != len(scoreable) or any(
                not isinstance(item, Prediction) or item.event_id not in scoreable
                or scoreable[item.event_id] != item.record_number
                or item.dataset_sha256 != prep['source_digest'] or item.model_id != run['model_id']
                or item.model_sha256 != run['model_sha256'] or item.manifest_sha256 != run['manifest_sha256']
                or item.release_id != run['release_id'] for item in predictions):
                raise RepositoryError('prediction rows do not match the frozen feature/model snapshot')
            if any(item.calibration_id != run['calibration_artifact_id'] for item in predictions):
                raise RepositoryError('prediction calibrator differs from the frozen release snapshot')
            from fraudlens.csv_pipeline.lineage import semantic_digest

            registered = connection.execute(
                'SELECT code_digest,environment_digest FROM registered_models WHERE model_id=?',
                (run['model_id'],),
            ).fetchone()
            semantic_document = {
                'manifest_schema_version': 'csv-prediction-semantic-v1',
                'input_digest': prep['source_digest'],
                'configuration_digest': prep['config_digest'],
                'feature_digest': run['feature_digest'],
                'model_version': run['model_id'],
                'model_digest': run['model_sha256'],
                'manifest_digest': run['manifest_sha256'],
                'release_id': run['release_id'],
                'calibration_artifact_id': run['calibration_artifact_id'],
                'code_digest': registered['code_digest'],
                'environment_digest': registered['environment_digest'],
                'records': [
                    {
                        'event_id': item.event_id,
                        'record_number': item.record_number,
                        'occurred_at_utc': _utc_text(item.occurred_at_utc),
                        'raw_score': format(float(item.raw_score), '.17g'),
                        'calibrated_score': (
                            None if item.calibrated_score is None
                            else format(float(item.calibrated_score), '.17g')
                        ),
                        'calibration_status': item.calibration_status.value,
                        'calibration_id': item.calibration_id,
                        'raw_threshold': format(float(item.raw_threshold), '.17g'),
                        'review_status': item.review_status,
                    }
                    for item in sorted(predictions, key=lambda value: (value.record_number, value.event_id))
                ],
            }
            semantic_json = json.dumps(
                semantic_document, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                allow_nan=False,
            )
            semantic_hash = semantic_digest(semantic_document)
            for item in predictions:
                connection.execute('INSERT INTO predictions '
                    '(prediction_id,prediction_run_id,event_id,record_number,occurred_at_utc,transaction_id,'
                    'raw_score,calibrated_score,calibration_status,raw_threshold,review_status,calibration_id) '
                    'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                    (str(uuid4()), prediction_run_id, item.event_id, item.record_number,
                     _utc_text(item.occurred_at_utc), item.transaction_id, item.raw_score,
                     item.calibrated_score, item.calibration_status.value, item.raw_threshold, item.review_status,
                     item.calibration_id))
            connection.execute("UPDATE prediction_runs SET status='succeeded',prediction_count=?,"
                "predictions_blob_digest=?,semantic_digest=?,semantic_json=?,updated_at_utc=? WHERE id=?",
                (len(predictions), blob_digest, semantic_hash, semantic_json, timestamp, prediction_run_id))
            connection.execute("UPDATE jobs SET status='succeeded',updated_at_utc=? WHERE id=? AND lease_generation=?",
                               (timestamp, run_id, lease.generation))
            connection.execute('DELETE FROM execution_lease WHERE singleton=1 AND job_id=? AND generation=?',
                               (run_id, lease.generation))
            connection.commit()

    def list_row_outcomes(
        self,
        dataset_id: UUID | str,
        *,
        outcome: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> RowOutcomePage:
        self._require_initialized()
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError('offset must be a nonnegative integer')
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError('limit must be an integer from 1 through 500')
        if outcome is not None and outcome not in {'accepted', 'rejected', 'duplicate'}:
            raise ValueError('outcome is not a supported value')
        normalized = str(UUID(str(dataset_id)))
        clause = '' if outcome is None else ' AND outcome=?'
        parameters = (normalized,) if outcome is None else (normalized, outcome)
        with self.connection() as connection:
            total = connection.execute(
                'SELECT count(*) FROM row_outcomes WHERE dataset_id=?' + clause, parameters
            ).fetchone()[0]
            rows = connection.execute(
                'SELECT * FROM row_outcomes WHERE dataset_id=?' + clause +
                ' ORDER BY record_number LIMIT ? OFFSET ?', parameters + (limit, offset),
            ).fetchall()
        items = tuple(
            RowOutcomeContract(
                dataset_id=row['dataset_id'],
                record_number=row['record_number'],
                event_id=row['event_id'],
                outcome=row['outcome'],
                primary_reason=row['primary_reason'],
            )
            for row in rows
        )
        return RowOutcomePage(items, total, offset, limit)

    def _find_idempotency(self, kind: JobKind, key: str) -> sqlite3.Row | None:
        with self.connection() as connection:
            return connection.execute(
                'SELECT * FROM jobs WHERE kind=? AND idempotency_key=?', (kind.value, key)
            ).fetchone()

    def _queued_or_running_count(self) -> int:
        with self.connection() as connection:
            return connection.execute(
                "SELECT count(*) FROM jobs WHERE status IN ('queued', 'running')"
            ).fetchone()[0]

    def _check_fence(
        self,
        connection: sqlite3.Connection,
        lease: ExecutionLease,
        now: datetime,
    ) -> None:
        row = connection.execute(
            'SELECT l.lease_until_utc, j.status, j.lease_generation '
            'FROM execution_lease AS l JOIN jobs AS j ON j.id=l.job_id '
            'WHERE l.singleton=1 AND l.job_id=? AND l.generation=?',
            (str(lease.job_id), lease.generation),
        ).fetchone()
        if (
            row is None
            or row['status'] != JobStatus.RUNNING.value
            or row['lease_generation'] != lease.generation
            or _parse_utc_text(row['lease_until_utc']) <= now
        ):
            raise StaleLeaseError('execution lease is expired or superseded')

    def _require_initialized(self) -> None:
        if not self._initialized:
            raise RuntimeError('CSV pipeline repository has not been initialized')


def _safe_evaluation_json(report: dict[str, object]) -> str:
    """Serialize only the fixed aggregate report shape; never persist row data."""
    allowed = {
        'report_type', 'protocol_id', 'authorization_ref', 'support', 'metrics',
        'eligible_count', 'positive_count', 'negative_count', 'prevalence',
        'raw_threshold', 'classification_policy', 'raw', 'calibrated',
        'brier', 'log_loss', 'average_precision', 'average_precision_undefined_reason',
        'roc_auc', 'roc_auc_undefined_reason', 'precision', 'precision_undefined_reason',
        'recall', 'recall_undefined_reason', 'f1', 'f1_undefined_reason',
        'confusion', 'true_positive', 'false_positive', 'true_negative', 'false_negative',
        'decision_threshold', 'decision_source', 'reliability_bins', 'bin_index',
        'lower_inclusive', 'upper_exclusive', 'count', 'mean_predicted',
        'observed_positive_rate', 'base_hashes_before', 'base_hashes_after',
        'candidate', 'eligible', 'reasons', 'automatic_promotion',
        'activation_required', 'labels_included', 'membership_ids_included',
        'calibrator_fit', 'integrity_verified', 'isolation_verified', 'converged', 'a',
        'raw_brier', 'calibrated_brier', 'raw_log_loss', 'calibrated_log_loss',
    }
    if not isinstance(report, dict):
        raise ValueError('evaluation report must be an aggregate object')
    def validate(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key not in allowed:
                    raise ValueError('evaluation report contains an unapproved field')
                validate(item)
        elif isinstance(value, list):
            for item in value:
                validate(item)
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError('evaluation report contains a nonfinite value')
        elif isinstance(value, (str, int, float, bool)) or value is None:
            if isinstance(value, str) and len(value) > 256:
                raise ValueError('evaluation report string field is too long')
        else:
            raise ValueError('evaluation report contains an unsupported value')
    validate(report)
    return json.dumps(report, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _utc_datetime(value: datetime | None) -> datetime:
    current = datetime.now(timezone.utc) if value is None else value
    if current.tzinfo is None or current.utcoffset() != timedelta(0):
        raise ValueError('timestamp must be timezone-aware UTC')
    return current.astimezone(timezone.utc)


def _utc_text(value: datetime) -> str:
    return value.isoformat(timespec='microseconds').replace('+00:00', 'Z')


def _parse_utc_text(value: str) -> datetime:
    if not value.endswith('Z'):
        raise ValueError('stored timestamp is not UTC')
    return datetime.fromisoformat(value[:-1] + '+00:00').astimezone(timezone.utc)


def _job_contract(row: sqlite3.Row) -> JobContract:
    return JobContract(
        id=row['id'],
        kind=row['kind'],
        status=row['status'],
        created_at_utc=row['created_at_utc'],
        attempt=row['attempt'],
        lease_generation=row['lease_generation'],
    )
