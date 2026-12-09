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

## T041 fixed mapping and aggregate-only evaluation

Implemented `calibration.py` with clipped logit, overflow-safe sigmoid, strict
finite positive-slope coefficients, canonical executable-free JSON serialization
and parsing, a coefficient manifest with independent SHA-256, and the fixed
scikit-learn logistic mapping. The estimator configuration matches the frozen
contract (`C=1e6`, `lbfgs`, `max_iter=1000`, `tol=1e-8`, no class weighting,
intercept enabled, seed 42). Only eligible fit scores/labels are passed to the
calibrator estimator; detector and evaluation arguments are ignored by fit and
the returned evaluation fit count is zero. Nonconvergence, single-class/low
support, invalid scores and nonpositive slope fail closed.

Implemented `evaluation.py` with raw and calibrated Brier/log loss/AP/ROC AUC,
precision/recall/F1 with explicit null reasons, confusion counts, fixed 10-bin
reliability, unchanged raw-threshold decisions for both score reports, and the
frozen acceptance rule requiring integrity/isolation/convergence, positive slope,
and both evaluation losses within `1e-12` of raw. It never promotes a candidate.
The delayed-performance helper uses the T040 authorization, exact label join and
support boundary and returns aggregates without membership IDs; it does not fit
or activate a calibrator.

T041 verification (Python 3.14.10, uv 0.13.8):

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t041 backend/tests/csv_pipeline/test_calibration.py backend/tests/csv_pipeline/test_calibration_protocol.py backend/tests/csv_pipeline/test_calibration_storage.py backend/tests/csv_pipeline/test_evaluation.py -q --tb=short
# 38 passed, including the T039 acceptance suite.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t041-regression backend/tests/csv_pipeline/test_inference.py backend/tests/csv_pipeline/test_prediction_api.py backend/tests/csv_pipeline/test_registry.py backend/tests/csv_pipeline/test_worker.py -q --tb=short
# 50 passed.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline/calibration.py backend/src/fraudlens/csv_pipeline/evaluation.py backend/tests/csv_pipeline/test_calibration.py backend/tests/csv_pipeline/test_evaluation.py
# All checks passed.
git diff --check
# Passed; only configured LF-to-CRLF notice was emitted.
```

Review finding during test work: a first metric fixture expected decisions from
the calibrated score, contrary to the contract's unchanged raw-threshold rule.
The test scores were corrected to make the raw-policy golden confusion counts
accurate; a cross-score case still ensures calibrated decisions are raw-derived.
The first Ruff run also identified re-export import style; this was corrected and
the final lint passed. All values remain invented fixtures. T039 and T041 are
complete; T042 is next. T037/B2 remains open, so actual data fit/evaluation and
calibrator activation remain blocked and unrun.

## T042 partial implementation and verification

T042 implementation is intentionally **not marked complete**. Added scoped
`V005__calibration_releases.sql` to snapshot an optional calibrator on immutable
releases and prediction runs and to retain a calibrator identity with each
prediction. The repository now gates calibrated release creation on a completed
eligible evaluation, frozen protocol candidate, parent base detector and active
revision compare-and-swap. Existing release activation supports rollback as a new
activation-history revision. Prediction requests fingerprint and snapshot the
calibrator selection. The worker verifies content-addressed calibrator and
manifest bytes plus parent model/manifest/feature identity before parsing finite
coefficients; raw review decisions still use the fixed raw threshold. The API
returns calibration identity with predictions and exposes only completed
aggregate evaluation reports, with authorization references and model hash
receipts omitted from the public projection. CLI provides freeze, calibrate,
evaluate, and activate-calibration commands; freeze/activation are connected to
repository operations. Calibrate/evaluate currently fail closed and do not open
their supplied data files because no approved B2 calibration/evaluation dataset
and frozen execution authorization exist. They need an authorized end-to-end
operator execution path before T042 can close.

The T042 tests started with an intended-RED baseline: 7 behavior failures for
missing commands, unsupported evaluation query handling, calibrated activation
gate and inference mapping; 2 safe-boundary checks already passed. After the
partial implementation, focused calibration/API/inference/registry/prediction/
worker tests passed **97**. Full CSV pipeline tests excluding the required
actual-model lane passed **255**. Ruff and `git diff --check` passed. The required
actual-model lane remains blocked because the original pinned model and manifest
are absent; this was not treated as a skip or a T042 failure. An initial full CSV
run also found stale lineage fixture inserts after the new nullable prediction
column and a migration ledger expected list; tests were updated to include the
calibration snapshot and V004/V005 migration names, then the non-actual-model
suite passed. No actual labels, fit/evaluation files, artifacts, model loading,
calibration, evaluation, or activation were performed.

Environment: Python 3.14.10, uv 0.13.8. Final verification commands:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t042 backend/tests/csv_pipeline/test_calibration_api.py backend/tests/csv_pipeline/test_calibration.py backend/tests/csv_pipeline/test_calibration_protocol.py backend/tests/csv_pipeline/test_evaluation.py backend/tests/csv_pipeline/test_registry.py backend/tests/csv_pipeline/test_inference.py backend/tests/csv_pipeline/test_prediction_api.py backend/tests/csv_pipeline/test_worker.py -q --tb=short
# 97 passed.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t042-regression backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 255 passed.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline backend/tests/csv_pipeline/test_calibration_api.py backend/tests/csv_pipeline/test_inference.py backend/tests/csv_pipeline/test_lineage.py backend/tests/csv_pipeline/test_storage.py
# All checks passed.
git diff --check
# Passed; configured line-ending notices only.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t042-actual backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 1 required failure: original selected model/manifest bundle is absent at the pinned path.
```

T042 remains open for the authorized calibrate/evaluate execution path and direct
activation/rollback candidate acceptance tests. B2/T037 is independently
unresolved. T043 must not imply calibration results until authorized aggregate
reports exist.

## T043 aggregate evaluation UI — 2026-12-09

Request: [T043/T044 prompt](../../prompts/development/2026-12-09-csv-mlops-t043-t044.md).
Added `CalibrationPanel.tsx` on the existing Data page with operator-provided
evaluation ID lookup through the existing read-only endpoint. No report is
requested on initial mount, no label upload or activation control is provided,
and unavailable reports display missing-approved-label/report guidance without
inventing metrics. Completed aggregate reports show raw/calibrated Brier, log
loss, AP, ROC AUC, precision, recall, F1, undefined reasons, class counts and
prevalence, confusion counts, and both ten-bin reliability tables. Empty bins
display null means explicitly. Equal/worse losses show no measured improvement;
rejected candidates retain reasons; eligible candidates require explicit
operator acceptance. Raw threshold and human review authority remain visible.
UI copy does not certify report provenance or claim fixture effectiveness.

The closed decoder checks count/class/bin reconciliation, finite metric bounds,
fixed decision policy, reason codes, null/undefined reason pairing, candidate
status consistency, immutable receipt identity, and rejects extra fields such as
labels or paths. Changing the evaluation ID clears stale results and invalidates
pending responses. Network/invalid response errors are safe and retryable via
the same form. No backend behavior changed for this unit.

Environment: Node v24.21.0, npm 11.19.0; locked React 18.3.1, Vitest 5.1.0,
TypeScript 7.0.2 and Vite 8.3.8. No dependency changes or installs.

```powershell
# workdir: web
npm.cmd test -- --run tests/csv-pipeline-calibration.test.tsx
# Intended RED: 9 failures explicitly at missing CalibrationPanel behavior;
# test collection and invented fixtures loaded successfully.
# GREEN after implementation and additional stale/loading/network/path cases:
# 13 passed.
npm.cmd test -- --run
# Final full web suite: 325 passed across 23 files.
npm.cmd run build
# Typecheck and production build passed. Existing Three.js >500 kB chunk advisory.
```

The initial `npm` invocation was blocked by PowerShell script policy; using
`npm.cmd` resolved it without changing policy. Typecheck initially caught a
zero-argument fetch mock tuple assertion, fixed by typing the request input.
Tests use invented aggregate responses only. No actual labels/artifacts were
opened. T043 is complete within its fixture UI scope. Real-browser/human review
and an authorized populated report remain unverified; T042 remains open for
operator execution. T044 readiness and fixture verification follow separately.
