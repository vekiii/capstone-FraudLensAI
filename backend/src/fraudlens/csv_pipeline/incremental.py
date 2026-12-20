"""Durable collection-scoped reconciliation around the existing quality pipeline."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal, Sequence
from uuid import UUID, uuid4

from fraudlens.csv_pipeline.contracts import (
    MAX_ATTEMPTS,
    MAX_INCREMENTAL_TOTAL_SOURCE_BYTES,
    IdempotencyRequest,
    IncrementalRunReport,
    IncrementalSourceManifest,
)
from fraudlens.csv_pipeline.ingestion import FileFailure, parse_csv
from fraudlens.csv_pipeline.quality import CanonicalRecord, QualityReport, RowResult, assess_records
from fraudlens.csv_pipeline.repository import (
    CsvPipelineRepository,
    IdempotencyConflict,
    QueueCapacityError,
)


class IncrementalIngestionError(ValueError):
    """Safe operator-facing incremental failure; message contains no source data."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class RecordClassification:
    disposition: Literal[
        'new', 'duplicate_prior', 'conflict_prior', 'duplicate_within_file', 'quality_rejected',
    ]
    event_id: str | None
    canonical_fingerprint: str | None
    insert_registry: bool


def classify_quality_row(
    result: RowResult,
    record: CanonicalRecord | None,
    existing_fingerprint: str | None,
) -> RecordClassification:
    """Map unchanged Feature 008 outcomes into collection-level dispositions."""
    if result.outcome == 'rejected':
        return RecordClassification('quality_rejected', None, None, False)
    if result.outcome == 'duplicate':
        return RecordClassification(
            'duplicate_within_file', result.event_id,
            record.canonical_sha256 if record is not None else existing_fingerprint, False,
        )
    if result.outcome != 'accepted' or record is None or result.event_id != record.event_id:
        raise IncrementalIngestionError('QUALITY_ROW_MISMATCH')
    fingerprint = record.canonical_sha256
    if existing_fingerprint is None:
        return RecordClassification('new', result.event_id, fingerprint, True)
    if existing_fingerprint == fingerprint:
        return RecordClassification('duplicate_prior', result.event_id, fingerprint, False)
    return RecordClassification('conflict_prior', result.event_id, fingerprint, False)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode('ascii')


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _policy_digest(schema: str, normalization: str, dedupe: str) -> str:
    return _digest({'schema': schema, 'normalization': normalization, 'dedupe': dedupe})


class IncrementalIngestionService:
    """Repository-backed runs; file quality remains owned by Feature 008."""

    def __init__(self, repository: CsvPipelineRepository) -> None:
        self.repository = repository

    def create_collection(self, collection_id: UUID | None = None) -> UUID:
        identifier = collection_id or uuid4()
        now = _now()
        policy = _policy_digest('csv-transactions-v1', 'csv-cleaning-v1', 'event-id-canonical-v1')
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute(
                'INSERT INTO ingestion_collections(collection_id,active_generation_no,created_at_utc) '
                'VALUES (?,NULL,?)', (str(identifier), now),
            )
            connection.execute(
                'INSERT INTO collection_generations(collection_id,generation_no,status,policy_digest,'
                'last_committed_sequence,rebuild_of_generation_no,created_at_utc) '
                "VALUES (?,1,'active',?,0,NULL,?)", (str(identifier), policy, now),
            )
            connection.execute(
                'UPDATE ingestion_collections SET active_generation_no=1 WHERE collection_id=?',
                (str(identifier),),
            )
            connection.commit()
        return identifier

    def submit_manifest(
        self,
        manifest: IncrementalSourceManifest,
        source_bytes: Sequence[bytes],
    ) -> UUID:
        """Preflight and freeze local bytes, then atomically admit a logical run."""
        if manifest.collection_id is None:
            raise IncrementalIngestionError('COLLECTION_REQUIRED')
        if len(source_bytes) != len(manifest.sources):
            raise IncrementalIngestionError('SOURCE_COUNT_MISMATCH')
        if len(source_bytes) > 100:
            raise IncrementalIngestionError('MANIFEST_TOO_LARGE')

        blobs = []
        identities: dict[str, str] = {}
        total_bytes = 0
        for entry, data in zip(manifest.sources, source_bytes, strict=True):
            total_bytes += len(data)
            if total_bytes > MAX_INCREMENTAL_TOTAL_SOURCE_BYTES:
                raise IncrementalIngestionError('MANIFEST_BYTES_LIMIT')
            try:
                parsed = parse_csv(data)
            except (FileFailure, TypeError):
                raise IncrementalIngestionError('INVALID_SOURCE') from None
            if entry.source.blob_sha256 is not None and parsed.source_sha256 != entry.source.blob_sha256:
                raise IncrementalIngestionError('SOURCE_DIGEST_MISMATCH')
            previous = identities.get(entry.source_identity)
            if previous is not None and previous != parsed.source_sha256:
                raise IncrementalIngestionError('SOURCE_ID_CONFLICT')
            identities[entry.source_identity] = parsed.source_sha256
            blobs.append(self.repository.blob_store.put(data))

        collection_id = str(manifest.collection_id)
        canonical_sources = [
            {'ordinal': ordinal, 'source_identity': entry.source_identity,
             'source_sha256': blob.digest}
            for ordinal, (entry, blob) in enumerate(zip(manifest.sources, blobs, strict=True), start=1)
        ]
        manifest_value = {
            'contract_version': manifest.contract_version,
            'collection_id': collection_id,
            'mode': manifest.mode,
            'schema_version': manifest.schema_version,
            'normalization_version': manifest.normalization_version,
            'dedupe_policy_version': manifest.dedupe_policy_version,
            'replay_of_run_id': None if manifest.replay_of_run_id is None else str(manifest.replay_of_run_id),
            'sources': canonical_sources,
        }
        manifest_digest = _digest(manifest_value)
        request_value = {
            'collection_id': collection_id,
            'manifest_sha256': manifest_digest,
            'mode': manifest.mode,
            'replay_of_run_id': manifest_value['replay_of_run_id'],
        }
        request_digest = _digest(request_value)
        IdempotencyRequest(idempotency_key=manifest.idempotency_key,
                           request_fingerprint=request_digest)
        run_id = str(uuid4())
        now = _now()
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            prior = connection.execute(
                'SELECT run_id,request_digest FROM ingestion_runs '
                'WHERE collection_id=? AND idempotency_key=?',
                (collection_id, manifest.idempotency_key),
            ).fetchone()
            if prior is not None:
                connection.rollback()
                if prior['request_digest'] != request_digest:
                    raise IdempotencyConflict('idempotency key is bound to different content')
                return UUID(prior['run_id'])

            collection = connection.execute(
                'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?',
                (collection_id,),
            ).fetchone()
            if collection is None:
                connection.rollback()
                raise IncrementalIngestionError('COLLECTION_NOT_FOUND')
            active = connection.execute(
                "SELECT run_id FROM ingestion_runs WHERE collection_id=? AND status IN "
                "('queued','running','failed_retryable','blocked') LIMIT 1", (collection_id,),
            ).fetchone()
            if active is not None:
                connection.rollback()
                raise IncrementalIngestionError('COLLECTION_BUSY')

            if manifest.mode == 'append':
                generation_no = int(collection['active_generation_no'])
            else:
                generation_no = int(connection.execute(
                    'SELECT coalesce(max(generation_no),0)+1 FROM collection_generations '
                    'WHERE collection_id=?', (collection_id,),
                ).fetchone()[0])
            generation = connection.execute(
                'SELECT policy_digest FROM collection_generations WHERE collection_id=? AND generation_no=?',
                (collection_id, generation_no if manifest.mode == 'append' else int(collection['active_generation_no'])),
            ).fetchone()
            expected_policy = _policy_digest(
                manifest.schema_version, manifest.normalization_version, manifest.dedupe_policy_version)
            if manifest.mode == 'append' and (generation is None or generation['policy_digest'] != expected_policy):
                connection.rollback()
                raise IncrementalIngestionError('POLICY_MISMATCH')

            if manifest.mode == 'rebuild':
                historical_sources = [
                    (row['source_identity'], row['source_sha256'])
                    for row in connection.execute(
                        'SELECT source_identity,source_sha256 FROM run_sources '
                        "WHERE collection_id=? AND generation_no=? AND status='committed' "
                        'ORDER BY generation_sequence',
                        (collection_id, int(collection['active_generation_no'])),
                    )
                ]
                requested_sources = [
                    (entry['source_identity'], entry['source_sha256']) for entry in canonical_sources
                ]
                if not historical_sources or requested_sources != historical_sources:
                    connection.rollback()
                    raise IncrementalIngestionError('REBUILD_SOURCE_SET_MISMATCH')
            elif manifest.mode == 'verify_replay':
                original = connection.execute(
                    'SELECT r.collection_id,r.mode,r.status,r.manifest_json,g.result_digest '
                    'FROM ingestion_runs r JOIN collection_generations g '
                    'ON g.collection_id=r.collection_id AND g.generation_no=r.generation_no '
                    'WHERE r.run_id=?', (manifest_value['replay_of_run_id'],),
                ).fetchone()
                if (original is None or original['collection_id'] != collection_id
                        or original['mode'] == 'verify_replay'
                        or original['status'] not in {'succeeded', 'succeeded_with_conflicts'}
                        or original['result_digest'] is None):
                    connection.rollback()
                    raise IncrementalIngestionError('REPLAY_RUN_UNAVAILABLE')
                original_manifest = json.loads(original['manifest_json'])
                if (original_manifest.get('sources') != canonical_sources
                        or original_manifest.get('schema_version') != manifest.schema_version
                        or original_manifest.get('normalization_version') != manifest.normalization_version
                        or original_manifest.get('dedupe_policy_version') != manifest.dedupe_policy_version):
                    connection.rollback()
                    raise IncrementalIngestionError('REPLAY_INPUT_MISMATCH')

            target_generation = generation_no
            if manifest.mode != 'append':
                connection.execute(
                    'INSERT INTO collection_generations(collection_id,generation_no,status,policy_digest,'
                    'last_committed_sequence,rebuild_of_generation_no,created_at_utc) '
                    "VALUES (?,?,'building',?,0,?,?)",
                    (collection_id, target_generation, expected_policy,
                     int(collection['active_generation_no']), now),
                )

            # A producer identity cannot be rebound to different bytes in one generation.
            for entry, blob in zip(manifest.sources, blobs, strict=True):
                prior_identity = connection.execute(
                    'SELECT source_sha256 FROM run_sources WHERE collection_id=? AND generation_no=? '
                    'AND source_identity=? ORDER BY generation_sequence LIMIT 1',
                    (collection_id, target_generation, entry.source_identity),
                ).fetchone()
                if prior_identity is not None and prior_identity['source_sha256'] != blob.digest:
                    connection.rollback()
                    raise IncrementalIngestionError('SOURCE_ID_CONFLICT')

            for blob in blobs:
                connection.execute(
                    'INSERT INTO source_blobs(digest,size_bytes,relative_path,created_at_utc) '
                    'VALUES (?,?,?,?) ON CONFLICT(digest) DO NOTHING',
                    (blob.digest, blob.size_bytes, blob.relative_path, now),
                )
            sequence = int(connection.execute(
                'SELECT coalesce(max(generation_sequence),0)+1 FROM run_sources '
                'WHERE collection_id=? AND generation_no=?', (collection_id, target_generation),
            ).fetchone()[0])
            connection.execute(
                'INSERT INTO ingestion_runs(run_id,collection_id,generation_no,mode,idempotency_key,'
                'request_digest,manifest_digest,manifest_json,replay_of_run_id,status,created_at_utc,updated_at_utc) '
                "VALUES (?,?,?,?,?,?,?,?,?,'queued',?,?)",
                (run_id, collection_id, target_generation, manifest.mode, manifest.idempotency_key,
                 request_digest, manifest_digest, _canonical_json(manifest_value).decode('ascii'),
                 manifest_value['replay_of_run_id'], now, now),
            )
            for ordinal, (entry, blob) in enumerate(zip(manifest.sources, blobs, strict=True), start=1):
                connection.execute(
                    'INSERT INTO run_sources(run_id,ordinal,collection_id,generation_no,generation_sequence,'
                    'source_identity,source_sha256,status) VALUES (?,?,?,?,?,?,?,\'pending\')',
                    (run_id, ordinal, collection_id, target_generation, sequence + ordinal - 1,
                     entry.source_identity, blob.digest),
                )
            connection.commit()
        return UUID(run_id)

    def advance_active_runs(self) -> None:
        """Reconcile completed quality jobs and queue the next source after restart."""
        with self.repository.connection() as connection:
            run_ids = [row[0] for row in connection.execute(
                "SELECT run_id FROM ingestion_runs WHERE status IN "
                "('queued','running','failed_retryable') ORDER BY created_at_utc,run_id")]
        for run_id in run_ids:
            self.advance_run(UUID(run_id))

    def advance_run(self, run_id: UUID | str) -> IncrementalRunReport:
        """Make one run restart progress without repeating committed source effects."""
        try:
            normalized = str(UUID(str(run_id)))
        except (ValueError, TypeError, AttributeError):
            raise IncrementalIngestionError('RUN_NOT_FOUND') from None
        for _ in range(102):
            with self.repository.connection() as connection:
                run = connection.execute('SELECT * FROM ingestion_runs WHERE run_id=?', (normalized,)).fetchone()
                if run is None:
                    raise IncrementalIngestionError('RUN_NOT_FOUND')
                if run['status'] in {'succeeded', 'succeeded_with_conflicts', 'failed_terminal', 'cancelled'}:
                    return self.get_report(normalized)
                generation = connection.execute(
                    'SELECT * FROM collection_generations WHERE collection_id=? AND generation_no=?',
                    (run['collection_id'], run['generation_no']),
                ).fetchone()
                checkpoint = int(generation['last_committed_sequence'])
                source = connection.execute(
                    'SELECT * FROM run_sources WHERE run_id=? AND generation_sequence=?',
                    (normalized, checkpoint + 1),
                ).fetchone()
            if source is None:
                return self._finish_run(normalized)

            with self.repository.connection() as connection:
                prior_bytes = connection.execute(
                    'SELECT run_id,ordinal FROM run_sources WHERE collection_id=? AND generation_no=? '
                    'AND source_sha256=? AND generation_sequence<? AND status=\'committed\' LIMIT 1',
                    (source['collection_id'], source['generation_no'], source['source_sha256'],
                     source['generation_sequence']),
                ).fetchone()
            if prior_bytes is not None:
                self._commit_duplicate_source(source)
                continue

            if source['quality_job_id'] is None:
                return self._ensure_quality_job(normalized, source)
            job = self.repository.get_job_details(source['quality_job_id'])
            if job is None:
                self._block_source(normalized, source['ordinal'], 'QUALITY_JOB_UNAVAILABLE')
                return self.get_report(normalized)
            if job['status'] in {'queued', 'running'}:
                self._set_run_status(normalized, 'running')
                return self.get_report(normalized)
            if job['status'] in {'failed', 'blocked'}:
                if int(job['attempt']) < MAX_ATTEMPTS:
                    retry_key = f"inc-{normalized}-{source['ordinal']}-retry-{job['attempt']}"
                    try:
                        self.repository.retry_job(job['id'], retry_key)
                    except (ValueError, KeyError, IdempotencyConflict):
                        self._block_source(normalized, source['ordinal'], 'QUALITY_RETRY_UNAVAILABLE')
                        return self.get_report(normalized)
                    self._set_source_queued(normalized, source['ordinal'])
                    self._set_run_status(normalized, 'running')
                    return self.get_report(normalized)
                self._block_source(normalized, source['ordinal'], 'QUALITY_ATTEMPTS_EXHAUSTED')
                return self.get_report(normalized)
            if job['status'] == 'succeeded':
                try:
                    quality = self._verify_quality(source, job)
                except IncrementalIngestionError as exc:
                    self._block_source(normalized, source['ordinal'], exc.code)
                    return self.get_report(normalized)
                self._reconcile_source(normalized, source, job, quality)
                continue
            self._block_source(normalized, source['ordinal'], 'QUALITY_JOB_STATE_INVALID')
            return self.get_report(normalized)
        self._block_run(normalized, 'RUN_ADVANCE_LIMIT')
        return self.get_report(normalized)

    def _ensure_quality_job(self, run_id: str, source: sqlite3.Row) -> IncrementalRunReport:
        data = self.repository.blob_store.read(source['source_sha256'])
        with self.repository.connection() as connection:
            existing = connection.execute(
                'SELECT j.id FROM jobs j JOIN datasets d ON d.id=j.dataset_id '
                "WHERE j.kind='quality' AND j.status='succeeded' AND j.source_digest=? "
                "AND d.schema_version='csv-transactions-v1' AND d.cleaning_version='csv-cleaning-v1' "
                'ORDER BY j.created_at_utc,j.id LIMIT 1',
                (source['source_sha256'],),
            ).fetchone()
        if existing is not None:
            job = self.repository.get_job(existing['id'])
            if job is None:
                raise IncrementalIngestionError('QUALITY_JOB_UNAVAILABLE')
        else:
            try:
                job = self.repository.submit_upload(
                    data, idempotency_key=f"incremental-{run_id}-{source['ordinal']}",
                    schema_version='csv-transactions-v1', cleaning_version='csv-cleaning-v1',
                )
            except QueueCapacityError:
                self._set_run_status(run_id, 'failed_retryable', 'QUEUE_CAPACITY')
                return self.get_report(run_id)
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute(
                'UPDATE run_sources SET quality_job_id=?,status=? WHERE run_id=? AND ordinal=? '
                'AND quality_job_id IS NULL',
                (str(job.id), 'queued' if job.status.value == 'queued' else 'running',
                 run_id, source['ordinal']),
            )
            connection.execute(
                "UPDATE ingestion_runs SET status='running',safe_error_code=NULL,updated_at_utc=? "
                'WHERE run_id=?', (_now(), run_id),
            )
            connection.commit()
        return self.get_report(run_id)

    def _verify_quality(self, source: sqlite3.Row, job: dict[str, object]) -> QualityReport:
        dataset_id = job.get('dataset_id')
        dataset = self.repository.get_dataset(dataset_id) if dataset_id else None
        if dataset is None or dataset['source_digest'] != source['source_sha256']:
            raise IncrementalIngestionError('QUALITY_DATASET_MISMATCH')
        try:
            data = self.repository.blob_store.read(source['source_sha256'])
            parsed = parse_csv(data)
        except (FileFailure, OSError):
            raise IncrementalIngestionError('SOURCE_UNAVAILABLE') from None
        quality = assess_records(parsed.records, parsed.source_sha256)
        canonical_bytes = json.dumps(
            [record.canonical_payload() for record in quality.accepted],
            sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        ).encode('utf-8')
        quality_payload = {
            'counts': quality.counts.model_dump(mode='json'),
            'rows': [row.__dict__ for row in quality.rows],
            'reason_counts': quality.reason_counts,
            'empty': quality.empty,
        }
        quality_bytes = json.dumps(
            quality_payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
        ).encode('utf-8')
        if (hashlib.sha256(canonical_bytes).hexdigest() != dataset['canonical_digest']
                or hashlib.sha256(quality_bytes).hexdigest() != dataset['quality_digest']
                or quality.counts.source_count != dataset['source_count']
                or quality.counts.accepted_count != dataset['accepted_count']
                or quality.counts.rejected_count != dataset['rejected_count']
                or quality.counts.duplicate_count != dataset['duplicate_count']):
            raise IncrementalIngestionError('QUALITY_DATASET_MISMATCH')
        return quality

    def _reconcile_source(
        self,
        run_id: str,
        source: sqlite3.Row,
        job: dict[str, object],
        quality: QualityReport,
    ) -> None:
        accepted = {row.record_number: row for row in quality.accepted}
        now = _now()
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = connection.execute('SELECT * FROM ingestion_runs WHERE run_id=?', (run_id,)).fetchone()
            generation = connection.execute(
                'SELECT last_committed_sequence FROM collection_generations '
                'WHERE collection_id=? AND generation_no=?',
                (source['collection_id'], source['generation_no']),
            ).fetchone()
            current = connection.execute(
                'SELECT status FROM run_sources WHERE run_id=? AND ordinal=?',
                (run_id, source['ordinal']),
            ).fetchone()
            if current is None or current['status'] == 'committed':
                connection.rollback()
                return
            if (run is None or run['status'] not in {'queued', 'running', 'failed_retryable'}
                    or int(generation['last_committed_sequence']) + 1 != source['generation_sequence']):
                connection.rollback()
                raise IncrementalIngestionError('CHECKPOINT_MISMATCH')

            for result in quality.rows:
                record = accepted.get(result.record_number)
                matched = None
                winner = None
                if result.outcome != 'rejected' and result.event_id is not None:
                    winner = connection.execute(
                        'SELECT first_run_id,first_source_ordinal,first_record_number,canonical_fingerprint '
                        'FROM event_registry WHERE collection_id=? AND generation_no=? AND event_id=?',
                        (source['collection_id'], source['generation_no'], result.event_id),
                    ).fetchone()
                classified = classify_quality_row(
                    result, record, None if winner is None else winner['canonical_fingerprint'],
                )
                if classified.insert_registry:
                    inserted = connection.execute(
                        'INSERT INTO event_registry(collection_id,generation_no,event_id,canonical_fingerprint,'
                        'first_run_id,first_source_ordinal,first_record_number,created_at_utc) '
                        'VALUES (?,?,?,?,?,?,?,?) '
                        'ON CONFLICT(collection_id,generation_no,event_id) DO NOTHING',
                        (source['collection_id'], source['generation_no'], classified.event_id,
                         classified.canonical_fingerprint, run_id, source['ordinal'],
                         result.record_number, now),
                    )
                    if inserted.rowcount == 0:
                        winner = connection.execute(
                            'SELECT first_run_id,first_source_ordinal,first_record_number,canonical_fingerprint '
                            'FROM event_registry WHERE collection_id=? AND generation_no=? AND event_id=?',
                            (source['collection_id'], source['generation_no'], classified.event_id),
                        ).fetchone()
                        if winner is None:
                            connection.rollback()
                            raise IncrementalIngestionError('REGISTRY_WINNER_UNAVAILABLE')
                        classified = classify_quality_row(result, record, winner['canonical_fingerprint'])
                if classified.disposition in {'duplicate_prior', 'conflict_prior', 'duplicate_within_file'}:
                    matched = winner
                connection.execute(
                    'INSERT INTO incremental_record_outcomes(run_id,source_ordinal,collection_id,generation_no,'
                    'dataset_id,record_number,disposition,event_id,canonical_fingerprint,matched_first_run_id,'
                    'matched_first_source_ordinal,matched_first_record_number) '
                    'VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                    (run_id, source['ordinal'], source['collection_id'], source['generation_no'],
                     str(job['dataset_id']), result.record_number, classified.disposition,
                     classified.event_id, classified.canonical_fingerprint,
                     None if matched is None else matched['first_run_id'],
                     None if matched is None else matched['first_source_ordinal'],
                     None if matched is None else matched['first_record_number']),
                )

            connection.execute(
                "UPDATE run_sources SET status='committed',source_disposition='processed',"
                'safe_error_code=NULL,committed_at_utc=? WHERE run_id=? AND ordinal=?',
                (now, run_id, source['ordinal']),
            )
            connection.execute(
                'UPDATE collection_generations SET last_committed_sequence=? '
                'WHERE collection_id=? AND generation_no=? AND last_committed_sequence=?',
                (source['generation_sequence'], source['collection_id'], source['generation_no'],
                 source['generation_sequence'] - 1),
            )
            connection.execute(
                "UPDATE ingestion_runs SET status='running',safe_error_code=NULL,updated_at_utc=? WHERE run_id=?",
                (now, run_id),
            )
            generation_digest = self._generation_digest(connection, source['collection_id'], source['generation_no'])
            connection.execute(
                'UPDATE collection_generations SET result_digest=? WHERE collection_id=? AND generation_no=?',
                (generation_digest, source['collection_id'], source['generation_no']),
            )
            connection.commit()

    def _commit_duplicate_source(self, source: sqlite3.Row) -> None:
        now = _now()
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            generation = connection.execute(
                'SELECT last_committed_sequence FROM collection_generations '
                'WHERE collection_id=? AND generation_no=?',
                (source['collection_id'], source['generation_no']),
            ).fetchone()
            if int(generation['last_committed_sequence']) + 1 != source['generation_sequence']:
                connection.rollback()
                raise IncrementalIngestionError('CHECKPOINT_MISMATCH')
            connection.execute(
                "UPDATE run_sources SET status='committed',source_disposition='duplicate_source',"
                'committed_at_utc=? WHERE run_id=? AND ordinal=?',
                (now, source['run_id'], source['ordinal']),
            )
            connection.execute(
                'UPDATE collection_generations SET last_committed_sequence=? '
                'WHERE collection_id=? AND generation_no=?',
                (source['generation_sequence'], source['collection_id'], source['generation_no']),
            )
            digest = self._generation_digest(connection, source['collection_id'], source['generation_no'])
            connection.execute(
                'UPDATE collection_generations SET result_digest=? WHERE collection_id=? AND generation_no=?',
                (digest, source['collection_id'], source['generation_no']),
            )
            connection.commit()

    def _finish_run(self, run_id: str) -> IncrementalRunReport:
        now = _now()
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            run = connection.execute('SELECT * FROM ingestion_runs WHERE run_id=?', (run_id,)).fetchone()
            generation = connection.execute(
                'SELECT * FROM collection_generations WHERE collection_id=? AND generation_no=?',
                (run['collection_id'], run['generation_no']),
            ).fetchone()
            pending = connection.execute(
                "SELECT count(*) FROM run_sources WHERE run_id=? AND status<>'committed'", (run_id,),
            ).fetchone()[0]
            if pending:
                connection.rollback()
                self._block_run(run_id, 'CHECKPOINT_MISMATCH')
                return self.get_report(run_id)
            digest = generation['result_digest'] or self._generation_digest(
                connection, run['collection_id'], run['generation_no'])
            conflicts = connection.execute(
                "SELECT count(*) FROM incremental_record_outcomes WHERE run_id=? AND disposition='conflict_prior'",
                (run_id,),
            ).fetchone()[0]
            status = 'succeeded_with_conflicts' if conflicts else 'succeeded'
            if run['mode'] == 'verify_replay':
                original = connection.execute(
                    'SELECT g.result_digest FROM ingestion_runs r JOIN collection_generations g '
                    'ON g.collection_id=r.collection_id AND g.generation_no=r.generation_no WHERE r.run_id=?',
                    (run['replay_of_run_id'],),
                ).fetchone()
                status = 'succeeded' if original and original['result_digest'] == digest else 'failed_terminal'
                connection.execute(
                    "UPDATE collection_generations SET status='retired',result_digest=?,completed_at_utc=? "
                    'WHERE collection_id=? AND generation_no=?',
                    (digest, now, run['collection_id'], run['generation_no']),
                )
                if status == 'failed_terminal':
                    connection.execute(
                        "UPDATE ingestion_runs SET status=?,safe_error_code=?,updated_at_utc=?,completed_at_utc=? "
                        'WHERE run_id=?',
                        (status, 'REPLAY_DIGEST_MISMATCH', now, now, run_id),
                    )
                    connection.commit()
                    return self.get_report(run_id)
            elif run['mode'] == 'rebuild':
                original_generation = connection.execute(
                    'SELECT result_digest FROM collection_generations '
                    'WHERE collection_id=? AND generation_no=?',
                    (run['collection_id'], generation['rebuild_of_generation_no']),
                ).fetchone()
                if original_generation is None or original_generation['result_digest'] != digest:
                    connection.execute(
                        "UPDATE collection_generations SET status='failed',result_digest=?,completed_at_utc=? "
                        'WHERE collection_id=? AND generation_no=?',
                        (digest, now, run['collection_id'], run['generation_no']),
                    )
                    connection.execute(
                        "UPDATE ingestion_runs SET status='failed_terminal',safe_error_code=?,"
                        'updated_at_utc=?,completed_at_utc=? WHERE run_id=?',
                        ('REBUILD_DIGEST_MISMATCH', now, now, run_id),
                    )
                    connection.commit()
                    return self.get_report(run_id)
                collection = connection.execute(
                    'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?',
                    (run['collection_id'],),
                ).fetchone()
                if int(collection['active_generation_no']) != int(generation['rebuild_of_generation_no']):
                    connection.rollback()
                    self._block_run(run_id, 'ACTIVE_GENERATION_CHANGED')
                    return self.get_report(run_id)
                connection.execute(
                    "UPDATE collection_generations SET status='retired' WHERE collection_id=? "
                    "AND generation_no=? AND status='active'",
                    (run['collection_id'], collection['active_generation_no']),
                )
                connection.execute(
                    "UPDATE collection_generations SET status='active',result_digest=?,completed_at_utc=? "
                    'WHERE collection_id=? AND generation_no=?',
                    (digest, now, run['collection_id'], run['generation_no']),
                )
                pointer = connection.execute(
                    'UPDATE ingestion_collections SET active_generation_no=? WHERE collection_id=? '
                    'AND active_generation_no=?',
                    (run['generation_no'], run['collection_id'], generation['rebuild_of_generation_no']),
                )
                if pointer.rowcount != 1:
                    connection.rollback()
                    self._block_run(run_id, 'ACTIVE_GENERATION_CHANGED')
                    return self.get_report(run_id)
            connection.execute(
                'UPDATE ingestion_runs SET status=?,safe_error_code=NULL,updated_at_utc=?,completed_at_utc=? '
                'WHERE run_id=?', (status, now, now, run_id),
            )
            connection.commit()
        return self.get_report(run_id)

    def _generation_digest(self, connection: sqlite3.Connection, collection_id: str,
                           generation_no: int) -> str:
        sources = [dict(row) for row in connection.execute(
            'SELECT generation_sequence,source_sha256,source_disposition FROM run_sources '
            "WHERE collection_id=? AND generation_no=? AND status='committed' "
            'ORDER BY generation_sequence', (collection_id, generation_no),
        )]
        events = [dict(row) for row in connection.execute(
            'SELECT event_id,canonical_fingerprint FROM event_registry '
            'WHERE collection_id=? AND generation_no=? ORDER BY event_id',
            (collection_id, generation_no),
        )]
        outcomes = [dict(row) for row in connection.execute(
            'SELECT s.generation_sequence,o.record_number,o.disposition,o.event_id,o.canonical_fingerprint '
            'FROM incremental_record_outcomes o JOIN run_sources s '
            'ON s.run_id=o.run_id AND s.ordinal=o.source_ordinal '
            'WHERE o.collection_id=? AND o.generation_no=? '
            'ORDER BY s.generation_sequence,o.record_number', (collection_id, generation_no),
        )]
        return _digest({'sources': sources, 'events': events, 'outcomes': outcomes})

    def _set_run_status(self, run_id: str, status: str, error: str | None = None) -> None:
        with self.repository.connection() as connection:
            connection.execute(
                'UPDATE ingestion_runs SET status=?,safe_error_code=?,updated_at_utc=? WHERE run_id=?',
                (status, error, _now(), run_id),
            )

    def _set_source_queued(self, run_id: str, ordinal: int) -> None:
        with self.repository.connection() as connection:
            connection.execute(
                "UPDATE run_sources SET status='queued',safe_error_code=NULL WHERE run_id=? AND ordinal=?",
                (run_id, ordinal),
            )

    def _block_source(self, run_id: str, ordinal: int, code: str) -> None:
        now = _now()
        with self.repository.connection() as connection:
            connection.execute('BEGIN IMMEDIATE')
            connection.execute(
                "UPDATE run_sources SET status='blocked',safe_error_code=? WHERE run_id=? AND ordinal=?",
                (code, run_id, ordinal),
            )
            connection.execute(
                "UPDATE ingestion_runs SET status='blocked',safe_error_code=?,updated_at_utc=? WHERE run_id=?",
                (code, now, run_id),
            )
            connection.commit()

    def _block_run(self, run_id: str, code: str) -> None:
        self._set_run_status(run_id, 'blocked', code)

    def get_report(self, run_id: UUID | str) -> IncrementalRunReport:
        normalized = str(UUID(str(run_id)))
        with self.repository.connection() as connection:
            run = connection.execute('SELECT * FROM ingestion_runs WHERE run_id=?', (normalized,)).fetchone()
            if run is None:
                raise IncrementalIngestionError('RUN_NOT_FOUND')
            generation = connection.execute(
                'SELECT * FROM collection_generations WHERE collection_id=? AND generation_no=?',
                (run['collection_id'], run['generation_no']),
            ).fetchone()
            quality = connection.execute(
                'SELECT coalesce(sum(d.source_count),0),coalesce(sum(d.accepted_count),0),'
                'coalesce(sum(d.rejected_count),0),coalesce(sum(d.duplicate_count),0) '
                'FROM run_sources s JOIN jobs j ON j.id=s.quality_job_id '
                'JOIN datasets d ON d.id=j.dataset_id WHERE s.run_id=?', (normalized,),
            ).fetchone()
            dispositions = {row['disposition']: row['n'] for row in connection.execute(
                'SELECT disposition,count(*) AS n FROM incremental_record_outcomes '
                'WHERE run_id=? GROUP BY disposition', (normalized,),
            )}
            duplicate_sources = connection.execute(
                "SELECT count(*) FROM run_sources WHERE run_id=? AND source_disposition='duplicate_source'",
                (normalized,),
            ).fetchone()[0]
            sources = []
            for row in connection.execute(
                'SELECT s.*,j.dataset_id,j.status AS job_status FROM run_sources s '
                'LEFT JOIN jobs j ON j.id=s.quality_job_id WHERE s.run_id=? ORDER BY s.ordinal',
                (normalized,),
            ):
                status = row['status']
                if status != 'committed' and row['job_status'] in {'queued', 'running'}:
                    status = row['job_status']
                sources.append({
                    'ordinal': row['ordinal'], 'generation_sequence': row['generation_sequence'],
                    'source_identity': row['source_identity'], 'source_sha256': row['source_sha256'],
                    'status': status, 'source_disposition': row['source_disposition'],
                    'quality_job_id': row['quality_job_id'], 'dataset_id': row['dataset_id'],
                    'safe_error_code': row['safe_error_code'],
                })
            checkpoint = {
                'last_committed_sequence': generation['last_committed_sequence'],
                'total_occurrences': len(sources),
                'last_source_sha256': next((source['source_sha256'] for source in reversed(sources)
                    if source['generation_sequence'] == generation['last_committed_sequence']), None),
            }
            digest = generation['result_digest']
        return IncrementalRunReport.model_validate({
            'contract_version': 'incremental-run-report-v1',
            'run_id': run['run_id'], 'collection_id': run['collection_id'],
            'generation': run['generation_no'], 'mode': run['mode'], 'status': run['status'],
            'manifest_sha256': run['manifest_digest'], 'checkpoint': checkpoint,
            'quality_totals': {
                'source_count': quality[0], 'accepted_count': quality[1],
                'rejected_count': quality[2], 'duplicate_count': quality[3],
            },
            'incremental_totals': {
                'new': dispositions.get('new', 0),
                'duplicate_prior': dispositions.get('duplicate_prior', 0),
                'conflict_prior': dispositions.get('conflict_prior', 0),
                'duplicate_source': duplicate_sources,
                'duplicate_within_file': dispositions.get('duplicate_within_file', 0),
                'quality_rejected': dispositions.get('quality_rejected', 0),
            },
            'generation_digest': digest,
            'sources': sources,
        })
