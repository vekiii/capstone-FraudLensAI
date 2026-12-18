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

## T044 fixture verification and blocked actual evaluation — 2026-12-09

Code baseline: T043 commit `fdb74fb`, after T041 `5bb6c52` and partial T042
`578d4d1`. Re-read current handoff, tasks, frozen calibration contract,
`blockers.md`, and calibration-readiness evidence. T037 remains unchecked and
has no approved independent dataset pair, provenance/exclusion manifests,
frozen approved-model raw predictions or written authorization. Presence-only
`Test-Path` checks of the original selected model.txt and manifest.json both
returned **False**. No restricted dataset discovery, label reads or original
artifact loading occurred. Actual metrics and original-model byte immutability
are **unmeasured**. Actual candidate disposition: **blocked before execution**;
no evaluation authorization consumed and no release activated or rejected on
actual performance grounds. T044 remains open for this required positive lane.

Fixture verification commands (repository root):

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t044 backend/tests/csv_pipeline/test_calibration.py backend/tests/csv_pipeline/test_calibration_protocol.py backend/tests/csv_pipeline/test_calibration_storage.py backend/tests/csv_pipeline/test_calibration_api.py backend/tests/csv_pipeline/test_evaluation.py backend/tests/csv_pipeline/test_quality.py backend/tests/csv_pipeline/test_preparation.py -q --tb=short
# 90 passed in 10.88s.
$env:PYTHONPATH='backend/src'
uv run --locked python evidence/tasks/csv-mlops-m4-fixture-check.py
# exit 0: deterministic mapping/loss/bin/policy/mock-byte assertions passed.
# publication_probe: blocked_T042_aggregate_serializer_rejects_evaluator_output
uv run --locked ruff check evidence/tasks/csv-mlops-m4-fixture-check.py
# All checks passed.
uv run --locked python -c "import sys, importlib.metadata as m; print(sys.version.split()[0]); print('scikit-learn', m.version('scikit-learn')); print('lightgbm', m.version('lightgbm'))"
# Python 3.14.10; scikit-learn 1.9.1; LightGBM 4.7.0.
Test-Path -LiteralPath data/eval/ibm-day-lightgbm-unweighted-freeze-001/artifacts/selected-unweighted-lightgbm/model.txt
Test-Path -LiteralPath data/eval/ibm-day-lightgbm-unweighted-freeze-001/artifacts/selected-unweighted-lightgbm/manifest.json
# False for both; no file contents read.
git check-ignore .cache/t044-fixture web/dist
# Both paths are ignored. Temporary mock files are confined to .cache and removed
# by TemporaryDirectory. No labels or generated artifacts are added to Git.
git diff --check
# Passed.
```

The 90 tests cover fixed logit/sigmoid endpoints and coefficients, fixed estimator
parameters and convergence, detector-fit spies, exclusion of evaluation rows
from fitting, disjointness/consumed-holdout rejection, exact one-to-one label
joins, class/support constraints, operational label rejection and no-label
feature/public-row boundaries, safe API/errors, one-time authorization, aggregate
metrics, raw-only behavior, revisioned activation/rollback and delayed-report
authorization. All labels and artifacts in these checks are invented. These are
automated checks by one contributor, not human review or second-person
reproduction. No new production behavior was implemented for T044.

### Deterministic diagnostic results — invented software fixture only

The committed diagnostic uses formulas recorded in its source for 1,000 invented
fit scores/labels and 1,000 different invented evaluation scores/labels. Identity
sets are disjoint from a dummy base-selection ID. Fit has 460 positive/540
negative; evaluation has 435 positive/565 negative. These constructed populations
have no connection to an approved dataset, model outputs, or deployment
prevalence. Their metrics **do not demonstrate detector/calibration effectiveness**.

The fixed estimator converged with `a=0.42303340747523144` and
`b=-0.17997880231599805`. Independent `math.fsum` Brier/log-loss calculations
agree with the report within absolute `1e-12`; each side's ten reliability bins
sum to 1,000. The script prints both full reliability tables for reproduction.

| Fixture diagnostic | Raw | Calibrated |
|---|---:|---:|
| Brier | 0.2080344024024024 | 0.2030591110714099 |
| Log loss | 0.6170548171417828 | 0.5917126926284315 |
| Average precision | 0.6837040911671912 | 0.6837040911671912 |
| ROC AUC | 0.7546536466280134 | 0.7546536466280134 |
| Precision under unchanged raw rule | 0.5372340425531915 | 0.5372340425531915 |
| Recall under unchanged raw rule | 0.9287356321839081 | 0.9287356321839081 |
| F1 under unchanged raw rule | 0.6807076663858467 | 0.6807076663858467 |

Both confusion tables are TP404, FP348, TN217, FN31 at raw threshold
`0.2489517623052024`. Software-only candidate rule returns eligible; the diagnostic
does not register, publish, accept or activate any candidate. Dummy base bytes
before/after both hash to
`34d1f25f15a6467bf62bcfdbb1ef21177268e04951f730aff8a9ef7d444a2a24`.
This proves preservation only of this inert temporary file. Original base model
immutability and true target independence remain unverified.

### Additional T042 defect found by cross-component verification

Passing `evaluate_frozen_predictions` output directly to `_safe_evaluation_json`
raises `ValueError: evaluation report contains an unapproved field`. The serializer
omits `auto_promoted` and recursively rejects the nested model/manifest hash-map
keys emitted by the evaluator. Thus an authorized real report cannot currently
complete this evaluator-to-storage boundary, independently of B2. The diagnostic
records this as a blocked publication probe, not a passing publication claim.
The positive unit suites do not prove report publication; existing API tests
use mock/minimal aggregate reports. Resolve this under the still-open T042 with
intended-RED full report persistence/API/decoder integration checks, preserving
the strict no-label/no-path projection. Do not weaken the serializer globally to
accept arbitrary fields. T043 remains tested with valid invented report
responses, not an authorized populated backend report.

Remaining gates: complete T042 authorized execution and report persistence;
resolve T021/T028 original-model verification and T037/B2 independent datasets
and written single-evaluation authorization; then freeze actual prediction
receipts, execute once, compare original byte hashes, and record explicit
candidate acceptance/rejection with human review. No promised improvement.
