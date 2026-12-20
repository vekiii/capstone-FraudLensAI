from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import UUID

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
    assert second_report.quality_totals.duplicate_count == 0

    changed = _csv(_row('event-1', amount='99.00'))
    conflict_manifest = _manifest(collection, 'run-conflict', [('export-3', changed)])
    conflict_run = service.submit_manifest(conflict_manifest, [changed])
    _drive_run(repository, service, conflict_run)
    conflict_report = service.get_report(conflict_run)
    assert conflict_report.status == 'succeeded_with_conflicts'
    assert conflict_report.incremental_totals.conflict_prior == 1
    with repository.connection() as connection:
        winner = connection.execute(
            "SELECT canonical_fingerprint,first_run_id,first_source_ordinal,first_record_number "
            "FROM event_registry WHERE collection_id=? AND event_id='event-1'",
            (collection,),
        ).fetchone()
    assert winner['canonical_fingerprint'] != '0' * 64
    assert winner['first_run_id'] == str(first_run)
    assert winner['first_source_ordinal'] == 1
    assert winner['first_record_number'] == 1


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


def test_late_events_are_accepted_and_checkpoint_follows_manifest_sequence(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    first = _csv(_row('newer-event', '2026-01-02T00:00:00Z'))
    late = _csv(_row('late-event', '2020-01-02T00:00:00Z'))
    late_repeat_reencoded = _csv(_row('late-event', '2020-01-01T19:00:00-05:00'))
    run = service.submit_manifest(
        _manifest(collection, 'out-of-order', [
            ('newer-source', first), ('late-source', late), ('late-repeat', late_repeat_reencoded),
        ]),
        [first, late, late_repeat_reencoded],
    )
    _drive_run(repository, service, run)
    report = service.get_report(run)

    assert report.status == 'succeeded'
    assert report.checkpoint.last_committed_sequence == 3
    assert report.incremental_totals.new == 2
    assert report.incremental_totals.duplicate_prior == 1
    with repository.connection() as connection:
        committed = connection.execute(
            'SELECT generation_sequence,status FROM run_sources WHERE run_id=? ORDER BY generation_sequence',
            (str(run),),
        ).fetchall()
        late_row = connection.execute(
            "SELECT disposition FROM incremental_record_outcomes WHERE run_id=? AND event_id='late-event' "
            'ORDER BY source_ordinal,record_number', (str(run),),
        ).fetchall()
    assert [tuple(row) for row in committed] == [(1, 'committed'), (2, 'committed'), (3, 'committed')]
    assert [row['disposition'] for row in late_row] == ['new', 'duplicate_prior']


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


@pytest.mark.parametrize('crash_after_submit', [False, True], ids=['before-submit', 'after-submit'])
def test_quality_job_submission_retry_resolves_to_one_ordinary_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crash_after_submit: bool,
) -> None:
    from fraudlens.csv_pipeline.contracts import JobKind

    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('submission-event'))
    run = service.submit_manifest(
        _manifest(collection, f'submission-{crash_after_submit}', [('source-1', source)]), [source])
    original_submit = repository.submit_upload
    injected = False

    def crash_once(*args: object, **kwargs: object) -> object:
        nonlocal injected
        if not injected:
            injected = True
            if crash_after_submit:
                original_submit(*args, **kwargs)
            raise RuntimeError('injected process crash around quality submission')
        return original_submit(*args, **kwargs)

    monkeypatch.setattr(repository, 'submit_upload', crash_once)
    with pytest.raises(RuntimeError, match='injected process crash'):
        service.advance_run(run)
    monkeypatch.setattr(repository, 'submit_upload', original_submit)

    report = service.advance_run(run)
    with repository.connection() as connection:
        jobs = connection.execute(
            "SELECT id,kind,idempotency_key FROM jobs WHERE idempotency_key LIKE ?",
            (f'incremental-{run}-%',),
        ).fetchall()
        occurrence = connection.execute(
            'SELECT quality_job_id FROM run_sources WHERE run_id=?', (str(run),),
        ).fetchone()
    assert len(jobs) == 1
    assert jobs[0]['kind'] == JobKind.QUALITY.value
    assert jobs[0]['idempotency_key'] == f'incremental-{run}-1'
    assert occurrence['quality_job_id'] == jobs[0]['id']
    assert report.status == 'running'


def test_lost_reconciliation_acknowledgement_does_not_repeat_committed_effects(
    tmp_path: Path,
) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('lost-ack-event'))
    run = service.submit_manifest(_manifest(collection, 'lost-ack', [('source-1', source)]), [source])
    service.advance_run(run)
    lease = repository.claim_next()
    assert lease is not None
    ingest_and_publish(repository, lease, source, config_digest=CONFIG_DIGEST)
    original = service._reconcile_source
    failed_after_commit = False

    def lose_ack(*args: object, **kwargs: object) -> None:
        nonlocal failed_after_commit
        original(*args, **kwargs)
        if not failed_after_commit:
            failed_after_commit = True
            raise sqlite3.OperationalError('injected lost acknowledgement')

    service._reconcile_source = lose_ack  # type: ignore[method-assign]
    with pytest.raises(sqlite3.OperationalError, match='lost acknowledgement'):
        service.advance_run(run)
    service._reconcile_source = original  # type: ignore[method-assign]
    report = service.advance_run(run)

    assert report.status == 'succeeded'
    assert report.checkpoint.last_committed_sequence == 1
    assert report.incremental_totals.new == 1
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT count(*) FROM incremental_record_outcomes WHERE run_id=?', (str(run),),
        ).fetchone()[0] == 1
        assert connection.execute(
            'SELECT count(*) FROM event_registry WHERE collection_id=?', (collection,),
        ).fetchone()[0] == 1


def test_crash_before_next_quality_submission_resumes_at_next_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository, service, collection = _setup(tmp_path)
    first = _csv(_row('first-source-event'))
    second = _csv(_row('second-source-event'))
    run = service.submit_manifest(
        _manifest(collection, 'next-source-recovery', [('source-1', first), ('source-2', second)]),
        [first, second],
    )
    service.advance_run(run)
    first_lease = repository.claim_next()
    assert first_lease is not None
    ingest_and_publish(repository, first_lease, first, config_digest=CONFIG_DIGEST)
    original_submit = repository.submit_upload

    def crash_before_second(*args: object, **kwargs: object) -> object:
        if kwargs.get('idempotency_key') == f'incremental-{run}-2':
            raise RuntimeError('injected crash before next source submission')
        return original_submit(*args, **kwargs)

    monkeypatch.setattr(repository, 'submit_upload', crash_before_second)
    with pytest.raises(RuntimeError, match='before next source submission'):
        service.advance_run(run)
    assert service.get_report(run).checkpoint.last_committed_sequence == 1
    monkeypatch.setattr(repository, 'submit_upload', original_submit)
    resumed = service.advance_run(run)
    assert resumed.checkpoint.last_committed_sequence == 1
    with repository.connection() as connection:
        jobs = connection.execute(
            'SELECT id,idempotency_key FROM jobs WHERE idempotency_key LIKE ? ORDER BY idempotency_key',
            (f'incremental-{run}-%',),
        ).fetchall()
    assert {row['idempotency_key'] for row in jobs} == {
        f'incremental-{run}-1', f'incremental-{run}-2',
    }
    assert len(jobs) == 2


def test_queue_capacity_is_retryable_and_terminal_quality_failure_blocks_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fraudlens.csv_pipeline.contracts import MAX_ATTEMPTS
    from fraudlens.csv_pipeline.repository import QueueCapacityError

    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('lifecycle-event'))
    run = service.submit_manifest(_manifest(collection, 'lifecycle', [('source-1', source)]), [source])
    original_submit = repository.submit_upload
    monkeypatch.setattr(repository, 'submit_upload', lambda *args, **kwargs: (_ for _ in ()).throw(
        QueueCapacityError('full')))
    failed = service.advance_run(run)
    assert failed.status == 'failed_retryable'
    assert failed.checkpoint.last_committed_sequence == 0
    monkeypatch.setattr(repository, 'submit_upload', original_submit)
    queued = service.advance_run(run)
    assert queued.status == 'running'
    job_id = queued.sources[0].quality_job_id
    assert job_id is not None

    with repository.connection() as connection:
        connection.execute(
            "UPDATE jobs SET status='failed',attempt=? WHERE id=?", (MAX_ATTEMPTS, str(job_id)),
        )
    blocked = service.advance_run(run)
    assert blocked.status == 'blocked'
    assert blocked.checkpoint.last_committed_sequence == 0
    assert service.advance_run(run).status == 'blocked'


def test_failed_quality_attempt_resumes_same_logical_run_and_advances_checkpoint(
    tmp_path: Path,
) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('retryable-event'))
    run = service.submit_manifest(_manifest(collection, 'retryable-run', [('source-1', source)]), [source])
    queued = service.advance_run(run)
    quality_job_id = queued.sources[0].quality_job_id
    assert quality_job_id is not None
    lease = repository.claim_next()
    assert lease is not None and str(lease.job_id) == str(quality_job_id)
    repository.fail_execution(lease, reason='INJECTED_WORKER_FAILURE')

    retrying = service.advance_run(run)
    assert retrying.run_id == run
    assert retrying.status == 'running'
    assert retrying.checkpoint.last_committed_sequence == 0
    assert retrying.sources[0].quality_job_id == quality_job_id
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT count(*) FROM jobs WHERE id=?', (str(quality_job_id),),
        ).fetchone()[0] == 1
        assert connection.execute(
            'SELECT count(*) FROM retry_operations WHERE job_id=?', (str(quality_job_id),),
        ).fetchone()[0] == 1

    worker_lease = repository.claim_next()
    assert worker_lease is not None and worker_lease.job_id == lease.job_id
    ingest_and_publish(repository, worker_lease, source, config_digest=CONFIG_DIGEST)
    complete = service.advance_run(run)
    assert complete.status == 'succeeded'
    assert complete.checkpoint.last_committed_sequence == 1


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


def test_incremental_run_reuses_ordinary_quality_job_and_preserves_file_counts(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('ordinary-reuse-event'))
    ordinary_job = repository.submit_upload(source, idempotency_key='ordinary-quality-job')
    lease = repository.claim_next()
    assert lease is not None and str(lease.job_id) == str(ordinary_job.id)
    ingest_and_publish(repository, lease, source, config_digest=CONFIG_DIGEST)
    ordinary = repository.get_job_details(ordinary_job.id)
    assert ordinary is not None and ordinary['status'] == 'succeeded'
    dataset_before = repository.get_dataset(ordinary['dataset_id'])
    row_outcomes_before = repository.list_row_outcomes(ordinary['dataset_id'])

    run = service.submit_manifest(_manifest(collection, 'ordinary-reuse', [('source-1', source)]), [source])
    _drive_run(repository, service, run)
    report = service.get_report(run)
    incremental_source = report.sources[0]

    assert str(incremental_source.quality_job_id) == str(ordinary_job.id)
    assert report.quality_totals.accepted_count == dataset_before['accepted_count'] == 1
    assert report.quality_totals.rejected_count == dataset_before['rejected_count'] == 0
    assert report.quality_totals.duplicate_count == dataset_before['duplicate_count'] == 0
    assert len(row_outcomes_before.items) == 1
    assert report.incremental_totals.new == 1
    assert report.incremental_totals.duplicate_prior == 0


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


def test_registry_insert_race_rereads_winner_without_overwriting_it(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('race-event'))
    run = service.submit_manifest(_manifest(collection, 'registry-race', [('source-1', source)]), [source])
    service.advance_run(run)
    lease = repository.claim_next()
    assert lease is not None
    job = repository.get_job_details(lease.job_id)
    assert job is not None
    ingest_and_publish(repository, lease, source, config_digest=CONFIG_DIGEST)
    with repository.connection() as connection:
        connection.execute(
            "CREATE TRIGGER inject_registry_winner BEFORE INSERT ON event_registry "
            "WHEN NEW.event_id='race-event' BEGIN "
            "INSERT INTO event_registry(collection_id,generation_no,event_id,canonical_fingerprint,"
            "first_run_id,first_source_ordinal,first_record_number,created_at_utc) "
            f"VALUES (NEW.collection_id,NEW.generation_no,NEW.event_id,'{'f' * 64}',NEW.first_run_id,"
            "NEW.first_source_ordinal,NEW.first_record_number,NEW.created_at_utc); END",
        )

    report = service.advance_run(run)
    with repository.connection() as connection:
        winner = connection.execute(
            'SELECT canonical_fingerprint,first_run_id FROM event_registry '
            'WHERE collection_id=? AND event_id=?', (collection, 'race-event'),
        ).fetchone()
        outcome = connection.execute(
            'SELECT disposition,matched_first_run_id FROM incremental_record_outcomes WHERE run_id=?',
            (str(run),),
        ).fetchone()

    assert report.status == 'succeeded_with_conflicts'
    assert winner['canonical_fingerprint'] == 'f' * 64
    assert outcome['disposition'] == 'conflict_prior'
    assert outcome['matched_first_run_id'] == winner['first_run_id']


@pytest.mark.parametrize('first_mode', ['append', 'rebuild'], ids=['append-first', 'rebuild-first'])
def test_concurrent_append_and_rebuild_admission_have_one_writer(
    tmp_path: Path, first_mode: str,
) -> None:
    repository, service, collection = _setup(tmp_path)
    historical = _csv(_row('historical-event'))
    seed = service.submit_manifest(
        _manifest(collection, 'historical-seed', [('historical-source', historical)]), [historical])
    _drive_run(repository, service, seed)
    barrier = Barrier(2)
    append_source = _csv(_row(f'admission-{first_mode}'))

    def submit(mode: str) -> tuple[str, str | None]:
        barrier.wait(timeout=5)
        try:
            if mode == 'rebuild':
                values = [('historical-source', historical)]
                bytes_list = [historical]
            else:
                values = [(f'{first_mode}-{mode}', append_source)]
                bytes_list = [append_source]
            result = service.submit_manifest(
                _manifest(collection, f'{first_mode}-{mode}', values, mode=mode), bytes_list,
            )
            return 'admitted', str(result)
        except IncrementalIngestionError as exc:
            return exc.code, None

    modes = (first_mode, 'rebuild' if first_mode == 'append' else 'append')
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(submit, modes))
    assert sorted(result[0] for result in results) == ['COLLECTION_BUSY', 'admitted']
    admitted = next(run_id for status, run_id in results if status == 'admitted')
    assert admitted is not None
    with repository.connection() as connection:
        assert connection.execute(
            "SELECT count(*) FROM ingestion_runs WHERE collection_id=? "
            "AND status IN ('queued','running','failed_retryable','blocked')", (collection,),
        ).fetchone()[0] == 1


def test_simultaneous_duplicate_event_race_has_one_immutable_registry_effect(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    source_a = _csv(_row('competing-event', amount='10.00'))
    source_b = _csv(_row('competing-event', timestamp='2026-01-01T19:00:00-05:00', amount='10.00'))
    barrier = Barrier(2)

    def compete(identity: str, source: bytes) -> tuple[str, str | None]:
        barrier.wait(timeout=5)
        try:
            run = service.submit_manifest(
                _manifest(collection, f'competing-{identity}', [(identity, source)]), [source])
            return str(run), identity
        except IncrementalIngestionError as exc:
            return exc.code, identity

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda values: compete(*values),
                                    (('producer-a', source_a), ('producer-b', source_b))))
    assert sorted(result[0] == 'COLLECTION_BUSY' for result in results) == [False, True]
    admitted_status, winner_identity = next(
        (status, identity) for status, identity in results if status != 'COLLECTION_BUSY'
    )
    assert winner_identity is not None
    loser_identity = 'producer-b' if winner_identity == 'producer-a' else 'producer-a'
    loser_source = source_b if loser_identity == 'producer-b' else source_a
    run_a = UUID(admitted_status)
    _drive_run(repository, service, run_a)
    run_b = service.submit_manifest(
        _manifest(collection, f'competing-{loser_identity}', [(loser_identity, loser_source)]), [loser_source])
    _drive_run(repository, service, run_b)
    report = service.get_report(run_b)
    with repository.connection() as connection:
        registry_count = connection.execute(
            'SELECT count(*) FROM event_registry WHERE collection_id=? AND event_id=?',
            (collection, 'competing-event'),
        ).fetchone()[0]
        winner = connection.execute(
            'SELECT first_run_id FROM event_registry WHERE collection_id=? AND event_id=?',
            (collection, 'competing-event'),
        ).fetchone()[0]

    assert report.incremental_totals.duplicate_prior == 1
    assert registry_count == 1
    assert winner == str(run_a)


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
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == service.get_report(original).generation

    rebuild = service.submit_manifest(
        _manifest(collection, 'rebuild', [('export-1', first), ('export-2', overlap)], mode='rebuild'),
        [first, overlap],
    )
    _drive_run(repository, service, rebuild)
    with repository.connection() as connection:
        original_jobs = connection.execute(
            'SELECT ordinal,quality_job_id FROM run_sources WHERE run_id=? ORDER BY ordinal',
            (str(original),),
        ).fetchall()
        rebuild_jobs = connection.execute(
            'SELECT ordinal,quality_job_id FROM run_sources WHERE run_id=? ORDER BY ordinal',
            (str(rebuild),),
        ).fetchall()
    assert [row['quality_job_id'] for row in rebuild_jobs] == [
        row['quality_job_id'] for row in original_jobs
    ]
    _drive_run(repository, service, rebuild)
    rebuilt = service.get_report(rebuild)
    assert rebuilt.status == 'succeeded'
    assert rebuilt.generation_digest == expected_digest
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == rebuilt.generation
        original_events = connection.execute(
            'SELECT event_id,canonical_fingerprint FROM event_registry '
            'WHERE collection_id=? AND generation_no=? ORDER BY event_id',
            (collection, service.get_report(original).generation),
        ).fetchall()
        rebuilt_events = connection.execute(
            'SELECT event_id,canonical_fingerprint FROM event_registry '
            'WHERE collection_id=? AND generation_no=? ORDER BY event_id',
            (collection, rebuilt.generation),
        ).fetchall()
        original_outcomes = connection.execute(
            'SELECT s.generation_sequence,o.record_number,o.disposition,o.event_id,o.canonical_fingerprint '
            'FROM incremental_record_outcomes o JOIN run_sources s '
            'ON s.run_id=o.run_id AND s.ordinal=o.source_ordinal '
            'WHERE o.collection_id=? AND o.generation_no=? ORDER BY s.generation_sequence,o.record_number',
            (collection, service.get_report(original).generation),
        ).fetchall()
        rebuilt_outcomes = connection.execute(
            'SELECT s.generation_sequence,o.record_number,o.disposition,o.event_id,o.canonical_fingerprint '
            'FROM incremental_record_outcomes o JOIN run_sources s '
            'ON s.run_id=o.run_id AND s.ordinal=o.source_ordinal '
            'WHERE o.collection_id=? AND o.generation_no=? ORDER BY s.generation_sequence,o.record_number',
            (collection, rebuilt.generation),
        ).fetchall()
    assert [tuple(row) for row in original_events] == [tuple(row) for row in rebuilt_events]
    assert [tuple(row) for row in original_outcomes] == [tuple(row) for row in rebuilt_outcomes]


def test_rebuild_requires_the_complete_ordered_active_source_history(tmp_path: Path) -> None:
    repository, service, collection = _setup(tmp_path)
    first = _csv(_row('history-1'))
    second = _csv(_row('history-2'))
    original = service.submit_manifest(
        _manifest(collection, 'history', [('history-source-1', first), ('history-source-2', second)]),
        [first, second],
    )
    _drive_run(repository, service, original)
    active_before = service.get_report(original).generation
    incomplete = _manifest(collection, 'incomplete-rebuild', [('history-source-2', second)], mode='rebuild')

    with pytest.raises(IncrementalIngestionError, match='REBUILD_SOURCE_SET_MISMATCH'):
        service.submit_manifest(incomplete, [second])
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == active_before
        assert connection.execute(
            "SELECT count(*) FROM collection_generations WHERE collection_id=? AND status='building'",
            (collection,),
        ).fetchone()[0] == 0


def test_failed_rebuild_keeps_previous_generation_active(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('failed-rebuild-event'))
    original = service.submit_manifest(
        _manifest(collection, 'failed-rebuild-original', [('source-1', source)]), [source])
    _drive_run(repository, service, original)
    previous_generation = service.get_report(original).generation
    rebuild = service.submit_manifest(
        _manifest(collection, 'failed-rebuild', [('source-1', source)], mode='rebuild'), [source])
    service.advance_run(rebuild)
    original_verify = service._verify_quality

    def fail_validation(*args: object, **kwargs: object):
        raise IncrementalIngestionError('INJECTED_REBUILD_QUALITY_FAILURE')

    monkeypatch.setattr(service, '_verify_quality', fail_validation)
    blocked = service.advance_run(rebuild)
    assert blocked.status == 'blocked'
    assert blocked.sources[0].safe_error_code == 'INJECTED_REBUILD_QUALITY_FAILURE'
    monkeypatch.setattr(service, '_verify_quality', original_verify)
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == previous_generation
        assert connection.execute(
            'SELECT status FROM collection_generations WHERE collection_id=? AND generation_no=?',
            (collection, blocked.generation),
        ).fetchone()[0] == 'building'


def test_rebuild_digest_mismatch_is_terminal_and_never_activates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('digest-rebuild-event'))
    original = service.submit_manifest(
        _manifest(collection, 'digest-original', [('source-1', source)]), [source])
    _drive_run(repository, service, original)
    previous_generation = service.get_report(original).generation
    rebuild = service.submit_manifest(
        _manifest(collection, 'digest-rebuild', [('source-1', source)], mode='rebuild'), [source])
    original_finish = service._finish_run

    def compare_against_corrupted_expected(run_id: str):
        with repository.connection() as connection:
            connection.execute(
                "UPDATE collection_generations SET result_digest=? WHERE collection_id=? AND generation_no=?",
                ('0' * 64, collection, previous_generation),
            )
        return original_finish(run_id)

    monkeypatch.setattr(service, '_finish_run', compare_against_corrupted_expected)
    _drive_run(repository, service, rebuild)

    report = service.get_report(rebuild)
    assert report.status == 'failed_terminal'
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT safe_error_code FROM ingestion_runs WHERE run_id=?', (str(rebuild),),
        ).fetchone()[0] == 'REBUILD_DIGEST_MISMATCH'
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == previous_generation
        assert connection.execute(
            'SELECT status FROM collection_generations WHERE collection_id=? AND generation_no=?',
            (collection, report.generation),
        ).fetchone()[0] == 'failed'


def test_verification_replay_rejects_different_frozen_sources_and_keeps_active_state(
    tmp_path: Path,
) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row('replay-original'))
    original = service.submit_manifest(
        _manifest(collection, 'replay-original-run', [('source-1', source)]), [source])
    _drive_run(repository, service, original)
    active_before = service.get_report(original).generation
    changed = _csv(_row('replay-changed'))
    replay = _manifest(
        collection, 'replay-changed-run', [('source-1', changed)],
        mode='verify_replay', replay_of=str(original),
    )

    with pytest.raises(IncrementalIngestionError, match='REPLAY_INPUT_MISMATCH'):
        service.submit_manifest(replay, [changed])
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == active_before
        assert connection.execute(
            "SELECT count(*) FROM collection_generations WHERE collection_id=? AND status='building'",
            (collection,),
        ).fetchone()[0] == 0


@pytest.mark.parametrize('crash_point', ['before-activation', 'during-activation', 'after-activation'])
def test_rebuild_activation_crash_preserves_or_recovers_atomic_pointer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, crash_point: str,
) -> None:
    repository, service, collection = _setup(tmp_path)
    source = _csv(_row(f'activation-{crash_point}'))
    original = service.submit_manifest(
        _manifest(collection, f'active-{crash_point}', [('source-1', source)]), [source])
    _drive_run(repository, service, original)
    previous_generation = service.get_report(original).generation
    rebuild = service.submit_manifest(
        _manifest(collection, f'rebuild-{crash_point}', [('source-1', source)], mode='rebuild'), [source])
    service.advance_run(rebuild)

    original_finish = service._finish_run
    if crash_point == 'before-activation':
        def fail_before(run_id: str):
            raise sqlite3.OperationalError('injected crash before activation transaction')
        monkeypatch.setattr(service, '_finish_run', fail_before)
        with pytest.raises(sqlite3.OperationalError, match='before activation'):
            service.advance_run(rebuild)
    elif crash_point == 'during-activation':
        with repository.connection() as connection:
            connection.execute(
                "CREATE TRIGGER fail_active_pointer BEFORE UPDATE OF active_generation_no "
                "ON ingestion_collections BEGIN SELECT RAISE(ABORT,'injected activation failure'); END"
            )
        with pytest.raises(sqlite3.IntegrityError, match='injected activation failure'):
            service.advance_run(rebuild)
        with repository.connection() as connection:
            connection.execute('DROP TRIGGER fail_active_pointer')
    else:
        def lose_activation_ack(run_id: str):
            original_finish(run_id)
            raise sqlite3.OperationalError('injected lost activation acknowledgement')
        monkeypatch.setattr(service, '_finish_run', lose_activation_ack)
        with pytest.raises(sqlite3.OperationalError, match='lost activation acknowledgement'):
            service.advance_run(rebuild)

    with repository.connection() as connection:
        active_before_recovery = connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0]
    if crash_point == 'after-activation':
        assert active_before_recovery == service.get_report(rebuild).generation
        assert service.advance_run(rebuild).status == 'succeeded'
    else:
        assert active_before_recovery == previous_generation
        monkeypatch.setattr(service, '_finish_run', original_finish)
        recovered = service.advance_run(rebuild)
        assert recovered.status == 'succeeded'
    with repository.connection() as connection:
        assert connection.execute(
            'SELECT active_generation_no FROM ingestion_collections WHERE collection_id=?', (collection,),
        ).fetchone()[0] == service.get_report(rebuild).generation
