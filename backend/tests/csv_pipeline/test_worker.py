"""SQLite/filesystem execution guarantees for the bounded quality worker."""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.contracts import QualityCounts
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, StaleLeaseError

CSV = (b'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
       b'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n'
       b'w-1,2026-01-01T00:00:00Z,b1,a1,b2,a2,1,EUR,1,EUR,SEPA\n')


def _crash_stage(*args):
    os._exit(23)


def _slow_stage(*args):
    time.sleep(30)


def _publish_orphan_blob_then_crash(database_path, storage_root, lease, config_digest, send, memory_limit):
    BlobStore(storage_root).put(b'published-output-before-database-commit')
    os._exit(23)


def _commit_then_crash(database_path, storage_root, lease, config_digest, send, memory_limit):
    from fraudlens.csv_pipeline.ingestion import ingest_and_publish

    blobs = BlobStore(storage_root)
    repository = CsvPipelineRepository(database_path, blobs)
    repository.initialize()
    details = repository.get_job_details(lease.job_id)
    assert details is not None
    ingest_and_publish(repository, lease, blobs.read(details['source_digest']), config_digest=config_digest)
    os._exit(0)


def _commit_then_delay_ack(database_path, storage_root, lease, config_digest, send, memory_limit):
    from fraudlens.csv_pipeline.ingestion import ingest_and_publish

    blobs = BlobStore(storage_root)
    repository = CsvPipelineRepository(database_path, blobs)
    repository.initialize()
    details = repository.get_job_details(lease.job_id)
    assert details is not None
    ingest_and_publish(repository, lease, blobs.read(details['source_digest']), config_digest=config_digest)
    time.sleep(2)
    send.send(('succeeded', None))


def _allocate_beyond_limit(*args):
    block = bytearray(256 * 1024 * 1024)
    for offset in range(0, len(block), 4096):
        block[offset] = 1
    time.sleep(30)


@pytest.fixture
def repo(tmp_path):
    blobs = BlobStore(tmp_path / 'blobs')
    value = CsvPipelineRepository(tmp_path / 'pipeline.sqlite', blobs)
    value.initialize()
    return value


def queued(repo, key='worker-1'):
    return repo.submit_upload(CSV, idempotency_key=key)


def test_singleton_lease_and_concurrent_acquisition(repo):
    queued(repo)
    barrier = Barrier(3)

    def claim():
        barrier.wait()
        return repo.claim_next()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(claim) for _ in range(2)]
        barrier.wait()
        results = [future.result() for future in futures]
    assert sum(result is not None for result in results) == 1
    assert repo.claim_next() is None


def test_heartbeat_expiry_reclaim_and_old_fence_rejected(repo):
    job = queued(repo)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    old = repo.claim_next(now_utc=start)
    renewed = repo.heartbeat(old, now_utc=start + timedelta(seconds=10))
    assert renewed.generation == old.generation
    new = repo.claim_next(now_utc=start + timedelta(seconds=71))
    assert new.generation == old.generation + 1
    with pytest.raises(StaleLeaseError):
        repo.heartbeat(old, now_utc=start + timedelta(seconds=72))
    assert repo.get_job(job.id).status.value == 'running'


def test_worker_publishes_quality_once_and_leaves_database_authoritative(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest())
    assert worker.run_once()
    assert not worker.run_once()
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM jobs WHERE status='succeeded'").fetchone()[0] == 1


def test_parent_heartbeat_accepts_matching_child_terminal_commit(repo, monkeypatch):
    from fraudlens.csv_pipeline import worker as worker_module

    receipt = queued(repo)
    monkeypatch.setattr(worker_module, 'HEARTBEAT_INTERVAL_SECONDS', 0.05)
    worker = worker_module.CsvPipelineWorker(
        repo, config_digest=sha256(b'config').hexdigest(),
        minimum_free_bytes=1, stage_target=_commit_then_delay_ack,
    )
    assert worker.run_once()
    assert repo.get_job_details(receipt.id)['status'] == 'succeeded'


def test_invalid_csv_failure_is_explainable_and_retriable(repo):
    receipt = repo.submit_upload(b'not,csv\n', idempotency_key='bad')
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    assert CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest()).run_once()
    details = repo.get_job_details(receipt.id)
    assert details['status'] == 'failed' and details['reason'] == 'INVALID_HEADER'
    retried, queued_again = repo.retry_job(receipt.id, 'retry-bad-1')
    assert queued_again and retried['status'] == 'queued'


def test_attempt_limit_is_enforced_after_expired_crashes(repo):
    queued(repo)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for attempt in range(3):
        lease = repo.claim_next(now_utc=now + timedelta(seconds=61 * attempt))
        assert lease is not None
    final = repo.claim_next(now_utc=now + timedelta(seconds=184))
    assert final is None
    with repo.connection() as connection:
        row = connection.execute('SELECT status, reason, attempt FROM jobs').fetchone()
    assert tuple(row) == ('failed', 'LEASE_EXPIRED', 3)


def test_stale_publication_after_reclaim_is_rejected(repo):
    receipt = queued(repo)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    old = repo.claim_next(now_utc=start)
    new = repo.claim_next(now_utc=start + timedelta(seconds=61))
    counts = QualityCounts(source_count=0, accepted_count=0, rejected_count=0, duplicate_count=0)
    with pytest.raises(StaleLeaseError):
        repo.publish_quality(old, dataset_id=uuid4(), schema_version='csv-transactions-v1',
            cleaning_version='csv-cleaning-v1', config_digest=sha256(b'c').hexdigest(),
            canonical_digest=sha256(b'd').hexdigest(), quality_digest=sha256(b'q').hexdigest(),
            counts=counts, rows=(), empty=True, now_utc=start + timedelta(seconds=62))
    assert repo.get_job(receipt.id).status.value == 'running'
    assert new.generation > old.generation


def test_duplicate_blob_uploads_do_not_duplicate_content(repo):
    first = repo.submit_upload(CSV, idempotency_key='blob-one')
    second = repo.submit_upload(CSV, idempotency_key='blob-two')
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM source_blobs').fetchone()[0] == 1
        assert connection.execute('SELECT count(*) FROM jobs').fetchone()[0] == 2
    assert first.id != second.id


def test_stage_deadline_and_storage_preflight_are_configurable_limits(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               stage_deadline_seconds=0, minimum_free_bytes=1)
    assert worker.run_once()
    assert repo.get_job_details(receipt.id)['reason'] == 'STAGE_TIMEOUT'


def test_insufficient_storage_fails_safely_before_stage(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               minimum_free_bytes=10**18)
    assert worker.run_once()
    details = repo.get_job_details(receipt.id)
    assert details['status'] == 'failed'
    assert details['reason'] == 'INSUFFICIENT_STORAGE'
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 0


def test_injected_full_disk_preflight_never_starts_stage(repo, monkeypatch):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    monkeypatch.setattr('fraudlens.csv_pipeline.worker.shutil.disk_usage',
                        lambda _path: SimpleNamespace(free=0))
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(), minimum_free_bytes=1,
                               stage_target=_crash_stage)
    assert worker.run_once()
    details = repo.get_job_details(receipt.id)
    assert details['status'] == 'failed' and details['reason'] == 'INSUFFICIENT_STORAGE'
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 0


def test_unexpected_child_crash_leaves_a_fenced_reclaimable_job(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               minimum_free_bytes=1, stage_target=_crash_stage)
    assert worker.run_once()
    assert repo.get_job_details(receipt.id)['status'] == 'running'
    reclaimed = repo.claim_next(now_utc=datetime.now(timezone.utc) + timedelta(seconds=61))
    assert reclaimed is not None and reclaimed.job_id == receipt.id and reclaimed.generation == 2


def test_actual_stage_deadline_terminates_child_and_publishes_failure(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               stage_deadline_seconds=1, minimum_free_bytes=1,
                               stage_target=_slow_stage)
    assert worker.run_once()
    assert repo.get_job_details(receipt.id)['reason'] == 'STAGE_TIMEOUT'


def test_blob_publication_before_database_commit_is_an_explainable_orphan(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               minimum_free_bytes=1, stage_target=_publish_orphan_blob_then_crash)
    assert worker.run_once()
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 0
        assert connection.execute('SELECT count(*) FROM source_blobs').fetchone()[0] == 1
    published = [path for path in (repo.blob_store.root / 'sha256').rglob('*') if path.is_file()]
    assert len(published) == 2
    assert repo.get_job_details(receipt.id)['status'] == 'running'


def test_committed_database_result_survives_lost_child_acknowledgement(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               minimum_free_bytes=1, stage_target=_commit_then_crash)
    assert worker.run_once()
    assert repo.get_job_details(receipt.id)['status'] == 'succeeded'
    assert repo.get_dataset(repo.get_job_details(receipt.id)['dataset_id']) is not None
    assert not worker.run_once()


def test_sqlite_commit_failure_does_not_publish_a_partial_dataset(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    with repo.connection() as connection:
        connection.execute(
            "CREATE TRIGGER injected_commit_failure BEFORE INSERT ON row_outcomes "
            "BEGIN SELECT RAISE(ABORT, 'injected commit failure'); END"
        )
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(), minimum_free_bytes=1)
    assert worker.run_once()
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 0
        assert connection.execute('SELECT count(*) FROM row_outcomes').fetchone()[0] == 0
    assert repo.get_job_details(receipt.id)['status'] == 'failed'


@pytest.mark.skipif(os.name != 'nt', reason='Windows Job Object enforces the production memory cap')
def test_windows_job_object_terminates_child_that_exceeds_memory_cap(repo):
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    receipt = queued(repo)
    worker = CsvPipelineWorker(repo, config_digest=sha256(b'config').hexdigest(),
                               stage_deadline_seconds=15, minimum_free_bytes=1,
                               memory_limit_bytes=128 * 1024 * 1024,
                               stage_target=_allocate_beyond_limit)
    assert worker.run_once()
    assert repo.get_job_details(receipt.id)['status'] == 'running'
    with repo.connection() as connection:
        assert connection.execute('SELECT count(*) FROM datasets').fetchone()[0] == 0

