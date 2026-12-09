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

## T040 protocol and restricted evaluation metadata

Implemented `calibration_protocol.py` with closed frozen method parameters,
canonical digest, strict UTC chronology, disjoint target/base-selection checks,
consumed/reused target rejection, exact one-to-one invented-label joins,
independent support checks, dataset provenance/permission receipt validation,
and fail-closed authorization binding. Added scoped `V004__evaluation.sql`
metadata for immutable protocol and pre-evaluation prediction hash snapshots,
one authorization per protocol, and one-time authorization consumption. The
repository stores only receipt digests and protocol metadata; it does not open
prediction files or labels. No API or inference path exposes label rows.

The evaluation-attempt method only atomically consumes a supplied authorization
and copies frozen prediction hashes into a `started` attempt record. It does not
load labels or execute scoring/metrics. The database has no label table. No
real authorization receipt exists, so this path was exercised only with clearly
invented test receipts.

T040 verification (Python 3.14.10, uv 0.13.8):

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t040-final backend/tests/csv_pipeline/test_calibration_protocol.py backend/tests/csv_pipeline/test_calibration_storage.py -q --tb=short
# 25 passed; includes all 19 existing T038 cases and six storage/receipt cases.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t040-regression backend/tests/csv_pipeline/test_registry.py backend/tests/csv_pipeline/test_lineage.py backend/tests/csv_pipeline/test_quality.py backend/tests/csv_pipeline/test_preparation.py -q --tb=short
# 55 passed.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline/calibration_protocol.py backend/src/fraudlens/csv_pipeline/repository.py backend/tests/csv_pipeline/test_calibration_protocol.py backend/tests/csv_pipeline/test_calibration_storage.py
# All checks passed.
git diff --check
# Passed; Git reported only configured LF-to-CRLF notices.
```

An initial focused run exposed an undefined digest variable in the new repository
insert; it was fixed, and the final protocol/storage run passed. Ruff also caught
one import ordering issue, fixed before final lint. T038 and T040 are complete.
T037/B2 remains open: no approved independent partitions, model prediction
receipts, or written one-time authorization. T039 remains complete as a RED test
task; its nine `calibration.py` missing-behavior failures remain for T041. No
actual calibration/evaluation was run and no promotion occurred.
