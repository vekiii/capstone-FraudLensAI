# Feature 010 implementation progress — T001–T010

**Date:** 2026-12-19  
**Branch:** `feature/010-incremental-csv-ingestion`  
**Base:** Feature 008 `6e171e5af2b0ce5a978a22adc330a33ae763e462`  
**Approval:** team approval recorded in [decision](../../specs/010-incremental-csv-ingestion/approval-decision.md).  
**Scope:** first ten implementation tasks requested by the user. Feature 008 and PR #13 gates remain separate.

## Implemented tasks

| Task | Result and evidence |
|---|---|
| T001 | Candidate Feature 010 and historical numbering recorded; team approval recorded in `approval-decision.md`. |
| T002 | Source/event identity, canonical fingerprint, first-wins conflicts, source-repeat, sequence/checkpoint, mutation serialization, recovery transaction, audit reuse, retention and manifest limits recorded in `approval-decision.md`. |
| T003 | Confirmed Feature 008 source ref and inspected its migrations, SQLite transaction conventions, quality publication, job retry/fencing, blob store, worker and contracts. Implementation is on a branch based on the Feature 008 source ref. |
| T004 | Added closed manifest/report contracts and negative validation tests. Initial RED collection failed on the missing report type; subsequent contract tests passed. |
| T005 | Added scoped foreign key, uniqueness, immutable event and rollback integration tests. A failing cross-collection relationship test led to a composite FK correction. |
| T006 | Added additive V009 migration. Clean initialization and simulated V008 upgrade preserve historical blob metadata. |
| T007 | Added canonical manifest/request digest binding, bounded contracts, report model and CLI path resolution. Local source paths are not included in the frozen manifest/report; path traversal, absolute input and size-limit tests are present. |
| T008 | Added transactional collection/run admission and simultaneous writer test with a barrier; only one mutation is admitted. |
| T009 | Same key/content returns the original run; changed request content conflicts. |
| T010 | Added manifest CLI input resolution for operator-root relative paths and existing blob digests, existing per-file size limit plus aggregate manifest limit, computed source hash, frozen occurrence order and producer identity checks. Tests cover same and changed bytes under an identity and equal bytes under different identities. |

## Verification observed so far

- Incremental contract, migration, ingestion and CLI tests: **23 passed**.
- `test_existing_worker_executes_and_reconciles_incremental_quality_job` and `test_rebuild_and_verification_replay_match_incremental_generation` are included in that count and passed.
- Full Feature 008 CSV pipeline regression: **452 passed in 205.23s**. The first run had 451 passes and one failure because the existing migration-list assertion ended at V008; after adding the expected additive V009 migration, the complete suite passed.
- Ruff over changed implementation and test files: **All checks passed**.
- `git diff --check`: passed at the progress review.
- The first pytest attempt failed during fixture setup because the workstation's default temp directory denied access. Rerun succeeded using workspace-local `.pytest-tmp`; this was environment setup, not a test failure.
- No hosted-runner verification is claimed. No changes were made to Feature 008 gate checkboxes or PR #13 review state.

## Known unfinished work and limits

Tasks T011 onward remain open and must not be inferred complete from the implementation scaffolding. Full CLI lifecycle, worker crash/restart matrix, concurrent identity races, lineage/privacy audit, full rebuild failure activation, broad compatibility contract assertions, performance measurements, full regression result, final convergence and independent review remain to be completed or explicitly verified. No commit, push or merge was performed.

## Next concrete step

Continue with T011 (ordinary quality-job linking and idempotent submission recovery), then proceed in dependency order only within the approved Feature 010 scope. No release/merge gate is implied by local checks.
