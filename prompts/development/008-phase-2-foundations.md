# Original development request - Feature 008 Phase 2

Date: 2026-12-08

Execute **Phase 2: Minimal Foundations (T004-T007)** for `008-csv-mlops-pipeline`. Implement, test, and validate; do not generate another plan.

## Initialization

Before any Spec Kit commands, set:

```powershell
$env:SPECIFY_FEATURE_DIRECTORY = 'specs/008-csv-mlops-pipeline'
$env:SPECIFY_FEATURE_NO_PERSIST = '1'
```

Read `next_work.md`, Phase 1 evidence, repository instructions, and the feature specification, design, data model, contracts, and tasks. Verify Phase 1 prerequisites before proceeding.

## Implementation sequence

- **T004 - Contract tests (RED):** Create `backend/tests/csv_pipeline/test_contracts.py`. Test C1/C2/C9: UUIDs, lowercase 64-hex SHA-256 digests, explicit UTC ISO timestamps, closed enums, nonnegative integer counts/attempts, and rejection of unknown fields. Enforce all specified limits: 10,485,760 source bytes, 100,000 records, 65,536 decoded UTF-8 bytes per field, one active execution lease, 10 pending/running queue entries, printable ASCII idempotency keys of length 1-128, 60s lease, 10s heartbeat, 3 attempts, 120s stage deadline, and 5s busy timeout.
- **T005 - Contracts and settings (GREEN):** Implement `contracts.py` and `settings.py` under `backend/src/fraudlens/csv_pipeline/`. Use closed Pydantic contracts, fixed limits, disabled-by-default configuration, independent database/storage root, and loopback origins. Do not load models or labels on startup. Pass T004.
- **T006 - Storage tests (RED):** Create `backend/tests/csv_pipeline/test_storage.py`. Test SQLite/blob publication, foreign keys, uniqueness, failure-before-commit, stale fencing, connection closure, and idempotency. Enforce C4: `source_count = accepted_count + rejected_count + duplicate_count`, `record_number >= 1`, and row page limits of 1-500 with default 100.
- **T007 - Storage implementation (GREEN):** Implement `backend/migrations/csv_pipeline/V001__ingestion.sql`, `repository.py`, and `blobs.py`. Provide scoped migrations, content-addressed blobs, atomic same-volume rename, database-authoritative completion, foreign keys, WAL, 5s busy timeout, and reliable connection closure. Pass T006 without modifying the investigation database.

## Execution constraints

- Execute in order: T004 -> T005 -> T006 -> T007.
- Preserve the platform branch, existing application behavior, and tracked/untracked work.
- Observe and record genuine RED before implementing corresponding GREEN behavior.
- Test boundary values, invalid inputs, failure paths, and concurrency guarantees.
- Do not weaken tests, contracts, scalar constraints, trusted hashes, or independence rules.
- No actual calibration/evaluation reads until B2 resolution and frozen authorization.
- Synthetic tests cannot close required positive original-model checks.
- No unrelated refactoring, unnecessary dependencies, automatic commits, pushes, or merges.
- Do not implement registries, calibration, monitoring, or subsequent phases.

## Verification and completion

After each implementation unit:

1. Validate the applicable acceptance criteria: FR-001, FR-004, FR-008, FR-014, SC-003.
2. Record intended RED, observed RED/GREEN, regression results, commands, versions, limitations, and review findings in milestone evidence.
3. Update `next_work.md` with actual progress.
4. Mark tasks complete only when their acceptance criteria are demonstrably satisfied.

Run the complete existing regression suite after T007.

Finish with task statuses, changed files, test results, unresolved blockers, and Phase 3 readiness.

**Stop after T007. Do not expand scope or bypass blockers.**
