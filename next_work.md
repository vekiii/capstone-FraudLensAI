## Feature 010 incremental CSV ingestion — T011–T023 progress — 2026-12-19

Completed T011–T023 in `specs/010-incremental-csv-ingestion/tasks.md` on
`feature/010-incremental-csv-ingestion`. Added source-job submission recovery,
pure canonical-record classification, conflict-safe immutable event insertion,
atomic reconciliation/recovery tests, queue/retry lifecycle coverage,
concurrent append/rebuild/event-ID race tests, late-event sequence checks,
historical source-set and verification-replay admission checks, compatible
quality-job/dataset reuse, deterministic rebuild digest validation, and atomic
generation activation failure tests. Tasks T011–T023 are checked with links to
the [execution receipt](evidence/tasks/feature-010-t011-t023-2026-12-19.md).

Verification: feature-focused contracts/CLI/migration/incremental suite **45
passed**; full `backend/tests/csv_pipeline` regression **474 passed in 253.04s**.
After the full run, the strengthened barrier-based duplicate-event admission
test passed separately (**1 passed**), then the current focused suite passed
again (**45 passed**). Ruff passed for changed Python files and final
`git diff --check` passed. No public API/CSV/quality/scoring contract or
Feature 008 gate changed. No hosted run, independent review, commit or push was
performed in this task. T024 onward remain open; reviewer-owned checklists were
not modified to signal approval.

**One concrete next step:** execute T024 (derive and verify run quality and
incremental totals independently, including unresolved-run checkpoint/error
reporting) before proceeding to lineage work.

## Graph database investigation proposal — 2026-12-19

Prepared [graph-database-proposal.md](docs/data-engineering/graph-database-proposal.md)
for team review. Reviewed the root contributor instructions, constitution,
`original_idea.md`, current pipeline review, incremental ingestion design, and
Feature 010 V009 migration/schema. Confirmed current durable transaction details
remain in source blobs and per-file outcomes; V009 `event_registry` stores event
identity, fingerprint and first-seen provenance, but not account endpoints or
complete graph facts. No application architecture, dependency, database, or
projection was changed.

Exploratory evidence: Python stdlib `sqlite3` 3.49.1 over a 5,000-edge synthetic
in-memory table returned 2 direct neighbors in 0.000109s and 3 depth-3 reachable
nodes in 0.000211s. A single smoke run only; not a comparative benchmark, not
production-scale validation, and Python `tracemalloc` excludes SQLite C memory.
No NetworkX or Neo4j benchmark was run; repository dependency manifests contain
no NetworkX/Neo4j reference. Proposal recommends **NO GO** for MVP graph storage
or projection and asks the team to identify a named workflow and thresholds
before approving a separate synthetic benchmark. No new dependency was added.

**One concrete next step:** obtain a recorded team decision on whether a named
multi-hop investigation workflow merits a separate synthetic benchmark. Keep
Feature 010 T011 and the independent Feature 008/PR #13 gates unchanged.

## Feature 010 incremental CSV ingestion — implementation progress — 2026-12-19

The user explicitly confirmed team approval for Feature 010 and requested the first ten tasks from its task plan. Work is on `feature/010-incremental-csv-ingestion`, based on Feature 008 source revision `6e171e5af2b0ce5a978a22adc330a33ae763e462`. Approval policies and unresolved acceptance gates are recorded in `specs/010-incremental-csv-ingestion/approval-decision.md`.

T001–T010 are implemented: closed manifest/report contracts; additive V009 schema; clean initialization and simulated V008 upgrade; collection/run admission and concurrent mutation guard; idempotency and source identity handling; local CLI source resolution under the operator root with source-size bounds. Incremental focused tests: **23 passed**. Complete `backend/tests/csv_pipeline` regression: **452 passed in 205.23s**. Ruff: **All checks passed**. The first broad regression run caught one existing test's expected migration list ending at V008; it now includes V009, and the complete rerun passed. The first pytest attempt could not set up temp fixtures because the machine temp path denied access; successful runs used workspace-local pytest temp directories. Detailed evidence: [Feature 010 T001–T010 progress](evidence/tasks/feature-010-first-ten-task-readiness-2026-12-19.md).

Feature 008 and PR #13 review gates were not changed. No commit, push or merge occurred. Detailed evidence: [Feature 010 T001–T010 progress](evidence/tasks/feature-010-first-ten-task-readiness-2026-12-19.md).

T011–T023 have since been completed on the Feature 010 branch; see the current
handoff at the top of this file. Do not infer T024 onward, independent review,
or Feature 008/PR #13 gates complete from this test run.

## PR #13 fixture CI failure follow-up — 2026-12-18

After `dcfff05` was pushed, both reported CSV Pipeline MVP Actions runs failed in
the same backend regression step. Their attached logs are duplicate executions:
**1,939 passed, 36 skipped, 4 errors**. The four parametrized cases in
`backend/tests/integration/test_local_contribution_flow.py` eagerly constructed
`ModelScorer` from ignored frozen-model inputs before checking the optional
verified sidecar. Those private model/feature inputs are absent on fixture-only
GitHub runners, so setup errored instead of reporting the cases as unavailable.

Updated the module fixture to skip when the ignored model artifact directory or
feature snapshot directory is absent. Present but malformed inputs still go
through the existing fail-closed loaders. Local targeted command completed with
**6 skipped** because this workstation lacks the ignored sidecar/bridge; it did
not reproduce the GitHub-only absent-model path. The first local attempt was
blocked by machine cache/temp permissions; the successful rerun used a
workspace-local UV cache and pytest basetemp. `git diff --check` passed. No
full-suite rerun, commit, push, or fresh hosted Actions run has occurred for
this patch. Details: [CI failure repair evidence](evidence/tasks/pr13-ci-failure-2026-12-18.md)
and [original request](prompts/development/2026-12-18-pr13-ci-failure.md).

**One concrete next step:** review and publish this narrow fixture-skip patch,
then inspect the resulting Actions run; do not describe the existing failed runs
as repaired.

The contributor subsequently attached two more logs. They are byte-for-byte
identical to each other and repeat the original 1,939 passed / 36 skipped / 4
errors result. They therefore confirm no change in the failure and do not test
the uncommitted fixture guard: the failing run used a source revision before
this patch. The requested fixture fix and its handoff/evidence are now committed
and pushed as `fix(ci): skip optional model flow without frozen inputs`; inspect
a fresh Actions run for the actual post-fix result.

## PR #13 controlled local integration — 2026-12-18

Fetched `origin/main` (`bee6ff9`) and merged it into `feature/csv-mlops-pipeline`.
Local two-parent merge commit `b9baf9679105cfa4cca56488e630e820b32eac8d`
records the integration. The untouched feature tip (`7df8323`) is preserved at
`backup/pr13-20261218-7df8323`. Five conflicts were resolved semantically in
README, this handoff, Cases, Data and site CSS. The integration also repaired
the proposal-test import path, explicit ignored sidecar skips, verified model
manifest/feature ordering, and a child-commit/parent-heartbeat race. The
original model bytes, raw threshold and calibration decision contract were
not changed.

Verification: full backend **1,945 passed, 34 skipped**; separate original-model
native parity **1 passed**; frontend **386 passed**, typecheck and build passed;
Ruff, privacy audit, browser harness typecheck, Compose syntax and diff checks
passed at their recorded points. Initial failing runs and RED/GREEN repair are
documented in [verification](evidence/tasks/pr13_verification_report.md), with
[integration decisions](evidence/tasks/pr13_integration_report.md) and
[release assessment](evidence/tasks/pr13_release_readiness.md).

**Merge readiness remains NO GO.** At the contributor's explicit follow-up request,
the resolved local integration is recorded in merge commit
`b9baf9679105cfa4cca56488e630e820b32eac8d`. This records the candidate and does
not waive its acceptance gates. Isolated Chrome and Edge each closed CDP
before the first integrated browser check, so desktop/mobile UI, investigation,
coverage and resource acceptance did not pass on this merge candidate. Docker
daemon and protected hosted model runner were unavailable; ignored bridge/sidecar
inputs, independent calibration data, historical exclusions, human review and a
second contributor's reproduction remain separate gates. No push, remote PR
merge, or model retraining occurred. The commit must not be presented as
browser-verified or ready for remote merge.

**One concrete next step:** recover a stable integrated browser journey on this
candidate and record desktop/mobile and resource observations before any remote
PR update or merge.

## Feature 008 original model and remaining implementation - 2026-12-11

Verified and installed the supplied original pinned model/manifest and supporting
files in ignored local paths; no private artifacts/IDs/predictions enter Git.
T021/T028/T062 local scope is complete. Native parity passed again (1 test), and
real original-model Chrome scores/pagination/populated lineage/API restart and
verified release activation/rollback passed on invented label-free inputs.

Implemented T042/T049/T060/T061 restricted calibrate/evaluate/performance execution
with immutable dataset-bound plans, exact input/label-manifest/runtime/provenance
bindings, checked joins/support/exclusions, actual fit/isolation/integrity receipts,
checkpoint-only recovery and aggregate persistence. V008 is additive. No original
detector fitting, real label evaluation, calibration promotion or T230 rerun.
Also fixed verified omission of returned active calibrated values/identity in the
prediction table, with RED/GREEN regression; raw review policy stays unchanged.

T029/T035/T050/T063/T066 local software/drill scope now passes. Actual browser
quality Retry restored exact counts without reupload; stable/shifted monitoring
used 1000 eligible each (distance 0 / amount-log 1). Owned worker-tree crash,
actual lease expiry and attempt-2 recovery preserved the old report. 10k quality:
5.700s after submission (+0.087s submission). Sampled worker-tree RSS sum peaked
at 217792512 bytes; Node/Chrome tree 4734001152 bytes, 0.1s sampling. Shared pages
may be counted multiple times; these are not absolute peak guarantees. Human
browser/resource review remains pending, especially that high browser observation.

Final verification: **1907 backend passed, 2 existing skips**, separate required
native parity **1 passed**, **376 frontend passed**, production build/typecheck,
strict browser TypeScript, Ruff and privacy/diff checks passed. Standard six-stage
fixture browser also passed; optional original-model browser passed four stages
with zero exceptions. No dependencies/locks changed. Docker daemon unavailable;
no new model-container or trusted hosted execution is claimed.

Convergence: five existing gate areas remain, appended as T074-T078: new independent
calibration datasets/complete historical exclusions, actual calibration execution,
human review, genuine second-contributor reproduction and protected trusted CI.
T016/T037/T044/T056/T064/T065/T067/T068/T069 remain open accordingly. Supplied
historical scores and partial T219 ID mappings do not resolve B2. No push/dispatch.

Evidence: [transfer receipt](evidence/tasks/original-lightgbm-transfer-2026-12-11.md),
[implementation/drill receipt](evidence/tasks/csv-remaining-implementation-2026-12-11.md),
[operator guide](docs/csv-mlops-restricted-execution.md). First local commit: ee8231e
(artifact receipt). This handoff accompanies the implementation/verification commit.

**One concrete next step:** obtain the new independent fit/evaluation data package
and complete historical identity/exclusion mapping for T074/B2 before any real
calibration/evaluation. Human/peer/trusted-runner gates must retain their own evidence.

## CSV CI failure repair - 2026-12-10

Inspected all five requested Actions runs on `feature/csv-mlops-pipeline`, starting
at `cd8d909`. Runs #6-8 failed coverage test collection (`from conftest` under
importlib); #5 had old frontend copy assertions already fixed in later commits.
Latest #9 passed fixture validation/container recovery but timed out in Chrome on
the retired quality-summary sentence. Logs, exact run/commit mapping and commands:
[CI repair receipt](evidence/tasks/csv-ci-failure-repair-2026-12-10.md).

Replaced coverage helper imports with an explicit module and removed the coverage
PYTHONPATH workaround. Browser now asserts exact labeled count cards and actual
prepared-row/warm-up states; three negative/serialization tests protect the check.
No application behavior, model gates, dependencies or locks changed.

Verified: 56 coverage tests collect without workaround; **375 frontend tests**,
typecheck/build, strict harness TypeScript, Ruff, privacy audit and diff check pass.
Real isolated Chrome passed all six fixture stages with no exceptions. The initial
sandbox CDP disconnect is separately recorded. Backend regression returned 1884
passes, two existing skips and one child-process import failure caused by omitting
CI's job-level PYTHONPATH locally. That check passed when rerun with CI's setting;
this is not represented as one fully green full-suite run. Normal-mode coverage
also passed all 56 tests. Docker is unavailable locally; #9's prior hosted container receipt
retains its own scope. No original model/labels/provider execution or manual dispatch.
The user has now authorized committing and pushing this patch. Historical failed
runs are not represented as repaired runs.

**One concrete next step:** observe fresh hosted CI after publishing this reviewed
patch; do not
rerun old commits expecting them to contain this patch.

## Cases: model findings, related alerts, RAG explanation - 2026-12-10

Branch `feature/csv-mlops-pipeline` (Feature 009 and the security hardening are
committed there; the Feature 009 section below names an older branch). The Cases page
now has a `MODEL-GENERATED` findings block (scope, score, flagging reasons from the
scorer's own explanation items), an on-demand *Related alerts* check (other listed
alerts sharing an account, max 25 lookups) and a collapsed `RAG-SUPPORTED` *RAG
Explanation* that runs a read-only keyword search of the reviewed corpus using terms
derived from the case's own fields, with highlighted exact sentences and provenance
(title, version, origin, section, reviewer, source link). No provider call, no backend,
contract or schema change. See [guide](docs/cases-rag-explanation.md),
[receipt](evidence/tasks/cases-rag-explanation.md) and
[request](prompts/development/2026-12-10-cases-rag-explanation.md).

Verification: **372 web tests passed (26 files)** incl. 7 new in
`web/tests/cases-insights.test.tsx`; typecheck and production build passed. Live check:
after `prepare-knowledge` and an API restart with `INVESTIGATION_ENABLED=true`, the real
`/api/knowledge/documents` and `/search` returned 4 sourced passages for CASE-001's
derived query through the Vite proxy. **Not done:** real-browser/visual and screen-reader
review (Chrome was unavailable to the browser tool), no retrieval-quality evaluation, no
dataset-mode run. Corpus is small and partly simulated, so many cases return the same
general passages. `Cases.tsx` now statically imports `investigation/api` (Vite notes the
lazy import in `InvestigationPanel` no longer splits it; Cases chunk is ~42 kB).

**One concrete next step:** open `/cases` in a real browser (desktop and mobile), expand
both sections and review contrast, keyboard operation and overflow.

## Feature 009 Data Coverage & Upload History - 2026-12-10

Implemented `/coverage` on `feature/document-provenance-overview`, based on the
previous CSV workspace branch. Six sections show actual upload/CSV/RAG metadata,
explicit reporting expectations, source/entity associations, coverage dimensions,
missing requirements and retained screening executions. New named CSV receipts
and safe RAG publication/failure receipts preserve historical unknowns. Additive
V007 migration, immutable audit, guarded local APIs, server filters/pagination,
formula-safe exports and accessible detail/configuration UI are included.

Coverage never treats upload alone as completed screening. Period-only persisted
feature/prediction counts establish completion; changed input versions make prior
screening stale, while identical content/schema/cleaning reuploads retain valid
evidence. RAG availability is distinct from receipt; absent expectations or
unavailable evidence stay unknown. No login/tenant model exists in this local app:
browser actors remain unknown, system imports are labeled, and no identity was
invented. Historical indexing timestamps remain unknown.

Verification: broader intermediate **491 backend passed** (actual-model module
excluded); later affected-store **111 passed**, later coverage/knowledge **82
passed**; final coverage **56 passed**. Counts overlap. Final full web **361
passed**, typecheck/production build and Ruff passed. Five intended RED groups
covered missing history/UI, interval/stale semantics, RAG failure receipts and
unchanged reuploads. No new real browser, provider/model/label execution, full
backend suite, hosted CI or production migration; human review remains pending.
No dependencies/locks changed; no commit or push. Feature 008 open work remains.

See [feature design](specs/009-data-coverage-history/plan.md),
[user guide](docs/data-coverage-history.md),
[execution receipt](evidence/tasks/data-coverage-history.md) and
[original request](prompts/development/2026-12-10-data-coverage-history.md).
All 18 implementation tasks are recorded complete within this documented scope;
convergence found no remaining buildable gap in the feature artifacts.

**One concrete next step:** review `/coverage` in a real browser on desktop/mobile,
including table overflow, status contrast and keyboard drawer behavior, then review
the scoped diff before publication.

## Feature 008 Data workspace UI update - 2026-12-10

Refined the Data page for upload and inspection: drag/drop plus animated submit/
worker status, structured quality count cards, reason chips, highlighted rejected
rows in a scrollable preview, and visible pagination. Prepared records now have
UTC-date/event filters and a daily-count chart for the loaded page, alongside a
scrollable feature table and page-loading message. Added responsive layout and
workspace shortcuts. Search/chart scope is explicitly the current API page, not
all records; model behavior and APIs are unchanged.

Frontend production build/typecheck passed on Node24/npm11. No automated tests
were added/run. Browser visual and assistive-technology review remain pending.
No dependencies or locks changed. Details: [UI receipt](evidence/tasks/csv-mlops-data-ui.md)
and [original request](prompts/development/2026-12-10-csv-data-workspace-ui.md).

**One concrete next step:** get a human visual review of desktop/mobile loading,
table overflow and rejected-row contrast; then resume T060's restricted
calibration/evaluation executor with invented RED/GREEN fixtures.

## Feature 008 final-review fixes: T059/T070 complete - 2026-12-10

Resolved F01 aggregate evaluator/storage/API rejection and F12 stale progress
summaries. Full reports now pass a closed nested v1 contract with fixed policy,
minimum support, denominators/bins, digest and no-promotion checks; row/path/
unknown/misplaced values are rejected. Invented eligible and rejected reports
publish once, survive reopen and return safely through the real API. The actual
web decoder accepted a 1,000-row invented API projection. Existing stored history
is readable and unchanged. No dependencies, locks or schema changed.

Verification: intended RED **1 failed/18 passed** at the expected hash-receipt
rejection; focused GREEN **58 passed**; final **457 backend passed**, **353 web
passed**, production build/typecheck, strict browser harness TypeScript, Ruff,
offline lock consistency, unchanged project/lock hashes and privacy/diff checks.
No new real-browser/container/image/recovery/rollback execution; prior receipts
retain their source/image scope. See [fix receipt](evidence/tasks/csv-mlops-final-review-fixes.md)
and [updated final review](evidence/tasks/csv-mlops-final-review.md).

**10 convergence tasks remain open (T060-T069)**, alongside their original
incomplete tasks: restricted calibrate/evaluate and delayed-label execution,
original artifacts/native parity, actual score/lineage/release checks, B2 owner
manifests/authorization and real calibration, full monitoring/browser/resource
observations, real second contributor and hosted/trusted CI. Candidate receipt
assurances remain a T060 issue; structural validation does not prove verified
fitting/independence. T042/T044/T049 stay open. Human review remains pending.
No real labels, original detector, reused validation or consumed T230 was opened;
only isolated invented state/authorizations were exercised. No remote publish,
workflow dispatch, production migration, activation or push.

**One concrete next step:** implement T060 with invented RED/GREEN cases for
restricted authorization/hash/isolation and recovery of the same frozen attempt;
keep actual execution blocked until owner/artifact gates pass.

## Feature 008 Phase 9 review complete; 12 convergence tasks open - 2026-12-10

T057/T058 are complete as review and handoff work. Assessed all 15 FRs, 7 SCs,
21 acceptance scenarios, 10 plan decisions, 10 constitution principles and all
58 original tasks. Convergence outcome: tasks_appended, not feature complete.
Appended Phase 10 tasks T059-T070: 2 missing/10 partial, 7 HIGH/4 MEDIUM/1 LOW.
Existing model/calibration/browser/peer tasks remain open.

Fresh checks: **431 backend passed** (CSV fixtures plus existing scoring,
temporal and risk API regressions; required original-model module excluded),
**353 web passed**, production build, strict browser-harness TypeScript, Ruff,
offline Python lock consistency, npm root lock metadata and privacy/diff checks.
No dependency/lock/application/schema changes. Prior container/browser/rollback
receipts retain their original scope; no new hosted or actual-model claim.
See [final review](evidence/tasks/csv-mlops-final-review.md) for complete FR/SC,
acceptance/task coverage, findings and actual commands/results.

Missing software: full evaluator-to-storage/API aggregate round trip, authorized
calibrate/evaluate execution, and delayed-label performance executor/persistence.
The serializer still rejects the full evaluator output; a fresh invented-value
probe reproduced this safely. Missing external evidence: original model/manifest
and native parity, approved independent B2 manifests/authorization, actual score/
lineage/calibration positives, full stable/shift browser/resource observations,
a real second contributor's scoped reproduction, and hosted/trusted-runner runs.
Stale progress summaries are explicitly tracked as documentation follow-up T070.

No original detector, real labels, reused validation or consumed T230 data was
opened/evaluated; no authorization consumed, migration, volume deletion, remote
publish, workflow dispatch or push. This turn added review/handoff artifacts only.

**One concrete next step:** implement T059's closed full aggregate publication
round trip using intended-RED then GREEN invented evaluator/storage/API fixtures;
keep actual label execution blocked until the documented owner/artifact gates.

## Feature 008 Phase 8 reviewed; CI gaps repaired - 2026-12-10

Reviewed T051-T056 against code, plan and prior receipts. Added the missing
container-build/recovery/real-browser CI job with inspected image/revision/lock
receipts and unconditional isolated cleanup. The Compose harness now accepts
validated csv-verify-* project/port/image/output options and stops on failure.
Corrected latent warm-up/vector bugs in the required model lane through an
artifact-free preflight, and removed its fabricated IBM identity for a CSV row.
The actual native-score/pin/matrix gate remains required and unverified.

Intended RED reproduced cleanup and fixture-vector defects; GREEN: **75 relevant
checks passed**. Pinned image build and new isolated csv-verify-phase8 container
journey passed, including worker-down queue/idempotency and report persistence
after recreation. Real Chrome passed all six fixture stages. Containers stopped;
new temporary volume retained. Locks and application/schema code unchanged.
See [Phase 8 review](evidence/tasks/csv-mlops-phase8-review.md) and its receipts.

T051-T055 software work is present; T056/SC-006 remain partial for a real second
contributor's scoped reproduction and human review. Hosted workflow execution,
trusted-runner provisioning, original-artifact parity and calibration remain
unverified. Explicit actual-model test failed on the absent original bundle;
this is not model verification. Prior full backend1779/2 existing skips and
web353 are baseline results, not fresh full-suite claims for this review.
No remote publish, user-state migration, data deletion or actual label access.

**One concrete next step:** obtain a second human contributor's own setup and
upload/reload/restart receipt using M6 instructions before closing T056/SC-006.

## Feature 008 T054/T055 verified; T056 peer receipt pending — 2026-12-10

Added a bounded real Chrome/CDP fixture journey without new dependencies. It
passed upload/exact quality counts, explicit stored-quality lookup after reload,
clean preparation (1 warm-up/2 scoreable), blocked actual scoring, empty lineage,
calibration unavailable and worker-backed monitoring/operations. The journey
exposed missing preparation polling; intended RED then bounded-poll GREEN fixes
it. Web suite: **353 passed**; CSV backend fixtures: **373 passed**; full backend:
**1779 passed, 2 existing skips** (frozen model/reports absent; Windows symlink).
The actual-model module was explicitly excluded and remains unverified. App build,
strict browser TypeScript, delivery-harness Ruff and privacy audit passed.

[Manual local delivery](docs/csv-mlops-delivery.md) and the isolated drill verify
identical migration files/applied inventory, backup integrity, worker-down queue
recovery, healthy prior-image rollback and candidate reactivation preserving the
complete logical DB history and blob hashes. Only project csv-t054-t056 on
18081 was exercised; containers stopped, temporary volume and backup retained.
Locks unchanged; inspected image/lock/source digests and actual receipts are in
[M6 reproduction evidence](evidence/tasks/csv-mlops-m6-reproduction.md).

T054/T055 are complete for the fixture capability. T056 remains partial: a real
second contributor's scoped run plus human review are pending. Actual scores,
populated prediction lineage, model/calibration verification and T050's browser
stable/shift drill remain unverified. No original model/real labels read, remote
publish, user-state migration or data deletion occurred. Prior model/B2/T042/T049 gates
remain open.

**One concrete next step:** obtain a second human contributor's own clean-setup,
upload/reload/restart receipt using the documented scope; append it to M6 evidence
before closing T056/SC-006.

## Feature 008 T051–T053 implemented and locally verified — 2026-12-10

Fixture CI, a separate main-only trusted original-model workflow, private/generated
file audit, pinned non-root multi-stage image, opt-in static serving and bounded
app/worker Compose are implemented. Static/API tests and bounded heartbeat/audit
checks: 42 passed. Web suite350/typecheck/build passed. The existing jsonschema
runtime dependency was moved from dev to base; generated lock kept all versions
and distribution hashes unchanged. No actual model or calibration labels read.

Live isolated container check passed: /data and existing cases/simulation routes,
expected mixed/clean counts, worker-down queue/idempotency, worker return and
container recreation preserving reports on one named volume. Containers stopped;
verification volume retained. See [M6 setup evidence](evidence/tasks/csv-mlops-m6-setup.md).

Final full backend: **1779 passed, 2 existing skips** (Windows symlink and unavailable
original frozen reports), actual-model module explicitly excluded/unverified.
Label-boundary checks21 passed; lint/diff checks passed. CI uses module launch,
importlib/helper paths and absolute inherited PYTHONPATH so subprocess checks work.
Base images/runtime versions and effective non-root/CPU/PID/memory/read-only
settings were actually inspected. No remote image publishing or deployment.

**Next step:** T054 bounded browser harness when explicitly requested; T055/CD and
T056 real peer reproduction remain unstarted. No GitHub dispatch, actual-model
verification, calibration or browser/peer reproduction is claimed. Trusted runner
and protected environment must be provisioned separately. Existing T049/T050/B2/
original-model gates stay open; T051–T053 do not close them.

## Feature 008 Phase 7 reviewed; T049/T050 remain partial — 2026-12-09

Reviewed T045–T050 against contracts, code and evidence. Fixed four defects:
repeated requests now keep their frozen missing-reference resolution after later
registration; frontend rejects inconsistent bin/count/missing-rate aggregates;
transient status reads can be refreshed without creating a job; entirely
unobserved distributions no longer claim stability. RED failures were observed
before fixes. Final **331 backend fixture / 350 web tests passed**; build,
typecheck and Ruff passed. Fresh isolated API/worker recovery reproduced stable
distance 0 / amount-shift distance 1 and successful attempt-2 publication after
61 real seconds, with historical report preserved. No model/label access.

See [Phase 7 review](evidence/tasks/csv-mlops-phase7-review.md) and
[M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md). T045–T048 are complete.
T049 was corrected to partial: UI/reference CLI work, but the authorized delayed-
performance executor/aggregate persistence is still unimplemented; its safe
unavailable response is not full execution. T050 stays partial: no interactive
browser runtime/node_repl, so API/jsdom checks do not close browser review.
T037/B2/T042/T044, approved-model and peer-review gates remain unresolved.

**Next step:** finish T049's restricted executor using invented inputs and the
frozen authorization/hash/join/exclusion boundary, retaining the B2 gate before
actual label execution; arrange real-browser T050 verification when tooling is
available. Do not begin Phase 8 without a new request.

## Feature 008 T050 measured API recovery; browser gate open — 2026-12-09

T049 is committed as `050c329`. T050's isolated API/worker supplement passed:
1001 accepted per batch, 1 warm-up, 1000 eligible; identical distributions have
distance 0 for all 11 features; amount shift gives distance 1 for current log
amount (others 0), warning true. An owned lease holder was terminated; after
61 real seconds and API/worker restart, attempt 2 succeeded, queue returned to 0,
one lease expiry/retry was recorded, and the earlier immutable report survived.
Production frontend decoders accepted the actual stable/shifted/operations JSON.
See [M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md) and its reproducible
API/process/decoder harnesses. Generated inputs/DBs/receipts remain ignored.

T050 remains unchecked: no interactive browser runtime/node_repl is available;
these are not browser drills or human/peer reproduction. No actual label reads,
evaluation, scoring, fitting or promotion occurred. Delayed performance stays
unavailable; T037/B2/T042/T044 and original-model gates remain open.

**Next step:** execute the documented real-browser reference/shift and worker
recovery drill using an isolated persistent root, record observations/review,
then assess T050 completion. Do not begin Phase 8 without a new request.

## Feature 008 T049 complete; T050 browser check pending — 2026-12-09

Monitoring UI is integrated into Data with strict aggregate decoders, explicit
reference/source selection, bounded operations, queued polling and stale-source
cancellation. Operator `register-reference` freezes an approved clean source;
`performance` returns unavailable before any file/DB access while B2 is unresolved.
Authorized delayed-label execution remains unimplemented/blocked, not implied by
command availability. See [M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md)
and [operator documentation](docs/csv-mlops-operations.md).

T049 checks: 5 CLI tests, 330 backend fixture regressions and 342 web tests passed;
TypeScript/Vite build passed. No original model or actual label access occurred.
Existing actual-artifact/calibration/peer-review gates remain open.

**Next step:** finish T050 controlled API/process recovery measurements as a
supplement; execute the real browser drill when an interactive runtime is
available. This session has no `node_repl`, required by computer-use, so jsdom and
API results cannot close the browser requirement. No Phase 8 work is authorized.

## Feature 008 US5 T047 complete / T048 intended RED — 2026-12-09

T047 is committed as 11340f8: monitoring worker/API, immutable request snapshots,
atomic fenced publication, attempt durations and safe bounded operations/logs.
Its final backend fixture regression passed 325 tests, including 18 operations
cases. Actual-model verification remains explicitly excluded/unverified.

T048 adds 13 intended-RED MonitoringPanel acceptance cases for stable/shifted/
small/missing/incompatible/pending/failed-worker results, sample counts,
unavailable label-based performance and invalid aggregate rejection. All 13 fail
at the deliberate missing T049 component assertion; fixture initialization and
test collection succeed. Existing web suite excluding that new RED file passes
325 tests across 23 files; TypeScript checking passes including the new tests.
No MonitoringPanel implementation or actual browser verification is claimed.
See [M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md).

**Next step:** implement T049 MonitoringPanel and closed decoders/API/Data wiring,
then the operator register-reference/performance CLI boundary with isolation
tests. The complete web suite remains intentionally RED until then. T037/B2/
T042/T044, actual artifact and browser/human-review blockers remain open; no
real labels/models were loaded or performance evaluation executed.

## Feature 008 US5 T047 implementation — 2026-12-09

T047 adds queued data-only/prediction monitoring requests, immutable source/
reference snapshots, atomic fenced report/job publication, durable attempt
timings, bounded operations/readiness/quality summaries and safe structured logs.
Both preparation and prediction monitoring routes are documented in the HTTP
contract. Computation occurs before the short write transaction so heartbeats
can proceed. Missing-reference resolution never silently refreshes.

Verification: 13 intended RED failures/1 existing pass; first GREEN14. Review
heartbeat test reproduced a database lock before the fix. Final CSV fixture
regression: **325 passed**, including18 operations cases; Ruff/diff checks pass.
Actual-model lane is explicitly excluded/unverified. No real labels/model data
were accessed. See [M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md).

**Next step:** T048 intended-RED MonitoringPanel tests only; implementation stays
T049. Existing T037/B2/T042/T044 and actual artifact/browser/human-review gates
remain open.

## Feature 008 US5 T045–T046 complete — 2026-12-09

T045 intended RED is committed as ac5bd83. T046 implements frozen linear-decile,
constant/category/score bins, base-2 Jensen-Shannon distance, separate missing/
unknown/rejection rates, strict warning/sample/version gates and explicit
immutable approved reference/report storage with foreign keys and verified
content-addressed blobs. Profiles/reports pin the policy and semantic digests;
missing labels always return unavailable performance, never accuracy or a model
degradation conclusion. Source selection excludes warm-up/ineligible records.

Final verification: **307 CSV fixture regression tests passed**, including all
52 monitoring cases; Ruff and diff checks passed. Identical invented inputs have
distance0/no warning; shifted constants have distance1/warning. Original-model
lane was explicitly excluded and remains unverified. No model or label files
were loaded, no application DB migration was manually executed, and no dependency
was added. Human/browser review and actual score-source positive checks remain
unverified. See [M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md).

**Next step:** T047 intended-RED monitoring/operations HTTP, failure and redaction
tests, then bounded worker/routes/logging integration. T037/B2/T042/T044 remain
open; their actual calibration/model gates were not bypassed.

## Feature 008 US5 T045 intended RED — 2026-12-09

T045 has 38 intended failing acceptance cases for frozen drift bins, base-2
distance/rate/sample/version boundaries and immutable explicit reference/report
storage. Failures identify missing monitoring behavior; relational seed helper
sanity checks and Ruff pass. No model or label access occurred. See
[M5 evidence](evidence/tasks/csv-mlops-m5-monitoring.md).

**Next step:** implement T046 monitoring math and scoped immutable storage;
then run the targeted tests and relevant CSV regressions. T037/B2/T042/T044
remain open and independent; actual score monitoring still needs verified models.

## Feature 008 US4 T044 fixture checks — 2026-12-09

T043 is committed as fdb74fb. T044's invented-fixture lane passed 90 backend
tests; its committed deterministic diagnostic independently checks losses, bin
counts, raw policy and unchanged inert mock base bytes. It also reproduced a
T042 publication defect: `_safe_evaluation_json` rejects the full evaluator
output (`auto_promoted` and nested base-hash keys). Actual authorized report
publication is not verified. No production behavior changed for T044.

T044 remains open: T037/B2 lacks approved independent datasets/exclusion receipts
and written authorization; both original pinned model/manifest paths are absent.
No real labels, original model, evaluation, calibration or activation were
accessed/performed. Fixture metrics are software diagnostics, not effectiveness
evidence. See [M4 evidence](evidence/tasks/csv-mlops-m4-calibration.md) and
[reproducible fixture check](evidence/tasks/csv-mlops-m4-fixture-check.py).

**Next step:** complete T042's full evaluator-to-storage/API round trip and
authorized CLI execution using invented fixtures first; obtain T037 owner
receipts and original-model verification before any actual label access.

## Feature 008 US4 T043 progress — 2026-12-09

T043 aggregate evaluation UI is implemented on Data. Its closed decoder and
read-only report lookup show raw/calibrated metrics, counts, undefined/empty
bins, rejected/no-improvement/unavailable states and the fixed raw review rule.
Intended RED: nine missing-panel failures; GREEN: 13 focused tests and 325 web
tests; typecheck/build passed. Tests use invented aggregate responses only.
Browser/human review and authorized populated reports remain unverified. No real
labels, original model, calibration or evaluation were accessed or performed.
See [M4 evidence](evidence/tasks/csv-mlops-m4-calibration.md).

**Next step:** execute T044 fixture leakage/algorithm checks and record current
T037/B2 and T042 blockers; actual execution needs approved inputs/authorization.

## Feature 008 US4 T039–T042 progress — 2026-12-09

T039–T041 are complete. T042 is partially implemented and remains open: additive
calibration snapshots, release-pinned verified coefficient loading, raw-threshold
preservation, safe aggregate API projection, protocol freeze and explicit
calibration activation/rollback commands are wired. Focused tests passed 97 and the CSV
pipeline suite excluding the required actual-model lane passed 255; Ruff and
`git diff --check` passed. The actual-model lane remains explicitly blocked by
the absent original pinned artifact and manifest.

Calibrate/evaluate CLI commands deliberately fail closed without reading supplied
data files. No approved B2 fit/evaluation datasets or frozen execution
authorization are available. No actual labels, artifacts, calibration,
evaluation, or activation were accessed or performed. Details and precise
remaining T042 work are in [M4 calibration evidence](evidence/tasks/csv-mlops-m4-calibration.md).

**One concrete next step:** obtain B2-approved independent fit/evaluation dataset
receipts, frozen base-model prediction receipts, and written authorization; then
finish and test the operator calibration/evaluation execution path before closing
T042 or starting UI work that could display calibration results.

Calibration readiness T037 remains open: B2 has no approved independent fit/eval
pair, provenance/exclusion manifests, or evaluation authorization. The method
parameters, eligibility, metrics, bins, activation rules, and authorization
boundary are recorded in [calibration readiness](evidence/tasks/csv-mlops-calibration-readiness.md).
T038 is complete as an intended-RED test slice: 17 protocol behavior cases fail
explicitly because `calibration_protocol.py` is not implemented; 2 invented-label
boundary/API checks pass. The quality/preparation regression tests passed 37.
No real labels, model artifacts, or calibration/evaluation data were read.

The working tree still contains the prior uncommitted T034–T036 implementation;
it was preserved during this calibration task. Prior lineage context and
blockers remain in [M3 evidence](evidence/tasks/csv-mlops-m3-lineage.md).

**One concrete next step:** obtain owner-approved fit/evaluation manifests,
provenance and exclusion evidence, approved base-model prediction receipts, and
written one-time evaluation authorization; then freeze the dataset-bound
protocol before any label access.

At T030's intended-RED baseline, the lineage suite reported nine missing
behavior failures and two existing integrity/fencing passes. T031 and T032 now
implement the missing behavior and pass those checks. The baseline details are
retained in [M3 lineage evidence](evidence/tasks/csv-mlops-m3-lineage.md).

Runtime follow-up: the stale API listener was stopped and the current checkout's
API is running on 8000 (PID 13508); health returns `ok`, and trusted release
readiness returns HTTP 200 with `no_active_release`. The existing Vite server on
5173 serves the current page module, so no second Vite instance is needed. The
CSV worker is running with `PYTHONPATH=backend/src`. The initial uv global cache
permission error was resolved by using `UV_CACHE_DIR=.cache/uv`. The newest DB
run and both direct API and Vite-proxy GETs agree on complete, 3 features, 1
warm-up and 2 scoreable. The 422 feature-page response reported by the user
came from the incorrectly encoded `%26` separator in the URL I supplied; with
a literal `&`, the endpoint returns HTTP 200 and all 3 rows. No feature API
defect is present in this request. T029 still needs review of the rendered page
and no-active-release blocked state. Runtime checks are recorded in
[M2 inference evidence](evidence/tasks/csv-mlops-m2-inference.md).

UI follow-up: the screenshot still showed the prior incomplete zero-feature
run although current API and Vite proxy return the newest run as complete with 3
features. `PredictionPanel` retained preparation state across dataset changes.
Added a dataset-change reset for old run/prediction/readiness and coverage state.
Intended RED reproduced the stale display; focused UI tests passed 7, complete
web suite passed 309 across 21 files, and web typecheck passed. T029 still needs
browser confirmation after refresh and upload.

## Feature 008 T029 browser preparation discrepancy — 2026-12-09

The user completed the model-free upload and coverage step in the browser. `clean.csv`
quality succeeded (3 accepted, 0 rejected, 0 duplicates); preparation over
`2024-01-01T00:00:00Z` through `2024-01-03T00:00:00Z` returned incomplete with
0 features, 0 warm-up and 0 scoreable rows. The current tracked fixture and
preparation code independently produce 3 features, 1 warm-up and 2 scoreable
rows for that same declaration. This is a live API/worker or persisted-run
discrepancy; T029 remains open. Full observation and actual command are in
[M2 inference evidence](evidence/tasks/csv-mlops-m2-inference.md). No model or
labels were used.

**One concrete next step:** refresh `/data`, upload `clean.csv` again, and
confirm the panel shows 3 features, 1 warm-up, and 2 scoreable rows; the
no-active-release state should block scoring without requesting predictions.
Capture the run JSON if the UI still differs. Keep T029 open until this browser
review is complete.

## Feature 008 release readiness discovery — 2026-12-09

Implemented the missing read-only `GET /api/csv-pipeline/v1/releases` route and wired release readiness into `PredictionPanel`. The route returns safe path-free registry metadata, exposes readiness only when the active release matches the original independent pins, its content-addressed blobs pass streaming SHA-256 checks, and runtime metadata matches. It does not load/deserialise the native model; the worker still performs full authentication before scoring. Unavailable releases keep score requests disabled with a precise reason. T027 is complete; its task now includes the release-discovery route.

The route first failed with HTTP 404 in three intended-RED tests. The API/blob subset passed 20 tests; frontend typecheck passed and focused prediction UI tests passed 6. Fixture CI now explicitly excludes `test_actual_model.py` and reports that this separate lane remains unverified. Synthetic pin tests do not verify the actual artifact. T021/B1/T028 remain blocked by the absent approved model/manifest; T029 real-browser verification remains open because this session has no interactive browser runner. See [release readiness evidence](evidence/tasks/csv-mlops-release-readiness.md) and [request](prompts/development/2026-12-09-csv-release-readiness-discovery.md).

**One concrete next step:** use an available interactive browser to exercise upload → preparation → release-blocked state, then rerun raw-score flow only after the custodian-approved artifact resolves T021/T028.

## Feature 008 Phase 4 M2 inference checks — 2026-12-09

T028 now has a dedicated required actual-artifact test at [test_actual_model.py](backend/tests/csv_pipeline/test_actual_model.py). It checks the pinned selected model, frozen feature mapping, exact per-row/batch matrix parity, and native-score tolerance on the clean 48-hour synthetic fixture. The explicit lane was run and failed with the intended missing original model/manifest blocker; it does not skip. Python 3.14.10 and LightGBM 4.7.0 match the configured runtime pins, but no original model was loaded and no actual parity was measured. T021/B1 and T028 remain open.

T029 model-free regressions passed: 233 backend CSV/IBM scorer/temporal/scoring-boundary/risk API tests and 307 web tests. Web tests are jsdom-only. No interactive browser runtime or app process was available; the backend `GET /releases` prerequisite remains absent, so real preparation/raw-score/blocked browser flows were not verified. No labels or calibration/evaluation data were accessed. Details: [M2 inference evidence](evidence/tasks/csv-mlops-m2-inference.md) and [request](prompts/development/2026-12-09-csv-mlops-m2-actual-inference.md).

**One concrete next step:** obtain the custodian-approved model/manifest receipt matching the original pins, complete T021, then rerun the required actual-model lane; separately enable a real browser run once release discovery is available.

## Feature 008 CSV page fresh-open reset — 2026-12-09

The user clarified that both failed and successful prior jobs should reset on reload. `QualityPanel` now starts with no restored job and clears the legacy `localStorage` pointer on mount. Upload results and retries still work for the active page session, but job IDs are not persisted, so reopening `/data` starts at “Choose a CSV file.” The user's `clean.csv` report remains valid: 3 accepted, 0 rejected, 0 duplicates. See [reset evidence](evidence/tasks/csv-quality-failed-reload-reset.md) and [request](prompts/development/2026-12-09-csv-quality-failed-reload-reset.md).

Verification: intended RED showed that both successful and failed job IDs were restored. Focused quality tests passed **12**, full web tests **307 across 21 files**, typecheck/build and `git diff --check` passed. Vite reported a large Three.js chunk advisory. The running Data page returned HTTP 200; API health returned 200 and queue size was 0. API, worker and Vite remain running at `http://127.0.0.1:5173/data`.

T016's former reload-recovery behavior is no longer implemented per the user's latest preference and remains open for interactive review/reconciliation. **One concrete next step:** reload `/data` and confirm it now opens at the CSV upload prompt.

## Feature 008 Phase 4 US2 prediction UI — 2026-12-09

T026 tests and T027 frontend implementation are recorded in [prediction UI evidence](evidence/tasks/csv-mlops-m2-prediction-ui.md). T026 is complete: its intended-RED import failure was observed and the focused suite passed 5 tests. The full web suite passed **306 tests across 21 files**; TypeScript check and production build passed. The Data page now connects successful quality datasets to explicit UTC coverage preparation, paginated feature inspection, warm-up/rejection eligibility messaging, and raw-only prediction display with pinned threshold, release identity and human-review wording.

T027 is partially implemented and remains open: the backend does not implement the API contract's `GET /releases`, so the Data page cannot discover a trusted active release. Scoring stays disabled without a server-provided release ID; no free-form model path or fake score is presented. T021/B1/B3/B4 still block original artifact/runtime verification, and no model, calibration data or labels were accessed. T028/T029, T016 browser/resource and second-contributor checks remain open. No human review or interactive browser test was performed.

**One concrete next step:** implement safe active-release discovery on the backend contract, then wire Data page release readiness and exercise preparation/raw-score/model-blocked flows in a browser when the approved model receipt is available.
## Feature 008 Phase 4 US2 registry and prediction persistence ? 2026-12-09

T024 and T025 are implemented on `feature/csv-mlops-pipeline`. T024 adds operator CLI registration/activation with independent artifact pins, verified content-addressed model/manifest storage, immutable releases, and revision-checked active selection. T025 adds frozen prediction-run snapshots, queue/recovery lifecycle, model-gated worker scoring, atomic DB/blob publication, immutable prediction rows, and paginated read endpoints. Synthetic parser/predictor doubles validate software behavior only. See [T024/T025 evidence](evidence/tasks/csv-mlops-m2-registry-predictions.md) and [implementation request](prompts/development/2026-12-09-csv-mlops-m2-registry-predictions.md).

Verification: 217 targeted CSV/scoring/model-case regression tests passed; the new focused registry/API/storage subset passed 23; Ruff and `git diff --check` passed. T025's intended missing-route RED probe failed at HTTP 404 as expected; chronology is documented because this probe followed initial implementation rather than preceding it. T024's original intended RED collection failed because `registry.py` was absent. No actual model artifact, calibration labels, or evaluation data were opened; the production selected-model path remains unavailable until the exact model/manifest receipt and runtime are supplied. T021 and T028/T029 remain open; T016 browser/reload/resource and independent contributor reproduction remain open. No browser model route or APP_MODE mutation was added.

**One concrete next step:** obtain the approved original model/manifest receipt and runtime confirmation, then complete T021 without loading the mismatching local model or reading labels; in parallel, T026 can proceed against the frozen prediction API.

## Feature 008 Phase 3 US1 follow-up — 2026-12-08

T012–T015 and T017 are complete. Worker fault tests cover child exits and lease reclaim, lost acknowledgements, rollback, disk preflight, deadlines and Windows memory pressure; they exposed and fixed a broken-pipe/EOF supervisor defect. The Data page has closed API decoders and an accessible upload, polling, quality, retry, pagination and reload-recovery UI.

T016 recheck: the user reported successful browser upload of `mixed.csv` with the expected 4-row ledger, then a failed upload of `invalid.csv` with structural-error text on attempts 1, 2 and 3 after retrying, matching `MALFORMED_CSV` and the configured attempt cap. Fresh focused checks passed: **622 backend passed, 1 skipped** across the CSV suite, all integration tests, investigation contracts and case regressions; **301 frontend tests passed**. Running app smoke checks returned API health `ok` and Data page HTTP 200. A fresh isolated 10k synthetic TestClient→worker run completed in **5.461s**, with 10,000 accepted and zero rejected/duplicates; sampled backend harness/worker process-tree working set peaked at **166.1 MB** over 126 samples. The browser process was not measured. Details and exact commands/limits: [M1 verification evidence](evidence/tasks/csv-mlops-m1-quality.md) and [US1 implementation evidence](evidence/tasks/csv-mlops-m3-us1.md).

T016 remains unchecked: browser reload recovery and browser memory/resource measurement remain outstanding. The worker-side synthetic resource sample is recorded but does not measure browser usage. SC-006's second-contributor reproduction and human review are also pending. GitHub Actions was not remotely executed. B1–B4 remain open; no model, labels, calibration or evaluation data was accessed.

**One concrete next step:** use an available Computer Use session to reload `/data`, re-upload `mixed.csv`, and confirm the successful quality report returns after refresh while recording browser memory during a 10k upload; then obtain a separate contributor's fresh-checkout reproduction before closing T016/SC-006.

## Previous T008/T010 milestone handoff (superseded)

T008/T010 established the deterministic label-free parser and quality stage; see [M1 evidence](evidence/tasks/csv-mlops-m1-ingestion-quality.md). The prior open-T009 status below is historical and has been superseded by the current US1 progress above.

## Independent CSV MLOps planning handoff Ã¢â‚¬â€ 2026-12-07

Created `feature/csv-mlops-pipeline` from local `main` at `156e25b` and generated [Feature 008 specification/design/tasks](specs/008-csv-mlops-pipeline/spec.md) using the requested Spec Kit skills. Local main is 34 commits behind the recorded origin/main; neither main nor the separate platform branch was advanced or merged. The platform branch/worktree and pre-existing untracked files are preserved. [Planning receipt](evidence/tasks/csv-mlops-planning-2026-12-07.md) records inspection, original prompt, script commands/limitations and 58 unchecked tasks across six vertical slices. The proposed stack is existing FastAPI/React, dedicated SQLite/local files, one worker and existing ML libraries. No application code, dependencies, migrations, tests, model/calibration execution, commit or push occurred. Final read-only consistency analysis is delivered in the assistant response after artifact generation.

The completed read-only consistency analysis found one HIGH ordering issue: M2 T024/T025 need minimal artifact/release tables before their explicit M3 schema task T031. Correct that dependency before implementing M2. The user subsequently authorized committing these planning documents locally on the new branch; the authorization and analysis result are recorded in the planning receipt. No push is authorized.

Actual inference requires the approved selected model/manifest pair; the inspected available model has a different digest. Actual calibration additionally needs new approved independent labeled fit/evaluation datasets; reused validation and consumed test cannot substitute. See [blockers and resolution](specs/008-csv-mlops-pipeline/blockers.md). **One concrete next step:** on a future implementation request, start [tasks T001Ã¢â‚¬â€œT017](specs/008-csv-mlops-pipeline/tasks.md) for a browser CSV upload and durable row-level quality report, independent of model availability. Select `$env:SPECIFY_FEATURE_DIRECTORY = 'specs/008-csv-mlops-pipeline'`; shared Spec Kit selection files remain unchanged.

## PR #3 live Windows demo verification Ã¢â‚¬â€ 2026-11-23
## Integracija Feature 006 — 24. novembar 2026.

Na grani `integration/capstone-evaluation-evidence`, od `main` commita
`527020c`, preneti su specifikacija, protokol, evaluacioni paket i dokazi
iz `3eee1d6`. Prošlo je 19 testova validatora i negativnih kontrola, kao i
300 frontend testova i build. Istorijski rezultat 15/16 ostaje vezan za
`d8acc2a`. Ponovljeni prolazi na integrisanoj postavci dali su 11/16 na
`218c357`, 15/16 na `6d58dfb` i 16/16 na `3cfadcc` uz Chrome proveru
modelskog slučaja i ponovnog otvaranja odluke. EV-01 i EV-06 koriste
objavljeni modelski slučaj iz trenutnog demoa.
[Zapis ponovljene evaluacije](evidence/tasks/feature-006-integrated-recheck-2026-11-24.md).

Sledeći korak je pregled integracionog PR-a i odluka tima o merge-u u `main`.

## Završna frontend integracija — 24. novembar 2026.

Na integracionoj grani zasnovanoj na `main` commitu `71ba4b7`, kandidat
`5d31af4` ima frontend dorade za Data, EDA i RAG. Prošlo je 300 web
i 22 ciljana backend testa. Chrome je prikazao popunjeni EDA, skor i
doprinose modela i ponovo otvorio isti dokaz i sačuvanu odluku sa četiri
ranija provider zahteva. Proba nije slala nove zahteve modelu.
[Dokaz](evidence/tasks/final-frontend-demo-integration.md).

Sledeći korak je pregled integracionog PR-a i odluka tima o SHA-u za predaju.

## Vedranova živa proba i CAP-08

Na reviziji `77ed64c` Vedran je u Chrome-u prošao tok za `row:2959955` od
modelskog skora do ponovnog otvaranja sačuvane odluke za dopunu.
SQLite je potvrdio `reviewed` i četiri završena zahteva modelu.
Pretraga procedura je zabeležena kao `no_match`.
[Zapis probe](evidence/tasks/capstone-evening-demo-guide.md#izvršena-vedranova-proba)
i [CAP-08 beleška](evidence/tasks/cap08-vedran-mitic.md) sadrže SHA probe.
Dogovoreni SHA za timski demo je `77ed64c16f30ebaf7b7a2212c58b3b0b08c92709`.
Sledeći korak za tim je merge dokumentacionog PR-a #9.

## PR #7 Windows comparison fixed and owner approval recorded — 2026-11-23

Milan personally confirmed both saved cases in the browser and approved the reviewed opt-in pinned sidecar v1 in his role as Feature 003 owner. The [Windows execution and approval evidence](evidence/tasks/002-003-pr7-windows-merge-browser-live-2026-11-23.md#follow-up--windows-comparison-and-feature-003-owner-decision) records the exact digest checks, `1e-12` absolute comparison tolerance for recomputed floats, and unchanged exact score, identities, units, directions and order. The delivered sidecar SHA-256 matched. Targeted backend 62 passed. The full Windows backend suite in UTF-8 mode passed 1,461 tests with one skip for unavailable symlink creation. Frontend 297 passed, and typecheck, build, Ruff and diff checks passed. This follow-up changes a test and records evidence only. The prior `row:2959955` rehearsal remains the live evidence for the 48,000 B demo cap. **Next step:** transition Draft PR #7 to Ready for review when the team chooses to proceed.

## PR #7 merged locally and rehearsed on Windows — 2026-11-23

Milan authorized the local merge of current `origin/main` (`cff04a0`) into `feature/002-model-contributions`. Merge commit `cc1c3d7` preserves both PR #7 and CAP-06 material in the two resolved documentation conflicts. The [Windows execution evidence](evidence/tasks/002-003-pr7-windows-merge-browser-live-2026-11-23.md) records the pinned offline package, two archived cases and 11 citations reopened in Chrome, and one new real-provider `row:2959955` attempt. The new report reached `ready_for_review` in 34.125 s with five cited items and four successful OpenAI responses. The largest body was 31,183 B of the 48,000 B cap. Frontend 297 passed and build passed. Targeted backend 61 passed and the exact regenerated-JSON comparison still failed on Windows. Delivery hash and score parity passed. The live rehearsal supports this compact demo. The integration is local, and owner implementation approval remains open. **Next step:** correct the Windows example assertion while preserving exact artifact verification and confirm the human UI review before publishing the integration to Draft PR #7.

## Feature 003 sidecar owner choice and offline review package — 2026-11-23

The user relayed the Feature 003 owner's choice of a separate sidecar v1 and the unchanged 48,000-byte provider input cap, and subsequently reported sending the small package to Milan. This is **not** implementation acceptance, Windows reproduction or authorization of the suggested later `row:2959955` general LIVE probe. On reviewed PR #7 executable commit `0164b6487bd53ae4d0a32e933b40272c3f26b169`, the ignored [Windows package and verification record](evidence/tasks/002-003-sidecar-owner-handoff-package-2026-11-23.md) contains the independently pinned `sidecars.json` and SQLite-backup copy of exactly the two post-correction real-provider reports, all 11 cited evidence items and embedded knowledge. Integrity/FK, row identity, application HTTP/digest checks and fresh ZIP extraction passed; original artifacts and prior outcomes remain unchanged. The two attempts contain no review/demo decision, and this documentation unit made no provider call. The user authorized publication of only this documentation on the existing Draft PR #7; executable code and frozen artifacts are unchanged. **Next step:** Milan performs his own Windows hash/reopen and implementation/contract review, then records findings; a single `row:2959955` LIVE probe needs separate authorization afterward.

## Draft PR #7 publication after local integration — 2026-11-23

The user authorized publication of the verified combined candidate. Commit `8f0f6d5` records the readable contribution panel, frontend test, Safari screenshots and evidence after local merge commit `876625c` integrated `main` at `c297ceb`. After an explicit remote refresh, `main` had not advanced and the existing PR branch `5a086e9` was an ancestor; a normal push advanced only `feature/002-model-contributions` to `8f0f6d5`. [Publication evidence](evidence/tasks/002-003-pr7-main-merge-panel-readability-2026-11-23.md) records the updated [Draft PR #7](https://github.com/vekiii/capstone-FraudLensAI/pull/7) description and verified `isDraft=true`, `mergeable=MERGEABLE`, head/base SHAs. The 1,455 backend, 296 frontend and 65/65 parity results belong to the tested combined code at `8f0f6d5`; this handoff adds documentation only. No new provider call, model/calculation/provider-projection change, main push, PR merge or Feature 003 acceptance. **Next step:** Feature 003 owner reviews the sidecar contract and the documented 85-byte input-budget reserve, then records an accept/revise decision before any PR merge.

## PR #7 merged locally with main; readable contribution panel — 2026-11-23

The user authorized a local merge of current `origin/main` (`c297ceb`) into `feature/002-model-contributions`. Before merging, all seven uncommitted review files were SHA-verified in a private temporary backup; screenshots and prior evidence remained intact. Local merge commit `876625c` resolved the sole `next_work.md` conflict while preserving both CAP-06 and PR #7 handoffs. The contribution panel now has readable labels/units, four-decimal log-odds summaries and expandable exact values, left uncommitted for review. [Combined-candidate evidence](evidence/tasks/002-003-pr7-main-merge-panel-readability-2026-11-23.md): backend 1,455 passed with the permitted process monitor, web 296 passed, typecheck/build/Ruff/diff passed, label-free 65/65 score/status parity, and Safari reopened both unchanged saved reports on the restarted combined API. All three LIVE/review stores retained their hashes and dispatch counts; no provider call. The 47,915 B observed request still leaves 85 B below the unchanged 48,000 B limit, and Feature 003 owner acceptance remains pending. **Next step:** review the uncommitted UI/evidence diff and obtain the Feature 003 contract/budget decision before any separately authorized publication. No push, Draft status change or PR merge was done.

## Draft PR #7 browser and technical review — 2026-11-23

[PR #7 review evidence](evidence/tasks/002-003-pr7-browser-technical-review-2026-11-23.md) covers actual Safari inspection of both saved post-correction real-provider reports, every cited evidence item, sidecar panel and opt-in/negative states on an ignored copy with test provider and no worker. Both reports and scores remained faithful in this scoped check; reload/reopen added zero provider dispatches. Existing 65/65 score/status and contribution parity remains valid for the exact PR head `5a086e9`; a targeted repair/budget plus aggregate-results run passed 22/22, including the previously skipped aggregate presentation test after exact-hash local inputs were restored. A full default-sandbox backend run had eight `ps` EPERM resource-guard failures; its non-training cases passed 10/10 when rerun with permission. GitHub now reports a real merge conflict with advanced `main` in this handoff file. Panel labels/units are raw and the observed LIVE 47,915-byte request leaves only 85 bytes under the unchanged cap. No source/prompt fix, new provider call, commit, push or merge. **Next step:** Feature 003 owner reviews sidecar/UI/budget decisions, then an authorized integration preserves both `next_work.md` handoffs, resolves the conflict, and tests the combined candidate before acceptance.

## CAP-06 paket za predaju — 23. novembar 2026.

PR #6 je uključen u `main` na `c297ceb`. Na kandidatu `55444ce`
iz čistog checkout-a prošlo je 56 ciljanih backend provera, uključujući
sedam CAP-06 kontrola, zatim 16 audit i 291 web test. Build i provera
sintetičkog serverskog markera su prošli.
[Dokaz i komande](evidence/security/cap06-submission-verification-2026-11-23.md).

Sledeći korak je da tim na konačnom SHA predaje zabeleži kompaktan živi
prolaz i kontrolisani budžetski prekid zajedno sa CAP-06 proverama.

## CAP-06 na integrisanom MVP-u — 23. novembar 2026.

Na grani `fix/cap06-final-verification` kandidat `0151fac` odbija query
parametre za skor rizika pre lookup-a ili skoringa. Prošlo je svih 16
audit testova, svih šest CAP-06 kontrola i 17 ciljanih backend regresija.
Svih 290 web testova i build su prošli. [Završna evidencija](evidence/security/cap06-integrated-main-2026-11-23.md).

Popravka i ovaj dokaz uključeni su u `main` kroz PR #6.

## Draft PR #7 opened for local contribution review — 2026-11-23

The user explicitly confirmed fetch, conditional normal push and Draft PR in chat. `git fetch origin` succeeded; `origin/main` `156e25b` was an ancestor of the local branch. The new `feature/002-model-contributions` branch was pushed without force. The GitHub connector returned 403 on PR creation, but `gh` opened and verified [Draft PR #7](https://github.com/vekiii/capstone-FraudLensAI/pull/7) to `main`, at head `f80de45` before this documentation handoff. [Final evidence](evidence/tasks/002-003-final-local-review-2026-11-23.md) preserves the checks, original LIVE outcomes, local review links and pending Feature 003 contract decisions. No merge or human contract acceptance. **Next step:** the user performs visual review and the Feature 003 owner decides the sidecar contract, log-odds presentation and 48,000-byte headroom in Draft PR #7.

## Final local contribution checks and manual review prepared — 2026-11-23

[Final local evidence](evidence/tasks/002-003-final-local-review-2026-11-23.md) records exact 48,000-byte initial/repair mock transport boundaries, controlled `budget_exhausted` audit/reopen behavior, current offline builder sizes and unchanged 65/65 score/status parity. Full backend: 1,453 passed, 1 skipped (authorized aggregate report absent); React: 295 passed, typecheck/build and Ruff/diff passed. Four logical local commits (`f361db9`, `0a90ff5`, `5d4f391`, `57f6dd5`) record calculation/sidecar, opt-in flow, wording/LIVE history and final bounds/handoff. An ignored copy of the post-correction store serves read-only API and React on `127.0.0.1:8000`/`:5173` with test provider and **no worker**; both saved LIVE outcomes and an isolated opt-out test report reopen. Browser automation is disabled, so the user's visual review remains pending. Original LIVE stores are unchanged. After two rejected fetch attempts, the user's explicit chat confirmation allowed `git fetch origin`: `origin/main` remains `156e25b` and is an ancestor of the local branch; no remote feature branch exists. **Next step:** push this branch normally and open only a Draft PR for Feature 003 owner review; no merge or claim of accepted contract.

## Local contribution LIVE recheck after wording correction — 2026-11-23

[Recheck evidence](evidence/tasks/002-003-local-contributions-live-recheck-2026-11-23.md) records the newly authorized two ordered real-provider attempts in a fresh ignored store. Both passed the scoped factual/wording review: the LLM correctly distinguished real frozen-model inference from synthetic input, used log-odds contributions with correct directions, kept scores/identities/citations and stated history limits. The first draft ended `needs_information` after one internal repair (5 real responses, 45.442 s); the second reached `ready_for_review` (4 responses, 27.166 s). All 9 measured HTTP request bodies were ≤48,000 bytes; the second final body was 47,915. Reopen verified all 11 citations and identical saved reports with no new calls. Original attempts/outcomes and store SHA stayed unchanged. Browser use was disabled; only in-process HTTP route checks and real provider calls were run. This is a post-correction check, **not independent evaluation or Feature 003 contract approval**. **Next step:** Feature 003 owner reviews the proposed sidecar contract, first report's cautious outcome and 85-byte request headroom before deciding on any Draft PR. No commit/push/PR/merge.

## Synthetic input versus model prediction wording corrected locally — 2026-11-23

[Correction evidence](evidence/tasks/002-003-synthetic-model-prediction-wording-2026-11-23.md) traces the first LIVE report's unsupported “not a real ML prediction” sentence to a contradictory instruction in the saved v6 prompt. The active prompt now distinguishes real frozen-model inference on synthetic input from the LLM's description; model dataset/provider projection and fixture-only wording were checked. Focused tests passed 40/40; label-free parity remains 65/65 exact scores/statuses. Both original LIVE attempts, reports, dispatch counts and review states are unchanged, including the first **not passed** result. No new provider call was made. **Next step:** Feature 003 owner reviews the prompt correction and sidecar contract, then decides whether to authorize a separate bounded LIVE remeasurement in a new store before any Draft PR.

## Local contribution LIVE demo completed with a report finding — 2026-11-23

[LIVE demo evidence](evidence/tasks/002-003-local-contributions-live-demo-2026-11-23.md) records the two authorized, ordered attempts in a new ignored store using the private root `.env` and unchanged `gpt-6-luna` semantic-v8/report-v6 profile. Frozen pins and 65/65 score/status parity matched. Both real-provider investigations reached `ready_for_review`, with four completed responses each (18,810 and 25,039 returned total tokens) and all 4/5 respective citations verified by HTTP. The first report inaccurately said the synthetic case was not a real ML prediction, so it was **not passed** and received no demo decision. The second correctly used log-odds contributions and received only a labeled test `request_more_information` review; reopen preserved report/evidence and four dispatches. Browser automation was disabled; visual LIVE verification did not run. Exact LIVE serialized request byte lengths were not persisted, though each request passed the unchanged 48,000-byte guards. No source/prompt fix, extra attempt, model/bridge change, commit/push/PR/merge. **Next step:** Feature 003 owner reviews the report wording finding and unapproved sidecar contract, then decides a local correction and separately authorized rerun before any Draft PR.

## Private local provider file prepared — 2026-11-23

[Private `.env` preparation](evidence/tasks/002-003-private-env-preparation-2026-11-23.md) confirms the already ignored root file was absent and has been created with blank `OPENAI_API_KEY` and `OPENAI_MODEL` fields, owned by the local user with mode `0600`. The API investigation routes and worker use the same root-file loader; process overrides take precedence. Loader presence was verified without printing values. No live API/worker, provider call or demo attempt was run. **Next step:** the user fills the file privately and explicitly reports completion; only then rerun the scoped LIVE preflight. No commit/push/PR.

## Local contribution LIVE demo preflight stopped — 2026-11-23

[LIVE preflight evidence](evidence/tasks/002-003-local-contributions-live-preflight-2026-11-23.md) records the new scoped authorization and a stop before provider calls: this checkout has no private root `.env`, `OPENAI_API_KEY` or `OPENAI_MODEL`. The project documents the prior `gpt-6-luna` profile, but no active local provider/model configuration exists. No LIVE attempt, isolated live store, report, browser flow or decision was created for either approved row; existing test-provider stores were preserved. Frozen model/manifest/bridge/sidecar SHA-256 pins matched; the label-free 65-row probe again showed exact score/status parity. Compatible Python 3.14.10/LightGBM 4.7.0/OpenAI SDK 3.51.0 is installed. **Next step:** privately configure the approved key and explicit model in this checkout, then rerun preflight and the authorized two-case LIVE sequence in order, with a new ignored store. No commit/push/PR/merge.

## Local contribution sidecar experiment implemented — 2026-11-23

[Implementation evidence](evidence/tasks/002-003-local-contributions-implementation-2026-11-23.md) records an explicitly authorized, uncommitted experiment on `feature/002-model-contributions`. A separately pinned ignored v1 bundle covers all 65 published alerts; full calculations remain local, while a bounded top-three/remainder summary is exposed by a separate endpoint, new-attempt evidence and a separate React view. Opt-out preserves the old flow; a wrong pin returns invalid without affecting the verified score. The existing bridge, v2 contracts and historical reports remain unchanged. Repeated label-free probe: 65/65 exact score/status parity, max raw reconstruction error 1.20e-13; T233: 8/8 offline and 1/1 HTTP. Actual offline provider-builder requests measured 45,417 and 28,660 bytes for rows 1500153 and 2959955, under 48,000. Two-case test-provider flows with opt-in on/off, browser display, saved test decision and reopen passed. Full backend: 1,446 passed/1 skipped after resolving sandbox-only `ps` EPERM; React: 295 passed, typecheck/build passed; Ruff/diff checks passed. No live LLM or new evaluation. **Next step:** Feature 003 owner reviews the local sidecar contract, unavailable/invalid behavior, evidence/projection and UI wording and records an accept/revise decision; T110/T111 and T257/T258 remain open for accepted delivery. No commit/push/PR/merge.

## Feature 002→003 local contribution compatibility reviewed technically — 2026-11-23

[Compatibility evidence](evidence/tasks/002-003-contribution-compatibility-2026-11-23.md) traces bridge→context→schema/semantics→evidence→provider→frontend and recommends a separate immutable contribution sidecar keyed to the unchanged v2 context. The isolated [example](specs/003-ai-investigation/contracts/examples/local-contribution-sidecar-v1.proposal.json) distinguishes canonical and public transaction IDs and the prefixed feature digest. A label-free verified probe passed 65/65 published alerts with exact existing score/status parity and raw reconstruction error ≤1.20e-13. Isolated proposal tests passed 14/14; focused backend 38/38 and frontend 18/18 passed; current v2 and provider projection correctly reject the new method/field. Offline actual-provider-builder capture (no network) measured constructed full drafting requests of 53,405 bytes for row 1500153 with full sidecar (over 48,000) and 36,807 for row 2959955; a proposed duplicate-free case/history text projection retaining all facts and two full procedure passages measured 38,896 and 29,076 bytes. Historical private encrypted continuation is unavailable locally, so these are not exact replay sizes. The local locked venv lacks `openai`; a locked install was blocked by DNS, and the read-only Integration venv supplied the pinned SDK for the offline builder. No model/threshold/preprocessing/bridge/production-contract change, live provider call, label access, commit, push or merge. **Next step:** Feature 003 owner decides sidecar binding, failure behavior, new-attempt evidence projection and optional case-page view before accepted contract RED/GREEN implementation.

## Frozen LightGBM local contributions prototype — 2026-11-23

[Execution evidence](evidence/tasks/002-local-contributions-2026-11-23.md) records a trusted, isolated `pred_contrib` module and seven passing focused tests. Three SHA-256-ID-selected label-free test rows and the requested browser row reconstructed raw score within 1.20e-13; grouping preserved the 32-column sum and the existing score/status path remained unchanged. A distinct [Feature 003 contract proposal](specs/003-ai-investigation/contracts/local-lightgbm-contributions-proposal-v1.md) and separate intentionally failing contract enum test are pending owner review. The quickstart's current npm commands now use `web/`; typecheck passed. Full application suites and an end-to-end RAG byte check were not run. No API/RAG/UI activation, bridge rewrite, model/preprocessing/threshold change, label access, T230, provider call, commit, push or merge. **Next step:** Feature 003 owner confirms v3 sidecar/assessment form, identity/digest binding and mismatch/unavailable behavior before contract implementation.

## Frozen LightGBM contributions workspace prepared — 2026-11-23

[Preparation evidence](evidence/tasks/002-model-contributions-preparation-2026-11-23.md) records the new isolated `/Users/ladylazarus/Desktop/FraudLensAI-Contributions` worktree on `feature/002-model-contributions` at fetched `origin/main` `156e25b524f035522c228d64ce824065c3890939`. Python 3.14.10 with locked dev/ml packages and the locked `web/` install succeeded. The frozen model/trusted manifest, all three label-free T219 partitions and optional hash-pinned bridge publication were copied into ignored paths and verified. The trusted loader, one-row existing score and bridge manifest check passed. The Feature 002 quickstart's `frontend/` npm path failed because the current app is under `web/`; actual `web/` install passed. No public contract/application change, suite run, training, labels, T230, showcase replay, Feature 006, live LLM, commit, push or merge. **Next step:** draft and review the versioned log-odds `pred_contrib` contract and RED acceptance tests with the Feature 003 consumer owner.

## PR #3 live Windows demo verification — 2026-11-23

The [Windows live demo record](evidence/tasks/pr3-live-demo-2026-11-23.md) covers PR #3 at `747ff97` and 17 hash-verified restored local inputs. The first case hit the 48,000-byte input cap. The user approved a compact-case run on `row:2959955`. It passed in Chrome with four real `gpt-6-luna` responses, five opened evidence references including two procedures, and a saved demo decision confirmed after reload with no extra provider requests. The [Windows startup and demo steps](specs/003-ai-investigation/quickstart.md#pr-3-demo-with-the-real-openai-provider-on-windows) cover a fresh run and the saved local SQLite store. The [publication request](prompts/development/2026-11-23-pr3-live-demo.md#publication-request) authorizes the documentation commit and push for PR #3. The executable candidate and limits were preserved. **Next step.** Milan reviews and merges PR #3 into `main` manually.

## T252 closed in PR #5 Ã¢â‚¬â€ 2026-11-23

Milan GavriÃ„â€¡ confirmed his personal review of the Feature 002 protocol, data card, T230 metrics and limitations and his own Windows T233 execution. [T252 is checked](specs/002-data-and-risk-scoring/tasks.md) for the reviewed executable `d46699f`. The [review record](evidence/tasks/feature-002-review.md#independent-review-and-t252-closure--2026-11-23) includes the 86-file comparison, eight matching frozen hashes, 8/8 offline and 1/1 HTTP parity, ten passing T230 aggregate checks, and the distinction between Milan's review and Codex's fresh technical run. PR #5 carries documentation. The [request](prompts/development/2026-11-23-pr5-t252-review.md) confirms a real LLM provider is required for the demo. **Next step after merging PR #5.** Arrange one scoped real-provider run of the model alert, cited report and saved-decision flow on the PR #3 candidate, using the verified Windows artifact package.

## T252 final collective approval recorded; reproduction item open Ã¢â‚¬â€ 2026-11-22

The team representative explicitly reconfirmed collective review and approval of the project, including T252. [The T252 review record](evidence/tasks/feature-002-review.md) now records that final decision against the reviewed `d46699f` executable candidate, with links to the `0600c36` governance reconciliation, frozen model, aggregate metrics, six Windows hashes, parity and application evidence. The [task](specs/002-data-and-risk-scoring/tasks.md) remains unchecked because its review packet requires a second contributor's own documented read-only reproduction and reviewer scope/results; the representative expressly does not claim an unverified individual check. No Vedran-specific attestation or project-wide gate is imposed. No training, evaluation, restricted-label access, application tests, replay or merge occurred in this documentation update. **Next step:** attach the actual second contributor's scoped review and reproduction record, then close T252 if it satisfies the written criterion; continue unrelated authorized work under its own requirements.

## T252 governance reconciled; unrelated work unblocked Ã¢â‚¬â€ 2026-11-22

The user expressly confirms team-representative approval of the reviewed local work and clarifies that they are not Vedran or his personal attestor. [The governance reconciliation](evidence/tasks/T252-governance-reconciliation-2026-11-22.md) records read-only Git/governance/hash/aggregate checks on the reviewed `d46699f` candidate and documentation checkout, separates Git authorship from review and approval, and marks Vedran's personal T252 review **not independently verified**. No constitution/AGENTS/Feature 002 requirement names Vedran personally or makes T252 a project-wide execution gate. T252 remains unchecked for its own actual second-contributor review/reproduction record. Other checked Feature 002 work is not reopened; the only other unchecked Feature 002 tasks, T254Ã¢â‚¬â€œT255 showcase replay, require separate approval. No authorized open Feature 002 implementation task remains to execute now. No training, T230 rerun, restricted-label read, showcase replay, test suite or merge was performed. **Next step:** obtain and record any qualified second contributor's actual scoped T252 review/reproduction; proceed with separately authorized routine work without treating this record gap as a blanket stop.

## T252 reported Vedran approval awaiting scope Ã¢â‚¬â€ 2026-11-22

A later chat reply states `it is vedran and he approved everyhting`. [The T252 review record](evidence/tasks/feature-002-review.md) preserves this as a reported approval, without attributing direct speech, unseen review steps, commands or findings to Vedran. Repository history links his Git alias `Veki` to the initial Feature 002 specification commit `f63bffe`; the relevant question is whether he separately reviewed Isidora's later protocol/data/model work and reproduced the read-only checks. His full identity, contribution boundary, reviewed commit, checklist findings and own results are not yet supplied. **T252 remains unchecked.** No tests or evaluation ran for this documentation update. **Next step:** obtain Vedran's direct or clearly relayed scoped review/reproduction details and record his actual disposition before deciding T252 closure.

## T252 user-reported Windows parity success Ã¢â‚¬â€ 2026-11-22

After the T219 train/validation input repair, Isidora pasted output from her `T233-parity.py` rerun: `8/8 exact float parity by ID-only deterministic sample; 1/1 HTTP parity`, with the expected eight selected source row IDs. A Starlette/httpx deprecation warning remained. [The T252 attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md) records the command context, exact output, preceding failed run and separate Codex check. Her six review-input hashes also match. This is an author-side Windows check; it does not satisfy the independent nonauthor review/reproduction gate for her Feature 002 contributions. **T252 remains unchecked.** No T230 rerun, label access, training or code change occurred in this documentation update. **Next step:** obtain a different nonauthor's actual protocol/data/model/metrics review and read-only reproduction record, with findings and disposition, before deciding T252 closure.

## T252 Windows parity input repair Ã¢â‚¬â€ 2026-11-22

Isidora's reported `T233-parity.py` run reached the HTTP step but returned `503` because the temporary review checkout lacked the T219 train and validation feature partitions required by `FeatureStore._verify()`. Codex verified and extracted only those two label-free files from the supplied ZIP (train SHA-256 `0c1debf145db1268172c08089db2911b7008239a7c28b8924ca531eea7631899`; validation `2106dea32e8943433068bedf8a2734a3e1d55ca303883b14bfd3705fe1b1d273`). Codex's separate parity rerun exited 0 with 8/8 offline and 1/1 HTTP matches; a Starlette/httpx deprecation warning persisted but did not cause failure. [The T252 attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md) separates the user failure and Codex rerun. No user-reported successful rerun or nonauthor review is recorded, so **T252 remains unchecked**. No test evaluation, training or code change occurred. **Next step:** Isidora reruns parity and supplies its output; a different nonauthor records review of her Feature 002 contributions.

## T252 Windows frozen-input hash receipt Ã¢â‚¬â€ 2026-11-22

Isidora Popovic supplied six PowerShell SHA-256 results from the temporary T252 checkout at reviewed commit `d46699f`; all match the frozen model, trusted manifest, sealed predictions, T230 aggregate report, T219 manifest and label-free test feature records. The supplied ZIP matched its sidecar checksum, and Codex independently verified the extracted six files. [The T252 attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md) records the exact values, source distinction and limitations. This resolves the missing-input/hash-output issue. No user-run `T233-parity.py` result, nonauthor review findings or measured review duration were supplied. **T252 remains unchecked.** No test evaluation or training was run. **Next step:** obtain the read-only parity/contract output and a different nonauthor's review of Isidora's Feature 002 contributions before deciding T252 closure.

## T252 authorship confirmed; frozen outputs absent locally Ã¢â‚¬â€ 2026-11-22

Isidora Popovic answered a direct Feature 002 authorship question `i did all as a team` and asked how to obtain the remaining SHA-256 values. [The T252 attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md) records the exact replies and the matching Git author history for protocol/data/training commits. Her team-representative approval remains recorded, but a different nonauthor must review her contributions. The original Windows checkout contains the T219 manifest and label-free test feature file; neither available Windows checkout contains the frozen model/prediction directory or T230 aggregate report, so their hashes cannot be measured there until the original files are transferred. No remaining user hash or parity output has been supplied. **T252 remains unchecked.** No tests or evaluation ran for this documentation update. **Next step:** obtain the ignored frozen outputs through approved team transfer, collect the actual hash/parity results, and record nonauthor review of Isidora's work.

## T252 reviewer identity and remaining-results response Ã¢â‚¬â€ 2026-11-22

The user identified herself as `isidora as a team` and answered `yes` when asked whether remaining model/prediction/report hash and T233 parity checks were completed, but did not provide the observed results or checkout path. [The T252 attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md) records these exact replies. Git ancestry of PR #3 commit `d46699f` attributes T212/T219/T226 and IBM-day/LightGBM work to `Isidora Popovic LUKOWA`; the user has not confirmed whether those commits are hers. If they are, her team approval cannot count as independent nonauthor review for those parts. The separate Windows T252 worktree still lacks the ignored review inputs. **T252 remains unchecked.** No tests or evaluation ran in this documentation update. **Next step:** obtain the actual remaining command outputs and resolve the reviewer/contributor identity; if the Git author is Isidora, record a different nonauthor's review for her work.

## T252 Windows hash receipt and renewed team-representative approval Ã¢â‚¬â€ 2026-11-22

The user supplied one PowerShell SHA-256 result matching the frozen label-free T219 test-feature file (`693320617cd8ff05c3ba177fcf9e3447bd2f7b92c5b29736fce304d60023c9e0`) and reiterated approval on behalf of the team. [The T252 attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md) now distinguishes this user result from prior assistant-side checks. A read-only remote check found PR #3 still at reviewed commit `d46699f` on 2026-11-22. The separate Windows review worktree still lacked the ignored model/prediction and aggregate-report inputs, and no user parity output or full reproduction record was supplied. **T252 remains unchecked.** No tests or evaluation were run for this documentation update. **Next step:** record the reviewer's actual identity/contribution boundary and remaining independent command results or explicitly disposition unavailable inputs before task closure.

## T252 user-reported approval attestation Ã¢â‚¬â€ 2026-11-22

Recorded the user's statement that they completed the T252 checklist and approve the reviewed scope on behalf of the team in [T252 approval attestation](evidence/tasks/T252-independent-approval-attestation-2026-11-22.md); linked the source statement and updated the review record/index. The record distinguishes user attestation from repository technical evidence. Review duration and the user's own reproduction environment, commands, hashes/results were not supplied; independence also needs reconciliation with the earlier Feature 002 authorship caveat. **T252 remains unchecked** under the existing evidence gate. No tests or model/data evaluation were run. **Next step:** attach the actual reproduction details and reconcile reviewer independence before closing T252.

# Next work Ã¢â‚¬â€ FraudLens AI

## PR #3 review documentation published Ã¢â‚¬â€ 2026-11-22

The final Codex report and its original prompt were committed as `2779b91`; the scoped user manual confirmation, T252 record, evidence index and this handoff were committed as `0837597`. Both commits were pushed on `codex/pr3-final-review` and opened as documentation [PR #5](https://github.com/vekiii/capstone-FraudLensAI/pull/5) targeting `integration/capstone-mvp`. PR #3's description was updated to the reviewed executable commit `d46699f`, with separate Mac/Windows/user evidence and links to PR #5. PR #3 remains Draft; neither PR was merged. Documentation-only diff checks passed; application regression was not rerun for publication. T252 is open. **Next step:** record the independent nonauthor T252 protocol/data-card/metrics review and remaining second-person reproduction, then make the PR #3 merge decision.

## T252 scoped user manual review Ã¢â‚¬â€ 2026-11-22

The user [confirmed a manual review](evidence/tasks/feature-002-review.md) of the local application flow, results and limitations in the test-provider scope, with no objections. The confirmation is tied only to the reviewed session commit `d46699fbd11219ebc92c6ef002d4924a4c7d4b34`; no later commit, individual clicks or code-line review is inferred. Codex's 1,408 backend/290 React tests, parity and HTTP technical review remain separate technical evidence. T252 is **open**: independent human review of protocol, data card, model metrics/limits and a confirmed second-person reproduction/disposition for the remaining scope are not yet recorded. No executable code, model, training, T230, live provider, commit, push or merge changed in this documentation update. **Next step:** obtain and record the actual independent nonauthor T252 review and reproduction with scope, environment, read-only commands, findings and disposition before closing T252 or deciding on PR #3 merge.

## PR #3 zavrÃ…Â¡ni Codex tehniÃ„Âki pregled Ã¢â‚¬â€ 2026-11-22

Na izolovanoj grani `codex/pr3-final-review` i taÃ„Ânom PR #3 HEAD-u `d46699fbd11219ebc92c6ef002d4924a4c7d4b34`, [agentski pregled](evidence/tasks/pr3-final-codex-technical-review-2026-11-22.md) provjerio je Milanove PR #4 dorade, sve pinovane lokalne artefakte, 8/8 offline i 1/1 HTTP paritet, 1.408 backend i 290 React prolaza, typecheck/build/Ruff/diff, aggregate-only T230 aritmetiku i svjeÃ…Â¾ HTTP modelÃ¢â€ â€™caseÃ¢â€ â€™test-provider workerÃ¢â€ â€™evidenceÃ¢â€ â€™test decision/reload tok. Prvi backend pokuÃ…Â¡aj imao je 1.408 setup greÃ…Â¡aka zbog nepostojeÃ„â€¡eg roditelja basetemp putanje; ispravljena komanda je proÃ…Â¡la. Browser alat je onemoguÃ„â€¡en u Work postavkama, pa vizuelni/browser tok nije ponovljen. Lokalni review API i React serveri ostaju dostupni na 127.0.0.1:8000 i :5173. Nema izmjene izvrÃ…Â¡nog koda, commita, pusha, mergea, T230 reruna, label pristupa ni live providera. T252 ostaje otvoren; ovo nije ljudski pregled. Izvorni Integration/StageC checkouti i njihove promjene su saÃ„Âuvani. **Naredni korak:** stvarni neautorski Ã„Âlan tima radi T252 pregled i vlastitu reprodukciju na PR #3 kandidatu, pa se njegov stvarni ishod biljeÃ…Â¾i prije merge odluke.

## PR #4 Windows fixes verified Ã¢â‚¬â€ 2026-11-22

On `integration/model-rag-handoff`, commit `f68d2cd` closes publisher and test SQLite connections before Windows rename or deletion, adds a direct synthetic publisher regression and requires the independently obtained `MODEL_CASE_BRIDGE_MANIFEST_SHA256` in both runtime consumers. [Windows fix evidence](evidence/tasks/pr4-windows-fixes-2026-11-22.md) records intended RED, 65 focused passes, **1,407 backend passes and 1 Windows symlink skip**, **290 React passes**, typecheck/build/Ruff/diff, 8/8 offline and 1/1 HTTP exact score parity, and Chrome test-provider report/evidence with a saved decision restored after reload. The run reused the verified full publication and excluded full-source regeneration, real provider checks and T230. [T252](evidence/tasks/feature-002-review.md) still needs independent human review/reproduction. **Next step**. Review the updated [PR #4](https://github.com/vekiii/capstone-FraudLensAI/pull/4) against the Windows evidence and decide whether to merge it into `integration/capstone-mvp`.

## PR #4 Windows reproduction and review Ã¢â‚¬â€ 2026-11-22

Switched the main checkout to local `integration/model-rag-handoff` tracking the PR #4 branch and deleted the identical local `review/pr4-model-rag` ref using `git branch -d`. The [Windows technical review](evidence/tasks/pr4-windows-review-2026-11-22.md) verified the supplied ZIP and its extracted artifacts in an ignored exact `c0d59f2` snapshot. Official workspace-local Python 3.14.10 enabled **8/8 offline and 1/1 HTTP exact score parity**, model/bridge/results/EDA responses, and the Chrome test-provider flow through a saved and restored test decision. React **290/290**, typecheck/build, Ruff and diff passed. Backend had **1,399 passed, 1 failed, 1 skipped**. The failed test leaves a SQLite handle open, and a separate direct synthetic publisher probe reproduced WinError 5 on activation with an open handle. Runtime still lacks an independent bridge-manifest pin. [T252](evidence/tasks/feature-002-review.md) records the technical contribution and remains open for human review/reproduction. No app changes, commit, push, merge, T230 repeat or live provider call. **Next step:** close the SQLite connections in the publisher and test, cover publication with a direct synthetic regression, add the independent manifest pin to both consumers, and rerun Windows checks before deciding on PR #4 merge.

## ModelÃ¢â‚¬â€œRAG commit/push handoff Ã¢â‚¬â€ 2026-11-22

The user authorized logical commits and a fast-forward-only push of `integration/model-rag-handoff`. The contract/decision, label-free publisher, read-only adapter/API, React and tests/evidence units were committed, and the new work branch was pushed to origin with upstream tracking. [Commit and transfer review](evidence/tasks/model-rag-handoff-2026-11-22.md) records the exact five implementation commit IDs, final diff audit, fetched origin comparison, push receipt, previous regression reuse and ignored reproduction inputs. `origin/integration/capstone-mvp` remained the unchanged base `dd0bf612`; no merge/rebase or direct push to it occurred. No executable code changed after the recorded 1,401 backend / 290 React passes. The local generated browser screenshot remains untracked and outside Git. T252 stays open. **Next step:** give the colleague the hash-checked ignored model/feature/bridge artifacts separately, then arrange independent T252 review/reproduction. No live provider call or showcase replay.

## Active 002Ã¢â€ â€™003 implementation Ã¢â‚¬â€ 2026-11-22

The user conveyed Feature 003 owner acceptance and explicitly authorized this bounded implementation. She subsequently identified herself as responsible for Feature 002 and confirmed the [bridge decisions](evidence/tasks/model-rag-handoff-2026-11-22.md) on 2026-11-22; no individual name, signature or independent review is inferred. The additive closed bridge schema/binding and v2 context example passed Draft202012 and existing semantic validation again in this confirmation turn. T103 is now complete; T104Ã¢â‚¬â€œT109 retain their recorded implementation evidence. The original StageC T210 snapshot was verified read-only (5,078,345 accepted, zero rejected); a new ignored, hash-sealed label-free publication contains 65 frozen-score `review_recommended` development cases and 4,543 relevant operational events. Exact score parity and a browser path from model alert to published case, test-provider report/evidence and isolated `bridge-test-operator` disposition were observed. Existing fixture/results/EDA/Simulation paths remain; Feature 006 was not included. Earlier full regression passed **1,401** backend and **290** React tests, plus typecheck/build/Ruff/diff. Those suites were not rerun for this documentation-only decision update. T252 remains open for independent human review/reproduction; this decision grants no live provider calls. **Next step:** arrange and record an actual T252 independent reviewer/reproducer in `evidence/tasks/feature-002-review.md`. No commit, push or merge.

## ModelÃ¢â‚¬â€œRAG bridge contract proposal Ã¢â‚¬â€ 2026-11-22

The [existing integration handoff](evidence/tasks/model-rag-handoff-2026-11-22.md) now contains a concrete **unaccepted** `model-case-bridge-v1` proposal: full canonical-ID crosswalk with collision rejection, frozen model/feature/source/dataset/run/threshold/time bindings, exact label-free facts and seven-day history, failure states, React dataset-case flow and evidence criteria. [Feature 003 T103Ã¢â‚¬â€œT109](specs/003-ai-investigation/tasks.md) are unchecked implementation tasks. Existing 002/003 contracts and historical snapshots were not edited. This documentation pass opened no labels or prediction CSV, ran no adapter/application tests, training, T230, showcase replay, live LLM, commit, push or merge. Earlier 8/8 score and 1/1 HTTP parity remain previous evidence, not a new result. Existing noncommitted work was preserved; Feature 006 stays excluded.

Local inventory found the three label-free T219 feature partitions and manifest, but not the raw CSV or T210 `accepted.jsonl`/manifest in this worktree. Those partitions lack exact directional money, bank-qualified accounts, raw minute time and full seven-day operational history. T252 independent human review remains open. **One concrete next step:** 002 and 003 owners review the proposed bridge and identify/approve a verifiable T210 label-free full operational source, recording actual decisions before T104 RED tests or adapter implementation.

## ModelÃ¢â‚¬â€œRAG integration handoff Ã¢â‚¬â€ 2026-11-22

The user's [integration request](prompts/development/2026-11-22-model-rag-handoff.md) was verified in a separate worktree at `<INTEGRATION_WORKTREE>`, branch `integration/model-rag-handoff`, based on the current PR #3 / `origin/integration/capstone-mvp` HEAD `dd0bf61280b74b5029651a622c6c075b85f14461`. [New evidence](evidence/tasks/model-rag-handoff-2026-11-22.md) records locked Python 3.14.10/React setup, copied hash-verified ignored artifacts (plus the results service's required validation aggregate), 8/8 exact offline-score parity and 1/1 HTTP parity, live local HTTP model/results/EDA 200 responses, actual React browser views, and a fixture test-provider investigation reaching `ready_for_review` without live LLM calls. Focused backend 64, React 285, typecheck/build/Ruff/diff checks passed. The model-to-investigation case/context bridge remains unimplemented; T252 remains open. No training, T230 rerun, labels, showcase replay, commit, push or merge.

The user conveyed a **team decision on 2026-11-22 that Feature 006 must not be merged or included**, including cherry-pick, code copy or dependency copy. The inspected PR provenance, tracked paths and dependency references showed no Feature 006 inclusion; Feature 004 Simulation Lab is distinct. No revert was made. Any future dependency on Feature 006 must be documented and resolved without importing it or returned for a separate scope decision.

**One concrete next step:** Feature 002 and 003 owners agree on a new versioned canonical transactionÃ¢â€ â€™published case identity, score/provenance, exact label-free facts/history, and stale/unavailable contract before adapter implementation. See the evidence proposal; preserve historical contracts and fixture flow.

## Capstone MVP integration Ã¢â‚¬â€ 2026-11-22

Draft [PR #3](https://github.com/vekiii/capstone-FraudLensAI/pull/3) assembles
Feature 002 clean-start, the single React app, the Feature 003 fixture investigation,
and Feature 004 Simulation Lab. See the [integration evidence](evidence/tasks/capstone-mvp-integration.md)
for the source revisions, 1,373 backend passes, two skips, 285 web passes, and
the Chrome walk-through including a restored analyst review.

The selected ML artifact, frozen reports and full-source EDA summary are absent
from this worktree. The model-to-investigation producer adapter and Feature 002
T252 are open. Feature 006 and the remainder of Feature 005 are deferred.

Next step. Have the Feature 002 and 003 owners agree on the case and history
contract for one scored transaction. Have the owner of the frozen local model
repeat T233 HTTP parity on the exact PR candidate.

## Latest handoff: 2026-11-21 Stage F EDA page and full regression completed

The user [reported the team's T243 approval](evidence/tasks/T243.md) for the [proposed fifth EDA page](docs/decisions/feature-002-eda.md), including its read-only bounded scope and estimated 3Ã¢â‚¬â€œ5 contributor-day schedule impact; no individual votes or reviewers were inferred. [T247](evidence/tasks/T247.md) added `/eda` navigation, accessible count/category/time and currency-separated amount tables/charts fed only by the existing hash-pinned [T246 summary](evidence/tasks/T246-full-source-eda-2026-11-21.md) (`b8900338ca375b2d632b260a794634fb19408012a1c14fc66e2f7b097a111820`). [T248](evidence/tasks/T248.md) recorded 18 intended decoder/API RED and 3 intended UI RED failures, followed by 27 focused GREEN tests for contract and loading/empty/unavailable/malformed/retry behavior. Actual Safari showed the verified 5,078,345-row EDA summary, missing-summary 404/unavailable state, successful retry after restoring the server, and existing fixture navigation. Malformed/empty states were automated-test checks only. [T249](evidence/tasks/T249.md) passed full backend **632**, frontend **229**, typecheck, build, Ruff and `git diff --check`. T243 and T247Ã¢â‚¬â€œT249 are checked. T252 remains open pending actual human review/reproduction; T254Ã¢â‚¬â€œT255 require separate showcase replay scope approval. No new source aggregation, project-data training, T230 repeat, label parsing, showcase replay, commit or push occurred.

**One concrete next task:** arrange and record the actual T252 human review/reproduction of protocol, data card, metrics and limitations in `evidence/tasks/feature-002-review.md`, including real reviewer identities/scope only when supplied. Keep T254Ã¢â‚¬â€œT255 separately gated.

## Previous handoff: 2026-11-21 T246 full-source label-free EDA completed

The user [authorized one full T210 EDA pass](prompts/development/002-T246-full-source-eda-execution.md). [T246 execution evidence](evidence/tasks/T246-full-source-eda-2026-11-21.md) and [progress log](evidence/tasks/T246-execution-2026-11-21.txt) record exact manifest/COMPLETE/accepted hash gates, byte-level removal of `is_laundering` before non-label JSON parsing, a complete 5,078,345-row aggregation with no sampling, 1,114,921 warm-up and 3,963,424 scoreable rows, and bounded 17,279-byte output SHA-256 `b8900338ca375b2d632b260a794634fb19408012a1c14fc66e2f7b097a111820`. Runner elapsed 43.058 s; observed peak RSS 50,020,352 bytes versus a 4 GiB ceiling. `/usr/bin/time -l` subsequently exited 1 due sandbox-denied `sysctl kern.clockrate`; the runner completed and was not retried. The hash-pinned real local `/api/eda/summary` returned HTTP 200 and schema-valid matching JSON; unsupported query 422; missing/modified temporary copies returned controlled 404 without changing the original. Focused regression passed 30, Ruff and `git diff --check` passed. T246 is checked. The full T249 regression was not run. T243 remains pending an actual team decision, and T252 remains open without a reviewer. No EDA UI, fitting, T230 repeat, label parsing, showcase replay, commit or push occurred.

**One concrete next step:** obtain and record the real T243 team decision on the proposed EDA page before starting T247/T248. Independently arrange the actual T252 human review/reproduction; T249 follows completed Stage F UI work.

## Latest handoff: 2026-11-21 T246 label-free full-source preparation

The [current request](prompts/development/002-T246-label-free-snapshot-preparation.md) and [T246 preparation evidence](evidence/tasks/T246-label-free-preparation-2026-11-21.md) establish that the verified T210 snapshot has a supported byte-level label-stripping path: existing `training_input._without_label` removes `is_laundering` before parsing non-label JSON. A new offline EDA publisher verifies pinned T210 manifest/source/accepted hashes and COMPLETE before streaming; checks canonical IDs, source-row order, warm-up count and UTC coverage; and publishes a bounded ignored summary only after reconciliation. Four synthetic RED tests failed at the missing publisher, then 15 focused publisher/aggregate/API tests passed. The local manifest/COMPLETE digest and accepted-file **stat size** were inspected read-only; no full snapshot verifier or all-source aggregate pass was run, so actual distribution values, runtime and live API 200 are unproven. T246 remains unchecked. T243 still awaits the actual team decision; T252 awaits actual reviewers. No UI, showcase replay, fitting, T230 repeat, commit or push.

**One concrete next step:** when a full-source pass is in scope, run the prepared `evidence/tasks/T246-publish-eda.py` against the exact verified T210 snapshot, record output hash/count/coverage/resource results, then prove a live hash-pinned `/api/eda/summary` 200 without exposing labels. Stop on any mismatch. T243 and T252 stay pending independently.

## Latest handoff: 2026-11-21 remaining Feature 002 tasks and decisions

The [current request](prompts/development/002-T243-T255-remaining-work.md) and [planning evidence](evidence/tasks/T243-T255-planning.md) reconcile every open task after T250/T251/T240. [T243 EDA proposal](docs/decisions/feature-002-eda.md) specifies a fifth read-only page, allowed label-free bounded aggregates, benefit and a 3Ã¢â‚¬â€œ5 contributor-day estimate; **team approval remains pending**, so T243 and EDA UI T247Ã¢â‚¬â€œT249 remain open. [T244](evidence/tasks/T244.md) recorded five intended RED failures; [T245](evidence/tasks/T245.md) turned them GREEN with bounded Python aggregates and closed models. [T246](evidence/tasks/T246.md) provides a hash-pinned read-only endpoint and contract examples, but remains unchecked because the local processed directory has no precomputed label-free full-source EDA summary for a live 200 response. The relevant backend regression passed 25 tests, Ruff and `git diff --check` passed; the full backend suite was not run under the current no-training restriction. [T252 review packet](evidence/tasks/feature-002-review.md) is prepared, but actual human review and second-person reproduction remain pending. [T253 design-only showcase contract](specs/002-data-and-risk-scoring/showcase.md) specifies preceding-24-hour development context, UTC/source-row event order, same-instant strict-prior features, frozen model/threshold, no labels and uncapped alerts; T253 is checked for documentation only. T254/T255 need **separate explicit replay scope approval**; a concrete conditional plan is in the planning evidence. No replay, new fit, T230 repeat, showcase-label access, commit or push occurred.

**One concrete next step:** prepare and verify a label-free full-source EDA summary from approved source facts without parsing showcase labels, then hash-pin it and prove a live T246 200 response; stop if no suitable label-free input can be established. Before T247, obtain and record the team's T243 decision on the proposed EDA page. Independently assign actual T252 human reviewers/reproducer; seek separate T254/T255 replay approval only after review of the T253 contract.

## Latest handoff: 2026-11-21 T250/T251 and T240 completion

The [development request](prompts/development/002-T250-T251-results-integration.md) and [T250](evidence/tasks/T250.md), [T251](evidence/tasks/T251.md), [T240](evidence/tasks/T240.md) evidence record the completed results integration. T250 first produced six intended RED failures at the missing results route; T251 then produced two intended RED failures at the absent results-service boundary. The new read-only `/api/model/results` accepts no filters, requires explicit local model mode and exact T230 approval/completion evidence, verifies the test report SHA-256 `5027dae9354796718a080086a6cadc0319d1b376336ad4dac8d93b4e534d9cdb` and frozen model/prediction/threshold/validation lineage before parsing, and returns bounded validation/test aggregates only. It opens no accepted source, label or prediction CSV and performs no evaluation. The frontend renders the actual API response with counts, denominators, UTC coverage, whole-partition P@K, synthetic origin and limitations; 409/404/error/loading/retry states are explicit. Browser checks observed real model-mode 200, fixture-mode 409 and a 404 from a local test server with a missing report path. Full backend regression passed **616** with process-monitor access (restricted sandbox initially gave 602 passes and eight known `ps`-denial failures); frontend passed **202**, Ruff/typecheck/build and `git diff --check` passed. T250/T251/T240 are checked. No new fit or T230 repeat, individual test/showcase label read, model/threshold change, replay, commit or push occurred. Human review and independent reproduction remain pending.

**One concrete next task:** T252 human review/reproduction of the protocol, data card, validation/test metrics and limitations; record actual reviewers and scope in `evidence/tasks/feature-002-review.md`. Stage F EDA remains approval gated.

## Latest handoff: 2026-11-21 Feature 002 Stage E

The [Stage E prompt](prompts/development/002-T237-stage-e-integration.md) and [T237Ã¢â‚¬â€œT242 evidence](evidence/tasks/T242.md) record the separate canonical-ID model UI, closed Feature 002 v1 decoders/API, safe presentation and browser verification. T237 RED had 29 intended missing-decoder failures and 32 existing passes; final frontend suite passed **197**, typecheck/build passed, focused backend regression passed **13**, and `git diff --check` passed. A real local model response for source row 2980342 displayed its exact score, human status, model/feature versions, source SHA-256 and observed facts. Browser checks also showed fixture CASE-001, unknown row 404 and fixture-mode model-unavailable state. No fixture ID was treated as canonical. T237/T238/T239/T241/T242 are checked. T240 is partial/open: synthetic aggregate rendering exists, but live results need T251. The prediction v1 response has no distinct `dataset_version`; the UI displays its validated source SHA-256 instead. No project fit/evaluation, test/showcase label access, replay, commit or push occurred.

**One concrete next step:** implement T250 authorization and negative tests, then T251 aggregate results API; only after its permitted output exists, connect and complete T240. Stage F EDA remains separately approval gated.

## Latest handoff: 2026-11-21 Stage D T231Ã¢â‚¬â€œT236 local opt-in integration completed

The user [accepted the exact frozen unweighted LightGBM for local capstone opt-in use](evidence/tasks/T231-stage-d-acceptance-2026-11-21.md): model SHA-256 `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`, independently trusted manifest SHA-256 `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45`, unchanged threshold `0.2489517623052024`. This is not production approval. [T231Ã¢â‚¬â€œT236 evidence](evidence/tasks/T236.md) records synthetic RED at the missing `PredictionResult` import, closed v1 contract, fail-closed native loader and frozen train-only 32-column preprocessing, explicit `APP_MODE=model`, controlled read-only risk endpoint, and preserved fixture `/api/cases` behavior. [ID-only parity probe](evidence/tasks/T233.md) passed exact float equality for eight deterministically selected sealed test prediction IDs and one HTTP response, without label access. Full backend regression passed **599** with 7 known warnings using process-monitor access; Ruff and `git diff --check` passed. The label-free research feature snapshot contains train/validation/test eligible rows only, so absent warm-up/showcase IDs return 404; a known ineligible injected record receives 409. No test result was used for optimization, no new fit/evaluation, showcase replay, frontend, results API, EDA, commit or push occurred.

**One concrete next step:** begin Stage E with T237 frontend decoder RED tests against the closed prediction contract, then T238 typed API decoding; keep live aggregate results display gated on T251.

## Latest handoff: 2026-11-21 authorized T230 evaluation completed once

The supplied completion ZIP SHA-256 `bffbcc350d45c02969b11d384fdb3ba1ba359086b69a9a24467d74842fb34cd2` contained the original `COMPLETE` marker and empty `rejections.jsonl`. Together with the [previously verified first ZIP](evidence/tasks/T230-snapshot-receipt-2026-11-21.md), all four exact T210 files passed byte hashes and the unchanged full snapshot verifier in staging and at ignored `data/processed/t210-hi-small-b19d39f5/`. The [pre-label gate and one authorized T230 execution](evidence/tasks/T230-snapshot-completion-and-evaluation-2026-11-21.md) passed frozen model/prediction/protocol/feature/lock/runtime identities; the existing evaluator ran once, exit 0, with prediction SHA-256 `99727d426f78698ee9a0f37ec50c1c900dc848f13bed6ef0756544f76c3f04f7` and fixed threshold `0.2489517623052024`. Its ignored [aggregate report](data/eval/t230-unweighted-test-evaluation-001.json) has SHA-256 `5027dae9354796718a080086a6cadc0319d1b376336ad4dac8d93b4e534d9cdb`: 233,070 test rows, 218 positive, TP/FP/TN/FN 44/21/232,831/174, precision `0.676923076923077`, recall `0.2018348623853211`, F1 `0.31095406360424027`, AP `0.2745021334479726`, ROC AUC `0.9761554451171647`, and 65 alerts. [T230](evidence/tasks/T230.md) is checked for its stated scope. No second evaluation, new fit, model/threshold change, showcase-label parse, application activation, commit or push occurred. The earlier blocked receipt remains historical evidence.

**One concrete next step:** human review the complete aggregate T230 report and provenance before any separate application-model acceptance or Stage D integration decision. The test result must not be used to tune this model or threshold.

## Latest handoff: 2026-11-21 T230 authorization recorded; supplied snapshot incomplete

The user [authorized one final T230 evaluation](evidence/tasks/T230-authorization-2026-11-21.md) of the frozen unweighted LightGBM model SHA-256 `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`, prediction SHA-256 `99727d426f78698ee9a0f37ec50c1c900dc848f13bed6ef0756544f76c3f04f7`, and unchanged threshold `0.2489517623052024`, contingent on pre-label integrity gates. The [receipt](evidence/tasks/T230-snapshot-receipt-2026-11-21.md) verified supplied ZIP SHA-256 `c76ab04410a24a150a9e525b23a4f14e980f73394afcc7c2e54ef471705b3ee3`, sidecar, safe member paths, accepted-file hash/size and exact T210 manifest hash after isolated temporary extraction. It also rechecked the selected model, trusted manifest, lineage, sealed predictions, feature manifest/file, protocols, runtime and lock; 233,070 ordered test prediction IDs matched the frozen partition. **Blocked before label access:** the ZIP lacks the original `COMPLETE` marker and manifest-listed empty `rejections.jsonl`, both required by the unchanged snapshot verifier called by T230. No snapshot was published to `data/processed/t210-hi-small-b19d39f5/`, no evaluator or fit was run, and no test/showcase label or test metric was read/computed. T230 remains unchecked; the original archive and all historical outputs remain unchanged.

**One concrete next step:** obtain the original `COMPLETE` marker and empty `rejections.jsonl` in a byte-preserving supplemental/full archive from the verified T210 snapshot, then verify the completed snapshot before the authorized one-time T230 run. Do not reconstruct missing files or bypass the verifier.

## Latest handoff: 2026-11-20 selected unweighted LightGBM frozen without refit

The user [selected the existing unweighted LightGBM and fixed threshold](evidence/tasks/T229-unweighted-freeze-decision-2026-11-20.md) after the approved FR-023 validation ranking: model SHA-256 `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`, threshold `0.2489517623052024`. The [second T229 freeze/export](evidence/tasks/T229-unweighted-freeze-export-2026-11-20.md) authenticated those exact bytes before native parsing; reused the original first-run trusted train-only vocabulary and 32-column order without fitting/relearning; reproduced all 482,650 saved validation scores exactly; and published **233,070** aligned, unique, finite test scores to ignored `data/eval/ibm-day-lightgbm-unweighted-freeze-001/` without reading labels. `status.json` is `complete`; the new trusted manifest SHA-256 is `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45`, provenance lineage SHA-256 `9f1679c767aeab290467bddac764a8658664864751ae3f7e5aaa9a46eea14b25`, `experiment.json` SHA-256 `a943836322fb2815d5cad85b291719333e21d22c1dcdb5fcbdbb18fbda1316ac`, and sealed prediction SHA-256 `99727d426f78698ee9a0f37ec50c1c900dc848f13bed6ef0756544f76c3f04f7`. The old weighted model/prediction freeze remains unchanged and separately documented in [T229](evidence/tasks/T229.md). The export ran once in 6.321 s with 676,200,448-byte observed peak process-tree RSS. Synthetic RED/GREEN and final relevant tests passed 50; Ruff and `git diff --check` passed. No new fit, test/showcase label access, test metrics, T230, application activation, commit or push occurred. The original T210 snapshot required by T230 is absent on this Mac.

**One concrete next step:** transfer the new output directory byte-for-byte to the original workstation, verify its exact T210 accepted snapshot and matching IBM-day test feature file, then request a **separate explicit T230 authorization** using only the new prediction SHA-256; do not run the evaluator from this handoff.

## Latest handoff: 2026-11-20 approved FR-023 comparison completed

The user [approved exact canonical protocol SHA-256](evidence/tasks/T224-stagec-cross-family-approval-2026-11-20.md) `7fd4e7349b2ef4921166d008f5c3b7e147c21a6554eae5160f33948d323bac32` for seven fixed train/validation fits, one train-prevalence constant, inclusion of the already-fitted unweighted LightGBM and application of the frozen cross-family **validation ranking** rule. The immediate read-only gate passed canonical/independent hashes, ten executable hashes, both transferred manifests and four train/validation files, lock/runtime and existing LightGBM model/result/score hashes. Both target paths were absent. The approved command ran **once**, exited 0 and published `data/eval/ibm-day-cross-family-comparison-001/status.json` as `complete`. Eight new outputs (seven fits plus constant) and both existing LightGBM references form the ten-entry approved comparison set. A read-only post-run pass verified all new model/result/score hashes and independently recomputed validation metrics for all ten aligned candidates. The frozen F1-first rule ranks the existing unweighted diagnostic LightGBM first (F1 `0.3057142857142857`, AP `0.2166607046990379`, threshold `0.2489517623052024`, 229 alerts), followed by new HGB 3 (F1 `0.2323856613102596`); all candidate F1 values differ. See [full execution evidence, table and hashes](evidence/tasks/T224-stagec-cross-family-execution-2026-11-20.md). Supervisor duration was 91.4 s and observed process-tree peak RSS 1,995,735,040 bytes. The comparison reused validation already used for development; this ranking is not independent test performance or application acceptance. The runner did not persist per-fit warning capture; no convergence warning appeared in the command output. No new test prediction, test/showcase label access, T230, activation, commit or push occurred. The original T210 snapshot remains absent on this Mac.

**One concrete next step:** human reviewers inspect the full ranked validation evidence and decide whether to freeze the existing unweighted LightGBM model SHA-256 `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c` with its validation threshold in a **new** trusted artifact; a separate authorization is needed for any new test-prediction export or T230 evaluation.

## Latest handoff: 2026-11-20 FR-023 cross-family comparison prepared, review pending

The [preparation evidence](evidence/tasks/T224-stagec-cross-family-preparation-2026-11-20.md) reconciles `protocol.md` with the exact first/second FR-021 approval and execution history, diagnostic approval/results, unchanged input and artifact hashes, and the Mac resource-monitoring limits. T219 is now checked because the stated protocol documentation and mismatch-stop criteria have evidence; this does **not** accept a model. The separate [FR-023 comparison candidate](specs/002-data-and-risk-scoring/t224-cross-family-comparison.ibm-day-60-20-20.candidate.json) is **pending human review**, canonical SHA-256 `7fd4e7349b2ef4921166d008f5c3b7e147c21a6554eae5160f33948d323bac32` (file-byte SHA-256 `64cb6f6370b2a2670c79a462c30827da26035ec77be31fe9b521de74fd7b80ad`). It proposes the train-prevalence constant, weighted tree and L2 logistic, and five fixed HGB fits on the same train/validation data, with the current-phase LightGBM winner and existing unweighted diagnostic model included by hash without refit. Formal eligibility of the latter and activation of the frozen cross-family rule require review. The new runner saves each candidate's model, scores, parameters, metrics, runtime and hashes under the inherited resource watchdog; scikit-learn pickle outputs are trusted-local research artifacts only, with no app loader approved. Synthetic RED/GREEN and the final relevant regression suite passed 61 tests with process-monitor access; Ruff and `git diff --check` passed. No project fit, test prediction, test/showcase label access, T230, activation, commit or push occurred. The original source/T210 snapshot remain unavailable on this Mac, and reused validation cannot independently confirm generalization.

**One concrete next step:** human review the exact new candidate hash, including the proposed unweighted-model eligibility and unchanged T224 rule; only a separate approval can authorize the seven remaining project-data fits and one constant comparison. The proposed command is in the evidence and must not be run from this handoff.

## Latest handoff: 2026-11-20 Stage C tasks reconciled with completed evidence

The [task reconciliation](evidence/tasks/T228-stagec-task-reconciliation-2026-11-20.md) compared the exact T219 and T220Ã¢â‚¬â€œT230 task actions with the approved eight-candidate experiment, first [T229 freeze](evidence/tasks/T229.md), validation audit, numerical investigation and five-arm diagnostic. T228 and T229 are now checked in [tasks.md](specs/002-data-and-risk-scoring/tasks.md): their written criteria were fulfilled by the first approved run and frozen model/233,070 test predictions, without any requirement to accept model quality or evaluate test labels. T219 remains unchecked because `protocol.md` still calls an older IBM-day candidate pending/no-fit and does not reflect the later exact-hash approved/executed revision; this is factual documentation reconciliation, not a model-quality gate. T230 remains unchecked: no separate authorization or aggregate test result exists, and this Mac lacks the exact T210 accepted snapshot read by its evaluator. Baseline/HistGradientBoosting real-data comparisons and cross-family selection remain deferred under FR-023/024 even though T223/T224 implementation tasks are checked. The five-arm unweighted model (`scale_pos_weight=1`, model SHA-256 `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`) reloads with 140 trees and 32 features; its train-only vocabulary matches the first artifact. It could be reused without another fit, but has no trusted artifact manifest, formal selection/freeze decision or sealed test predictions. No new fit, test prediction, test/showcase label access, T230, activation, commit or push occurred in this reconciliation.

**One concrete next step:** prepare a read-only human review package binding the existing unweighted model hash, validation threshold/metrics, preprocessing and diagnostic lineage; seek a separate decision on whether to advance it to a new frozen artifact and future authorized prediction export. Do not treat this as a model acceptance or T230 authorization.

## Latest handoff: 2026-11-20 approved five-arm numeric diagnostic completed

The user [approved the exact diagnostic canonical SHA-256](evidence/tasks/T228-stagec-numeric-diagnostic-approval-2026-11-20.md) `22a4e6c8efe744de7d4d9b5304a8252f144ffa532037d7f0d8a5a83c66951b5b` for one train/validation-only five-arm run. Immediately before launch, read-only checks passed candidate/parent hashes, all ten current implementation hashes, both transferred manifests and all five JSONL hashes, `uv.lock`, Python 3.14.10 and the locked LightGBM/NumPy/scikit-learn versions. The current resource guard hash is distinct from the historical parent hash; the latter was not changed. Both target paths were absent. The exact approved command ran once and exited 0. [Execution evidence](evidence/tasks/T228-stagec-numeric-diagnostic-execution-2026-11-20.md) records `data/eval/ibm-day-lightgbm-numeric-diagnostic-001/status.json` as `complete`, five verified arms, full hashes, 58.761 s supervisor duration and 1,154,203,648-byte sampled peak RSS. All five native models reloaded and saved validation scores/metrics were checked. Control model and entire validation-score CSV are byte-identical to the prior selected experiment. Among these diagnostic arms, removing class weighting eliminated exact 0/1 validation probabilities and raised AP from 0.01323 to 0.21666 and F1 from 0.03747 to 0.30571, with recall changing from 0.60722 to 0.22718; this is reused validation, not independent generalization evidence. The no-average arm also removed saturation but hit the 1000-round cap; L2 and delta-step variants did not yield useful validation rankings under the existing rule. No new test predictions, test/showcase label access, T230, application activation, commit or push occurred. Existing frozen experiment outputs remain unchanged. The original T210 source remains unavailable locally; memory polling can miss short spikes.

**One concrete next step:** human review of whether to propose `scale_pos_weight=1` as the sole change in a later training protocol, with independent holdout assessment separately authorized before any application decision. No additional fit or T230 is authorized by this handoff.

## Latest handoff: 2026-11-20 five-arm numeric diagnostic prepared, review pending

The [separate preparation evidence](evidence/tasks/T228-stagec-numeric-diagnostic-preparation-2026-11-20.md) records the new train/validation-only diagnostic runner, exact five one-factor arms, per-arm retained outputs, inherited resource supervision, RED/GREEN checks and immutable prior-output hashes. The [new pending-review candidate](specs/002-data-and-risk-scoring/t228-lightgbm-numeric-diagnostic.ibm-day-60-20-20.candidate.json) has canonical SHA-256 `22a4e6c8efe744de7d4d9b5304a8252f144ffa532037d7f0d8a5a83c66951b5b` and file-byte SHA-256 `082ada367c4255d6ed59d615ba3362d5099c6443c38258cf4d18690ccc144d24`. It is distinct from the previously approved FR-021 protocol. Relevant checks: 58 passed (six LightGBM deprecation warnings), Ruff passed, `git diff --check` passed. No fit on project data, new test predictions, T230, test/showcase label access, model activation, commit or push occurred. The original T210 source snapshot is not locally available; inherited identities are hash-linked, not independently reproduced. The 0.1 s memory sampling can miss short spikes, and Windows memory monitoring sees only the direct worker.

**One concrete next step:** human review of this exact candidate and, if desired, separate approval before the following command is ever executed. Proposed command only:

```sh
PYTHONPATH=backend/src .venv/bin/python -m fraudlens.training.diagnostic_run \
  --features data/processed/t219-ibm-day-60-20-20-v1 \
  --labels data/processed/t219-ibm-day-60-20-20-labels-v1 \
  --protocol specs/002-data-and-risk-scoring/t228-lightgbm-numeric-diagnostic.ibm-day-60-20-20.candidate.json \
  --protocol-sha256 22a4e6c8efe744de7d4d9b5304a8252f144ffa532037d7f0d8a5a83c66951b5b \
  --parent-protocol specs/002-data-and-risk-scoring/t219-training-protocol.ibm-day-60-20-20.macos-preflight-schema-review.candidate.json \
  --output data/eval/ibm-day-lightgbm-numeric-diagnostic-001 \
  --root . --n-jobs 4
```

## Latest handoff: 2026-11-20 numerical diagnosis and proposed controlled study

The [separate numerical diagnosis](evidence/tasks/T228-stagec-numeric-diagnostic-2026-11-20.md) inspected only the frozen selected LightGBM model and existing train features/validation features and labels. It confirmed `boost_from_average=1`, train-only `scale_pos_weight=968.5364842454395`, no additional sample/validation weights, initial unweighted train probability **0.0010314207007674078** (raw logit **Ã¢Ë†â€™6.87578615301562**), and unregularized leaves with tiny Hessian sums that drive raw margins as high as **16,101,669.349779349** by tree 4. Train/validation numeric input checks found no NaN/inf/negative values or validation values outside train feature ranges; the amounts are large but the upstream causal contribution remains unproven. Within 14,796 probability-1.0 rows, **118 raw margins** remain distinct. Post-hoc raw-score validation AP **0.020062480640418316** and P@20 **0.55** differ from frozen probability metrics, but raw top-score ties remain large and these are **diagnostics, not official replacements**. Training uses class-weighted gradients while early stopping uses unweighted validation binary logloss; only the selected four-tree model was retained, without the original per-round history. A five-arm one-factor diagnostic design (baseline, no class weight, no average initialization, L2, leaf-output cap) is proposed **for review only**. No fit, test/showcase label access, T230, protocol/code/output change, activation, commit or push occurred. Validation has already been used for selection and diagnosis; further validation results would not independently establish generalization.

**One concrete next step:** human reviewers assess and, if desired, separately approve a hashed five-arm train/validation diagnostic protocol before any new fit.

## Latest handoff: 2026-11-20 frozen validation audit, no new fit

The separate [Stage C validation audit](evidence/tasks/T228-stagec-validation-audit-2026-11-20.md) read the completed output, selected validation scores and corresponding validation labels without changing the experiment or using test/showcase labels. It independently reproduced candidate 1's exact threshold **1.0**, TP/FP/TN/FN **286/14,510/467,669/185**, **14,796** alerts, precision **0.01932954852662882**, recall **0.6072186836518046**, F1 **0.03746643086395494**, AP **0.013226874634255597**, and P@20 **0.7**; these agree with `experiment.json` and the recorded highest-F1 selection. The frozen selected model's predictions exactly match all saved validation scores. No metric or serialization error was found, but **14,796 rows tie at score 1.0**, including all top-20 entries, so P@20 depends strongly on the protocol's transaction-ID tie rule. The native raw margins are extreme and saturate the binary sigmoid; there is no additional sigmoid or clipping in the runner. Other candidates' score files, precision/recall/thresholds, models and fit histories were not retained. Frozen model, report and sealed test-prediction hashes remain unchanged; no T230, new fit, activation, commit or push occurred. Test performance is still unmeasured.

**One concrete next step:** human reviewers assess the score saturation and top-score tie before any separate T230 decision or future protocol revision.

## Latest handoff: 2026-11-20 second approved FR-021 experiment completed

The user [approved the exact second-candidate hash](evidence/tasks/T219-stagec-second-protocol-approval-2026-11-20.md) `1ebac4f24aa198cfd1de70b96204676cb3fbd0cc07786296944c6ade0214f6be` for one attempt. Immediately before execution, the read-only verifier passed the candidate, **20 implementation files**, both transferred manifests, five JSONL file hashes, `uv.lock`, methodology and HEAD; `.venv` was Python 3.14.10 with locked LightGBM 4.7.0, scikit-learn 1.9.1 and NumPy 2.5.5. The specified output and `.incomplete` sibling were absent. The exact four-thread command ran **once** and exited 0; `data/eval/ibm-day-lightgbm-macos-preflight-schema-review-002/status.json` is `complete`, with all eight ordered LightGBM candidate results. The first failed `.incomplete` record and both earlier protocol JSON files remain unchanged.

Candidate **1** (31 leaves, learning rate 0.05, min child 200, best iteration 4) has the highest validation F1 **0.03746643086395494**, so it was selected without a ranking tie; its threshold is **1.0**, validation precision **0.01932954852662882**, recall **0.6072186836518046**, AP **0.013226874634255597**, P@20 **0.7**. All eight F1/AP/P@20 results are in [T228 execution evidence](evidence/tasks/T228-stagec-second-fit-2026-11-20.md). The runner retained precision, recall and chosen threshold only for the selected candidate; values for the other seven are unavailable without another fit. The selected native artifact was authenticated and reloaded; [T229 evidence](evidence/tasks/T229.md) freezes model SHA-256 `d978b27599f38cc22a1ce1aa525cc9e9b5fd4335412ed7dca63db9d477325914`, artifact manifest `9010faab6c2ae1ab395817e371970f223b3cf3e08e368f4066c98d68cc4cdbfd`, `experiment.json` `7dda36e76957169525ff8ca3c52a514ed04141f0e559b1fbb0c27471f1b3a81c` and sealed test predictions `cc63b5d3cfbfd4ce9a2fc13794e5e0e8c48758565128938abfc5e31fe844048f`. The sealed predictions passed structure/ID/hash checks only; **test performance is unmeasured**. Supervisor time was 29.084 s and observed process-tree peak RSS 1,161,068,544 bytes. No test/showcase label access, T230, model activation, commit or push occurred. Original source/parent manifest remain unavailable for independent reconstruction, and 0.1 s memory sampling may miss shorter spikes. Formal task checklist review remains open.

**One concrete next step:** human reviewers inspect the completed validation experiment and frozen prediction hash; T230 needs separate explicit authorization before any test-label access.

## Latest handoff: 2026-11-20 Stage C manifest-schema correction and verified no-fit preflight

Corrected the failed first attempt's runner contract: the transferred IBM-day feature manifest deliberately omits top-level `feature_version`/`feature_order`; its exact schema, parent manifest hash and file hashes are now checked, while the protocol version/order must match the code constants and every feature row's fields. The shared preparation path validates hashes, builds train-only vocabulary and train/validation matrices, aligns train/validation labels and checks frozen counts; `--preflight-only` invokes that path under the existing resource watchdog and cannot call the model grid. RED reproduced the original failure; final focused synthetic regression passed **84 tests**; Ruff and `git diff --check` passed. The final real transferred-input preflight exited 0 with train `(1169261, 32)`, validation `(482650, 32)`, 1,206/471 positives, 11.532 s supervisor time and 918,028,288-byte observed peak RSS. It hashes test feature-file bytes for integrity but parses no test feature rows or test/showcase labels. Only `preflight.json` and `status.json` were written under ignored `work/stagec-preflight-schema-002`; no estimator fit, model, experiment report or test prediction occurred. An earlier no-fit report under `...-001` was retained after its imprecise test-feature wording was corrected. The original failed `.incomplete` directory remains intact. See [remediation evidence](evidence/tasks/T228-stagec-preflight-schema-remediation-2026-11-20.md).

The [new separate FR-021 candidate](specs/002-data-and-risk-scoring/t219-training-protocol.ibm-day-60-20-20.macos-preflight-schema-review.candidate.json) has canonical SHA-256 **`1ebac4f24aa198cfd1de70b96204676cb3fbd0cc07786296944c6ade0214f6be`** and file SHA-256 `2446c611f348c1dffe8ef0e912d08051924f66454002d9dcebeb9926aac6e017`; its parent is the previous approved-first-attempt candidate, which remains unchanged. The read-only verifier passed all 20 implementation hashes, transferred manifests/files, lock and unchanged methodology; a separate standard-library canonical calculation agreed. Status is **pending human review**. The previous approval does not authorize this new hash or a second fit. Historical source/T210/T218 inputs remain unavailable here, and sampled-memory limits remain documented. No real-data fit, test/showcase label access, T230, commit or push occurred; T228Ã¢â‚¬â€œT230 remain open.

**One concrete next step:** human reviewers decide whether to approve the new exact canonical hash for the proposed second fit attempt.

## Latest handoff: 2026-11-20 approved FR-021 fit attempt stopped before fitting

The user explicitly approved the revised FR-021 candidate canonical SHA-256 `90b2aaa07590f771343e30f7843078f2dbd71d26679040cdafc33a5fbe5c67cf`, eight prepared-data LightGBM fits with four threads, and the documented 0.1 s memory-sampling limit; [approval evidence](evidence/tasks/T219-stagec-protocol-approval-2026-11-20.md) records the scope. The immediately preceding read-only verifier passed all 18 implementation hashes, both manifests, five JSONL byte hashes, `uv.lock`, lineage and methodology; `.venv` was Python 3.14.10 with locked LightGBM 4.7.0, scikit-learn 1.9.1 and NumPy 2.5.5. Both output names were absent. The exact approved command was executed **once** and exited 1 before any fit: `local_run.py:201` requires top-level `feature_version` and `feature_order`, but the transferred feature manifest omits them. The final output is absent; `data/eval/ibm-day-lightgbm-macos-resource-review-001.incomplete/status.json` records `incomplete`, 1.121 s and observed prefit RSS 150,044,672 bytes. No model, validation metrics, experiment report or sealed test predictions were produced. No retry, test/showcase label access, T230, model activation, commit or push occurred; T228Ã¢â‚¬â€œT230 remain open. See [T228 attempt](evidence/tasks/T228-stagec-approved-fit-attempt-2026-11-20.md) and [T229 status](evidence/tasks/T229.md). Older handoffs below describe earlier states.

**One concrete next step:** correct the runner's manifest-schema expectation against the frozen input contract, bind the changed code in a new protocol candidate and obtain approval of its new canonical hash before another research-data fit.

## Latest handoff: 2026-11-20 revised FR-021 Mac resource candidate

Reviewed the Stage C technical diff against HEAD `aa1accac0ff90f2eb370618be15f145b3cc6bf2b`. The eight LightGBM settings/order, seed, train-only weighting and preprocessing, validation early stopping/selection, split and label boundary remain unchanged. A material incomplete-output issue was found and corrected: the supervised worker now writes to a sibling `.incomplete` directory, and the requested output path appears only after zero exit, final resource/report checks and atomic publication. RED failed for the prior partial-output and non-staged behavior; controlled GREEN checks and one small synthetic LightGBM subprocess/artifact roundtrip passed. The [new candidate](specs/002-data-and-risk-scoring/t219-training-protocol.ibm-day-60-20-20.macos-resource-review.candidate.json) has canonical SHA-256 `90b2aaa07590f771343e30f7843078f2dbd71d26679040cdafc33a5fbe5c67cf` and file SHA-256 `fcdd833474f6fdf47b1bbbabfd003e2f9081e99c3506f229977d35f9a83085f7`; the original candidate is unchanged. The read-only verifier rehashed both transferred manifests, five JSONL files, all 18 implementation files and the lock, and passed the existing protocol verifier. Final relevant regression: 77 passed; Ruff and `git diff --check` passed. See [review evidence](evidence/tasks/T219-stagec-macos-resource-review-2026-11-20.md). Historical source/T210/T218 inputs are absent here, and 0.1 s sampling is not a hard instantaneous descendant-memory cap. No research-data fit, test/showcase label access, T230, approval, commit or push occurred; T228Ã¢â‚¬â€œT230 remain open.

**One concrete next step:** human reviewers decide whether to approve the exact new canonical digest and its residual memory-monitoring limitation before the prepared training command is run.

## Latest handoff: 2026-11-20 Stage C Mac technical remediation

Exact Python 3.14.10 is installed only under ignored `work/python-3.14.10/` and the project's `.venv` now runs it with all 47 locked packages; `uv.lock` is unchanged. uv 0.12.15 lacked a 3.14.10 Apple Silicon download entry, while the official standalone build existed; sandbox DNS was a separate install failure resolved for the locked sync. The local runner now supervises a subprocess, checks 20 GiB initial disk and the 10 GiB reserve, polls process-tree RSS, enforces 8 GiB observed memory and 3,600 s per fit / 28,800 s phase / 54,000 s all-fit timers, kills an active worker on breach, and records `incomplete` or `complete` status. macOS `ru_maxrss` is read in bytes. Polling cannot hard-cap very brief descendant-process spikes, and Windows descendant memory is not covered; see [technical evidence](evidence/tasks/T228-stagec-mac-resource-remediation-2026-11-20.md). RED failed at the missing guard module; final synthetic no-fit regression passed 75 tests, Ruff and `git diff --check` passed, and artifact byte writer/reader checks passed on 3.14.10. The unchanged candidate JSON still hashes the old runner and candidate code and does not bind the new guard. No fit, test/showcase label access, T230, protocol approval, commit or push occurred. T228Ã¢â‚¬â€œT230 remain open.

**One concrete next step:** prepare a new FR-021 protocol candidate with hashes for the modified runner/candidate loop and new guard, plus the residual memory-monitoring limitation, then submit its exact canonical digest for human review before any fit.

## Latest handoff: 2026-11-20 Stage C colleague Mac receipt

The receiving colleague's new Desktop checkout is `<STAGEC_CHECKOUT>` on `feature/002-clean-start` at remote HEAD `aa1accac0ff90f2eb370618be15f145b3cc6bf2b`. The transferred ZIP, two prepared manifests, five JSONL files, candidate canonical hash and 16 implementation-file hashes passed independent checks; copied prepared files remain Git-ignored. The locked install succeeded after adding macOS `libomp`; 43 synthetic no-fit tests, CLI help and Ruff passed. Runtime Python is 3.14.7 because the project pins only major/minor and uv cannot download 3.14.10 on this host; the artifact writer requires exactly 3.14.10. The macOS runner does not measure peak working set or enforce the declared fit resource ceilings. The original T210 snapshot and historical local reports are absent, so candidate regeneration/reproduction is unavailable from this transfer. The [receiving-side evidence](evidence/tasks/T228-stagec-mac-receipt-2026-11-20.md) records exact checks and limitations. No fit, test/showcase label access, T230 evaluation, protocol approval, commit or push occurred. T228Ã¢â‚¬â€œT230 remain open.

**One concrete next step:** resolve the Python 3.14.10 runtime mismatch and macOS fit-resource enforcement for human review before seeking explicit approval of the candidate FR-021 hash and any fit.


## Latest handoff: 2026-11-20 colleague bundle publication

The generated T228 transfer ZIP remains local and Git-ignored; its SHA-256 file, macOS guide, task evidence, prompt record, ignore rule and evidence index were committed as `b7693f6` and pushed to `origin/feature/002-clean-start` (remote advanced from `42adea7`). The [transfer evidence](evidence/tasks/T228-transfer.md) records who requested, implemented and checked the bundle. No model fit, test evaluation or second-person Mac reproduction occurred. The exact FR-021 candidate protocol hash is still awaiting explicit approval before fitting.

**One concrete next step:** send the local ZIP and checksum through the team's approved transfer channel, then record the protocol approval before the colleague runs the fit.

## Latest handoff: 2026-11-20 T228 colleague bundle

Created local, ignored `T228-colleague-transfer-2026-11-20.zip` with tracked repository files, the feature and train/validation label inputs, T219 evidence, protocol candidate, runbook and macOS colleague guide. Created matching [SHA-256 file](T228-colleague-transfer-2026-11-20.zip.sha256). Archive CRC validation passed, duplicate archive paths were removed, and both expected prepared manifests are present. It excludes raw CSV, test-label data, showcase data and model/evaluation outputs. An initial broad filename exclusion check matched one historical showcase-decision prompt, which is documentation only; inspection confirmed no showcase dataset or test-label files are bundled. The FR-021 protocol candidate remains unapproved; archive receipt does not authorize fitting. No model training or test evaluation occurred. [Transfer evidence](evidence/tasks/T228-transfer.md) records contributions and checks; [evidence index](evidence/README.md) links it.

**One concrete next step:** transfer the archive only through the team's approved channel; record approval of the exact protocol hash before the colleague runs the fit command.

## Latest handoff: 2026-11-20 colleague training guide

Added [T228-colleague-macos-guide.md](evidence/tasks/T228-colleague-macos-guide.md) with step-by-step macOS setup, required data transfer and digest checks, locked environment setup, no-fit checks, gated LightGBM command, expected outputs, model scope and later comparison decisions. It explicitly distinguishes macOS from iOS and records that the FR-021 hash `f34c51bcaeec63072a29eceae987b85ff3e8d88ac106fe51e9fc16355d5b3f5f` remains unapproved, so fitting must wait for written protocol approval. Prepared files are ignored and absent from a clone; the colleague must obtain them and verify manifests through the approved transfer process. Mac/Apple Silicon installation and fit compatibility are not yet verified. No training or tests were run for this documentation-only change.

**One concrete next step:** obtain explicit approval for the candidate protocol hash, then have the colleague confirm Mac `uv sync --locked` succeeds and verify the transferred manifests before any fit.

## Latest handoff: 2026-11-20 IBM split / T219 / T228 implementation

The user asked to align the AML split with IBM Multi-GNN's complete-day 60/20/20 method, retire fixed positive-count/prevalence-ratio gates, update FR-021/027 and prepare a locally runnable LightGBM workflow without training. The old T218 3m development/showcase boundary and 70/15/15 partitions are preserved as history; research v2 applies to the 1,884,981 scoreable development rows only. Warm-up remains context and showcase remains excluded/sealed. Complete UTC days yield train/validation/test 1,169,261 / 482,650 / 233,070 (62.03% / 25.61% / 12.36%), cutoffs Sep 4 / Sep 5 / development end 2022-09-06 11:12 UTC. Counts are train 1,206 positive / 1,168,055 negative; validation 471 / 482,179; test 218 / 232,852. Test counts came from the existing T218 daily aggregate; no test record labels were read.

Research feature manifest SHA-256 `63873b79a1ff875c5702a62c40c7a9cb3faef6bb7e0bb658739abac35274c05f`; restricted train/validation labels manifest SHA-256 `5aee2e1d5f4f2ca7329fcc7b5b1ca0c808c4e8e39e84559e76a0d3e1a6add12c`. Versioned FR-021 candidate [t219-training-protocol.ibm-60-20-20.candidate.json](specs/002-data-and-risk-scoring/t219-training-protocol.ibm-60-20-20.candidate.json) canonical SHA-256 `f34c51bcaeec63072a29eceae987b85ff3e8d88ac106fe51e9fc16355d5b3f5f`; its file SHA-256 is `4793819cc7df65ea37df90659149d63de6352ca5a70b23cbb50a192e62f300bf`. It remains a candidate, not approved/frozen.

A configurable local LightGBM runner and explicitly gated final-test evaluator exist. No model fit or test-label access occurred. Latest focused suite: 137 passed, 1 Windows symlink-permission skip; Ruff passed after an import-only correction; both CLIs' `--help` succeeded. Review [T219](evidence/tasks/T219.md), [T228](evidence/tasks/T228.md), the [local runbook](evidence/tasks/T228-local-runbook.md), and [team handoff](TEAM_TRAINING_HANDOFF.md). Upstream release/acquisition/timezone metadata remain unknown; the 60/20/20 shares are constrained by the five available development dates.

**One concrete next step:** Review the v2 candidate and verify its canonical SHA-256. After the team decides to use that protocol, run the recorded local training command yourself; do not open test labels until the test-score file is frozen and the separate evaluator is explicitly authorized.


## Latest handoff: 2026-11-20 T203/T210/T219 continuation

T203 permits local preparation for the exact source SHA-256 `b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040`; the later team-confirmed decision separately permits fitting that exact copy despite unknown upstream revision/acquisition date. T210 is complete for this content-addressed local copy under that exception: canonical snapshot, data card, quality report, full chronological label-free feature files and restricted train/validation-only labels are published under ignored `data/processed/`. Feature manifest SHA-256: `5ca1660eb582b68b27f58241b115eea5d69d3feb77f78f9fe46c12611b4f517a`; restricted label manifest SHA-256: `3f1e8b49387457f4d1701060272ef23df81237aab552d43ed2bcd34e0ed8e54b`. Counts and resources are in [T210 evidence](evidence/tasks/T210.md). No test/showcase record label was parsed or published. The historical T210 manifest still has `provenance_complete=false` and `temporal_partitioning_complete=false`; later evidence is recorded in separate manifests, and exact upstream source revision/date/terms remain unknown.

The full [FR-021 candidate](specs/002-data-and-risk-scoring/t219-training-protocol.candidate.json) structurally verified against independently rehashed inputs. Canonical JSON SHA-256 is `1f89a09ca8ccc4b8fb75cd38003c92d966e931ff6fac69a6304597884dc23c54`. Explicit human approval of that exact hash is **pending**; builder rehearsal is not approval. A gated T228 runner is also absent. No model fit, validation experiment, development-test label access or showcase record-label read occurred. The first label attempt stopped safely on a string-vs-number token mismatch; the corrected publisher passed, with 73 focused no-fit tests, Ruff and `git diff --check` passing. See [T219 evidence](evidence/tasks/T219.md) and [team handoff](TEAM_TRAINING_HANDOFF.md). Older status sections below are historical.

Updated 2026-11-20 Europe/Budapest. Branch `feature/002-clean-start`. Historical T209Ã¢â‚¬â€œT210 source, benchmark and ingestion changes were committed locally as `27902a1`; the commit receipt is [recorded](evidence/tasks/session-commits-2026-11-19.md). No push was requested or performed for that unit.

**T218/T219 retry handoff (2026-11-19):** The one-time T218 aggregate audit was not rerun; its recorded showcase tolerance failure is unchanged. A full-size 5m-row synthetic sort/ID-hash benchmark passed in 14.659 seconds at 43,048,960-byte peak working set. The verified local 5,078,345-row label-free pass passed in 33.111 seconds at 44,785,664-byte peak, with all frozen counts reconciled. Five scoreable partition-ID hashes and the ignored report SHA-256 are pinned in [protocol](specs/002-data-and-risk-scoring/protocol.md#t219-fr-021-prefit-identity-and-field-freeze-partial-fitting-stopped); exact commands/results are in [T219 evidence](evidence/tasks/T219.md). Full backend suite passed, 432 tests with one known Starlette/httpx warning; Ruff and `git diff --check` passed. The later decision and its checked binding are described below. No push requested.

**T218 decision update (2026-11-19):** The user directed that the exact frozen chronological split be retained and the showcase prevalence cap removed for local demo preparation. The [protocol decision](specs/002-data-and-risk-scoring/protocol.md#t218-post-audit-human-decision-keep-split-showcase-ratio-diagnostic) and [T218 evidence](evidence/tasks/T218.md) preserve the original failed audit and 1.41661Ãƒâ€” showcase ratio. Train/validation/test prevalence checks and all Ã¢â€°Â¥20-positive checks remain; no label-based boundary change or showcase model selection is authorized. This is a post-audit exception, so showcase must not be reported as an unbiased performance holdout. The decision was first recorded as documentation only; the checked code binding was added in the T219 continuation above.

**T219 exception-gate continuation (2026-11-19):** The verifier now checks the original T218 aggregate report and committed human decision record against exact source, boundary, audit and decision hashes; it preserves the original `audit_passed=false` and permits only the showcase-only diagnostic exception when other partition checks pass. It also requires independently observed source, boundary, snapshot-manifest, accepted-output, partition-ID-report and audit-report digests and rejects missing/empty fields. A read-only check against the actual ignored aggregate report and committed decision record succeeded; synthetic mismatch cases passed. See [T219 evidence](evidence/tasks/T219.md). The user expressly chose **Ã¢â‚¬Å“Keep model choices pendingÃ¢â‚¬Â** for T221. Thus T219 stays unchecked: no final full-protocol hash, reviewed feature/training resource ceilings or fitting-level provenance resolution. **Next step:** when the user chooses T221 model parameters, freeze those values and resource limits, then hash/verify the complete protocol; keep fitting stopped meanwhile. Full backend suite: 452 passed, one known Starlette/httpx warning; Ruff and `git diff --check` passed. No push requested.

## Current state

**T228 input clarification and partial publisher (2026-11-20):** The user confirmed team approval to fit the exact local CSV copy SHA-256 `b19d39f5Ã¢â‚¬Â¦` despite unknown upstream revision/date. The [verbatim decision](prompts/development/002-T228-input-clarification.md) and [protocol section](specs/002-data-and-risk-scoring/protocol.md#t228-approval-scope-clarification) record this later, narrow exception; the prefit verifier requires its exact source, snapshot and decision-record hash. The historical T210 `provenance_complete=false` remains unchanged. The T210 accepted JSONL has source rows with a label field, but no published chronological `hi-small-temporal-v1` feature/partition files or separate train/validation label boundary. [training_input.py](backend/src/fraudlens/data/training_input.py) strips the canonical label before parsing, sorts non-label rows, computes features and checks frozen counts/ID hashes before atomic publication, capped by default at 10,000 rows. The focused no-fit RED/GREEN run ended **102 passed**, and Ruff passed. No real feature publication or model fit occurred. The complete FR-021 protocol/hash, full-source capacity and guarded runner remain open. [T228 evidence](evidence/tasks/T228.md) records details.

**Team training handoff (2026-11-20):** [TEAM_TRAINING_HANDOFF.md](TEAM_TRAINING_HANDOFF.md) gives the teammate the exact branch/data transfer status, safe locked setup and checks, T228 prerequisites, model protocol, local/Codex workflow and stop conditions. It does not claim a runnable full-data training command or a completed fit. T228 remains open; the last observed no-fit readiness check and blockers remain in [T228 evidence](evidence/tasks/T228.md).

**T228 readiness review (2026-11-20):** The user asked to check the training path and provide local instructions. [T228 evidence](evidence/tasks/T228.md) and [local handout](evidence/tasks/T228-local-runbook.md) record the observed stops: T210's `provenance_complete=false` and `temporal_partitioning_complete=false`, no full approved FR-021 protocol digest, no verified full-source feature/partition output, and no gated full-source runner. T203 still authorizes canonical preparation only. No fit, validation comparison, test/showcase record-label read or `data/eval/` output occurred. No-fit focused checks: 114 passed, 1 Windows symlink skip; the T219 decision check passed after setting `PYTHONPATH=backend/src`. T228 stays open.

**T227 artifact integrity (2026-11-20):** [artifacts.py](backend/src/fraudlens/scoring/artifacts.py) writes native model bytes with a versioned JSON manifest and verifies independently trusted manifest SHA-256, source/protocol identities, ordered features and preprocessing vocabularies, locked runtime versions, local path confinement, and model hash before returning bytes. It performs no native or pickle deserialization. The scorer module became a package while retaining its fixture API. Synthetic no-fit checks: 113 passed, 1 Windows symlink-permission skip; Ruff passed. [T227 evidence](evidence/tasks/T227.md) records details. No model was trained or loaded. Full backend regression remains unrun under the user's no-training instruction; FR-021 approval/provenance still block fitting.

**T226 validation evaluation GREEN (2026-11-20):** [evaluation.py](backend/src/fraudlens/training/evaluation.py) implements fixed-score positive-class F1 threshold selection, AP/ROC AUC/Brier/confusion/top-k metrics, current LightGBM-only ranking and uncapped UTC daily alert counts. T225's 25 cases are GREEN; a NumPy-array regression first failed at an ambiguous truth check and then passed after correction. The 43-case focused evaluation/boundary/candidate run passed without fitting models; Ruff passed. [T226 evidence](evidence/tasks/T226.md) records exact commands and limitations. Full backend regression was not run because existing baseline tests fit estimators under the user's no-training instruction. No real-source fit or sealed test/showcase label read occurred.

**T225 validation evaluation RED tests (2026-11-20):** [test_evaluation.py](backend/tests/unit/test_evaluation.py) defines 25 fixed-score cases for positive-class F1 threshold selection, AP and top-k denominators, LightGBM ranking ties, daily alert counts and invalid scores/inputs. All 25 failed at the intended missing `fraudlens.training.evaluation` module; Ruff passed. [T225 evidence](evidence/tasks/T225.md) records the exact commands and limits. No model fit or real data evaluation occurred. T226 is the GREEN implementation step.

**T224 candidate code and deferred training (2026-11-20):** The eight frozen LightGBM and five HistGradientBoosting configurations are implemented in [candidates.py](backend/src/fraudlens/training/candidates.py). A [cross-family selection rule](specs/002-data-and-risk-scoring/t224-cross-family-selection.json) was frozen before comparison results; it is inactive during the current LightGBM-only selection phase and needs a later reviewed activation decision. The user instructed that no model be trained until the remaining code is ready and they run the training files themselves. [T224 evidence](evidence/tasks/T224.md) records RED, mocked no-fit checks, the interrupted pre-steering test, lint and remaining limitations. No completed run after that instruction fitted an estimator. Full backend regression was not run because existing tests fit synthetic baselines. FR-021/provenance, full-scale feature publication and resource preflight still block real training.

**T223 synthetic preparation and baselines (2026-11-20):** The latest user instruction assigned train-only preparation and three baselines to T223, ahead of LightGBM implementation. [Training boundaries](backend/src/fraudlens/training/boundaries.py) now fit categorical vocabularies on train rows only, convert the frozen features to a one-hot model matrix, read train/validation labels only, and expose sealed test/showcase views. [Baselines](backend/src/fraudlens/training/baselines.py) implement the train-prevalence constant, depth-5/min-leaf-500 weighted tree, and weighted L2 logistic with train-fit numeric scaling. T220's ten cases and new baseline cases passed on synthetic fixtures; full regression and final lint details are in [T223 evidence](evidence/tasks/T223.md). The task/spec/plan sequence was amended; frozen LightGBM choices and current-phase selection remain. No real-source fit or record-level holdout label access occurred. The FR-021 full protocol hash, fitting-level provenance, full-source feature capacity and trusted loader remain pending.

**T222 compatibility and artifact decision (2026-11-20):** A separate pinned `ml` group now locks scikit-learn 1.9.1 and LightGBM 4.7.0 for Python 3.14.10. The [synthetic compatibility runner](evidence/tasks/T222-compat.py) passed scikit-learn baseline imports/fits and a native LightGBM text save/load prediction roundtrip. The backend suite excluding the ten intentional T220 RED cases passed 452 tests with one known warning; Ruff passed. The first LightGBM artifact format is native text plus a versioned JSON manifest, with trusted local path, hash, feature and runtime checks required before loading. [T222 evidence](evidence/tasks/T222.md) records exact versions, commands, source links, network-sandbox retry and limits. No real-source model fit or label access occurred. Its originally stated T223 LightGBM sequence was superseded by the user's later T223 baseline instruction; the complete FR-021 protocol/provenance gates still stop fitting.

**T221 model-choice decision (2026-11-20):** The user reported team approval to add LightGBM while retaining the existing three baselines and five HistGradientBoosting candidates, then directed focus on LightGBM now. The [amended model-choice JSON](specs/002-data-and-risk-scoring/t221-model-choices.json) ranks only the eight LightGBM candidates in the current phase and has canonical SHA-256 `3ee00698879c428a6a4ca46bff6564da6e68c48363daf0ba9b5dba4da3b59f5e`; [T221 evidence](evidence/tasks/T221.md) records both decisions and the superseded initial digest. T221 current-phase choices are frozen. The complete FR-021 protocol hash remains unapproved; T203 permits local canonical preparation only and the T219 provenance gate remains closed. Full-source feature capacity and hardware preflight remain pending. No real model fit or label read occurred.

**T220 RED tests (2026-11-20):** Ten synthetic training-boundary cases were added in [test_training_boundaries.py](backend/tests/unit/test_training_boundaries.py). All ten fail at the intended missing `fraudlens.training.boundaries` module; Ruff and `git diff --check` passed. [T220 evidence](evidence/tasks/T220.md) records the commands and limits. T220 is complete as a RED test task; no training preparation implementation, real labels or model fit occurred. GREEN remains pending the later implementation unit. T221 approval/provenance blockers still apply.

**T221 Phase 1 evidence update (2026-11-20):** The proposal and approved-protocol-hash clarification are recorded in [T221 evidence](evidence/tasks/T221.md) and indexed in [evidence/README.md](evidence/README.md); original request preserved in [development prompt](prompts/development/002-T221-model-training.md). Backend suite: 452 passed with one known warning; Ruff and `git diff --check` passed. No fitting/evaluation. T221 remains partial: provenance/T203 restriction and FR-023/024 reconciliation block approval/fitting. A canonical approved training JSON/hash does not yet exist.

**T221 Phase 1 proposal (2026-11-20):** Drafted a LightGBM training proposal in [protocol](specs/002-data-and-risk-scoring/protocol.md#t221-proposed-training-choices--pending-human-approval), preserving the frozen feature contract, partitions, showcase restrictions, audit records and hashes. Updated the generic T219 prefit verifier to treat its protocol digest parameter as the externally human-approved canonical hash; it recomputes canonical JSON SHA-256 and rejects any mismatch. Committed as `9901bc7` and pushed to `origin/feature/002-clean-start`. The complete backend suite passed: 452 tests, with one known Starlette/httpx deprecation warning. Ruff passed. `git diff --check` passed. No fitting, label access, test evaluation, or third-party reference execution occurred. The first pytest attempt hit restricted global-temp access; the workspace-local rerun passed. This remains a proposal, not an approved or hash-frozen training protocol; provenance and the FR-023/024 scope conflict remain blockers.

Feature 001 foundation remains complete for its local synthetic demo. Its peer setup, human review and historical checks are recorded in [peer reproduction](evidence/tasks/peer-reproduction.md), [human review](evidence/tasks/human-review.md), [phase 06 handoff](evidence/tasks/phase-06-handoff.md) and [foundation validation](evidence/tasks/foundation-validation.md). No new foundation tests were run in this continuation.

Feature 002 specification was committed as `df4dabf`. T201Ã¢â‚¬â€œT208 implementation and synthetic checks were committed as `3d2991e` and pushed to `origin/feature/002-clean-start`; the local publication receipt is [recorded](evidence/tasks/session-publication-2026-11-18.md). Those tasks provide the source parser, validator, resumable canonical pipeline and snapshot verifier. Their individual evidence is under `evidence/tasks/T201.md` through `T208.md`.

**T209 is complete.** Four synthetic wide/hot-account probes, including 5,078,345 rows, passed with verified count-only manifests. The full-size run took 331.236 seconds, peaked at 83,034,112 bytes working set and used 6,120,299,645 bytes for stage plus snapshot. The [protocol](specs/002-data-and-risk-scoring/protocol.md) freezes 10,000-row chunks/checkpoints, a 512 MiB working-set ceiling, a 10 GiB disk reserve, at least 20 GiB initial free space, and a 15-minute synthetic canonical-run ceiling. See [T209 evidence](evidence/tasks/T209.md) and [benchmark runner](evidence/tasks/T209-benchmark.py).

**T203 is closed for one local copy under an explicit user-directed exception.** The selected ignored `data/raw/HI-Small_Trans.csv` is pinned by SHA-256 `b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040` and size 475,664,283 bytes. Its exact 11-column header, duplicate `Account` positions and non-label lexical forms were checked without inspecting label values. IBM states CDLA-Sharing-1.0 for the data. The upstream Kaggle revision, download date, Kaggle listing terms, publisher-declared dtypes and timezone remain unknown; the protocol states a conditional project UTC convention. The exception permits local canonical preparation of these exact bytes and does not establish redistribution rights or model efficacy. See [T203 evidence](evidence/tasks/T203.md), [data card](data/README.md) and the [protocol decision](specs/002-data-and-risk-scoring/protocol.md#t203-local-copy-decision-and-t210-scope).

**T210 canonical ingestion ran, but the checklist remains open.** The ignored [snapshot manifest](data/processed/t210-hi-small-b19d39f5/manifest.json) and [quality report](data/processed/t210-hi-small-b19d39f5-quality.json) record 5,078,345 source/accepted rows, zero rejected rows, zero missing non-label values, 508 verified checkpoints, output hashes, source-text ranges and bounded category counts. The run took 903.834 seconds, exceeding the prior 900-second ceiling by 3.834 seconds. The breach remains recorded; after review, the protocol sets a 20-minute ceiling for repeats of this exact integrated source/quality run on this workstation. The highest sampled working set was 84,594,688 bytes, and disk remained above reserve. The completed snapshot passed marker/manifest/file-hash verification. Upstream release, warm-up and scoreable counts, temporal partitions and restricted label audit remain incomplete or deferred; no model or label evaluation was run. See [T210 evidence](evidence/tasks/T210.md) and [ingestion runner](evidence/tasks/T210-ingest.py).

All raw and generated data paths remain Git-ignored; no real data or row-level labels should be committed. T210's missing temporal and label-audit fields belong to the later authorized tasks. Human review and second-person reproduction remain pending. The T209 runner and T210 runner passed Ruff; `git diff --check` passed. The actual T210 pipeline and snapshot verifier completed. No new application test suite was run for T203/T209/T210 documentation and operational ingestion.

**T211 is complete as a synthetic RED test task.** Twelve cases in [test_temporal_features.py](backend/tests/unit/test_temporal_features.py) cover UTC equivalence, strict prior-only/tied events, the exact 24-hour edge, separate currency sums, bank-qualified identity, warm-up eligibility, Decimal exactness and missing required inputs. The focused pytest run collected 12 tests and all failed at the expected missing T213 feature-module boundary; Ruff passed after an import-order correction. No GREEN claim or real-source temporal pass has been made. See [T211 evidence](evidence/tasks/T211.md).

**T212 is complete as a protocol decision.** Available publisher material still does not assign a source timezone; the project UTC convention remains explicitly conditional for the pinned local copy. The [protocol](specs/002-data-and-risk-scoring/protocol.md#t212-frozen-temporal-feature-contract-2026-11-19) freezes `hi-small-temporal-v1`: eight strict-prior historical fields, three current fields, exact Decimal sums, missing-value rejection and train-only categorical vocabularies with reserved unknown buckets. A non-label scan of all 5,078,345 raw rows observed at most 13 integer/6 fractional digits in each amount column. See [T212 evidence](evidence/tasks/T212.md). No feature implementation, real-source temporal pass, model experiment or label audit ran for T212.

**T213 is complete for the synthetic temporal kernel.** [features.py](backend/src/fraudlens/data/features.py) normalizes UTC, orders by instant/source row, expires events older than 24 hours, computes entire timestamp groups before adding peers, and emits the frozen eleven label-free fields plus warm-up eligibility. T211's exact-lower-edge and warm-up expectations were corrected to match `[tÃ¢Ë†â€™24h,t)`; the focused 12 tests, expanded 64-case Stage A/temporal regression, and full 374-test backend suite passed. Ruff passed. The full suite reported one installed-test-client deprecation warning. The in-memory sort helper is for finite synthetic batches; the ordered iterator needs a separately measured external sort and publication workflow for real-scale data. No T210 temporal counts, partitions, model fit or label audit were produced. See [T213 evidence](evidence/tasks/T213.md).

**T214 is complete as synthetic RED tests.** Six cases in [test_partitions.py](backend/tests/unit/test_partitions.py) specify half-open warm-up, offset-equivalent timestamp groups, nearest development/showcase source-count boundary, 70/15/15 scoreable-development whole-group boundaries, earlier exact-distance ties, label independence and impossible nonempty-split rejection. The focused run collected six tests and all failed at the expected missing T215 partition module; Ruff passed. No real data or model check ran. See [T214 evidence](evidence/tasks/T214.md).

**T215 is complete for synthetic chronological partition planning.** [partitions.py](backend/src/fraudlens/data/partitions.py) implements half-open warm-up, source-count development/showcase and scoreable-development train/validation/test boundaries at whole UTC timestamp groups, earlier ties and nonempty splits. T214's six tests and the 380-test backend suite passed; Ruff passed. The finite-batch helper materializes rows and IDs, so real-scale sorting, bounded publication and T210 temporal counts remain pending. See [T215 evidence](evidence/tasks/T215.md).

**T216 is complete as synthetic RED tests.** Eleven cases in [test_label_access.py](backend/tests/unit/test_label_access.py) cover permitted aggregate shapes, refused record-level and showcase subrange requests, purpose/filter restrictions and allowed/denied audit logging. All eleven fail at the intended missing T217 module boundary; Ruff passes. No label access, real-data audit or model evaluation ran. See [T216 evidence](evidence/tasks/T216.md).

**T217 is complete for the synthetic restricted audit interface.** [label_access.py](backend/src/fraudlens/training/label_access.py) permits only fixed pretraining aggregate shapes and logs allowed, denied and error requests with UTC time and purpose. It denies filtered/record-level access before label reads and enforces one showcase-wide total per shared log. Sixteen focused cases and the 396-test backend suite passed; Ruff passed. The log is append-only by application behavior, not tamper-evident or cross-process serialized. No real labels were read; the actual class audit, prevalence tolerance check and partition hashes remain T218/T219. See [T217 evidence](evidence/tasks/T217.md).

**T218 is complete as a stopped aggregate audit.** The verified T210 snapshot's 5,078,345 accepted rows were grouped by timestamp without parsing labels, and the count-only boundary SHA-256 `b1300cad3b94bb9c2325a221c2352ca327dc2c6cf0cd1268d0bdb39a0928a728` was committed as `292e9d0` before label access. Warm-up is 1,114,921; development is 2,999,902 source rows. The one permitted aggregate audit then found 1,895 positives/1,884,981 scoreable development rows and showcase 2,960/2,078,443, or 1.41661Ãƒâ€” development prevalence. Train/validation/test and minimum-20 checks passed, but showcase exceeded the frozen inclusive 1.25Ãƒâ€” bound. The runner exited 1 with the declared FR-018 stop; training/model publication require a human decision. The ignored report/log and exact results are in [T218 evidence](evidence/tasks/T218.md), with status in the [protocol](specs/002-data-and-risk-scoring/protocol.md#t218-count-only-boundary-freeze-before-restricted-label-audit). No boundary or tolerance was changed and no model evaluation ran.

## Historical next step, superseded by later exact-hash approvals and completed runs

The earlier instruction to review candidate SHA-256 `f34c51bcaeec63072a29eceae987b85ff3e8d88ac106fe51e9fc16355d5b3f5f` preceded the approved revised protocol and completed Stage C experiments. Use the latest handoff above for current work. Test labels remain closed until a matching prediction freeze and separate explicit evaluation authorization.


## Main handoff before Capstone MVP integration

## Latest recovery - 2026-11-13

The user's pull of feature 002 into main started a merge with `0f5ad9a` and
conflicted in this file. Verification found **566 passed / 6 failed** on Windows;
the same CRLF/LF test-helper issue remains. Ran `git merge --abort` successfully.
Main is still `b9650a1`; the new feature commit remains available on
`origin/002-data-and-risk-scoring`. No push, completed feature 002 merge or code
fix occurred. Only this handoff and the recovery evidence were subsequently
edited, left uncommitted.
See [actual recovery checks](evidence/tasks/main-pull-recovery-2026-11-13.md).
Next step remains fixing and verifying the hash expectation on the feature
branch before another merge review. Use `git fetch origin` to obtain updates
without merging a feature branch into whichever branch is currently active.

## Current handoff - main merge review, 2026-11-13

Main incorporates verified `origin/initialization` at `f37e67a`, preserving its
history. Feature 001 is accepted in its synthetic fixture scope. Fresh checks:
310 backend tests, 151 frontend tests, Ruff, TypeScript typecheck and build passed.
The prepared main runtime is identical to the isolated tested candidate.
See [merge review and limitations](evidence/tasks/main-merge-review-2026-11-13.md).
No push was performed. Use `git log -1` for the resulting local merge commit.

Feature 002 specification/planning documents are present on main; its importer
implementation is NOT merged. `origin/002-data-and-risk-scoring` was `5530608`:
459 backend tests passed, six failed on Windows because a test helper compares a
raw CRLF mapping hash against the approved LF-normalized hash. The prior macOS
success and full IBM import are historical branch evidence, not fresh Windows
verification. Remaining feature 002 implementation is still incomplete.

**One concrete next step:** on the feature 002 branch, correct the helper's
expected-hash calculation to match the approved normalization policy, cover
LF/CRLF explicitly, and rerun backend/regression checks before another merge
review. Read that branch's current tasks and evidence before changing it. Do not
restart feature 002 from the older planning snapshot on main.

Important: the local branch named `initialization` already points to `5530608`,
unlike `origin/initialization` at `f37e67a`. This review deliberately selected the
remote snapshot by exact commit. Local branch pointers and collaborators' work
were preserved. Do not blindly merge the local initialization branch into main.

## Historical pre-merge handoff (preserved below)

Updated 2026-11-12 Europe/Belgrade. Branch initialization; HEAD at specification start: 33bcf62.

## Current state
Feature 001-project-foundation completed/accepted in its local synthetic-demo scope:
T001-T028 checked. Vedran Mitic confirms joint setup verification and human
code/contracts/evidence review by all team members. No individual signatures or
separate-machine installations claimed. Historical pending entries superseded.
- Peer results: 310 backend passed (exit 0), 151 frontend passed, Ruff,
  typecheck/build, health/UI/retry and 404/422 results recorded.
- Project Python 3.14.3; system py 3.14.7; Node 24.20.0; npm 11.19.0; uv 0.10.9.
- Prior temp permission errors resolved through unique workspace temp/cache paths.
- Known Starlette/httpx warning remains, no outstanding failure reported.
- Evidence: evidence/tasks/peer-reproduction.md, human-review.md,
  phase-06-handoff.md and foundation-validation.md. Browser evidence remains the
  historical T019 run; no new browser/test run during acceptance recording.

Feature **002-data-and-risk-scoring is revised after adversarial review, not implemented**:
- [Specification](specs/002-data-and-risk-scoring/spec.md): import/provenance, historical
  features and rules, bounded ML comparison, local explanations and dataset-backed case review.
- [Quality checklist](specs/002-data-and-risk-scoring/checklists/requirements.md): agent
  document review recorded; human, Phase 2, technical-plan and implementation gates
  remain open. No unresolved clarification markers.
- [Specification evidence](evidence/tasks/feature-002-specification.md) and
  [original request](prompts/development/002-data-and-risk-scoring-specification.md).
- [Technical plan](specs/002-data-and-risk-scoring/plan.md),
  [research decisions](specs/002-data-and-risk-scoring/research.md),
  [data model](specs/002-data-and-risk-scoring/data-model.md),
  [v2 contracts](specs/002-data-and-risk-scoring/contracts/api.md),
  [quickstart](specs/002-data-and-risk-scoring/quickstart.md) and
  [Codex prompts](prompts/development/002-implementation-prompts.md) are drafted.
  tasks.md, source audit, affected-consumer contract review, implementation and
  actual Feature 002 verification remain pending.
- [Adversarial review transcript](prompts/development/002-review.md) is reflected in the
  revised specification: label-independent event history, meaningful rule baseline,
  temporal/threshold/evaluation safeguards, import/run completion, contract migration,
  acceptance scenarios and a proposed contributor code/task handoff. See
  [revision evidence](evidence/tasks/feature-002-specification.md).
- Authoritative Phase 2 assignment requirements remain unavailable; the checklist
  is not that source and no Phase 2 compliance claim is made.
- No IBM dataset downloaded/audited, no model trained, no dependencies or product code changed.
- Defaults: chronological 70/15/15, strict past-only history, label-free operational data,
  one deployed explainable model compared to rules. AutoML is optional and bounded.
- Foundation's fixed-size IDs and amount/currency limits require explicit reviewed contract
  migration; do not relax validators or lose source precision silently.
- The preceding planning request authorized technical planning and future
  prompts only. No Feature 002 implementation was performed by that unit.

## One concrete next step
Generate Feature 002 tasks.md from the current spec and technical plan using
the [Prompt 0 task-generation handoff](prompts/development/002-implementation-prompts.md),
tracing FR-001Ã¢â‚¬â€œ026 and SC-001Ã¢â‚¬â€œ009 to tasks and evidence. Then begin the source audit
and affected-consumer contract review. Track the missing authoritative Phase 2
assignment as an open compliance source. Select specs/002-data-and-risk-scoring
explicitly; the local .specify/feature.json is ignored, not shared through Git.
Review/publish documentation changes through the team's normal Git workflow;
the current publication request is recorded separately below.
Read AGENTS and this handoff before further work; preserve existing local changes.

## Contribution evidence report added 2026-11-12

- Added [consolidated evidence and contribution plan](evidence/tasks/project-evidence-plan-2026-11-12.md),
  with the complete 19-commit ledger through f63bffe, three identifiable contributors,
  task-level attribution, shared T019 credit and future evidence/time capture plan.
- [Reproducible calculation](evidence/tasks/project-evidence-calculations-2026-11-12.json)
  gives 10.76 provisional person-hours centrally, 7.17Ã¢â‚¬â€œ14.34 under explicit
  publication-window assumptions. These are not measured hours or confidence bounds.
  No work/hours assigned to an unnamed fourth member, per current user clarification.
- Documentation only; no application tests/browser runs, feature implementation,
  acceptance marker changes or Git commit/push. Historical runtime/test results above
  remain unchanged. See report for source limitations and participant confirmation needs.
- Audit verification passed: calculation script; 19-row Git/date/author reconciliation;
  independent arithmetic; 43 local links; UTF-8/fences/whitespace/helper syntax;
  historical test-count reconciliation. Source inventory covers 69 pinned files.
- This contribution report does not authorize implementation; the current next
  development step is Feature 002 task generation described above.

## Feature 002 technical-plan handoff added 2026-11-12

- See [planning evidence](evidence/tasks/feature-002-technical-plan.md) and
  [original request](prompts/development/002-technical-plan-request-2026-11-12.md).
  The plan and supporting research/data/API/scoring contracts, JSON Schema,
  quickstart and eight future Codex prompts are documentation proposals.
- The current shell lacks an invokable Python 3.14 and `jsonschema`; JSON parse,
  internal schema references, example arithmetic and 52 local Markdown links
  were checked with Python 3.13.3. `git diff --check` passed. No application
  tests or IBM import/model run occurred.
- `data/artifacts/` is not yet ignored by Git. The first implementation slice
  must add/check that ignore rule before artifact generation. Raw/processed
  paths are already ignored. Source audit, Phase 2 document, contract review,
  tasks, human review and independent reproduction are open.
- This handoff preserves existing local edits and makes no Git commit/push.

## Documentation publication request Ã¢â‚¬â€ 2026-11-12

- The user explicitly requested commits and a push for all pending documentation;
  see the [original publication request](prompts/development/002-publication-request-2026-11-12.md).
  That instruction supersedes earlier no-commit/no-push statements for this
  session. It does not expand Feature 002 implementation scope.
- The [contribution report addendum](evidence/tasks/project-evidence-plan-2026-11-12.md)
  names the four publication commits and their distinct contents. The historical
  19-commit time calculation remains pinned and does not count unmeasured hours
  from these documentation commits.
- Verify the current local/remote branch state with Git. The concrete next
  development step remains Feature 002 tasks.md generation and source/contract
  audit; human, Phase 2, dataset and implementation gates remain open.
