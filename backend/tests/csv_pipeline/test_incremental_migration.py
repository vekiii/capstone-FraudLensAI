from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.repository import CsvPipelineRepository

MIGRATIONS = Path(__file__).resolve().parents[2] / 'migrations' / 'csv_pipeline'


def _repository(tmp_path: Path) -> CsvPipelineRepository:
    repository = CsvPipelineRepository(tmp_path / 'pipeline.sqlite', BlobStore(tmp_path / 'blobs'))
    repository.initialize()
    return repository


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def _create_collection(repository: CsvPipelineRepository, collection_id: str) -> None:
    now = _utc()
    with repository.connection() as connection:
        connection.execute('BEGIN IMMEDIATE')
        connection.execute(
            'INSERT INTO ingestion_collections(collection_id,active_generation_no,created_at_utc) '
            'VALUES (?,NULL,?)', (collection_id, now),
        )
        connection.execute(
            'INSERT INTO collection_generations(collection_id,generation_no,status,policy_digest,'
            'last_committed_sequence,rebuild_of_generation_no,created_at_utc) '
            "VALUES (?,1,'active',?,0,NULL,?)", (collection_id, hashlib.sha256(b'policy').hexdigest(), now),
        )
        connection.execute(
            'UPDATE ingestion_collections SET active_generation_no=1 WHERE collection_id=?',
            (collection_id,),
        )
        connection.commit()


def _insert_run(repository: CsvPipelineRepository, collection_id: str, run_id: str) -> None:
    now = _utc()
    request_digest = hashlib.sha256(run_id.encode()).hexdigest()
    with repository.connection() as connection:
        connection.execute(
            "INSERT INTO ingestion_runs(run_id,collection_id,generation_no,mode,idempotency_key,"
            "request_digest,manifest_digest,manifest_json,status,created_at_utc,updated_at_utc) "
            "VALUES (?,?,1,'append',?,?,?,?, 'queued',?,?)",
            (run_id, collection_id, f'key-{run_id}', request_digest, request_digest, '{}', now, now),
        )


def test_clean_database_applies_incremental_migration_and_constraints(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    with repository.connection() as connection:
        versions = {row[0] for row in connection.execute(
            'SELECT version FROM csv_pipeline_schema_migrations')}
        assert 'V009__incremental_ingestion.sql' in versions
        names = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {
            'ingestion_collections', 'collection_generations', 'ingestion_runs', 'run_sources',
            'event_registry', 'incremental_record_outcomes',
        } <= names

    collection_id = str(uuid4())
    _create_collection(repository, collection_id)
    _insert_run(repository, collection_id, str(uuid4()))
    with repository.connection() as connection, pytest.raises(sqlite3.IntegrityError):
        _insert_run(repository, collection_id, str(uuid4()))
    with repository.connection() as connection, pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO collection_generations(collection_id,generation_no,status,policy_digest,"
            "last_committed_sequence,rebuild_of_generation_no,created_at_utc) "
            "VALUES (?,2,'active',?,0,1,?)",
            (collection_id, hashlib.sha256(b'policy2').hexdigest(), _utc()),
        )


def test_existing_v008_database_upgrades_without_changing_historical_rows(tmp_path: Path) -> None:
    database = tmp_path / 'pipeline.sqlite'
    connection = sqlite3.connect(database, isolation_level=None)
    connection.execute('PRAGMA foreign_keys=ON')
    connection.execute(
        "CREATE TABLE csv_pipeline_schema_migrations (version TEXT PRIMARY KEY, applied_at_utc TEXT NOT NULL)"
    )
    migrations = sorted(
        MIGRATIONS.glob('V*__*.sql'),
        key=lambda path: (
            path.name[:4],
            0 if path.name == 'V003__model_registry_predictions.sql' else 1,
            path.name,
        ),
    )
    for migration in migrations:
        if migration.name == 'V009__incremental_ingestion.sql':
            continue
        connection.executescript('BEGIN IMMEDIATE;\n' + migration.read_text(encoding='utf-8') + '\nCOMMIT;')
        connection.execute(
            "INSERT INTO csv_pipeline_schema_migrations(version,applied_at_utc) VALUES (?,?)",
            (migration.name, _utc()),
        )
    blob_data = b'existing Feature 008 source'
    digest = hashlib.sha256(blob_data).hexdigest()
    connection.execute(
        'INSERT INTO source_blobs(digest,size_bytes,relative_path,created_at_utc) VALUES (?,?,?,?)',
        (digest, len(blob_data), f'sha256/{digest[:2]}/{digest}', _utc()),
    )
    connection.close()

    repository = CsvPipelineRepository(database, BlobStore(tmp_path / 'blobs'))
    repository.initialize()
    with repository.connection() as upgraded:
        assert upgraded.execute('SELECT size_bytes FROM source_blobs WHERE digest=?', (digest,)).fetchone()[0] == len(blob_data)
        assert upgraded.execute(
            "SELECT count(*) FROM csv_pipeline_schema_migrations WHERE version='V009__incremental_ingestion.sql'"
        ).fetchone()[0] == 1


def test_incremental_schema_rejects_cross_collection_run_and_immutable_event_update(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    first_collection, second_collection = str(uuid4()), str(uuid4())
    _create_collection(repository, first_collection)
    _create_collection(repository, second_collection)
    first_run, second_run = str(uuid4()), str(uuid4())
    _insert_run(repository, first_collection, first_run)
    _insert_run(repository, second_collection, second_run)
    data = b'csv bytes'
    blob = repository.blob_store.put(data)
    now = _utc()
    with repository.connection() as connection:
        connection.execute(
            'INSERT INTO source_blobs(digest,size_bytes,relative_path,created_at_utc) VALUES (?,?,?,?)',
            (blob.digest, blob.size_bytes, blob.relative_path, now),
        )
        connection.execute(
            "INSERT INTO run_sources(run_id,ordinal,collection_id,generation_no,generation_sequence,"
            "source_identity,source_sha256,status) VALUES (?,1,?,1,1,'source-1',?,'pending')",
            (first_run, first_collection, blob.digest),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO run_sources(run_id,ordinal,collection_id,generation_no,generation_sequence,"
                "source_identity,source_sha256,status) VALUES (?,1,?,1,2,'source-2',?,'pending')",
                (second_run, first_collection, blob.digest),
            )
        event_fingerprint = hashlib.sha256(b'event').hexdigest()
        connection.execute(
            'INSERT INTO event_registry(collection_id,generation_no,event_id,canonical_fingerprint,'
            'first_run_id,first_source_ordinal,first_record_number,created_at_utc) '
            "VALUES (?,1,'event-1',?,?,1,1,?)",
            (first_collection, event_fingerprint, first_run, now),
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "UPDATE event_registry SET canonical_fingerprint=? WHERE event_id='event-1'",
                (hashlib.sha256(b'changed').hexdigest(),),
            )


def test_checkpoint_and_registry_writes_rollback_as_one_unit(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    collection_id, run_id = str(uuid4()), str(uuid4())
    _create_collection(repository, collection_id)
    _insert_run(repository, collection_id, run_id)
    data = b'csv bytes'
    blob = repository.blob_store.put(data)
    now = _utc()
    with repository.connection() as connection:
        connection.execute(
            'INSERT INTO source_blobs(digest,size_bytes,relative_path,created_at_utc) VALUES (?,?,?,?)',
            (blob.digest, blob.size_bytes, blob.relative_path, now),
        )
        connection.execute(
            "INSERT INTO run_sources(run_id,ordinal,collection_id,generation_no,generation_sequence,"
            "source_identity,source_sha256,status) VALUES (?,1,?,1,1,'source-1',?,'pending')",
            (run_id, collection_id, blob.digest),
        )
        connection.execute('BEGIN IMMEDIATE')
        with pytest.raises(RuntimeError):
            try:
                connection.execute(
                    'UPDATE collection_generations SET last_committed_sequence=1 '
                    'WHERE collection_id=? AND generation_no=1', (collection_id,),
                )
                connection.execute(
                    'INSERT INTO event_registry(collection_id,generation_no,event_id,canonical_fingerprint,'
                    'first_run_id,first_source_ordinal,first_record_number,created_at_utc) '
                    "VALUES (?,1,'event-1',?,?,1,1,?)",
                    (collection_id, hashlib.sha256(b'event').hexdigest(), run_id, now),
                )
                raise RuntimeError('injected transaction failure')
            except RuntimeError:
                connection.rollback()
                raise
        assert connection.execute(
            'SELECT last_committed_sequence FROM collection_generations WHERE collection_id=?',
            (collection_id,),
        ).fetchone()[0] == 0
        assert connection.execute(
            'SELECT count(*) FROM event_registry WHERE collection_id=?', (collection_id,),
        ).fetchone()[0] == 0
