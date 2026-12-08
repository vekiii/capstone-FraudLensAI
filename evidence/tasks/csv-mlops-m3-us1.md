# Feature 008 Phase 3 US1 implementation evidence

Date: 2026-12-08 (Europe/Budapest)  
Branch: `feature/csv-mlops-pipeline`  
Scope: Resolve the T012–T014 gate, implement T015 UI, add T017 initial CI, and perform model-free T016 verification. No commit, push, merge, calibration/model work, or private-data access.

## Preserved scope and work

- Re-read root `AGENTS.md`, `next_work.md`, prior phase evidence, Feature 008 specification/design/contracts/tasks and the existing CSV pipeline code.
- Preserved the selected feature branch and pre-existing tracked/untracked files. No manifest or lockfile edit was made. Existing `main.py` and pipeline code remain additive and feature-off by default.
- No B1–B4 blocker was resolved. No model artifact, labels, calibration, or evaluation data was read. Synthetic 10k input and runtime state were placed under ignored `data/processed/.csv-pipeline-e2e/`.
- An initial `uv sync --locked --all-groups` could not access the machine cache lock; using a repository-local ignored cache then reached the package host but network access was denied. The same locked sync succeeded after managed approval, downloading only versions already in `uv.lock`. `pyproject.toml` and `uv.lock` are unchanged.

## T012/T013 — fault and resource verification

Expanded worker integration coverage for hard child exit/reclaim/fencing, actual deadline termination with a short injected deadline, disk-full preflight injection, a blob published before the database transaction, rollback on an injected SQLite row insert failure, and a child exiting after durable SQLite completion but before acknowledgement. A Windows-only pressure test allocates beyond an injected 128 MiB Job Object limit. The production defaults remain the fixed 120-second deadline and 1 GiB child memory cap; the test does not claim a measured 1 GiB peak.

RED observed: the first hard-exit run exposed a real Windows supervisor defect. A readable broken pipe after child exit caused `EOFError` to escape instead of leaving the job fenced/reclaimable or trusting a committed database result. The first fault run had 4 failures, including that EOF path; the memory-pressure child also hit `MemoryError` under the imposed limit. The supervisor now treats lost receipts as no receipt and reads authoritative state on the next poll/reclaim. No contract or failure code was weakened.

GREEN: `test_worker.py` passed 16 tests; the full CSV pipeline suite passed 131 tests. Hard exit before publication remained running and reclaimed at the next lease fence; post-commit child exit stayed succeeded; SQLite trigger failure left no dataset or rows and failed explainably; disk-full preflight started no child; deadline reported `STAGE_TIMEOUT`; Windows memory pressure produced no completed dataset. Disk full was injected at `disk_usage` and did not physically fill the volume. The 1-second deadline and 128 MiB limit are controlled test settings, not production measurements.

## T014/T015 — closed frontend contracts and integrated quality UI

Expanded tests to cover closed job, quality and row-page decoders; malformed JSON; unknown fields/enums; count reconciliation; row/page boundaries; upload headers and raw File body; loading, empty, partial, failure and success states; retry request; row pagination; keyboard-focusable native controls; safe errors; and reload recovery. Initial test-authoring RED previously showed missing decoders and missing UI. The implementation now supplies closed decoders, bounded API wrappers, localStorage job recovery, durable polling, retry, committed quality retrieval, 100-row pagination, accessible status/error regions, and text-only row rendering. The existing Data/EDA content remains present. The panel explicitly says quality checks do not establish model scoring eligibility.

Focused result: 11 CSV UI tests pass. Full web result: 301 tests passed across 20 files. `npm.cmd run typecheck` passed; `npm.cmd run build` passed. The existing Three.js chunk-size warning remains. No frontend dependency or lockfile changes.

## T016 — end-to-end and performance checks

Created a deterministic 10,000-row synthetic CSV (858,818 bytes; timestamps span more than 24 hours) under ignored processed data. Command: `$env:PYTHONPATH='backend/src'; .\\.venv\\Scripts\\python.exe data/processed/.csv-pipeline-e2e/direct-perf.py`. A real FastAPI `TestClient` upload, spawned worker execution, committed quality retrieval and first paged rows completed in **2.478 seconds**, with 10,000 accepted, 0 rejected, 0 duplicates, and a stable quality digest. This is the model-free API-to-worker performance check on this Windows workstation; it is not a browser timing or an independently reproduced benchmark.

The web server returned HTTP 200 at `/data`, and backend/API tests cover the raw upload, polling, result and row contracts. A full interactive browser upload/reload/retry was not completed. The bundled Computer Use workflow could not run because the `node_repl`/`@oai/sky` runtime is not exposed in this session. Chrome/Edge DevTools endpoints did not start in the managed environment; a Chrome headless attempt exited during GPU startup. Therefore T016 remains open for a real browser run and browser resource measurement. No browser evidence is claimed.

## T017 — CI

Added `.github/workflows/csv-pipeline.yml` for locked Python groups, Ruff, scoped pipeline tests, locked frontend installation, all frontend tests, typecheck and production build. Its tracked-file guard rejects raw/processed data and `.env`/secret directories, and confirms processed output remains ignored. Local checks found no tracked raw/processed paths, `git check-ignore` passed, and `git diff --check` passed. GitHub Actions itself was not run because no push/remote execution was requested.

## Regression and versions

- Python 3.14.10; uv 0.13.8; Node 24.21.0; npm 11.19.0; Vitest 5.1.0; Vite 8.3.8.
- `uv sync --locked --all-groups --cache-dir data/processed/.uv-csv-pipeline-cache` — passed; locked dependencies only.
- `python -m pytest backend/tests -q -p no:cacheprovider --basetemp data/processed/.pytest-backend-final-csv-pipeline` — **1537 passed, 2 skipped, 6 LightGBM deprecation warnings**, 189.07s.
- `python -m pytest backend/tests/csv_pipeline -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-resolved` — **131 passed**.
- `ruff check backend/src/fraudlens/csv_pipeline backend/src/fraudlens/main.py backend/tests/csv_pipeline` — passed.
- `npm.cmd test -- --run` — **301 passed**; `npm.cmd run typecheck` — passed; `npm.cmd run build` — passed with the existing large Three.js chunk warning.
- `git check-ignore data/processed/.csv-pipeline-ci-output`, tracked raw/processed path check, and `git diff --check` — passed.

## Status and remaining work

T009, T011, T012, T013, T014, T015 and T017 are complete. T016 remains open only for interactive browser upload/reload/retry and browser resource observation. B1–B4 remain open for later inference/calibration/evaluation work. No task is marked complete based on unavailable browser or external GitHub Actions evidence.
