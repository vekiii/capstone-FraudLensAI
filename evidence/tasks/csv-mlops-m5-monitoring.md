# Feature 008 M5 monitoring evidence

## T045 intended RED — 2026-12-09

Read root AGENTS/next_work, feature plan, FR-012/013, SC-005, C8/data model,
calibration-and-monitoring contract and existing scoped repository migrations.
Request: [original T045/T046 prompt](../../prompts/development/2026-12-09-csv-mlops-t045-t046.md).

Added 38 invented-fixture acceptance cases in `test_monitoring.py`: independent
linear-decile and constant Decimal bin goldens; base-2 Jensen-Shannon goldens
(identical 0, disjoint 1, proportional counts and an intermediate analytical
value); invalid counts; frozen target bins; all nine numeric features; explicit
categorical vocabulary including absent categories/unknown; missing/unknown/
rejection rates; strict warning boundaries; both 1000-row sample gates; absent
reference and incompatible versions; fixed score bins including score 1;
model/calibrator identity; deterministic content/config digests; nonfinite/label
rejection; immutable explicit registration/report storage, restart, refresh
conflicts, clean/sufficient source checks, injected commit failure and tampering.
No production monitoring code is present in this commit.

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t045-red backend/tests/csv_pipeline/test_monitoring.py -q --tb=short
# 38 intended failures in 1.42s: missing monitoring module or repository
# reference-registration method. Collection succeeded.
uv run --locked ruff check backend/tests/csv_pipeline/test_monitoring.py
# All checks passed after separating four multi-statement test lines.
```

Additionally invoked the seed helper against a temporary scoped SQLite database
for complete/1000, incomplete/1000, complete/999 and complete/1000/rejected1.
All four satisfy the existing database constraints, so later storage RED cases
are not concealing broken relational fixtures. This standalone fixture sanity
command needed `PYTHONPATH=backend/src` (pytest already configures it); its first
attempt lacked that variable, then passed after setting it. No migration or
application database was accessed outside temporary ignored `.cache` storage.

T045 is complete as a test-writing unit, with T046 still unimplemented. No actual
model, labels, calibration data, predictive performance or browser result is
claimed. No tests were skipped to manufacture completion. Human review remains
pending. Next: implement T046 and run the acceptance and related regressions.

## T046 implementation and review — 2026-12-09

T045 RED commit: `ac5bd83`. Implemented `monitoring.py`, additive scoped
`V005__monitoring.sql`, and repository registration/read/report methods. The
existing `V005__calibration_releases.sql` is preserved: the scoped runner stores
full migration filenames and applies both deterministically. Updated the storage
regression's expected migration ledger to include the new filename. No migration
was manually executed against the running application's or investigation's DB;
tests initialize temporary scoped databases only.

### Implemented behavior

- All nine numeric features use nine internal linear deciles at q=.1 through
  .9, deduplicated, with symbolic `-infinity`/`+infinity` tails. Intervals are
  left-inclusive/right-exclusive. This records the concrete ten-bin convention
  under the contract's linear-decile rule. Constants use <value, =value, >value.
  Decimal quantiles preserve monetary sum text precision; no currency conversion
  or summing of amounts across currencies is performed. The report records that
  population currency mix can influence currency-scoped feature distributions.
- Both categories require explicit frozen ordered vocabularies, retain absent
  reference categories and append a reserved unknown bucket. Score bins are
  fixed tenths and include score 1 in the final bin. Target data reuse reference
  definitions; neither target quantiles nor vocabularies are fitted.
- Base-2 Jensen-Shannon distance uses normalized nonnegative integer histograms,
  zero-term omission, no smoothing, and the square root. Distances are finite
  [0,1]. Missing, unknown and rejection rates are separate. Warnings are strictly
  distance>.1 or an increase in rate>.05; decreases alone do not warn.
- Reference/target each require >=1000 eligible rows. Missing references, small
  samples and incompatible versions return unavailable with null metrics/warning
  and explicit reasons. Empty field distributions return null distance plus
  `no_observed_values`, not zero drift. Data-only comparison checks data versions;
  score comparison additionally checks detector/calibrator identities and hashes.
- Profiles/reports pin `drift-policy-v1` and canonical policy/content digests.
  Unknown input fields, including labels/IDs, are rejected. Feature integer counts,
  decimal-text sums and finite numeric current log amounts are preserved.
  Reports never contain accuracy: performance is unavailable with null metrics
  until a separate restricted authorized-label boundary exists. No retraining,
  model switch, analyst action or predictive-degradation conclusion is triggered.
- Explicit reference registration requires an approval receipt token, completed
  clean source and >=1000 eligible non-warm-up feature rows. Source IDs are foreign
  keys. Rows are read from committed feature resources. Optional stored-score
  sources additionally require a completed prediction snapshot, the approved
  original model/manifest pins, verified model/manifest/prediction blobs and
  calibrator integrity/parent references. This path loads no native model or labels.
- Reference/report identities are immutable and have no update/delete API;
  SQLite triggers also reject edits/deletion. There is no implicit latest-reference
  selection. Unknown requested reference IDs produce explicit unavailable receipts
  rather than selecting another reference. Blobs publish before DB inserts using
  the existing same-volume content-addressed storage; DB commit is authoritative.
  Commit failure leaves no readable report; any orphan blob remains safe and is
  not automatically deleted. Reads verify blob and semantic hashes. Existing WAL,
  foreign-key, busy-timeout and connection-closure mechanisms are reused.

### Verification and findings

The initial implementation passed 35/38 tests; three storage failures exposed
wrong SQL placeholder counts. Fixed with explicit insert column lists. All 38
original tests then passed. Review added eight cases for data-only model identity,
all-missing distributions, tampering, strict count types and approval receipts.
The review RED was 3 failures/43 passes (data-only comparability and two count
feature types); fixes passed 63 combined monitoring/storage checks. Four further
RED cases exposed missing policy digest and scalar representation validation;
fixed without weakening any original acceptance check. Two additional storage
checks cover persisted unavailable reasons, duplicate report IDs, foreign-key/WAL
state and report tampering. Final monitoring suite contains 52 cases.

Environment: Python 3.14.10, uv 0.13.8. No dependencies installed or changed.

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t046 backend/tests/csv_pipeline/test_monitoring.py -q --tb=short
# First GREEN attempt: 35 passed, 3 SQL-placeholder failures.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t046-storage backend/tests/csv_pipeline/test_monitoring.py -q --tb=short
# Original 38 acceptance tests passed.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t046-review-red backend/tests/csv_pipeline/test_monitoring.py -q --tb=short
# Review RED: 3 failed, 43 passed.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t046-green backend/tests/csv_pipeline/test_monitoring.py backend/tests/csv_pipeline/test_storage.py -q --tb=short
# 63 passed.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t046-scalars-red backend/tests/csv_pipeline/test_monitoring.py -k 'scalar_representation or frozen_policy_digest' -q --tb=short
# Additional RED: 4 failed, 48 deselected.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t046-final backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 307 passed in 125.67s, including all 52 monitoring cases and scoped storage
# migration regressions. Required actual-model lane explicitly excluded because
# original artifacts remain unavailable; this is not full actual-model verification.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline/monitoring.py backend/src/fraudlens/csv_pipeline/repository.py backend/tests/csv_pipeline/test_monitoring.py backend/tests/csv_pipeline/test_storage.py
# All checks passed.
git diff --check
# Passed; configured LF-to-CRLF notices only.
```

A standalone reproduction using the test module's invented 1000-row reference
and constant-valued target gave distance **0.0** on all nine numeric features for
identical inputs (complete, warning=false) and **1.0** for all nine after changing
the target constant from 2 to 20 (warning=true). Both return
`performance_unavailable`, `approved_labels_unavailable`, metrics=null. The
frozen policy SHA-256 is
`a1d2b87c2af15bacf5506bcf826fcea5b59179e8400e609b8e6b596850a8b70f`.

```powershell
$env:PYTHONPATH='backend/src'
uv run --locked python -c "import runpy,json; ns=runpy.run_path('backend/tests/csv_pipeline/test_monitoring.py'); ref=ns['reference'](); stable=ns['compare'](ref); shift=ns['compare'](ref,ns['rows'](value=20)); print(json.dumps({'scope':'invented-data-only','policy_digest':ref['policy_digest'],'stable_status':stable['status'],'stable_warning':stable['warning'],'stable_numeric_distances':{k:stable['fields'][k]['distance'] for k in ns['NUMERIC']},'shift_warning':shift['warning'],'shift_numeric_distances':{k:shift['fields'][k]['distance'] for k in ns['NUMERIC']},'performance':shift['performance']},sort_keys=True))"
```

All inputs/results above are software fixtures. No original model/calibration
dataset, labels or actual scores were read. Actual score-source positive checks
remain unverified pending original artifacts; no synthetic check closes that
gate. Existing B1/B2/T037/T042/T044 blockers remain open. No frontend, monitoring
worker stage, operations API, CLI reference registration, browser drill or
resource claim is included: those belong to T047–T050. Human review is pending.

T045 and T046 are complete in the invented-data/reference-storage scope. Next
implementation unit is T047 (monitoring stage, bounded routes and safe logs).
All existing CSV regression tests in the fixture lane passed; actual artifact,
calibration and browser verification blockers remain recorded separately.
