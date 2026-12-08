# Feature 008 M1 quality verification receipt

Date: 2026-12-08. See [US1 implementation and regression evidence](csv-mlops-m3-us1.md) for full commands, actual RED/GREEN, environment details and limitations.

## M1 verification

- T012–T015 and T017 complete; T016 remains open for interactive browser upload/reload/retry and browser resource observation.
- Full backend regression: 1537 passed, 2 skipped. Focused CSV pipeline suite: 131 passed. Ruff passed.
- Frontend suite: 301 passed. TypeScript typecheck and Vite production build passed.
- Synthetic 10,000-row FastAPI upload → spawned worker → committed quality report completed in 2.478 seconds; all 10,000 records accepted. This is direct API/worker timing, not browser timing or independent reproduction.
- CI workflow exists at `.github/workflows/csv-pipeline.yml`; tracked-file and ignore-rule guards passed locally. GitHub Actions has not yet run remotely.

## Remaining acceptance evidence

An interactive browser run is still required to demonstrate upload, reload recovery and retry in the browser and to measure browser-side runtime/resource use. Browser automation tools were unavailable in this session. Do not close T016 based on synthetic unit tests or the direct API timing.

No model, calibration labels, evaluation partition or provider access was used. B1–B4 remain open for the later model/calibration phases.

## T016 recheck — 2026-12-08

The user reported a successful interactive browser upload of the bundled `data/fixtures/csv_pipeline/mixed.csv`. The displayed job succeeded on attempt 1 with 4 source rows, 1 accepted, 2 rejected and 1 duplicate; reason counts were `INVALID_AMOUNT_PAID: 1`, `DUPLICATE_IDENTICAL: 1`, and `EVENT_ID_CONFLICT: 1`. The displayed row outcomes matched the frozen fixture ledger. This is recorded as a user-reported browser observation; the uploaded file itself was not read or copied by this check.

The user then reported uploading the bundled `data/fixtures/csv_pipeline/invalid.csv`: the browser displayed `Processing failed`, `The CSV structure is invalid`, and job status `failed · attempt 1`. This matches the fixture's expected structural parse failure (`MALFORMED_CSV`). The user subsequently reported the same failed state on attempts 2 and 3 after retrying. This provides browser-observed retry progression through the configured attempt cap and stable failure messaging. The browser display does not expose database publication state; automated API/storage tests cover failure publication rules.

Focused regressions rerun in this checkout:

- `$env:PYTHONPATH='backend/src'; .\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline backend/tests/integration backend/tests/contracts/test_investigation_contracts.py backend/tests/unit/test_case_scoring.py backend/tests/unit/test_case_fixtures.py -q -p no:cacheprovider --basetemp data/processed/.pytest-t016-focus` — **622 passed, 1 skipped in 57.16s**. This covers the CSV pipeline plus startup, cases, investigation APIs/contracts, and the full backend integration directory.
- `npm.cmd --prefix web test -- --run` — **301 passed across 20 files**.
- Live smoke checks: `GET http://127.0.0.1:8000/api/health` returned `ok`; `GET http://127.0.0.1:5173/data` returned HTTP 200.

Instrumented a fresh, isolated 10,000-row synthetic FastAPI `TestClient` upload → spawned worker → committed quality report using the existing `data/processed/.csv-pipeline-e2e/direct-perf.py` harness with its SQLite/blob root remapped to a unique ignored run directory. `PYTHONPATH=backend/src`; Python 3.14.10. Result: 10,000 source and accepted, 0 rejected, 0 duplicates; first 100-row page returned; quality digest `8df21d0c9775f2ee4dbe5c7062d8d88b97cae5d7a1e0e7c93f82f3d317112210`; elapsed **5.461s**, within SC-001's 30s target. This is a fresh isolated run; the earlier run recorded 2.478s.

PowerShell sampled new Python process working sets every 50ms while the harness ran. Across 126 samples, peak summed working set for the benchmark Python process and its spawned worker was **166.1 MB**. Sample log: ignored `data/processed/.csv-pipeline-e2e/t016-resource-5af953a4eecd40d3acf8f77a7cc5439e/worker-memory-samples.csv`. This measures the backend harness/worker process tree, not browser memory or a production deployment; no actual browser resource peak is available. The benchmark used a separate temporary database/blob root and did not add a job to the running app's database.

Browser reload recovery is still unobserved. No second contributor reproduction or human review is recorded. The computer-use skill requires its `node_repl` + `@oai/sky` runtime, but `node_repl` is not available in this session's tools; no browser-control fallback is authorized by that skill. Therefore T016 remains open for browser reload recovery/browser resource measurement (and SC-006's second-contributor reproduction); do not mark it complete from the current browser observations or automated regressions alone.

No model, labels, calibration/evaluation inputs, or private data were accessed. B1–B4 remain open.
