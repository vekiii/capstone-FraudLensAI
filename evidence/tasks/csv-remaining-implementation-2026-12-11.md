# Feature 008 remaining software implementation - 2026-12-11

[Request](../../prompts/development/2026-12-11-original-model-and-remaining-tasks.md),
[artifact receipt](original-lightgbm-transfer-2026-12-11.md),
[operator guide](../../docs/csv-mlops-restricted-execution.md).

## Implemented boundaries (T042/T049/T060/T061)

- Added `operator.py` and additive V008 execution-plan/attempt tables. No existing
  history is rewritten. Immutable plans bind method, purpose, model/manifest,
  original feature pin, actual numeric runtime, complete restricted file hashes,
  prediction/label manifests, target IDs, exclusions, provenance and UTC coverage.
- Authorization, base blob integrity, environment and exact opaque file hash are
  checked before restricted JSON/label decoding. Dataset receipts are matched to
  frozen method prediction/identity/exclusion digests. Exact joins, duplicate/type/
  class support, base selection, consumed holdout and reused validation exclusions
  are checked before fitting/evaluation. No owner evidence is inferred from files.
- Only the frozen sigmoid estimator fits, only on fit records. Convergence/slope
  and checked fit/evaluation identity/exclusion receipts drive eligibility; the
  operator does not use the legacy fixture helper's hardcoded candidate assurances.
  Coefficient/manifest bytes are reverified before evaluating. Detector hashes
  stay identical. Reports use the existing closed aggregate publication/API.
- Evaluation and performance purposes cannot be swapped or reused as a second
  look. SQLite claims precede label reads; aggregate/coefficient checkpoints can
  be republished without recomputation. Without a checkpoint, an interrupted claim
  remains consumed and fails closed. No reset/retuning path was added.
- Accepted invented calibration can be explicitly activated as a new release and
  loaded by existing inference; runtime fit support metadata is recorded. Actual
  release activation remains separate from eligibility. No original calibrator
  was fitted or promoted.
- Delayed performance verifies the exact completed stored run, source and model/
  manifest and ordered prediction hash. It persists raw-score aggregates without
  fitting or promotion. It remains operator-only; drift/UI unavailable states are
  unchanged when no separately completed performance evidence exists.
- Found and fixed an actual UI gap under FR-007/014: persisted active calibrated
  values were omitted while the page always claimed calibration unavailable.
  Optional columns now show those returned values/identity; raw review decisions
  and the existing raw-only table remain unchanged. No fabricated scores.

## RED -> GREEN and verification

1. New executor test module initially produced **11 intended missing-module setup
   errors** for the absent restricted executor. First implementation then passed
   11 tests. Expanded restricted/CLI/storage regression: **72 passed**. Later final
   executor cases: **22 passed** (invented records/labels/artifacts only).
2. New calibrated-value UI test failed as intended: **1 failed / 9 passed**, missing
   the returned calibrated value. After the conditional display fix, full web:
   **376 passed (27 files)**. Build/typecheck exit 0; existing Three.js large-chunk
   and Cases/investigation static/dynamic import warnings remain.
3. First full fixture backend run: **1904 passed / 2 skipped / 1 failed** because
   the exact expected migration inventory omitted new V008. Added its explicit
   filename without weakening idempotence or separate-database preservation.
4. Next full backend run: **1907 passed / 2 skipped**, 273.26s. After tightening the
   restricted label-manifest content binding, the **22 executor tests passed**
   again. Final full-source fixture regression after the manifest binding change:
   **1907 passed / 2 skipped / 6 existing warnings**, **600.16s**, using the command
   below. The required original-model lane was separately rerun: **1 passed in
   5.51s**. Counts overlap and are not independent evaluation evidence.
5. Ruff (CSV source/tests and original-model drill), strict browser TypeScript,
   tracked privacy/generated-output audit and `git diff --check` passed. No new
   dependencies or lock changes. Standard fixture CI configuration remains unchanged.

Full regression command uses the actual CI child-process environment:

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'backend/src')
.venv/Scripts/python.exe -m pytest backend/tests -q -ra --import-mode=importlib -o 'pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration' --ignore=backend/tests/csv_pipeline/test_actual_model.py -p no:cacheprovider --basetemp .cache/original-model-release-regression
npm.cmd --prefix web run test -- --run
npm.cmd --prefix web run build
.venv/Scripts/python.exe -m ruff check backend/src/fraudlens/csv_pipeline backend/tests/csv_pipeline evals/csv_pipeline/verify_original.py
node web/node_modules/typescript/bin/tsc --noEmit --strict --allowImportingTsExtensions --target ES2022 --module ESNext --moduleResolution Bundler --types node --typeRoots web/node_modules/@types --skipLibCheck evals/csv_pipeline/browser.ts
.venv/Scripts/python.exe infra/csv-pipeline/audit.py
git diff --check
```

Existing skips: results API requires the full local frozen-model/manifest/authorized
aggregate set (the model alone does not provide it); Windows symlink creation is
unavailable in this test context. Six existing LightGBM eval_set deprecation
warnings remain. These skips do not replace the separately passing T028 native lane.

## Actual browser/model/recovery evidence

`evals/csv_pipeline/verify_original.py` runs on new ignored SQLite/blob/profile
state and ephemeral loopback ports. It changes no existing app database, model
configuration or original artifact bytes. It retains receipts, stops its own
processes, and never reads labels, trains the detector, calls providers or repeats
T230. Installed Chrome: **159.0.8154.58**; Python **3.14.10**; Windows 11 build
26300; CPU Intel64 Family 6 Model 186 Stepping 3.

Passing original-model runs verified:

- 1001 invented records give one warm-up and 1000 eligible actual native scores;
  forward/back browser pagination displays 100 rows per page and immutable model/
  release references. Populated lineage/replay resolves without asserting that a
  stored-digest match itself proves native-model parity (T028 is separate).
- 1000-eligible stable and shifted browser comparisons: all stable distances **0**;
  shifted current_amount_paid_log1p distance **1**, warning true, other fields 0.
  Frozen policy/version/sample counts and report digests are retained.
- Owned worker stopped before submission: UI observes queued state. Then a real
  owned worker-tree crash after lease claim, actual 60-second lease expiry and
  restarted worker result in **attempt 2, succeeded**. Stable report remains intact.
- A separate reversible missing-source fault only in the temporary blob store
  produces an actual failed quality job. Restoring the exact bytes and clicking
  **Retry processing** in Chrome succeeds on attempt 2 without reupload.
- Real API stop/restart preserves lineage/semantic snapshots. A second verified
  original-model release is activated then rolled back with revision checks; old
  prediction release and semantic bytes remain unchanged.

Final expanded receipt:
`.cache/original-model-drill-1796991011613799500/receipt.json` (passed, browser four
stages, zero exceptions). Prior resource/lease receipt:
`.cache/original-model-drill-1796990877943287600/receipt.json` (passed). Final expanded
run sampled worker-tree RSS sum **217792512 bytes** over 791 samples and Node/Chrome
tree **4734001152 bytes** over 891 samples, interval 0.1s. This is a sampled sum,
not an absolute memory-peak guarantee; shared pages may be counted multiple times.
Worker observed usage is below 1 GiB. Browser memory needs human performance review;
no browser-memory budget or unsupported explanation is invented. Exact final 10k
timing is **5.700s after submission**, plus **0.087s submission**, with 10000
accepted. A prior successful run measured 1.856s after submission; these timings
are observations on this workstation under different concurrent check loads.

The standard six-stage fixture-only browser journey also passed with zero errors
after adding the optional original-model scenario. Its original default polling
deadline remains unchanged. Only the explicit original-model crash drill waits
for real lease expiry within the existing 120s stage/150s journey deadlines.

Earlier attempts are retained honestly: the first draft rejected an incorrectly
included reserved unknown vocabulary token; sandbox Chrome disconnected CDP
before checks; another draft queried the wrong lease-table column. Corrected
fresh isolated runs passed; none of those failures is presented as success.
Windows emits an existing certificate-store warning even for loopback urllib;
PowerShell stderr handling can give the wrapper a nonzero exit despite a native
passing receipt. Actual JSON results/exception-free completion are recorded above.

## Remaining scope

No independent new calibration data was supplied. No actual calibration,
delayed-label performance, effectiveness evaluation or probability improvement
claim is made. Supplied historical predictions and incomplete earlier-experiment
ID mappings do not resolve T037/T064/B2. T044/T065 need those prerequisites before
one actual execution. Real second-contributor reproduction (T056/T068), human
review/resource disposition (T016/T067), and protected trusted-runner provisioning/
original-artifact CI (T069) remain external gates. No fresh Docker/model-container
execution or remote workflow dispatch/push was performed for this patch.

Convergence outcome: **tasks_appended**, five existing remaining gate areas traced
as T074-T078 in Phase 12. Two HIGH/three MEDIUM partial findings, across 15 FRs,
7 SCs and 21 acceptance scenarios with the plan/constitution. The implemented
bounded software scope is verified; the entire feature is not declared complete.
