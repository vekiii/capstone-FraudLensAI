# Feature 008 T030 intended-RED baseline — 2026-12-09

## Scope and constraints

Executed T030 only. Read `specs/008-csv-mlops-pipeline/spec.md` (FR-008/009,
SC-003), `data-model.md`, `contracts/api-v1.md`, `tasks.md`, and the current
CSV pipeline repository, blob store, registry, inference code, and adjacent
registry/prediction tests. No production code, migration, original model, labels,
or calibration/evaluation data were accessed or changed. Test artifacts use
deterministic mock bytes and metadata.

## Test-first RED result

Added `backend/tests/csv_pipeline/test_lineage.py`. The initial pytest invocation
could not access the machine-level pytest temp root. Re-running with a workspace
temp root isolated the environment issue; tests collected and executed normally.

Command:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t030 backend/tests/csv_pipeline/test_lineage.py -q
```

Result: **9 failed, 2 passed**. Failures are explicit missing-functionality
assertions: `fraudlens.csv_pipeline.lineage` does not exist, replay is not
implemented, registered artifacts lack a parent model reference, and prediction
runs lack a semantic digest. No collection/import or fixture failures occurred
in the successful run. Existing content-addressed blob tampering detection and
stale activation revision fencing passed.

The test payloads cover stable equality, changed input/configuration/model
identity, volatile timestamp/UUID exclusion and stored replay. Registry checks
cover immutable identities, parent lineage, stale compare-and-swap activation,
and retained prediction identity over activate/rollback. Tampering uses only a
temporary mock blob.

## Checks and environment

- Python: **3.14.10** (`uv run --locked python --version`).
- Ruff: `uv run --locked ruff check backend/tests/csv_pipeline/test_lineage.py` —
  passed.
- `git diff --check -- backend/tests/csv_pipeline/test_lineage.py` — passed.
- Full backend regression suite not run; this task is the intended-RED test
  authoring milestone.
- No model, label, calibration or evaluation files were opened.

## Review and status

The first test run failed at pytest's default machine temp directory due to
Windows access denial. It was not recorded as product RED; the successful
workspace-local rerun above is the test result. Two tests passed because
safeguards were already implemented by earlier tasks. At that T030 handoff, the
lineage cases awaited T031/T032; the current implementation now passes them.
Human review remains pending.

**At the time of the T030 RED run, next step:** implement T031/T032 against this
test file, preserving semantic canonicalization and immutable history.

## T031 implementation and verification — 2026-12-09

Implemented the additive lineage schema and persistence behavior. The repository
already used a file named `V003__model_registry_predictions.sql`; replacing or
renaming it would break databases that recorded that migration. The requested
`V003__artifact_lineage.sql` is therefore additive and the migration runner
orders the existing registry schema before it. Both filenames are recorded
separately, so existing pipeline databases can apply the new schema once.

The new schema stores immutable base/calibrator artifact versions, digest and
manifest blob references, parent references, immutable activation history and
per-prediction semantic JSON/digest snapshots. Base model registration publishes
its artifact version and release in one SQLite transaction; only one base
detector is allowed, while calibrators are additive, content-hash checked and
must reference that base. Existing model and release identities remain
immutable. Native model loading now checks both content-addressed blobs and the
published bundle before deserialization.

Activation uses `BEGIN IMMEDIATE`, compares the caller's expected revision,
records the prior/new release, and updates the active pointer in the same
transaction. Rollback is a new activation-history revision and requires the
target release to have been active previously. Historical prediction snapshots
and result blobs are not updated by activation or rollback.

Semantic prediction digests use canonical UTF-8 JSON, sorted object keys,
normalized UTC timestamps, finite values and stable record ordering. Creation
timestamps, job/run/retry IDs and durations are excluded. The digest and
canonical semantic document are committed atomically with prediction rows and
the result blob reference. Stored replay verifies the referenced blob and
recomputes the snapshot digest. T030 fixtures were corrected to seed a stored
prediction snapshot and to represent calibrators as child versions of the one
base model; their integrity assertions remain intact.

Verification used uv **0.13.8**, Python **3.14.10**, pytest **9.2.0** and the
locked environment; no dependency was added. Commands and results:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t031 backend/tests/csv_pipeline/test_lineage.py backend/tests/csv_pipeline/test_registry.py -q
# 16 passed
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t031 backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q
# 196 passed
uv run --locked ruff check backend/src/fraudlens/csv_pipeline/lineage.py backend/src/fraudlens/csv_pipeline/repository.py backend/src/fraudlens/csv_pipeline/registry.py backend/tests/csv_pipeline/test_lineage.py backend/tests/csv_pipeline/test_storage.py
# All checks passed
git diff --check
# passed
```

The required actual-model lane was excluded because the approved original model
and manifest are still unavailable; no model or labels were opened. These
synthetic artifact tests do not establish original-model readiness. T030 and
T031 are complete. T032 lineage resolution/API/CLI, T021/T028 original-model
checks, and human review remain open.

**Next step:** execute T032 to provide safe resolved lineage and reproduce CLI
behavior, then verify its HTTP/API contract and historical replay path.

## T032 resolved lineage and replay receipts — 2026-12-09

Implemented path-free prediction lineage resolution over the immutable
prediction snapshot, registered base artifact, release, activation history,
and any child calibrators. The resolver checks semantic identity against the
persisted run, recomputes the semantic digest, and verifies content-addressed
prediction/model/manifest blobs. Calibration is explicitly unresolved when a
prediction did not snapshot a calibrator. Receipts distinguish a synthetic
fixture from registered bytes and always report actual-model parity as
unverified; they do not return local paths.

Added read-only `GET /prediction-runs/{id}/lineage` and
`GET /prediction-runs/{id}/replay` endpoints and the local
`fraudlens-csv-pipeline reproduce --prediction-run-id <uuid>` command. Safe
errors omit filesystem paths. No training, model loading, label reads, or
calibration/evaluation-data access was performed.

T032 verification used uv **0.13.8**, Python **3.14.10**, pytest **9.2.0**.
No dependency was added. Commands/results:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t032 backend/tests/csv_pipeline/test_lineage_resolution.py backend/tests/csv_pipeline/test_lineage.py backend/tests/csv_pipeline/test_registry.py backend/tests/csv_pipeline/test_release_api.py -q
# 23 passed
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t032-full backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q
# 200 passed
uv run --locked ruff check backend/src/fraudlens/csv_pipeline/lineage.py backend/src/fraudlens/csv_pipeline/repository.py backend/src/fraudlens/csv_pipeline/api.py backend/src/fraudlens/csv_pipeline/cli.py backend/tests/csv_pipeline/test_lineage_resolution.py
# All checks passed
```

The first broad-suite attempt reused the targeted pytest base directory and
encountered six Windows fixture-cleanup errors from locked SQLite files; a
fresh base directory completed with 200 passing tests. The required
`test_actual_model.py` lane remains excluded because the approved original
model/manifest and provenance receipt are unavailable. No original-model score
parity is claimed. T032 is complete; T033 UI tests, T034 UI implementation,
T035 crash/restart checks, and T036 operator documentation remain open.

**Next step:** write the T033 lineage/release-status/replay result UI tests,
then implement T034 against the frozen path-free receipt shapes.

## T033 lineage UI intended-RED tests — 2026-12-09

Added `web/tests/csv-pipeline-lineage.test.tsx` with synthetic-only response
fixtures. The cases require distinct wording for synthetic fixture verification
versus actual-model parity, display the immutable release and replay digest,
and expose missing release/calibration references. The panel is intentionally
loaded dynamically so its current absence is reported as an explicit missing
T034 behavior assertion rather than a test collection/import failure.

```powershell
npm.cmd test -- --run tests/csv-pipeline-lineage.test.tsx  # from web/
# intended RED: 3 failed because LineagePanel is not implemented (T034)
npm.cmd --prefix web run typecheck
# passed
```

No frontend production files changed. Synthetic test receipts do not verify
the original model. T033 is complete as a test-first task; all three UI tests
remain RED until T034. **Next step:** implement `LineagePanel` and its API
decoders/integration against these receipt fields without exposing paths or
claiming original-model parity.

## T034–T036 lineage UI, crash checks, and operations — 2026-12-09

T034 implemented a read-only `LineagePanel` on the Data page. It presents the
prediction run ID, semantic digest/replay status, model/release versions and
digests, unresolved calibration/release references, activation history, and
current active-release readiness. Navigation is by local section anchors. The
panel states actual-model parity is not verified and gives the local CLI
activation syntax; it does not accept artifact paths or mutate release state.
API additions use closed decoders for lineage and replay receipts. The
PredictionPanel reports the created prediction run ID to the Data page.

T035 added synthetic-only checks for persisted semantic digest replay after
reopening the SQLite repository and for activation transaction failure after
an injected `activation_history` insert crash. On failure, the active pointer
remains empty and activation history has no partial row. Existing worker fault
tests also inject a child crash after blob publication but before database
publication and confirm there is no dataset/source-blob DB record for the
orphaned publication. Existing deterministic lineage tests activate a second
temporary synthetic verified release and roll back to the first, confirming
the historical prediction snapshot remains unchanged. These are synthetic
crash/restart tests only. The required original-model replay after process
restart and approved-original release activation/rollback were not run: the
approved model/manifest/provenance receipt is unavailable, and no frozen
authorization exists to access model or calibration/evaluation data. T035
remains open; no synthetic result is claimed as an original-model positive.

T036 added [the CSV pipeline operations runbook](../../docs/csv-mlops-operations.md)
covering trusted artifact receipts, read-only original bundles, independent
persistent database/blob roots, revisioned activation/rollback, digest replay,
retention, read-only orphan inventory, and no deletion-by-default.

Verification on the locked Python 3.14.10 / uv 0.13.8 environment and Node
package lock:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t035-final backend/tests/csv_pipeline/test_lineage.py backend/tests/csv_pipeline/test_worker.py -q
# 29 passed
uv run --locked ruff check backend/tests/csv_pipeline/test_lineage.py
# All checks passed
npm.cmd test -- --run tests/csv-pipeline-lineage.test.tsx  # from web/
# 3 passed
npm.cmd test -- --run  # from web/
# 312 passed across 22 files
npm.cmd run typecheck  # from web/
# passed
```

The first pytest attempt used Windows' shared AppData temp directory and failed
because that location is inaccessible in this session. Re-running with an
ignored workspace-local `--basetemp` succeeded. The full frontend suite prints
an existing Vitest jsdom-worker advisory; all tests passed. No model, labels, or
calibration/evaluation data were accessed. Human review and actual-model
parity remain pending.

T034 and T036 are complete. T035 is partially verified and remains open for
the custodian-approved original-model receipt and authorized actual-model
restart/release verification.

**Next step:** obtain the approved original model/manifest/provenance receipt
and frozen authorization, then complete T021/T028 prerequisites before
attempting T035's actual-model replay and activation/rollback checks.
