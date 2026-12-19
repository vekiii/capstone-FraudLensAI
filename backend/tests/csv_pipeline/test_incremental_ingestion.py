from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from fraudlens.csv_pipeline.blobs import BlobStore
from fraudlens.csv_pipeline.contracts import IncrementalSourceManifest
from fraudlens.csv_pipeline.incremental import (
    IncrementalIngestionError,
    IncrementalIngestionService,
)
from fraudlens.csv_pipeline.ingestion import ingest_and_publish
from fraudlens.csv_pipeline.repository import CsvPipelineRepository, IdempotencyConflict

HEADER = (
    'event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,'
    'amount_received,receiving_currency,amount_paid,payment_currency,payment_format\n'
)
CONFIG_DIGEST = 'a' * 64


def _row(event_id: str, timestamp: str = '2026-01-02T00:00:00Z', amount: str = '10.00') -> str:
    return f'{event_id},{timestamp},b1,a1,b2,a2,{amount},USD,{amount},USD,wire\n'


def _csv(*rows: str) -> bytes:
    return (HEADER + ''.join(rows)).encode()


def _setup(tmp_path: Path) -> tuple[CsvPipelineRepository, IncrementalIngestionService, str]:
    repository = CsvPipelineRepository(tmp_path / 'pipeline.sqlite', BlobStore(tmp_path / 'blobs'))
    repository.initialize()
    service = IncrementalIngestionService(repository)
    collection = str(service.create_collection())
    return repository, service, collection


def _manifest(collection: str, key: str, sources: list[tuple[str, bytes]], *, mode: str = 'append',
              replay_of: str | None = None) -> IncrementalSourceManifest:
    return IncrementalSourceManifest.model_validate({
        'contract_version': 'incremental-source-manifest-v1',
        'collection_id': collection,
        'idempotency_key': key,
        'mode': mode,
        'schema_version': 'csv-transactions-v1',
        'normalization_version': 'csv-cleaning-v1',
        'dedupe_policy_version': 'event-id-canonical-v1',
        'replay_of_run_id': replay_of,
        'sources': [
            {'source_identity': identity, 'source': {'path': f'{identity}.csv'}}
            for identity, _ in sources
        ],
    })


def _drive_run(repository: CsvPipelineRepository, service: IncrementalIngestionService,
               run_id: object) -> None:
    for _ in range(20):
        report = service.advance_run(run_id)
        if report.status in {'succeeded', 'succeeded_with_conflicts', 'failed_terminal'}:
            return
        with repository.connection() as connection:
            queued = connection.execute(
                "SELECT id FROM jobs WHERE status='queued' ORDER BY created_at_utc,id LIMIT 1"
            ).fetchone()
        if queued is None:
            continue
        lease = repository.claim_next()
        assert lease is not None
        job = repository.get_job_details(lease.job_id)
        assert job is not None
        source = repository.blob_store.read(job['source_digest'])
        ingest_and_publish(repository, lease, source, config_digest=CONFIG_DIGEST)
        try:
            service.advance_run(run_id)
        except sqlite3.OperationalError:
            raise
    pytest.fail('run did not reach a terminal state within bounded source steps')


def test_overlapping_late_conflicting_and_repeated_sources_are_distinguished(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    first = _csv(_row('event-1'), _row('event-2'))
    first_manifest = _manifest(collection, 'run-first', [('export-1', first)])
    first_run = service.submit_manifest(first_manifest, [first])
    _drive_run(repository, service, first_run)
    first_report = service.get_report(first_run)
    assert first_report.status == 'succeeded'
    assert first_report.incremental_totals.new == 2

    late = _csv(
        _row('event-1'),
        _row('event-2'),
        _row('event-late', '2024-01-01T00:00:00Z'),
    )
    second_manifest = _manifest(collection, 'run-overlap', [('export-2', late), ('export-2', late)])
    second_run = service.submit_manifest(second_manifest, [late, late])
    _drive_run(repository, service, second_run)
    second_report = service.get_report(second_run)
    assert second_report.status == 'succeeded'
    assert second_report.incremental_totals.duplicate_prior == 2
    assert second_report.incremental_totals.new == 1
    assert second_report.incremental_totals.duplicate_source == 1
    assert second_report.quality_totals.accepted_count == 3

    changed = _csv(_row('event-1', amount='99.00'))
    conflict_manifest = _manifest(collection, 'run-conflict', [('export-3', changed)])
    conflict_run = service.submit_manifest(conflict_manifest, [changed])
    _drive_run(repository, service, conflict_run)
    conflict_report = service.get_report(conflict_run)
    assert conflict_report.status == 'succeeded_with_conflicts'
    assert conflict_report.incremental_totals.conflict_prior == 1
    with repository.connection() as connection:
        winner = connection.execute(
            "SELECT canonical_fingerprint FROM event_registry WHERE collection_id=? AND event_id='event-1'",
            (collection,),
        ).fetchone()[0]
    assert winner != '0' * 64


def test_manifest_idempotency_and_source_identity_conflict(tmp_path: Path) -> None:
    _, service, collection = _setup(tmp_path)
    source = _csv(_row('event-1'))
    manifest = _manifest(collection, 'same-key', [('stable-export', source)])
    first = service.submit_manifest(manifest, [source])
    assert service.submit_manifest(manifest, [source]) == first
    with pytest.raises(IdempotencyConflict):
        service.submit_manifest(manifest, [_csv(_row('event-1', amount='11.00'))])

    _drive_run(service.repository, service, first)
    changed = _csv(_row('event-2'))
    with pytest.raises(IncrementalIngestionError, match='SOURCE_ID_CONFLICT'):
        service.submit_manifest(_manifest(collection, 'new-key', [('stable-export', changed)]), [changed])


def test_source_identity_and_content_hash_are_independent(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    same = _csv(_row('event-same'))
    first = service.submit_manifest(_manifest(collection, 'source-first', [('producer-a', same)]), [same])
    _drive_run(repository, service, first)
    same_identity = service.submit_manifest(
        _manifest(collection, 'source-repeat', [('producer-a', same)]), [same])
    _drive_run(repository, service, same_identity)
    different_identity = service.submit_manifest(
        _manifest(collection, 'content-repeat', [('producer-b', same)]), [same])
    _drive_run(repository, service, different_identity)

    assert service.get_report(same_identity).sources[0].source_disposition == 'duplicate_source'
    assert service.get_report(different_identity).sources[0].source_disposition == 'duplicate_source'


def test_quality_success_before_checkpoint_crash_recovers_without_reprocessing(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('event-1'))
    run = service.submit_manifest(_manifest(collection, 'recover', [('export-1', source)]), [source])
    report = service.advance_run(run)
    assert report.status == 'running'
    lease = repository.claim_next()
    assert lease is not None
    job_before = repository.get_job_details(lease.job_id)
    assert job_before is not None
    ingest_and_publish(repository, lease, source, config_digest=CONFIG_DIGEST)
    original = service._reconcile_source
    def fail_once(*args: object, **kwargs: object) -> None:
        service._reconcile_source = original  # type: ignore[method-assign]
        raise sqlite3.OperationalError('injected process failure before reconciliation')
    service._reconcile_source = fail_once  # type: ignore[method-assign]
    with pytest.raises(sqlite3.OperationalError):
        service.advance_run(run)
    service._reconcile_source = original  # type: ignore[method-assign]

    report = service.advance_run(run)
    assert report.status == 'succeeded'
    assert report.checkpoint.last_committed_sequence == 1
    assert repository.get_job_details(lease.job_id)['attempt'] == 1


def test_existing_worker_executes_and_reconciles_incremental_quality_job(tmp_path: Path) -> None:
    from fraudlens.csv_pipeline.worker import CsvPipelineWorker

    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('worker-event'))
    run = service.submit_manifest(_manifest(collection, 'worker-run', [('worker-source', source)]), [source])
    service.advance_run(run)
    worker = CsvPipelineWorker(
        repository, config_digest=CONFIG_DIGEST, stage_deadline_seconds=60, minimum_free_bytes=0,
    )

    assert worker.run_once()
    assert service.get_report(run).status == 'succeeded'
    assert service.get_report(run).incremental_totals.new == 1


def test_reconciliation_rollback_preserves_registry_and_checkpoint(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('event-1'))
    run = service.submit_manifest(_manifest(collection, 'rollback', [('export-1', source)]), [source])
    service.advance_run(run)
    lease = repository.claim_next()
    assert lease is not None
    job = repository.get_job_details(lease.job_id)
    assert job is not None
    ingest_and_publish(repository, lease, source, config_digest=CONFIG_DIGEST)
    with repository.connection() as connection:
        connection.execute(
            "CREATE TRIGGER fail_incremental_outcome BEFORE INSERT ON incremental_record_outcomes "
            "BEGIN SELECT RAISE(ABORT,'injected publication failure'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        service.advance_run(run)
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT last_committed_sequence FROM collection_generations WHERE collection_id=?',
            (collection,),
        ).fetchone()[0] == 0
        assert connection.execute(
            'SELECT count(*) FROM event_registry WHERE collection_id=?', (collection,),
        ).fetchone()[0] == 0
        connection.execute('DROP TRIGGER fail_incremental_outcome')
    report = service.advance_run(run)
    assert report.status == 'succeeded'
    assert report.incremental_totals.new == 1


def test_concurrent_run_admission_is_serialized_per_collection(tmp_path: Path) -> None:
    _, service, collection = _setup(tmp_path)
    source = _csv(_row('event-1'))
    one = service.submit_manifest(_manifest(collection, 'run-one', [('export-1', source)]), [source])
    assert one
    with pytest.raises(IncrementalIngestionError, match='COLLECTION_BUSY'):
        service.submit_manifest(_manifest(collection, 'run-two', [('export-2', _csv(_row('event-2')))]),
                                [_csv(_row('event-2'))])


def test_simultaneous_admissions_have_one_collection_writer(tmp_path: Path) -> None:
    _, service, collection = _setup(tmp_path)
    gate = Barrier(2)

    def submit(identity: str) -> str:
        source = _csv(_row(identity))
        gate.wait(timeout=5)
        try:
            service.submit_manifest(_manifest(collection, f'key-{identity}', [(identity, source)]), [source])
            return 'admitted'
        except IncrementalIngestionError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit, ('event-a', 'event-b')))
    assert sorted(results) == ['COLLECTION_BUSY', 'admitted']


def test_rebuild_and_verification_replay_match_incremental_generation(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    first = _csv(_row('event-1'), _row('event-2'))
    overlap = _csv(_row('event-2'), _row('event-3', '2024-01-01T00:00:00Z'))
    original = service.submit_manifest(
        _manifest(collection, 'original', [('export-1', first), ('export-2', overlap)]),
        [first, overlap],
    )
    _drive_run(repository, service, original)
    expected_digest = service.get_report(original).generation_digest

    replay = service.submit_manifest(
        _manifest(collection, 'verification', [('export-1', first), ('export-2', overlap)],
                  mode='verify_replay', replay_of=str(original)),
        [first, overlap],
    )
    _drive_run(repository, service, replay)
    assert service.get_report(replay).status == 'succeeded'
    assert service.get_report(replay).generation_digest == expected_digest

    rebuild = service.submit_manifest(
        _manifest(collection, 'rebuild', [('export-1', first), ('export-2', overlap)], mode='rebuild'),
        [first, overlap],
    )
    _drive_run(repository, service, rebuild)
    rebuilt = service.get_report(rebuild)
    assert rebuilt.status == 'succeeded'
    assert rebuilt.generation_digest == expected_digest
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == rebuilt.generation
