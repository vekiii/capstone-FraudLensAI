# Feature 008 US4 calibration implementation evidence

Date: 2026-12-09. The only data used in this task are invented unit-test values.
No real labels, calibration/evaluation dataset, original model artifact, fitting,
evaluation, metric run, or activation was accessed or performed. B2 remains
unresolved; see [calibration readiness](csv-mlops-calibration-readiness.md).

## T039 intended-RED tests

Added `backend/tests/csv_pipeline/test_calibration.py` for clipped logit and
stable sigmoid behavior, coefficient validation/JSON serialization, fit-only
mapping with detector fit spy and no evaluation-row fit, convergence and support,
raw-threshold policy, metric denominators/undefined reasons, fixed reliability
bins, candidate acceptance, unchanged base hashes, and no automatic promotion.
All values are synthetic. These are acceptance tests for T041's later mapping and
evaluation implementation.

Environment: Python 3.14.10, uv 0.13.8.

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t039-red backend/tests/csv_pipeline/test_calibration.py -q --tb=short
# Intended RED: 9 failed because fraudlens.csv_pipeline.calibration is not yet
# implemented. Collection and fixture setup succeeded; no unrelated import or
# fixture error was observed.
uv run --locked ruff check backend/tests/csv_pipeline/test_calibration.py
# All checks passed.
```

T039 is complete as a test-writing task; behavior remains unimplemented under
T041. T040 protocol implementation and migrations are recorded in the follow-up
section after verification.
