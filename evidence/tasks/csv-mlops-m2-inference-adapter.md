# T022/T023 CSV inference adapter evidence

Date: 2026-12-09 (Europe/Budapest)
Branch: `feature/csv-mlops-pipeline`
Scope: T022 and T023 only. No calibration, registry, prediction persistence/API/UI, real model, or label access.

## Intended RED

Added `backend/tests/csv_pipeline/test_inference.py` first. The initial focused run collected the new module and failed as intended with `ModuleNotFoundError: fraudlens.csv_pipeline.inference`; that implementation did not exist yet. The first `uv run --locked` attempt could not acquire the user's protected global uv cache lock. Re-running with a task-scoped `UV_CACHE_DIR` produced the intended RED.

## GREEN implementation

- Added an authenticated `VerifiedVectorPredictor` boundary. It requires the existing trusted manifest inputs and expected selected model hash/threshold, validates runtime/artifact hashes and frozen feature/matrix order before native parsing, then enforces the 32-column matrix and finite `[0,1]` output.
- Refactored Feature 2 `ModelScorer` to use that same vector path. Its canonical `ibm-hi-small:<source-hash>:row:<n>` identity check, scoreable check, FeatureStore and snapshot digest checks remain in place.
- Added a CSV adapter that creates `csv:<dataset-sha256>:event:<event-id>` identities, scores only clean continuous scoreable rows, omits warm-up rows, blocks incomplete batches, and records raw-only scores with the frozen threshold. No training or label-reading function is called.
- Closed prediction values enforce C5, including finite score ranges and the calibrated-score/null status rule. No calibrator was added.

## Verification

Environment: Python 3.14.10, LightGBM 4.7.0, NumPy 2.5.5, locked project environment. The model-parser tests use synthetic bytes and a parser double; they are implementation checks, not original-model checks.

- Intended RED: `$env:UV_CACHE_DIR=Join-Path $env:TEMP 'uv-cache-fraudlens-csv'; uv run --locked pytest backend/tests/csv_pipeline/test_inference.py -q` -> failed at collection because the new inference module was missing (expected).
- CSV suite GREEN: `$env:UV_CACHE_DIR=Join-Path $env:TEMP 'uv-cache-fraudlens-csv'; uv run --locked --group ml pytest -p no:cacheprovider --basetemp .cache/pytest-csv-final backend/tests/csv_pipeline -q` -> **174 passed**.
- Existing scorer/artifact/boundary/fixture/model-case bridge regressions: `$env:UV_CACHE_DIR=Join-Path $env:TEMP 'uv-cache-fraudlens-csv'; uv run --locked --group ml pytest -p no:cacheprovider --basetemp .cache/pytest-scoring-final backend/tests/unit/test_model_scorer.py backend/tests/unit/test_artifacts.py backend/tests/unit/test_scoring_boundary.py backend/tests/unit/test_fixture_scoring.py backend/tests/unit/test_model_candidates.py backend/tests/integration/test_model_case_bridge_api.py backend/tests/integration/test_model_case_bridge_reader.py backend/tests/integration/test_model_case_bridge_publisher.py -q` -> **76 passed, 1 skipped** (the existing platform-dependent artifact symlink case).
- Ruff targeted files -> **All checks passed**.
- `git diff --check` -> clean before evidence files were added.

An initial full-suite pass had one unrelated/transient preparation API job-lookup 404; the exact test passed alone, and the complete suite then passed on rerun. Pytest's default temp directory was inaccessible in this Windows sandbox, so verification used ignored `.cache/pytest-*` basetemp directories.

## Limits and remaining blockers

The original selected model and matching manifest are still absent. No authentic original model was loaded or scored, no actual model parity/native score was measured, and no labels were read. T021 remains open; T028/T029 remain gated. B1/B3/B4 remain unresolved as recorded in `evidence/tasks/csv-mlops-model-readiness.md`. T016 browser/resource observations and second-contributor reproduction also remain open. Human review of the shared scoring refactor is pending.
