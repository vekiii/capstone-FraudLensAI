# T054–T056 reproduction evidence — 2026-12-10

Request: [original prompt](../../prompts/development/2026-12-10-csv-mlops-t054-t056.md).
Base commit: `cbbd043812d705ab6ff4d3fd7db68ae10cfa7ca8`, initially clean.
Feature 008 explicitly selected; prerequisite script passed; requirements
checklist 13/13; no extension hooks. Scope is T054/T055 and the executable local
part of T056. **T056 and SC-006 remain open for a real second contributor.**

## Implementation and RED/GREEN

The existing dependency-free Chrome/CDP method in
`evidence/tasks/T019-browser-verification.mjs` was available, as was installed
Chrome. Added [bounded journey](../../evals/csv_pipeline/browser.ts), using Node24
built-ins and a new independent browser profile. No package added or lock changed.
The harness permits only an explicit loopback HTTP origin, uses an ephemeral CDP
port, bounds commands/conditions/overall duration, closes Chrome, and writes a
receipt. It calls the real UI/API/worker without response substitution.

The existing UI deliberately discarded automatic local-storage selection. Added
an explicit, UUID-validated saved-quality-job lookup and displayed the job ID;
fresh pages still start without a report. The new regression first failed with
`saved quality job lookup is missing` (1 failed, 12 passed), then passed (13/13).

The first healthy real-browser run passed mixed upload and reload but timed out
waiting for prepared records. It exposed a one-shot GET while preparation was
queued. Added a regression using a valid queued response: it failed because the
second response was never read (1 failed, 7 passed). An earlier draft incorrectly
used the unsupported status `preparing`; that invalid-response failure was
corrected and **does not count as intended RED**. Added a cancellable 1s poll with
a 120s deadline, distinct processing wording, and a timeout regression. Focused
quality/prediction GREEN was 21/21 before the added deadline case; final web suite
is **353 passed, 24 files**. Application source changes are confined to the two
CSV panels; no API/permission/model boundary was widened.

## Actual checks and receipts

| Check | Observed outcome |
|---|---|
| Fresh Python environment | `UV_PROJECT_ENVIRONMENT=.cache/t056-venv uv sync --locked --all-groups`: 54 packages installed, Python3.14.10; uv0.13.8 |
| Fresh npm dependencies | Copied committed package/lock to empty `.cache/t056-clean-web`; `npm.cmd --prefix .cache/t056-clean-web ci --ignore-scripts --no-audit --no-fund --cache .cache/npm`: 91 packages installed |
| Web regression | 353 passed across 24 files |
| App build/typecheck | Local build and rebuilt container build passed; existing >500kB Vite chunk warning retained |
| Browser TypeScript | Explicit strict `tsc --noEmit` using existing Node types passed |
| CSV fixture backend | 373 passed, actual-model module explicitly excluded |
| Broader backend regression | **1779 passed, 2 skipped**, 518.61s; actual-model module explicitly excluded |
| Privacy audit / Python lint | Tracked-file audit and Ruff for new delivery harness passed |
| Real Chrome | Chrome158.0.8127.108; final six-stage journey passed without uncaught browser exceptions |
| Delivery/rollback | Both images healthy; identical nine migration filenames/hashes and applied inventory; stopped-state backup integrity `ok`; queued worker recovery; prior-image rollback and candidate reactivation preserved all logical DB history and blob hashes |
| Final container state | Only `csv-t054-t056` app/worker stopped; temporary volume and backup retained |

Actual [browser receipt](csv-mlops-m6-browser.json): mixed counts 4 source,
1 accepted/2 rejected/1 duplicate; reload and explicit stored lookup; clean counts
3 accepted with 3 features/1 warm-up/2 scoreable; no approved model active and no
predictions; lineage empty; missing evaluation unavailable; real worker publishes
missing-reference monitoring with performance unavailable and bounded operations.
This does not close T050's stable/shifted-browser drill or verify actual scores,
populated prediction lineage, calibration or model effectiveness.

Full backend command used the runbook's absolute inherited PYTHONPATH,
`--import-mode=importlib`, legacy helper paths, workspace-local
`--basetemp=.cache/t056-regression-temp` and `cache_dir=.cache/t056-pytest-cache`.
The two existing skips were `test_results_api.py:51` (local frozen model,
manifest and authorized aggregate reports absent) and `test_artifacts.py:135`
(Windows symlink creation unavailable). Six existing LightGBM `eval_set`
deprecation warnings came from the synthetic diagnostic regression. This legacy
check fits/roundtrips a tiny invented model; it does not train or verify the
approved detector or provide effectiveness evidence. Post-stage privacy audit
passed for 1206 tracked files; staged diff whitespace checks passed.

Actual [delivery receipt](csv-mlops-m6-delivery.json) captures migration/lock/image
digests, release absence, backup hashes, complete logical-history digest and blob
inventory. The backup at `.cache/t056-delivery-5088f1772b5c4d3e83a0f7ac330ae3d0/backup`
contains the full quiescent state. Read-only inspection found six datasets, two
preparations/six features, nine jobs, one monitoring report and zero model
releases/predictions/calibration reports/activation entries. These historical
records and all three deduplicated blobs survived both image switches. Browser
final verification subsequently added another fixture journey; it did not
overwrite this backup or any historical record.

Receipt SHA-256 (captured file bytes):

- browser JSON: `f571e63b4775e66f41e0c9f5d894034359034646f53f9d0c4d702e3f6ec7b347`
- delivery JSON: `397d820b4558c2b9e7435ee2ef7916afaf167d25ab7be1f971cf18057e930042`

## Verified build and release scope

- Candidate local Docker image ID: `sha256:b7649ade5b1f1605222ba8b7ba32d89d4961917b415c11987c6b5993bf17935e`.
- Prior local ID: `sha256:640f105de3998d4f83ff3e32d3a801ebb340b0206d968b448d4bef76f7427523`.
- `uv.lock`: `d3673491e9c1b0e5080f121486f8379b95426215ce7a52a1e4127c6768a928e1`.
- `web/package-lock.json`: `f385bd7caffd10d7d188d262d34191d2e3eb811dfaf63e957bac20e90bf0540a`.
- Changed application input, QualityPanel working bytes: `185ad5bf18d25ff68dfb656cae4644d26ec59e2e0d9118b6232946abaaf317d8`.
- Changed application input, PredictionPanel working bytes: `1ee2912abfdb80dc32f244985d426ee8699ce9a1d18ff7a5c76a39afa9849108`.

This image was built from the base commit plus these reviewed application edits;
it is a working-tree build, not a final-commit-attested published release. Docker
inspect supplied the IDs; the first attempt incorrectly selected BuildKit's
config digest and Docker rejected it as nonexistent. Selecting the inspected
image ID corrected that diagnostic. No remote publish/deployment occurred.

`active_csv_release_id` is null, releases empty, model readiness false with
`no_active_release`. Model/manifest/calibrator/release semantic digests are
**unavailable**, not fabricated. No original model or real labels were accessed,
and no approved-detector training, actual calibration/effectiveness evaluation
or release activation was executed.
T021/T028/T035/T037/B2/T042/T044/T049/T050 retain their existing independent gates.

## Commands and environment limitations

See the complete [manual local delivery runbook](../../docs/csv-mlops-delivery.md).
Executed browser command:

```powershell
node evals/csv_pipeline/browser.ts --base http://127.0.0.1:18081 --browser 'C:\Program Files\Google\Chrome\Application\chrome.exe' --output .cache/csv-browser-final.json
```

Executed delivery command with the two IDs above:
`uv run --locked python infra/csv-pipeline/verify_delivery.py --candidate <candidate-id> --prior <prior-id>`.
Only project `csv-t054-t056`, port18081 and its named volume were exercised.
No existing user state volume, schema migration/downgrade or rollback data reset.

Initial sandbox network access blocked fresh uv downloads; authorized retry
succeeded. In-place npm ci encountered Windows EPERM on an active native Vite
binding; restored the existing installation using its unchanged lock, then proved
clean npm ci separately in a new directory. The live Vite process was preserved.
Initial Chrome sandbox launch did not expose CDP; authorized launch succeeded.
One browser run began before the isolated server was healthy and timed out;
healthy-server reruns supplied the behavioral results above.

The first backend invocation hit repeated default-temp setup errors and was
stopped. A scoped reproduction confirmed `PermissionError [WinError5]` scanning
the machine's `Temp/pytest-of-*` directory, before test behavior ran. Workspace
`--basetemp` and `cache_dir` resolved it; the 373-test fixture rerun passed.
A one-line SQLite diagnostic had a shell quoting SyntaxError; the corrected
read-only diagnostic supplied the actual table counts above. The delivery run
also emitted a Windows certificate-store warning; all local HTTP/Docker checks
completed. Environment failures are not acceptance RED results.

## Second contributor — pending, no attestation

No second contributor supplied a run or receipt in this session. This agent's
execution, a second command invocation or a generated identity cannot fulfill
SC-006. Human review is also pending.

A second human contributor should use their own clean checkout/environment,
record their name/date/OS, exact commit and lock hashes, follow the locked setup
and isolated delivery runbook, and independently upload mixed CSV, record the
quality job ID, reload/open it and verify unchanged counts after app restart.
Attach their actual terminal/browser receipt and scope. Record the inspected
image IDs and retained volume; leave model/calibration verification unavailable
unless the separately approved inputs and authorization actually exist. Do not
copy this workstation's results as their own. This is the concrete remaining
T056 next step; no external teammate message was sent.
