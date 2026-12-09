"""Dedicated SQLite metadata and fenced quality publication repository."""

from __future__ import annotations

import hashlib
import json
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
            for migration in sorted(_MIGRATIONS.glob('V*__*.sql')):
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
