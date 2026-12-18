# Feature 008 Phase 3 ingestion and quality evidence

Date: 2026-12-08
Branch: `feature/csv-mlops-pipeline`
Feature: `specs/008-csv-mlops-pipeline`
Original request: [Phase 3 prompt](../../prompts/development/008-phase-3-ingestion-quality.md)

## Context and boundaries

Read the current `next_work.md`, root `AGENTS.md`, Phase 1 setup and Phase 2 foundations evidence, Feature 008 specification, plan, architecture, research, data model, CSV/quality and API contracts, and task list. Set `SPECIFY_FEATURE_DIRECTORY=specs/008-csv-mlops-pipeline` and `SPECIFY_FEATURE_NO_PERSIST=1`; no Spec Kit commands were needed. Verified branch `feature/csv-mlops-pipeline` and retained all pre-existing tracked/untracked work. No branch/commit/push/merge occurred. No package or lockfile changed. The separate platform worktree was untouched.

T004-T007 prerequisites are complete. B1-B4 and especially B2 remain recorded in `specs/008-csv-mlops-pipeline/blockers.md`; Phase 3 read no model, labels, calibration data, evaluation data or research validators. The new code imports no ML/model/label facilities. No route or frontend was implemented.

## T008 - parser and quality tests

Added `backend/tests/csv_pipeline/test_quality.py` with coverage of UTF-8/BOM, exact headers and forbidden labels, strict quoted CSV and newline parsing, logical numbering, malformed structure, source/record/field caps, C3 identifier/text/amount/timestamp limits, explicit timezone normalization, exact Decimal values, precedence, first-valid identity ownership, duplicate/conflict outcomes, stable hashes and C4 count reconciliation. Integration tests verify structural failures mark the fenced job failed with no datasets/rows and successful quality output commits atomically through the existing repository.

Intended RED: `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_quality.py -q -x -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-t008-red-3` failed at collection with the expected `ModuleNotFoundError` for missing `fraudlens.csv_pipeline.ingestion`. An earlier test-authoring attempt had an ANSI encoding syntax error; it was corrected before recording the intended RED and is not counted as the task RED.

GREEN after T010: focused command below passed **98 tests** across quality, Phase 2 contracts and storage. Ruff passed. No requirement was weakened.

## T009 - HTTP contract tests (intentionally RED, routes out of scope)

Added `backend/tests/csv_pipeline/test_upload_api.py`. It freezes default-disabled route behavior, raw-body upload envelope, allowed-origin/custom-header checks, idempotency key boundaries, body/media/byte limits, idempotent/conflicting retries, pending null totals, pagination bounds, pending retry, queue cap, unknown-resource safety and error disclosure. Enabled-lane test setup uses only temporary pipeline roots.

RED command: `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_upload_api.py -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-t009-final-red --maxfail=10` observed **10 expected failures before maxfail, 2 passed**. Missing behavior is the intentionally unimplemented HTTP router/app wiring: disabled paths return the existing generic `case_not_found`, and enabling `CSV_PIPELINE_ENABLED` currently has no effect in `create_app`. Starlette emitted its existing `httpx` deprecation warning. No route behavior was added in T010. Remaining coverage for worker-produced terminal states and committed multi-page retrieval depends on worker/API integration and remains for subsequent tasks.

## T010 - strict ingestion and deterministic quality

Added `ingestion.py` and `quality.py`; extended `repository.py` with fenced `fail_execution`. Ingestion validates media, original-byte cap, strict UTF-8/BOM, RFC-style quote/escape placement and LF/CRLF endings, exact label-free header, maximum records and UTF-8 field bytes. It retains exact source bytes/hash. Quality applies C3 with full-string rules, precise `Decimal`, permitted-only whitespace trimming, explicit-offset timestamps canonicalized to UTC microseconds, fixed first-reason precedence, first-valid ID ownership, exact duplicates and ID conflicts. Row outcomes omit raw values. `ingest_and_publish` computes deterministic stage digests and uses the existing single-transaction/fenced repository publication; structural failure durably fails the fenced job without publishing a dataset or partial rows.

GREEN: `& .venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_contracts.py backend/tests/csv_pipeline/test_storage.py backend/tests/csv_pipeline/test_quality.py -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-m1-final-check` — **98 passed**. `& .venv/Scripts/ruff.exe check backend` — passed. Test boundary run covers 100,001 records (whole-file `ROW_LIMIT`), 65,536/65,537 decoded bytes, 10,485,761 source bytes, C3 limits, BOM and malformed quoting. Atomic success/failure behavior is verified against temporary isolated SQLite/blob paths.

### 10,000-record performance probe

Reproducible synthetic probe script: ignored `data/processed/.csv_pipeline_bench_m1.py`; it creates 8,000 accepted unique rows, 1,000 rejected invalid identities and 1,000 exact duplicates (source 852,276 bytes), then parses, assesses and persists through the dedicated repository. Environment: Windows 11 build 26300; Python 3.14.10; Intel Core i5-1335U, 12 logical processors; available RAM could not be queried because Windows CIM access is denied. pytest 9.2.0, Pydantic 2.14.3, FastAPI 0.162.4, Ruff 0.17.4, Node 24.21.0, npm 11.19.0.

Observed latest probe: parse 0.3307s; quality 1.2601s; repository initialization, source receipt and publication add 0.4969s (publication call itself 0.1731s); total from parser start through persisted result 2.0877s. Accepted/rejected/duplicate: 8,000/1,000/1,000. `tracemalloc` peak during parse+quality: 13,235,063 bytes (~12.6 MiB), excluding native/runtime allocations. This is a parser/quality/SQLite benchmark, not browser/API end-to-end SC-001 evidence. The persistent probe output is under ignored `data/processed/.csv-pipeline-bench-20261208b/`.

## Regressions and limits

- Focused Phase 2 + T008 suite: 98 passed.
- `ruff check backend`: passed.
- Full backend regression excluding intentional T009 API RED still fails collection with 23 existing errors, including unavailable `httpx2` imports and `PermissionError` for `data/artifacts/pytest-mapping-gate`; this matches Phase 1/2 evidence. No backend regression tests execute after collection abort.
- Full frontend Vitest: **141 failed, 149 passed** (same prior baseline); no frontend files changed.
- `npm.cmd --prefix web run build`: typecheck and build passed; existing Three.js >500kB chunk warning.
- Full browser-to-storage workflow, retry after worker failure, model scoring, calibration, registry, monitoring and end-to-end SC-001 are not implemented or claimed.

## Status and review

T008 complete. T009 test foundation is present and observed RED, but remains open for missing worker/terminal-state and committed-page coverage; T011 route behavior remains outside this implementation. T010 complete. No calibration/evaluation or private data access. Remaining next step: complete T009's remaining enabled API assertions alongside planned worker/API fixtures, then implement T011 only in its authorized phase. MVP remains model-independent quality foundations, not a browser-to-storage product yet.


