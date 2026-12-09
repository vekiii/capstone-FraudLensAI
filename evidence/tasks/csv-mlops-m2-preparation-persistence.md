# Feature 008 M2 persistence and model readiness evidence (T020-T021)

Date: 2026-12-09 (Europe/Budapest)  
Branch: `feature/csv-mlops-pipeline`  
Scope: T020 durable preparation/API/worker stage; T021 read-only artifact/runtime readiness check. No inference, model deserialization, calibration, labels, frontend implementation, commit or push.

## T020 RED and implementation

Intended-RED command:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline/test_preparation_api.py -q -p no:cacheprovider --basetemp data/processed/.pytest-t020-red
```

Observed RED: **5 failed**, each at the intended behavior: POST `/datasets/{id}/preparations` returned 404 because no preparation submission route existed.

Implemented V002 preparation-run and feature-record tables with dataset/run foreign keys, unique feature event/source identities, UTC/count/digest constraints and ordered indexes. The existing V002 retry/idempotency migration was already tracked; the initial regression therefore correctly exposed that the migration inventory test only allowed V001 plus the older V002. The assertion was extended to include both distinct, scoped V002 migration files; the existing retry migration was preserved unchanged.

Repository/API/worker changes now queue immutable coverage declarations with dataset-bound idempotency, reject empty datasets, expose run summaries and paginated feature rows, replay and verify the original source/quality digests before preparation, and publish all feature rows plus completion atomically behind the existing worker lease fence. Out-of-coverage accepted times fail with `COVERAGE_MISMATCH` before any feature rows publish. Warm-up rows and incomplete quality/gap runs remain inspectable with explicit scoring eligibility false. Persisted feature JSON retains `FEATURE_ORDER`; no model, label, or absolute path enters the response.

T020 intended-RED/GREEN command/result:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline/test_preparation_api.py -q -p no:cacheprovider --basetemp data/processed/.pytest-t020-green2
# 6 passed in 18.72s
```

The tests cover empty dataset rejection without queueing, not-ready visibility before publication, clean warm-up/scoreable counts and exact feature order, rejected-row/reason history with all scoring blocked, noncontinuous coverage inspection with all scoring blocked, out-of-range coverage failure without partial features, idempotency fingerprint binding, and rejection of unknown request/query fields.

## T021 readiness check

Trusted expected values in `backend/src/fraudlens/scoring/model_scorer.py` and prior read-only inspection: model SHA-256 `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`; manifest SHA-256 `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45`. Checked expected selected artifact locations by existence and filename/size metadata only. `data/artifacts/selected-unweighted-lightgbm/` and its `model.txt`/`manifest.json` are absent. The available `data/artifacts/aml_lgbm_model.txt` remains the previously measured mismatching digest `5c20d22e5e395d3b7e1f2741583f350bdac10d43afcc697ccbcd5373efcfd798`; it was not opened or loaded during this task. The nearby preprocessing bundle was not opened. No original manifest receipt was available.

Read-only runtime check:

```powershell
.\.venv\Scripts\python.exe -c "import sys; from importlib.metadata import version; print('python='+sys.version.split()[0]); print('lightgbm='+version('lightgbm'))"
# python=3.14.10; lightgbm=4.7.0
```

These values match `PYTHON_VERSION` and `LIGHTGBM_VERSION` in `backend/src/fraudlens/scoring/artifacts.py`. `infra/csv-pipeline/Dockerfile` and `compose.yaml` do not exist yet, so target/container runtime and image digest checks are unrun. No trusted artifact pair was available to verify, and no direct/model parity check ran.

**T021 remains open/blocked:** B1 remains unresolved until the artifact custodian supplies the original selected native text model and matching manifest with provenance/receipt; compare their bytes against the independent pins and run the existing verifier/direct-vs-batch positive checks only then. B3 local interpreter/package versions match, but the pinned target image/runtime remains unverified until T052 delivery work. B4 remains open. No label/calibration/evaluation data was accessed. The task-specific receipt and resolution requirements are in [model readiness evidence](csv-mlops-model-readiness.md).

## Regression, versions and scope

Runtime: Python 3.14.10, LightGBM package metadata 4.7.0, Ruff 0.17.4, uv 0.13.8.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-t020-final2
# 146 passed in 52.35s (before adding the final closed-field assertion)

.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-t020-final4
# 147 passed in 42.89s (final rerun after the close-field check)

.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline/test_preparation_api.py -q -p no:cacheprovider --basetemp data/processed/.pytest-t020-final-focused
# 7 passed in 20.68s

.\.venv\Scripts\ruff.exe check backend/src/fraudlens/csv_pipeline backend/tests/csv_pipeline
# All checks passed (ruff 0.17.4)

git diff --check
# passed

.\.venv\Scripts\python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp data/processed/.pytest-backend-t020-final
# 1551 passed, 2 skipped, 1 failed in 377.35s
```

The sole full-backend failure was the pre-existing `backend/tests/unit/test_resource_guard.py::test_small_synthetic_lightgbm_fit_and_artifact_roundtrip_under_supervisor`. Its subprocess could not import `fraudlens` (`ModuleNotFoundError`) because this direct invocation did not pass `PYTHONPATH=backend/src`; it exited before importing LightGBM or performing the synthetic fit. The remaining suite passed, including all 146 CSV pipeline tests present at the time of that full-backend invocation; the final CSV pipeline rerun subsequently passed all 147 tests. The failed test was not rerun because doing so with corrected subprocess package-path settings would execute its synthetic model-fit step, outside this task's no-new-model boundary.

Database and blobs in the HTTP tests live under pytest's ignored `data/processed/` basetemp. No migration or access to the investigation database occurred. User's existing untracked files/directories were preserved. T016 browser reload/resource checks remain open. M2 scoring/model readiness remains blocked by B1/B3/B4.
