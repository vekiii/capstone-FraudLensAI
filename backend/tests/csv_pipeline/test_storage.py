import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from fraudlens.csv_pipeline.blobs import BlobIntegrityError, BlobStore, BlobWriteError
from fraudlens.csv_pipeline.contracts import QualityCounts, RowOutcomeContract
from fraudlens.csv_pipeline.repository import (
    CsvPipelineRepository,
    IdempotencyConflict,
    QueueCapacityError,
    StaleLeaseError,
)

NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    value = BlobStore(tmp_path / 'blobs')
    yield value


@pytest.fixture
def repository(tmp_path, store):
    value = CsvPipelineRepository(tmp_path / 'pipeline.sqlite', store)
    value.initialize()
    yield value
    value.close()


def submitted(repository, key='upload-1', payload=b'synthetic csv bytes'):
    return repository.submit_upload(payload, idempotency_key=key)


def claimed(repository, key='upload-1', payload=b'synthetic csv bytes', now=NOW):
    submitted(repository, key=key, payload=payload)
    lease = repository.claim_next(now_utc=now)
    assert lease is not None
    return lease


def outcome(dataset_id, number, event_id=None, outcome='accepted', reason=None):
    return RowOutcomeContract(
        dataset_id=dataset_id,
        record_number=number,
        event_id=event_id or f'event-{number}',
        outcome=outcome,
        primary_reason=reason,
    )


def publish(repository, lease, count=1, outcomes=None, counts=None):
    dataset_id = uuid4()
    quality_counts = counts or QualityCounts(
        source_count=count,
        accepted_count=count,
        rejected_count=0,
        duplicate_count=0,
    )
    rows = outcomes if outcomes is not None else [outcome(dataset_id, n) for n in range(1, count + 1)]
    return repository.publish_quality(
        lease,
        dataset_id=dataset_id,
        schema_version='csv-transactions-v1',
        cleaning_version='csv-cleaning-v1',
        config_digest='1' * 64,
        canonical_digest='2' * 64,
        quality_digest='3' * 64,
        counts=quality_counts,
        rows=rows,
        empty=count == 0,
        now_utc=NOW,
    )


def test_blob_store_publishes_content_addressed_bytes_atomically(store):
    payload = b'fixed synthetic input\r\n'
    blob = store.put(payload)

    assert blob.digest == '7af02b1d48be25b57552fa6962f1ceb5df820b8aedc579de9653bc12579dbfc8'
    assert blob.size_bytes == len(payload)
    assert store.read(blob.digest) == payload
    assert store.path_for(blob.digest).is_file()
    assert (store.root / '.staging').stat().st_dev == store.path_for(blob.digest).parent.stat().st_dev
    assert not list((store.root / '.staging').glob('*'))


def test_blob_store_stream_verification_checks_content_without_returning_bytes(store):
    payload = b'bounded test blob' * 128
    blob = store.put(payload)

    assert store.verify(blob.digest) == len(payload)
    store.path_for(blob.digest).write_bytes(b'tampered')
    with pytest.raises(BlobIntegrityError):
        store.verify(blob.digest)


def test_blob_store_concurrent_identical_writes_share_one_blob(store):
    payload = b'concurrent,content,addressed,write'
    with ThreadPoolExecutor(max_workers=8) as pool:
        references = list(pool.map(store.put, [payload] * 16))

    assert len({reference.digest for reference in references}) == 1
    assert all(reference == references[0] for reference in references)
    assert store.read(references[0].digest) == payload


def test_blob_store_write_failure_leaves_no_published_target_or_staging_file(store, monkeypatch):
    def fail_replace(_source, _target):
        raise OSError('injected same-volume rename failure')

    monkeypatch.setattr('fraudlens.csv_pipeline.blobs.os.replace', fail_replace)
    with pytest.raises(BlobWriteError):
        store.put(b'failure-before-publication')

    assert not any(path.is_file() for path in (store.root / 'sha256').rglob('*'))
    assert not list((store.root / '.staging').glob('*'))


def test_submission_publishes_blob_and_job_and_same_request_is_idempotent(repository, store):
    first = submitted(repository)
    repeated = submitted(repository)

    assert first.id == repeated.id
    assert first.status.value == 'queued'
    assert repository.get_job(first.id).id == first.id
    assert len([path for path in (store.root / 'sha256').rglob('*') if path.is_file()]) == 1


def test_idempotency_conflicts_when_same_key_has_changed_source(repository):
    submitted(repository, key='same-key', payload=b'first')
    with pytest.raises(IdempotencyConflict):
        submitted(repository, key='same-key', payload=b'changed')


def test_queue_limit_counts_pending_and_running_jobs(repository):
    for index in range(9):
        submitted(repository, key=f'queued-{index}', payload=f'payload-{index}'.encode())
    repository.claim_next(now_utc=NOW)
    submitted(repository, key='queued-9', payload=b'payload-9')

    with pytest.raises(QueueCapacityError):
        submitted(repository, key='eleventh', payload=b'overflow')


def test_only_one_execution_lease_can_be_claimed_concurrently(repository):
    submitted(repository, key='first', payload=b'first')
    submitted(repository, key='second', payload=b'second')
    with ThreadPoolExecutor(max_workers=2) as pool:
        leases = list(pool.map(lambda _: repository.claim_next(now_utc=NOW), range(2)))

    assert sum(lease is not None for lease in leases) == 1


def test_expired_lease_is_refenced_and_stale_worker_cannot_publish(repository):
    old_lease = claimed(repository)
    expired_at = NOW + timedelta(seconds=61)
    new_lease = repository.claim_next(now_utc=expired_at)

    assert new_lease is not None
    assert new_lease.job_id == old_lease.job_id
    assert new_lease.generation > old_lease.generation
    with pytest.raises(StaleLeaseError):
        publish(repository, old_lease)
    assert repository.get_dataset(UUID(int=0)) is None
    assert repository.get_job(old_lease.job_id).status.value == 'running'


def test_heartbeat_extends_lease_without_changing_fence(repository):
    lease = claimed(repository)
    heartbeat_at = NOW + timedelta(seconds=10)

    renewed = repository.heartbeat(lease, now_utc=heartbeat_at)

    assert renewed.job_id == lease.job_id
    assert renewed.generation == lease.generation
    assert renewed.lease_until_utc == heartbeat_at + timedelta(seconds=60)
    assert repository.claim_next(now_utc=NOW + timedelta(seconds=61)) is None


def test_expired_work_stops_after_three_attempts(repository):
    lease = claimed(repository)
    for _ in range(2):
        lease = repository.claim_next(now_utc=lease.lease_until_utc + timedelta(seconds=1))
        assert lease is not None

    assert lease.generation == 3
    assert repository.claim_next(now_utc=lease.lease_until_utc + timedelta(seconds=1)) is None
    job = repository.get_job(lease.job_id)
    assert job.status.value == 'failed'
    assert job.attempt == 3


def test_failure_during_quality_publication_rolls_back_dataset_and_rows(repository):
    lease = claimed(repository)
    with repository.connection() as connection:
        connection.execute(
            "CREATE TRIGGER fail_test_row BEFORE INSERT ON row_outcomes "
            "WHEN NEW.record_number = 2 BEGIN SELECT RAISE(ABORT, 'injected'); END"
        )
    dataset_id = uuid4()
    rows = [outcome(dataset_id, 1), outcome(dataset_id, 2)]
    counts = QualityCounts(source_count=2, accepted_count=2, rejected_count=0, duplicate_count=0)

    with pytest.raises(sqlite3.IntegrityError):
        repository.publish_quality(
            lease,
            dataset_id=dataset_id,
            schema_version='csv-transactions-v1',
            cleaning_version='csv-cleaning-v1',
            config_digest='1' * 64,
            canonical_digest='2' * 64,
            quality_digest='3' * 64,
            counts=counts,
            rows=rows,
            empty=False,
            now_utc=NOW,
        )

    assert repository.get_dataset(dataset_id) is None
    assert repository.list_row_outcomes(dataset_id).total == 0
    assert repository.get_job(lease.job_id).status.value == 'running'


def test_database_enforces_foreign_keys_unique_rows_wal_and_busy_timeout(repository):
    with repository.connection() as connection:
        assert connection.execute('PRAGMA foreign_keys').fetchone()[0] == 1
        assert connection.execute('PRAGMA journal_mode').fetchone()[0].lower() == 'wal'
        assert connection.execute('PRAGMA busy_timeout').fetchone()[0] == 5000
        references = connection.execute('PRAGMA foreign_key_list(datasets)').fetchall()
        assert any(row[2] == 'source_blobs' for row in references)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO datasets (id, source_digest, config_digest, schema_version, "
                "cleaning_version, canonical_digest, quality_digest, source_count, accepted_count, "
                "rejected_count, duplicate_count, empty, created_at_utc) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(uuid4()), 'f' * 64, '1' * 64, 'csv-transactions-v1', 'csv-cleaning-v1',
                 '2' * 64, '3' * 64, 0, 0, 0, 0, 1, '2026-12-08T12:00:00Z'),
            )
        connection.rollback()


def test_quality_publication_checks_count_reconciliation_and_row_number(repository):
    with pytest.raises(ValidationError):
        QualityCounts(source_count=2, accepted_count=1, rejected_count=0, duplicate_count=0)
    with pytest.raises(ValidationError):
        RowOutcomeContract(
            dataset_id=str(uuid4()), record_number=0, outcome='accepted'
        )

    lease = claimed(repository)
    dataset_id = uuid4()
    duplicate_records = [outcome(dataset_id, 1), outcome(dataset_id, 1)]
    counts = QualityCounts(source_count=2, accepted_count=2, rejected_count=0, duplicate_count=0)
    with pytest.raises(sqlite3.IntegrityError):
        repository.publish_quality(
            lease,
            dataset_id=dataset_id,
            schema_version='csv-transactions-v1',
            cleaning_version='csv-cleaning-v1',
            config_digest='1' * 64,
            canonical_digest='2' * 64,
            quality_digest='3' * 64,
            counts=counts,
            rows=duplicate_records,
            empty=False,
            now_utc=NOW,
        )
    assert repository.get_dataset(dataset_id) is None


def test_row_pagination_defaults_to_100_and_caps_at_500(repository):
    lease = claimed(repository)
    dataset_id = uuid4()
    rows = [outcome(dataset_id, n) for n in range(1, 502)]
    counts = QualityCounts(source_count=501, accepted_count=501, rejected_count=0, duplicate_count=0)
    repository.publish_quality(
        lease,
        dataset_id=dataset_id,
        schema_version='csv-transactions-v1',
        cleaning_version='csv-cleaning-v1',
        config_digest='1' * 64,
        canonical_digest='2' * 64,
        quality_digest='3' * 64,
        counts=counts,
        rows=rows,
        empty=False,
        now_utc=NOW,
    )

    default_page = repository.list_row_outcomes(dataset_id)
    maximum_page = repository.list_row_outcomes(dataset_id, offset=1, limit=500)
    assert (default_page.offset, default_page.limit, default_page.total, len(default_page.items)) == (0, 100, 501, 100)
    assert (maximum_page.offset, maximum_page.limit, maximum_page.total, len(maximum_page.items)) == (1, 500, 501, 500)
    for invalid_limit in (0, 501, -1, True, 1.5):
        with pytest.raises(ValueError):
            repository.list_row_outcomes(dataset_id, limit=invalid_limit)
    with pytest.raises(ValueError):
        repository.list_row_outcomes(dataset_id, offset=-1)


def test_repository_connection_context_closes_sqlite_handle(repository):
    with repository.connection() as connection:
        assert connection.execute('SELECT 1').fetchone()[0] == 1

    with pytest.raises(sqlite3.ProgrammingError, match='closed'):
        connection.execute('SELECT 1')


def test_scoped_migration_is_idempotent_and_never_touches_investigation_database(tmp_path, store):
    investigation_db = tmp_path / 'investigations.sqlite'
    with sqlite3.connect(investigation_db) as connection:
        connection.execute('CREATE TABLE sentinel (value TEXT NOT NULL)')
        connection.execute("INSERT INTO sentinel VALUES ('preserve-this-row')")
    connection.close()
    original_bytes = investigation_db.read_bytes()

    scoped = CsvPipelineRepository(tmp_path / 'pipeline.sqlite', store)
    scoped.initialize()
    scoped.initialize()
    with scoped.connection() as connection:
        versions = connection.execute(
            'SELECT version FROM csv_pipeline_schema_migrations'
        ).fetchall()
    scoped.close()

    assert [row[0] for row in versions] == [
        'V001__ingestion.sql', 'V002__features_predictions.sql',
        'V002__retry_idempotency.sql',
        'V003__artifact_lineage.sql',
        'V003__model_registry_predictions.sql',
        'V004__evaluation.sql',
        'V005__calibration_releases.sql',
        'V005__monitoring.sql',
        'V006__monitoring_execution.sql',
        'V007__coverage.sql',
        'V008__operator_execution.sql',
        'V009__incremental_ingestion.sql',
    ]
    assert investigation_db.read_bytes() == original_bytes

