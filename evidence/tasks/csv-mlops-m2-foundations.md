# Feature 008 Phase 2 minimal foundations evidence

Date: 2026-12-08
Branch: `feature/csv-mlops-pipeline`
Starting HEAD: `6842ccd0a90f7a8bf2bcd992ead7d5afb494fbc3`
Feature: `specs/008-csv-mlops-pipeline`

## Prerequisites and scope

Read root `AGENTS.md`, `.specify/memory/constitution.md`, `original_idea.md`, `next_work.md`, Phase 1 [setup evidence](csv-mlops-setup.md), and Feature 008 specification, plan, architecture, data model, contracts, blockers, and tasks. `SPECIFY_FEATURE_DIRECTORY=specs/008-csv-mlops-pipeline` and `SPECIFY_FEATURE_NO_PERSIST=1` were set in the PowerShell session; no Spec Kit command is part of this implementation request.

T001-T003 were verified complete. The working branch is `feature/csv-mlops-pipeline`; the tracked tree has Phase 1 modifications and existing untracked user data, all preserved. The separate platform worktree remains at `36ddc24ce1963ad5778b0bd6c75dfd48ecd1504d`. No model or calibration data was opened. B2 remains unresolved and this phase does not use labels.

Environment: project `.venv` Python 3.14.10, pytest 9.2.0, Pydantic 2.14.3; uv 0.13.8, Node v24.21.0 and npm 11.19.0 from Phase 1 evidence. No package or lockfile change is authorized or needed for T004-T007.

## T004 - contract tests (RED)

Added `backend/tests/csv_pipeline/test_contracts.py`. Tests cover C1 UUIDs, lowercase exact-length SHA-256, valid explicit UTC ISO timestamps, closed enums, strict nonnegative integer attempts/counts and closed fields; C2 source/record/UTF-8 field limits; C9 printable ASCII idempotency key boundaries and fixed lease/heartbeat/attempt/deadline/SQLite timeout constants; plus disabled-by-default independent paths and loopback-only closed settings. Test inputs include upper/lower boundaries, malformed values, booleans/floats/string integers, extra keys, remote/wildcard origins and environment paths naming nonexistent model/label inputs.

Intended RED command: `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_contracts.py -q`. Observed result: collection fails with `ModuleNotFoundError: fraudlens.csv_pipeline.contracts`, the production contracts module that T005 is meant to add is absent. This is the expected missing-behavior RED, not an environment dependency failure; pytest and Pydantic are installed. Pytest also emitted existing cache permission/Windows path warnings. No GREEN or regression is claimed yet; T005 is next.

## T005 - contracts and settings (GREEN)

Added `contracts.py` with immutable `extra='forbid'` Pydantic contracts, strict nonnegative integer aliases, UUID/digest/timestamp validation, closed job/outcome enums, exact source/row/UTF-8 field caps, printable ASCII idempotency keys, and the C9 fixed execution/queue constants. `QualityCounts` reconciles counts; row record numbers start at one. Added side-effect-free `settings.py`: disabled by default, pipeline-only database and blob roots under ignored `data/processed/csv-mlops/`, exact loopback origins only, environment parsing for those settings, and no model/label path handling or file opens.

GREEN command: `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_contracts.py -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-m2-green` — **38 passed** on Python 3.14.10 / pytest 9.2.0 / Pydantic 2.14.3. The initial run using the global temp root was blocked by `PermissionError` on the existing `%LOCALAPPDATA%/Temp/pytest-of-IsidoraPopovicLUKOWA` directory; redirecting pytest's temporary root to the ignored repository `data/processed/` path fixed the environment issue. An initial test expectation incorrectly treated lowercase 64-hex `a` as invalid; corrected the test vector (not the validator), then all tests passed. The T004 missing-module RED was observed before implementation. No dependencies were added. Existing full-suite baseline remains as recorded in Phase 1 evidence; no full regression was run at this intermediate unit.

FR-001 scalar limit/closed contract checks, FR-004 fixed durable-operation settings, and FR-014 local-origin/closed settings boundaries have focused coverage. No app wiring or startup model/label access was introduced. T005 acceptance is satisfied; T006 is next.

## T006 - storage tests (RED)

Added `backend/tests/csv_pipeline/test_storage.py` before storage implementation. It covers content-addressed atomic blob bytes and concurrent identical writes; injected rename failure cleanup; upload persistence/idempotency/conflict and queue cap; singleton concurrent claims and stale lease fencing; rollback/no visible dataset or rows after an injected SQL failure; foreign keys, uniqueness, WAL and 5-second busy timeout; C4 count reconciliation, record number and default/max/invalid row pagination; and connection closure.

Intended RED command: `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_storage.py -q -x -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-t006-red`. Observed result: test collection fails at the intended missing implementation boundary, `ModuleNotFoundError: fraudlens.csv_pipeline.blobs`. The baseline environment's default pytest temp root is inaccessible, so this run uses a fresh ignored `data/processed/` temp root; no install or external data access occurred. During test authoring, independently recomputed the fixed test payload digest and corrected the expected digest before GREEN. No implementation or regression result is claimed yet. T006 test-first acceptance is satisfied; T007 is next.

## T007 - scoped storage implementation (GREEN)

Added `backend/migrations/csv_pipeline/V001__ingestion.sql`, `backend/src/fraudlens/csv_pipeline/repository.py`, and `blobs.py`. The migration is read only from the CSV pipeline migration directory and is transactionally recorded in a pipeline-specific migration ledger. It creates separate source blob, dataset, job, singleton execution lease, and row outcome tables with closed status/outcome/reason constraints, count checks, foreign keys and uniqueness. Initialization enables WAL; each short-lived connection enables foreign keys and a 5,000 ms busy timeout and closes in `finally`. A scope test applies the migration twice and verifies an existing investigation DB file remains byte-identical.

Blob writes hash exact bytes, stage beneath the same storage root, flush before `os.replace`, verify reads against the digest, and publish content-addressed relative paths. Writes serialize per resolved root within the process to handle concurrent identical Windows writes safely. Submission checks idempotency and queue bounds inside `BEGIN IMMEDIATE`, stores the blob before committing blob metadata/job, and uses SQLite as the authoritative durable receipt. Singleton lease claims, expiry requeue/failure, heartbeat renewal, attempt ceiling and generation fencing are transactional. Quality publication checks C4 counts/outcomes and commits the dataset, all row outcomes, job success and lease release in one DB transaction. Injected row insertion failure leaves no dataset or partial rows; an unreferenced source blob is allowed because no completed DB stage references it.

T006 first RED was the absent `blobs` module. The first integrated test run exposed the Windows concurrent-write race and two test expectation issues (the digest had been computed from a different newline byte sequence; the blob-count assertion included the address-prefix directory). The implementation now serializes writers per root; tests assert the exact CRLF payload digest and count files only. A later concurrent run caught a remaining same-process publication race; the shared per-root write lock fixed it. No contract or acceptance criterion was weakened.

Focused GREEN command (Python 3.14.10, pytest 9.2.0, Pydantic 2.14.3): `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_contracts.py backend/tests/csv_pipeline/test_storage.py -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-m2-final-4` — **70 passed**. `& .venv/Scripts/ruff.exe check backend` — **passed**. `git diff --check` and the added-file whitespace scan are recorded after final status review.

## Complete existing regression after T007

- `& .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-m2-backend-full-v2` — **blocked at collection**, 23 existing collection errors, including missing optional `numpy`/`httpx2` imports and the existing permission error at `data/artifacts/pytest-mapping-gate`. Full output is retained at ignored `data/processed/.csv-pipeline-m2-backend-full-v2.log`. This matches the Phase 1 baseline collection count; the focused new tests pass separately.
- `node web/node_modules/vitest/vitest.mjs run` — **failed at the existing baseline**, 19 files: 6 passed, 13 failed; 290 tests: 149 passed, 141 failed. Output is retained at ignored `data/processed/.csv-pipeline-m2-frontend-vitest-v2.log`. Failure categories and counts match Phase 1; no frontend files changed.
- `& 'C:\Program Files\nodejs\npm.cmd' --prefix web run build` — **passed** typecheck and production Vite build. Existing warning: the Three.js chunk exceeds 500 kB.
- `& .venv/Scripts/ruff.exe check backend` — **passed**.

FR-001 fixed limits and closed values, FR-004 queue/idempotency/lease storage primitives, FR-008 atomic durable quality publication and FR-014 loopback settings boundaries have focused implementation checks. No API/UI integration was part of T004-T007. SC-003's injected partial-quality-publication failure check passes, but prediction lineage and pinned replay digest checks are later work and SC-003 remains incomplete overall. No model/labels were opened, so B1/B2/B3/B4 and positive original-model checks remain unresolved. T004-T007 acceptance is complete; T008 can begin independently of model/calibration blockers, with the recorded M2 task-order finding still requiring review before M2.

Final hygiene: `git diff --check` returned 0; a UTF-8 whitespace scan across 12 added/edited text artifacts passed. Pytest logs and temporary directories are under ignored `data/processed/`. Final `git status` remained on `feature/csv-mlops-pipeline`; pre-existing untracked user entries (`T230-snapshot-completion-files.zip`, its SHA file, `fraud-demo/`, `output/`, and `~/`) remained present. No commit, push, merge, or platform-worktree change occurred.
