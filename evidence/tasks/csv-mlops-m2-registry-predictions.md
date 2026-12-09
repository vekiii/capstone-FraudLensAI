# T024/T025 model registry and prediction persistence evidence

Date: 2026-12-09 (Europe/Budapest)
Branch: `feature/csv-mlops-pipeline`
Scope: T024 and T025 only.

## T024 — verified registry and release selection

`registry.py` now authenticates a local artifact using `TrustedArtifact` and the independently supplied expected model SHA-256 before calling the shared verified predictor loader. Registration copies model and manifest bytes to content-addressed blobs and atomically publishes a stable local bundle directory; SQLite records only hashes, runtime/feature metadata, and a relative artifact key. Model and release rows reject update/delete. Release activation uses compare-and-swap revisions. The operator CLI exposes `register-model` and `activate-release`; no HTTP route accepts a model path, and `APP_MODE` is not changed.

The original T024 RED run failed during collection with the expected missing `fraudlens.csv_pipeline.registry` module. `test_registry.py` uses a synthetic artifact and a loader double. It verifies external hash mismatch rejection before publication, content addressing, immutable release identity, revision conflict, safe receipts, absence of a browser model route, and no APP_MODE side effect. This does not verify the absent approved model or deserialize a real artifact.

## T025 — immutable prediction runs and API

Migration `V003__model_registry_predictions.sql` adds model/release tables, a revisioned active release pointer, prediction-run snapshots, and prediction rows with C5 checks, unique `(prediction_run_id,event_id)`, immutable prediction rows, and immutable run snapshot fields. `repository.py` queues idempotent predictions only for complete clean continuous preparations, snapshots release/model/manifest/feature digests, fences worker publication, stores a content-addressed JSON receipt, and commits row results/status atomically. Warm-up rows are excluded by scoring the frozen feature stage; publication checks each row against the stored scoreable set and frozen run identities. Worker failures return a stable model-unavailable status and retry reuses the original snapshot. HTTP offers a guarded request endpoint and paginated prediction reads; it never accepts an artifact path.

The test file was added after implementation had begun, so the strict test-first order was not met. A deliberate baseline RED probe temporarily removed the new prediction routes, ran the HTTP publication test, observed the intended `404 != 202`, and restored the routes. The test then passed against the implementation. The test covers not-ready reads, successful raw-only score publication, `>=` threshold review status, nullable calibration, no label field, blob receipt, idempotent resubmission, failed-run recovery/retry, incomplete-preparation rejection, and closed request bodies. Its registered artifact and injected predictor are synthetic doubles.

## Verification

Environment: Python 3.14.10, LightGBM 4.7.0, NumPy 2.5.5, locked project dependencies.

- T024 intended RED: `uv run --locked --group ml pytest -p no:cacheprovider --basetemp .cache/pytest-t024-red backend/tests/csv_pipeline/test_registry.py -q` -> collection failed because `registry.py` was absent (expected).
- T024/T025/storage focused: `uv run --locked --group ml pytest -p no:cacheprovider --basetemp .cache/pytest-t024-t025-restore backend/tests/csv_pipeline/test_registry.py backend/tests/csv_pipeline/test_prediction_api.py backend/tests/csv_pipeline/test_storage.py -q` -> **23 passed**.
- Final regression: `uv run --locked --group ml pytest -p no:cacheprovider --basetemp .cache/pytest-t024-t025-final2 backend/tests/csv_pipeline backend/tests/unit/test_scoring_boundary.py backend/tests/unit/test_model_scorer.py backend/tests/contracts/test_model_case_bridge.py -q` -> **217 passed**.
- Targeted Ruff check -> **All checks passed**.
- `git diff --check` -> clean.
- Runtime receipt: `uv run --locked python -c "import sys, lightgbm, numpy; print(sys.version.split()[0], lightgbm.__version__, numpy.__version__)"` -> `3.14.10 4.7.0 2.5.5`.
- An initial uv invocation hit the protected global cache lock. Re-running with `$env:UV_CACHE_DIR = Join-Path $env:TEMP 'uv-cache-fraudlens-csv'` succeeded. Pytest used ignored task-scoped basetemp paths because the default Windows temp was inaccessible.

## Blockers and limits

The matching approved model/manifest receipt is still absent. No actual model was registered or scored; no mismatching local model was read or loaded; no label, calibration, or evaluation data was accessed. T021 remains open, and T028/T029 original-model parity/browser checks remain gated. B1/B3/B4 remain unresolved per [model readiness](csv-mlops-model-readiness.md). T016 browser reload/resource observation and second-contributor reproduction remain open. T026 UI, T027 UI implementation, and later tasks were not started. A human review of this milestone remains pending.
