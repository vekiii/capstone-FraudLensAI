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

## T047 worker, bounded HTTP and safe observability — 2026-12-09

Request: [T047/T048 original prompt](../../prompts/development/2026-12-09-csv-mlops-t047-t048.md).
Read current AGENTS, next_work, task statuses, FR-012/013, SC-005, monitoring
and HTTP contracts, existing lease/retry code, T046 storage and worker tests.

T047 first added 14 tests; intended RED was **13 failures/1 pass**. Failures
were missing operations fields/query bounds, missing submission/read routes and
safe structured logger. The existing generic not-found response already passed.
Fixture collection/initialization succeeded; all inputs are invented. After
implementation, all 14 passed in 114.48s, including actual spawned worker
execution on synthetic stored features. Ruff found two routine issues (unused
worker logging import and test imports), both fixed. Four additional checks
cover deadline/retry/redaction, incompatible sources/prediction not-found,
frozen missing-reference resolution and heartbeat concurrency. The heartbeat
test first failed with SQLite database locked, proving computation was holding
the writer lock. Moved feature snapshot reads, calculation and blob publication
before the short fenced report/job-success transaction; WAL heartbeat writes
can now proceed during computation. No acceptance test was weakened.

Implemented:

- `V006__monitoring_execution.sql` adds immutable request snapshots and a durable
  attempt-start/finish ledger via job transition triggers. Old migrations are
  unchanged. Existing scoped migrations, singleton lease, heartbeat10s,
  lease60s, three attempts, timeout120s and 10-entry queue remain in force.
- Monitoring requests snapshot explicit reference resolution/digest and target
  digest. Missing references stay missing for that request even if registered
  later. Idempotency keys bind the snapshot; repeats are accepted even when the
  queue is full. Changed input conflicts. The monitoring worker consumes only
  published feature/score resources; it does not reread raw CSV or labels.
- Report publication rechecks the lease fence before atomically inserting the
  report, completing the job and clearing the lease. Failure-before-commit
  leaves no visible report; retries reuse the request and retain prior attempts.
  Stale publishers cannot complete a report. No automatic orphan deletion.
- Added preparation-based `POST /runs/{id}/monitoring` so the approved data-only
  milestone works without model artifacts. The existing planned prediction route
  is also implemented. Both use origin/client guards, idempotency, closed UUID-or-
  null reference declarations, JSON-only envelopes <=1024 bytes, no query fields
  and safe errors. Unknown/missing references and small samples produce explicit
  unavailable reports; known incompatible versions reject with409.
- `GET /monitoring/{id}` projects queued/running/failed state with null report,
  or a verified complete/unavailable aggregate report after DB publication.
  UUID/query validation and missing/integrity/storage failures use safe envelopes;
  exception messages, private paths and label data are never echoed.
- Operations retains queue_size and adds queued/running/failed/retried counts,
  closed error-code totals, stage duration totals, recent safe job receipts,
  quality-count trends and projected model readiness. Limit defaults20 and must
  be1..100; duplicate/unknown query fields reject. Recent jobs/trends are each
  bounded by limit; duration groups have only four stages and errors use fixed
  codes (unrecognized => OTHER). Job UUIDs are receipt IDs, not metric dimensions.
  Retried count counts jobs actually attempted more than once. Active/historical
  unmeasured duration stays null; completed duration uses UTC attempt times and
  SQLite's timestamp resolution, not upload latency or heartbeat timestamps.
- Structured worker logs allow only job UUID, closed stage/code, attempt,
  finite nonnegative duration and version. Service failures emit only a closed
  code and version. Removed prediction-stage traceback logging so native errors
  cannot leak arbitrary input/path text. No event/account IDs, raw cells, labels,
  paths, secrets or exception strings are logging/metric dimensions.

Updated the HTTP contract with the data-only submission and exact receipt/
operations shapes; no unrelated application behavior or new dependencies.

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t047-red backend/tests/csv_pipeline/test_operations.py -q --tb=short
# 13 intended failures, 1 pre-existing safe-envelope pass.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t047-green backend/tests/csv_pipeline/test_operations.py -q --tb=short
# First implementation GREEN: 14 passed.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t047-heartbeat-red backend/tests/csv_pipeline/test_operations.py -k computation_does_not_block -q --tb=short
# Intended review RED: 1 database-is-locked failure, 17 deselected.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t047-final backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 325 passed in 179.43s, including all 18 operations cases and the 52 monitoring
# calculation/storage cases. Actual-model lane explicitly excluded/unverified.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t047-envelope backend/tests/csv_pipeline/test_operations.py -k 'requests_reject or computation_does_not_block or timeout_attempts' -q --tb=short
# 3 passed, 15 deselected after the final pre-copy body-size guard and additional
# oversized/non-JSON envelope assertions.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline backend/tests/csv_pipeline/test_operations.py backend/tests/csv_pipeline/test_storage.py
# Passed after the two import fixes.
git diff --check
# Passed; configured LF-to-CRLF notices only.
```

Environment: Python3.14.10, uv0.13.8, Windows local worker. All databases and
artifacts used for checks are temporary synthetic inputs under ignored paths.
No original artifact/labels were accessed and no actual calibration or model
performance was measured. Actual-model lane remains explicitly unverified.
Monitoring UI and CLI reference/performance commands remain T049; browser
recovery drills/human review remain T050. T037/B2/T042/T044 blockers persist.

## T048 intended-RED monitoring UI tests — 2026-12-09

T047 is committed as `11340f8`. Re-read next_work at this task boundary. Added
`web/tests/csv-pipeline-monitoring.test.tsx` with 13 intended-RED cases for T049's
future MonitoringPanel. No production frontend module/API/decoder was added.

Tests cover explicit reference/source selection with no automatic latest
baseline; data-only stable results despite absent model readiness; shifted
warnings without claims of model degradation; small/missing/incompatible
comparisons with null drift and visible sample counts; delayed-label performance
unavailability without numeric accuracy; failed worker/backlog; safe409 version
errors; pending worker progress; and rejection of label-bearing/nonfinite/
negative-count aggregate responses. Invented normal fixtures contain all nine
numeric and both categorical fields, compatible versions, fixed policy/digest,
1000 reference/target records, closed operational summaries and null performance.
Their histogram counts are checked before reaching the missing-component
boundary. Invalid-response cases intentionally mutate an initially valid fixture.
The fixture service uses the exact T047 routes and envelopes; job statuses are
consistent with pending/completed monitoring state. Tests use only invented
values and include no real labels, model outputs or private dataset access.

```powershell
# workdir: web
npm.cmd test -- --run tests/csv-pipeline-monitoring.test.tsx
# 13 intended assertion failures: missing T049 behavior: MonitoringPanel.
# Collection succeeded; no unrelated import or fixture failure.
npm.cmd test -- --run tests/csv-pipeline-monitoring.test.tsx --reporter=dot
# Same 13 missing-component assertion failures after fixture count validation.
npm.cmd test -- --run --exclude tests/csv-pipeline-monitoring.test.tsx
# Existing web suite: 325 passed across 23 files.
npm.cmd run typecheck
# Passed, including the new test file.
```

Environment: Node v24.21.0, npm11.19.0, locked Vitest5.1.0/React18.3.1/
TypeScript7.0.2. No dependency install or new browser tooling. These are jsdom
acceptance tests, not browser/human review. T048 is complete as a test-writing
unit; T049 remains open. The complete web suite including T048 is intentionally
RED until MonitoringPanel/decoder/API/Data integration exists. No conditional
pass, skip or placeholder component was introduced to hide missing behavior.
Backend regression remains the measured 325 passing fixture tests from T047;
the actual-model lane and T037/B2/T042/T044 gates remain unverified/open.

Next: implement T049 against these tests, add the scoped operator CLI commands
and isolation checks, then complete T050 browser/recovery drills with actual
safe receipts. No actual delayed-label performance execution is authorized here.
# T049 — Monitoring UI and operator boundaries (2026-12-09)

Request: [original prompt](../../prompts/development/2026-12-09-csv-mlops-t049-t050.md).
Scope was T049/T050 only; the shared Spec Kit selection was explicitly 008 with
`SPECIFY_FEATURE_NO_PERSIST=1`. Prerequisite script found the feature artifacts;
requirements checklist passed (13/13); no extensions/hooks were configured.

## Implementation and review

- `MonitoringPanel` is integrated into Data through preparation/prediction source
  callbacks. It requires an explicit reference UUID, displays stable/shifted/
  unavailable/failed/pending states, polls queued/running results, cancels stale
  requests on source changes/unmount, and validates receipt/source identity.
- Closed decoders reject unknown fields, invalid digests/UUIDs/versions/policy,
  nonfinite distances, negative counts, unsupported failure codes and unsafe
  aggregate extensions. Bins, rates, samples, raw-only/data-only distinctions and
  null unavailable values are retained. Rate warning validation matches decimal
  comparison at the strict 0.05 boundary. Operations are bounded to 20 entries.
- UI shows frozen versions/digests, eligible counts, bin counts/distances, rate
  warnings, queue/retries/failures, durations/readiness and quality trends. No
  row cells/labels/paths or account/event metric dimensions are introduced.
- `register-reference` reuses immutable reference registration and its clean,
  >=1000 eligible source gate; frozen vocabulary is bounded operator-root JSON,
  with exactly the two category keys. Receipts expose no filesystem paths.
- `performance` implements the required unavailable mode. B2 authorization is
  unresolved; it returns a null-metric safe receipt/exit 2 before DB or file
  access, even if paths are supplied. **Authorized delayed-label execution is
  still unimplemented/blocked**; the underlying restricted evaluation function
  exists, but no receipt or label read was authorized for this work. Tests spy
  on restricted reads, fitting, evaluation and release activation to forbid them.
- Operator docs record commands, boundaries and availability. No dependencies,
  label/model reads, training, reference refresh, promotion or shared DB changes.

## Commands and observed results

```powershell
$env:SPECIFY_FEATURE_DIRECTORY='specs/008-csv-mlops-pipeline'
$env:SPECIFY_FEATURE_NO_PERSIST='1'
.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireTasks -IncludeTasks
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t049-red2 backend/tests/csv_pipeline/test_monitoring_cli.py -q --tb=line
# Intended RED: 5 failed, all unsupported CLI command behavior.
npm.cmd --prefix web test -- --run tests/csv-pipeline-monitoring.test.tsx --reporter=dot
# Intended RED baseline: 13 missing MonitoringPanel assertion failures.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t049-green backend/tests/csv_pipeline/test_monitoring_cli.py -q --tb=short
# GREEN: 5 passed (4.14s).
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t049-regression backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 330 passed (98.05s), actual-model lane explicitly excluded/unverified.
npm.cmd --prefix web test -- --run tests/csv-pipeline-monitoring.test.tsx --reporter=dot
# 17 passed: all 13 original cases + queued recovery, source reset,
# backend wire text/failure codes and explicit prediction-source selection.
npm.cmd --prefix web test -- --run --reporter=dot
# Final: 342 passed across 24 files (12.27s).
npm.cmd --prefix web run build
# TypeScript checking and Vite production build passed.
```

Earlier diagnostics: CLI spy names were corrected to the actual existing public
functions before the final intended RED run. Initial UI GREEN was 12/13 because
negative wording matched an activation-instruction assertion; wording fixed.
The first full web run found 3 fresh-page request regressions: operations had
been fetched before a source existed. Fetch now waits for a preparation; existing
tests were preserved and all passed. Added fixture prediction ID annotation was
widened to the contract's `string|null` to resolve typechecking. No production
acceptance constraints were changed to pass these checks.

Versions: Python 3.14.10 / uv 0.13.8; Node 24.21.0 / npm 11.19.0;
locked React 18.3.1, TypeScript 7.0.2, Vitest 5.1.0, Vite 8.3.8.
Existing React SSR/EDA act warnings and the large Three.js build-chunk warning
remain nonfatal; no monitoring failure was suppressed. These are fixture/jsdom
checks, not browser review, actual-model validation or second-person reproduction.
T021/T028/T029/T035/T037/B2/T042/T044 remain open as previously recorded.
# T050 — Controlled drift/recovery supplement; browser gate OPEN (2026-12-09)

T049 implementation is committed as `050c329`. T050 is **partial and remains
unchecked**: the following measurements use the real API via FastAPI TestClient
(ASGI, not a browser or live TCP server) and separate worker processes. The
computer-use skill requires `node_repl`/`@oai/sky`; discovery confirmed no
`node_repl` or interactive browser tool in this session. No browser-control
fallback was used. No screenshots, browser rendering, browser timing, human
review or second contributor reproduction are claimed.

## Reproduction and actual observations

The committed [recovery harness](csv-mlops-m5-recovery-check.py) creates a fresh
ignored root, isolated database/blob directory, 3 deterministic invented CSV
batches and an explicit fixture approval/vocabulary receipt. No production DB,
user server, original model, label partition or existing source is modified.
The [decoder check](csv-mlops-m5-decode-check.mjs) then passes the actual API
JSON through the production frontend decoders under Node's built-in TypeScript
support. It supplements jsdom; it does not render the UI.

```powershell
$env:UV_CACHE_DIR='.cache/uv'
$env:PYTHONPATH='backend/src'
uv run --locked python evidence/tasks/csv-mlops-m5-recovery-check.py
# Passed. Output root .cache/t050-t4r6u3px; full safe receipts and summary.json.
node evidence/tasks/csv-mlops-m5-decode-check.mjs .cache/t050-t4r6u3px
# stable / shifted / operations: production frontend decoder accepted actual API receipt.
uv run --locked ruff check evidence/tasks/csv-mlops-m5-recovery-check.py
# Passed.
git check-ignore .cache/t050-t4r6u3px/pipeline.sqlite .cache/t050-t4r6u3px/stable.json .cache/t050-t4r6u3px/blobs
# All ignored. No generated DB/blob/report is committed.
```

Each batch: **1001 accepted, 0 rejected, 0 duplicates; 1001 features; 1 warm-up;
1000 eligible**. First event is 2024-01-01T00:00:00Z and the remaining 1000 are
2024-01-03T00:00:00Z; continuous coverage declares that full interval. Unique
account pairs and equal-time exclusion leave all historical feature values at
zero. Reference/stable amount is 1; shifted amount is 100. Both currencies USD,
format TRANSFER. This deliberately changes only the current amount log feature;
it does not promise a shift in all fields or predictive effectiveness.

| Field group | Identical target distance | Shifted target distance |
|---|---:|---:|
| Eight historical numeric features | 0 each | 0 each |
| current_amount_paid_log1p | 0 | 1 |
| current_payment_currency | 0 | 0 |
| current_payment_format | 0 | 0 |

Stable warning=false; shifted warning=true. Missing, unknown and rejection rates
all 0, deltas 0; no rate warnings. Reference and each target have 1000 eligible
samples. `drift-policy-v1` SHA-256:
`a1d2b87c2af15bacf5506bcf826fcea5b59179e8400e609b8e6b596850a8b70f`.
Version tuple: `csv-transactions-v1` / `csv-cleaning-v1` /
`hi-small-temporal-v1`; model/calibration IDs and hashes null (data only).
Reference digest:
`52e711d0e109b62267613749d100018f74e58cde129c04d59c0f314a8ae2fbb4`.
Stable semantic report digest:
`c1b6c986fef309c96a93537e52e53a7576fd5ef0af9825faef753d6b87f96b73`.
Shifted report digest:
`8ed014eb99840cdd3a21c152745085a2f82dbd45d8f12f65a01c83300269a1d3`.

Recovery observed: submit shifted request with no worker => queued/no report;
owned subprocess claims it => running/no report; terminate only that PID, close
the API instance, wait **61 actual seconds**, create another API instance and
restart CLI worker against the same persistent root. It finishes **attempt 2**
with one immutable published report. Queue 0; retried jobs 1;
`error_counts={"LEASE_EXPIRED":1}`. Stable report before/after restart is exactly
equal, including its semantic digest. No synthetic clock advance or lease-duration
change was used. All owned processes exited; no user process was stopped.

Observed stage totals: quality 3 attempts / 4.862979054450989s; preparation 3 /
4.627011716365814s; monitoring 3 / 65.3559923171997s. Monitoring total includes the
expired attempt and downtime; it is not an inference latency benchmark. An
initial harness run detected a marker-publication race (file existed before its
contents were visible); its child was terminated in `finally`. Marker publication
was made atomic and a fresh isolated run produced the successful receipts above.
No production code was changed by that harness correction.

Delayed-label execution was **not authorized or performed**. Both reports have
`performance_unavailable`, `reason=approved_labels_unavailable`, `metrics=null`.
No accuracy, label join, detector fit, mapping fit or release promotion occurred.
Original-model/score-monitoring positives remain gated by approved artifacts;
existing T037/B2/T042/T044 remain unresolved.

## Remaining browser/human check to close T050

With an available browser runtime, use an isolated persistent database and the
same deterministic batch construction: upload/prepare reference and identical/
shifted batches, register the explicit reference through the CLI, and submit
comparisons on Data. Verify counts, policy/version, tables and warnings visually;
stop only the owned worker, observe queued/running UI with no fabricated report,
reload during the drill (reselect/upload the source as the page's fresh-session
policy requires), restart the worker after lease expiry, and confirm the UI
updates to the immutable recovered report. Capture actual browser steps/results
and any human review here. Do not replace these observations with the existing
17 jsdom tests or decoder acceptance. Keep delayed performance unavailable until
its separately frozen authorization is resolved. No Phase 8 task was started.
# Phase 7 review follow-up — 2026-12-09

See [full review and RED/GREEN evidence](csv-mlops-phase7-review.md). Fixed frozen
request idempotency after later baseline registration, frontend histogram/bin
integrity, transient read recovery without new job submission, and misleading
stable wording for entirely unobserved fields. Regression: **331 backend fixture
tests and 350 web tests passed**; build/typecheck/Ruff passed. Fresh isolated
reference/shift and real lease-expiry recovery repeated successfully; current
decoders accepted actual receipts in ignored `.cache/t050-u3oiko6u`.

**Status correction:** T049 is partial, because the authorized delayed-performance
executor is unimplemented even though safe unavailable mode exists. T050 remains
open for actual browser observations. Earlier dated completion claims describe
the narrower implemented UI/unavailable mode and do not close either requirement.
Actual model/label and B2 authorization gates are unchanged; no Phase 8 work began.
