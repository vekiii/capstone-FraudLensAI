# Feature 008 final review and convergence handoff

Follow-up, 2026-12-10: F01 (aggregate publication) and F12 (stale status
summaries) are resolved in [the fix receipt](csv-mlops-final-review-fixes.md).
The assessment and results below retain their original review-time scope.
T060-T069 and the associated original incomplete tasks remain open.

Date: 2026-12-10, Europe/Budapest. Scope: T057/T058, not a declaration that the
whole feature or its actual model/calibration capabilities are complete.
Request: [original development prompt](../../prompts/development/2026-12-10-csv-mlops-phase9-review.md).
Review base: `6dc7bc0` (current checkout when checks started).

## Outcome

**T057 review completed. T058 convergence completed with `tasks_appended`.**
All 15 FRs, 7 SCs, 21 user-story acceptance scenarios, 10 plan decisions,
10 constitution principles and 58 original tasks were assessed against current
source and relevant evidence. Added 12 traceable tasks, T059–T070, under
Phase 10. Counts: **2 missing / 10 partial**, **7 HIGH / 4 MEDIUM / 1 LOW**;
no additional contradicts/unrequested finding identified. No feature-complete,
model-ready or calibration-effectiveness claim follows from fixture success.

The useful operational slice is implemented: bounded synthetic CSV upload,
deterministic quality/normalization, durable job recovery, temporal preparation,
safe model-unavailable states, fixture-tested prediction/lineage/release
boundaries, data-only monitoring, operational visibility, integrated Data UI,
locked local image/Compose and CI definitions. Missing operator execution and
external verification remain material limitations, detailed below.

## Fresh T057 checks

| Check | Actual result and scope |
|---|---|
| Python lock consistency | `uv lock --check --offline`: passed, 56 packages resolved; no lock regeneration or network resolution |
| Relevant backend regression | **431 passed**, no skips, 144.85s: entire CSV fixture suite plus existing model scorer, temporal features, scoring boundary and risk API regressions; required actual-model test explicitly excluded |
| Web regression | **353 passed**, 24 files, 17.44s |
| Web production build | TypeScript and Vite passed; existing >500kB Three.js chunk advisory remains |
| Browser harness typecheck | Explicit strict TypeScript check passed using existing Node types |
| Python lint | CSV source/tests, main integration and all `infra/csv-pipeline` scripts passed Ruff |
| Privacy/generated-output audit | Passed initially for 1211 tracked files and after staging for 1214 files |
| npm lock metadata | Root dependencies/devDependencies/engines exactly match package-lock root metadata |
| Dependency changes | Git lock/package diff check passed; declarations and both locks unchanged |
| Aggregate publication probe | **Known unresolved defect reproduced**: full invented evaluator report rejected with `evaluation report contains an unapproved field`; not an authorized data evaluation or successful publication |
| Final diff hygiene | Whitespace/diff checks passed before commit |

Commands used the existing locked clean environment `.cache/t056-venv`, with
absolute inherited `PYTHONPATH=backend/src` and workspace-local pytest temp/cache:

```powershell
$env:SPECIFY_FEATURE_DIRECTORY = 'specs/008-csv-mlops-pipeline'
$env:SPECIFY_FEATURE_NO_PERSIST = '1'
powershell -NoProfile -ExecutionPolicy Bypass -File .specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks
$env:UV_CACHE_DIR = '.cache/uv'
$env:UV_PROJECT_ENVIRONMENT = '.cache/t056-venv'
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend/src')
uv lock --check --offline
uv run --locked --no-sync python -m pytest backend/tests/csv_pipeline backend/tests/unit/test_model_scorer.py backend/tests/unit/test_temporal_features.py backend/tests/unit/test_scoring_boundary.py backend/tests/integration/test_risk_api.py -q -ra --ignore=backend/tests/csv_pipeline/test_actual_model.py --basetemp=.cache/phase9-regression-temp -o cache_dir=.cache/phase9-pytest-cache
npm.cmd --prefix web run test -- --run
npm.cmd --prefix web run build
node web/node_modules/typescript/bin/tsc --noEmit --strict --target ES2022 --module ESNext --moduleResolution Bundler --types node --typeRoots web/node_modules/@types --skipLibCheck evals/csv_pipeline/browser.ts
.cache/t056-venv/Scripts/python.exe -m ruff check backend/src/fraudlens/csv_pipeline backend/src/fraudlens/main.py backend/tests/csv_pipeline infra/csv-pipeline
.cache/t056-venv/Scripts/python.exe infra/csv-pipeline/audit.py
git diff --exit-code -- pyproject.toml uv.lock web/package.json web/package-lock.json
git diff --check
```

The [sanitized final metadata receipt](csv-mlops-final-checks.json) records exact
working-file hashes and the aggregate probe. That probe generated 1000 invented
binary values/scores in memory, kept inert equal base-hash strings, and called
only the pure evaluator/serializer. It opened no dataset, label file or model,
fitted no mapping/detector, published no report and consumed no authorization.
The rejection is currently caused by unapproved evaluator keys, including
`auto_promoted` and nested base-hash names. It explains why passing isolated
algorithm/storage tests do not establish the complete T042 publication path.

No production behavior changed in Phase 9, so no artificial RED was created.
Prior Phase 8 RED/GREEN remains in its own evidence. Tests were selected to
cover Feature 008 and shared scoring compatibility; the entire unrelated backend
was not needlessly repeated. The earlier **1779 passed / 2 existing skips** is
a historical full-suite result, not a fresh Phase 9 claim. Its skipped frozen
model/report and Windows symlink checks remain unverified at that scope.

## Functional requirement review

Paths below are relative to `backend/src/fraudlens/csv_pipeline/` unless noted.
Software fixture verification and actual-artifact/data verification are separate.

| Requirement | Current implementation/evidence | Acceptance limit or remaining work |
|---|---|---|
| FR-001 | `contracts.py`, `settings.py`, `ingestion.py`, API/worker limits; strict supported header, 10MiB/100k/64KiB limits and one leased worker tested | Fixture capability demonstrated; no arbitrary customer-data support claimed |
| FR-002 | `quality.py` deterministic first-reason accounting and `source=accepted+rejected+duplicate`; parser/API failures do not publish datasets | Exact mixed ledger also observed in real Chrome; invalid paths are covered by current tests |
| FR-003 | Original-byte blobs, Decimal strings, UTC normalization, strict sorting and first-valid event-ID duplicate/conflict policy | No currency conversion, imputation or invented history added |
| FR-004 | `repository.py`, `blobs.py`, `worker.py`: durable jobs, unique idempotency, short transactions, lease generations, fencing, attempt cap/deadline/free-space guards | Crash/reclaim tests and prior isolated process/container recovery pass; actual-model recovery still needs T063 |
| FR-005 | `preparation.py` reuses the existing temporal kernel; continuous coverage and rejection/warm-up gates; independent temporal golden checks | Declaration is operator attestation, not inferred data completeness; raw-model applicability remains separately gated |
| FR-006 | `scoring/vector_predictor.py`, `inference.py`, `registry.py` enforce external pins/runtime/order/matrix/finite scores; IBM/CSV identity regressions pass | Required original-artifact parity is **not verified**: T062; no substitute model or repinning |
| FR-007 | Immutable raw/nullable calibrated predictions, snapshotted release, original `0.2489517623052024` review rule and human wording; fixture-tested | Actual raw scores and accepted calibrated outputs remain unverified: T063/T065; T060 executor incomplete |
| FR-008 | Content-addressed blobs and immutable row/preparation/prediction receipts; `lineage.py` canonical digest/replay; synthetic crash and replay tests | Actual original-model lineage/restart proof pending T063 |
| FR-009 | Operator registration, revision-checked activation/rollback, append-only history; browser exposes read-only release status and no arbitrary artifact paths | Mock/synthetic release boundaries and actual compatible-image rollback demonstrated; actual detector/calibrator release disposition pending T062/T063/T065 |
| FR-010 | Frozen sigmoid method, support/disjointness/exclusion/exact-join validators; deterministic mapping with invented labels; operational inputs reject labels | B2 owner manifests/authorization absent (T064); restricted fit/evaluate executor missing (T060); no actual fit authorized |
| FR-011 | Pure fixed-policy metrics/reliability/candidate functions and immutable authorization/report primitives exist | Full evaluator output cannot serialize (T059); execution, provenance-backed candidate eligibility and recovery must be completed (T060), then actual authorized evaluation T065 |
| FR-012 | Immutable explicit references, version/sample gates, fixed bins and base-2 Jensen-Shannon distance/rates; missing-label unavailability | Data-only API measurements exist; browser stable/shift/recovery T066 and delayed-label executor T061 remain incomplete |
| FR-013 | Bounded operations/quality trends, queue/retry/duration counts, safe structured logs and heartbeat/readiness separation | Redaction and worker tests pass; model/label readiness is never inferred from healthy processes |
| FR-014 | Existing Data page integrates quality/preparation/predictions/lineage/calibration/monitoring with closed decoders and safe loading/error/unavailable states | Real browser upload/reload/prepared/blocked/empty-lineage/calibration-unavailable/missing-reference cases passed earlier; actual populated score/lineage/report and stable/shift browser positives remain gated |
| FR-015 | Locked fixture CI, separately gated required actual-model workflow, pinned non-root local image, bounded Compose, manual local CD and evidence | Hosted workflows/trusted infrastructure unverified (T069), independent contributor missing (T068), final actual capability gates open; no external deployment implied |

## Success criteria review

| Criterion | Evidence and honest status |
|---|---|
| SC-001 | Historical model-free 10k API→worker quality runs: 2.478s and 5.461s; sampled combined Python/worker peak166.1MB, below the recorded 30s goal. These are recorded workstation/backend observations, not browser/actual-model memory or a fresh final benchmark. Remaining T016 observations are T067. |
| SC-002 | Eligibility/warm-up/unique prediction/unavailable contracts pass current fixtures; real browser shows one warm-up/two scoreable prepared records with no fabricated scores. Actual native parity <=1e-12 remains blocked by T062/T063. |
| SC-003 | Synthetic semantic replay, immutable histories and injected publication/recovery checks pass. Actual prediction lineage/replay across original-model restart/rollback remains unverified: T063. |
| SC-004 | Invented-label mapping/leakage/loss/bin/policy tests pass, including no eval-partition fit and inert base-byte checks. Actual detector bytes/calibration/effectiveness not measured; explicit blockers remain B1/B2/T059/T060/T065. No improvement claim. |
| SC-005 | Prior isolated API/process drill used 1000 eligible records per population, identical distances0 and amount-shift distance1, plus real61s lease recovery. Current tests verify math/version/sample/missing-label behavior. Full corresponding browser drill remains T066. |
| SC-006 | **Not satisfied:** no real second contributor's scoped setup/upload/reload receipt. A second agent invocation or this review cannot close it: T068. |
| SC-007 | Fresh relevant regression passes with no skips, and previous scoped fault/browser/container receipts exist. Required original-artifact positives, actual authorized calibration and human/hosted checks remain open. Fixture CI cannot declare those capabilities released. |

## User-story acceptance and existing task inventory

All 21 acceptance scenarios were checked, including scenarios backed only by
fixture wiring or safe unavailable behavior. None is promoted to actual model or
label verification by its checkbox or passing test double.

| Scenarios / original tasks | Reviewed coverage and current gap |
|---|---|
| Setup T001–T007 | Package/fixtures/config/closed limits, dedicated SQLite/blob scope, generated-output ignores and storage integrity present |
| US1/AC1–4; T008–T017 | Parser/row reasons/accounting/idempotency/file errors/empty/recovery/API/UI/CI present. T016 remains partial for consolidated browser retry/resource/review observations (T067); second-person proof belongs to T068 |
| US2/AC1–2,4; T018–T027 | Temporal/coverage/publication/namespace contracts, registry snapshot, UI and `/releases` discovery present. Original B1/B3/B4 capability remains bounded by actual verification |
| US2/AC3; T021/T028/T029 | Original artifacts/parity missing; required lane exists and fails explicitly when original inputs are absent. Blocked browser flow passed, actual positive score flow not verified: T062/T063 |
| US3/AC1–3; T030–T036 | Fixture integrity/replay/version/activation/rollback/UI/operator docs present. Original-model T035 positives remain T063 |
| US4/AC1–4; T037–T044 | Method/protocol/math/label-isolation/storage/UI primitives present; B2, operator execution and aggregate round trip are incomplete. T037/T042/T044 remain open: T059/T060/T064/T065 |
| US5/AC1–3; T045–T050 | Bins/drift/version/sample/operations/UI/reference CLI and unavailable performance present. T049 restricted delayed-label execution and T050 full browser drill remain T061/T066 |
| US6/AC1–3; T051–T056 | CI/image/Compose/real fixture browser/manual safe image rollback implemented with local receipts. Actual artifact lane/hosted execution and peer T056 remain unverified: T062/T068/T069 |
| T057/T058 | Final checks, all-FR/SC review, findings/tasks and handoff completed here. This closes review work, not the remaining feature implementation |

## Convergence findings and execution order

| Finding | Type / severity | Source and current evidence | Appended action |
|---|---|---|---|
| F01 | Partial / HIGH | FR-011/014; `_safe_evaluation_json` rejects full `evaluate_frozen_predictions` result, reproduced with invented values | T059: closed aggregate evaluator→storage→API publication round trip |
| F02 | Missing / HIGH | FR-010/011; CLI `calibrate`/`evaluate` unconditionally return blocked. Evaluator candidate construction also hardcodes fit/isolation assurances rather than binding actual fit receipts | T060: restricted execution, real receipt validation, provenance-backed eligibility and single-attempt recovery; invented-input development first |
| F03 | Missing / HIGH | FR-012; CLI `performance` always returns unavailable before data/DB access despite pure aggregate helper existing | T061: authorized delayed-label executor and persistence, no fitting/promotion |
| F04 | Partial / HIGH | FR-006, SC-002/007; custodian original model/manifest receipt and native test success absent | T062: original pins/runtime/required parity without labels/substitution |
| F05 | Partial / HIGH | FR-007/008/009; T029/T035 actual browser score/lineage/restart/release checks incomplete | T063: actual-artifact positives after T062 |
| F06 | Partial / HIGH | FR-010/011; B2 has no eligible independent owner manifests or one-time authorization | T064: dataset-bound eligibility/provenance/exclusions/authorization before label access |
| F07 | Partial / HIGH | SC-004; T044 actual run/disposition absent and currently blocked | T065: one authorized calibration/evaluation only after prerequisites |
| F08 | Partial / MEDIUM | FR-014/015, SC-005; real browser harness covers unavailable monitoring, not the controlled stable/shift/recovery positive drill | T066: bounded browser monitoring drill |
| F09 | Partial / MEDIUM | T016, SC-001; browser/resource/review evidence not fully consolidated; no actual-model peak observation | T067: finish scoped observations without discarding prior verified API/browser portions |
| F10 | Partial / MEDIUM | SC-006; no second human receipt | T068: real contributor reproduction |
| F11 | Partial / MEDIUM | FR-015/plan; new hosted job and trusted infrastructure remain unrun/unprovisioned | T069: maintainer-approved provisioning and actual CI receipts |
| F12 | Partial / LOW | FR-015; tasks intro incorrectly still calls `/releases` absent; planning-era status text remains in feature/readiness documents | T070: reconcile execution-status summaries while preserving dated history and normative requirements |

T059–T061 are software work that can proceed using invented inputs without
opening real datasets. T062 and T064 require custodian/owner evidence. T063 and
T065 follow their explicit prerequisites. T066/T067 need controlled observations;
T068 needs another human. T069 requires maintainer authorization/infrastructure.
T070 is documentation maintenance. These are follow-up tasks, not changes made
to application code by this Phase 9 review.

T067 retains the plan's worker-resource acceptance scope; it does not introduce
a new browser-memory budget. Browser measurements are needed only for claims
about browser resources; backend observations must retain their backend scope.

The convergence pass only appended Phase 10 to tasks.md. Original task IDs and
open model/calibration/reproduction markers were preserved. T057/T058 completion
markers are Phase 9 bookkeeping after the convergence pass, not closure of any
finding. No extensions file/hook exists. Final outcome is **tasks_appended**.
Task inventory after bookkeeping: 70 unique IDs, 47 complete and 23 open.
The open count includes original tasks and their more specific convergence
follow-ups, not 23 independent feature gaps. An explicit UTF-8 comparison
confirmed every original task row except T057/T058 is preserved; the first
diagnostic used Windows default decoding and was corrected before this check.

## Plan, governance, privacy and scope review

Ten plan decisions assessed: existing FastAPI/React/Python/Node stack; dedicated
SQLite/local immutable storage; one bounded leased worker; shared verified vector
boundary; fixed raw policy with optional authorized mapping; immutable lineage
and local activation; explicit reference monitoring; existing Data-page
integration; pinned same-image app/worker and split fixture/actual-model CI;
manual compatible local delivery preserving state. Implemented portions follow
these decisions. Authorized operator execution and actual verification remain
the gaps above. No replacement platform/server or extra product screen appeared.

All ten constitution principles checked: team scope, specification-first,
test-first business behavior, deterministic facts/permissions, verifiable claims,
human decisions, independent evaluation, replaceable contracts, reproducibility
and minimum complexity. No new violation requiring a constitution change was
identified in the reviewed operational paths. Blocked capabilities remain blocked;
scope is the approved local synthetic single-operator MVP. This review adds no
ML training, LLM/RAG investigation integration, multi-agent product orchestration,
open-web investigation, graph database, automatic account action or regulatory
submission.

Operational CSVs have a fixed label-free schema; label/unknown headers reject.
Prediction inputs and public row resources contain no target labels. Invented
evaluation labels stay inside restricted/test boundaries; public evaluation is
aggregate-only. Request origin/custom header, path-free errors, UUID/closed
decoders, redacted structured logs and bounded operations are covered by current
tests. The serializer gap is a safe publication failure, not permission to admit
arbitrary fields. T059 must preserve unknown-field/label/path rejection.

No actual model, real labels, approved calibration dataset, reused validation or
consumed T230 artifact/holdout was opened or evaluated. No new evaluation
authorization was consumed, and no fit/evaluate command was run on real data.
T230 remains permanently excluded. No secrets, raw/generated datasets, DBs,
models, machine caches or native build outputs enter this commit. No migration,
rollback, volume deletion, remote publish, workflow dispatch or push occurred.

Previous real-browser/container/build/rollback observations are linked in
[M6 reproduction](csv-mlops-m6-reproduction.md),
[Phase 8 review](csv-mlops-phase8-review.md), and
[M5 monitoring](csv-mlops-m5-monitoring.md). They retain their original dates,
host scope, limitations and pending human review. No container/browser rerun was
needed for these documentation-only Phase 9 changes.

**Concrete next step:** implement T059's closed aggregate round trip with an
intended-RED evaluator→storage→API test using invented inputs, then proceed to
the restricted executors. Obtain owner/custodian and second-contributor receipts
in parallel when humans are available; do not treat their absence as success.
