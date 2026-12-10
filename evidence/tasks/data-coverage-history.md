# Feature 009 execution receipt - 2026-12-10

Branch: `feature/document-provenance-overview`, based on `ed7659b` of
`feature/csv-mlops-pipeline`. User request:
[original prompt](../../prompts/development/2026-12-10-data-coverage-history.md).
No commit, push, production deployment or user-data migration was performed.

## Workflow and discovery

Read root AGENTS, current next_work, constitution and approved product context.
Used repository Spec Kit skills Specify, Clarify, Plan, Tasks, Analyze, Implement
and Converge. Selected `SPECIFY_FEATURE_DIRECTORY=specs/009-data-coverage-history`
in PowerShell for workflow commands. Resolved the composed spec template, ran
paths-only clarification prerequisites, setup-plan, setup-tasks and analysis/
implementation/convergence prerequisites. `.specify/extensions.yml` is absent:
no registered hooks. Persisted ignored local feature selection. Existing branch
was retained. Shared instructions were not rewritten.

PowerShell initially blocked `.ps1` scripts and npm's script wrapper. Ran repository
workflow scripts with process-local `powershell -NoProfile -ExecutionPolicy Bypass
-File ...`; used `npm.cmd` for npm. No machine execution policy changed.

Planning skill requested a research agent. It reported no filesystem tools and
made no changes; parent completed discovery. [Inventory](../../specs/009-data-coverage-history/inspection.md).
Actual frontend is React/Vite. No login, verified principal, tenant model,
expected reporting calendar or browser RAG upload endpoint exists. These were
recorded as explicit assumptions, not silently implemented or invented.

## Analysis before implementation

Read-only consistency review covered 16 FRs, 6 SCs, 3 stories/13 acceptance scenarios,
9 design decisions and all 10 constitution principles. 18 ordered tasks trace to
all requirements (100% task coverage). No critical ambiguity, duplication,
contradictory dependency or constitution violation found. Specification quality
checklist: 6 checked / 0 unchecked. No remediation approval was required.

## Implemented scope

- Additive CSV V007 metadata/expectation/association/audit migration. Named upload
  metadata is atomic with first job; replay never rewrites original provenance.
- Safe SQL history projection, complete-result filters/counts/sort/pagination,
  detail, quality reasons, CSV/RAG readiness and immutable transition history.
- Additive knowledge publication/document receipts and safe rejected batch-attempt
  receipts. Historical fields stay unknown; previous corpus versions retained.
- Explicit bounded calendar requirements and document/entity/source/period links.
  Central conservative seven-state calculation and month/quarter/year grouping.
- Actual period feature/prediction count joins, current-version matching, retained
  stale execution history. Identical bytes/schema/cleaning reuploads retain valid
  prior processing/screening; changed input versions invalidate old screening.
- Local workspace guards, closed/bounded mutations and filters, safe exports,
  no browser identity or tenant impersonation; constant bulk history SELECT count.
- `/coverage` route/navigation and six sections, global filters, summaries,
  matrix/detail drawer, configuration/association forms, server-filtered gaps,
  responsive existing dark theme, keyboard dismissal/focus trap, CSV downloads.
- User guide, spec/plan/research/model/contracts/tasks/quickstart and original prompt.

## RED evidence

1. New history/period tests failed against absent coverage API (first confirmed
   failure: `test_upload_history_preserves_filename_server_time_and_unknown_actor`,
   missing `total` in existing 404 envelope). This was missing behavior, not setup.
2. Frontend coverage suite: **6 intended failures**, absent page and decoder.
3. Detailed coverage oracle: **4 failed / 12 passed**; retained stale history,
   period-only warm-up and in-period row reconciliation exposed incorrect behavior.
4. RAG failure receipt: **1 failed / 2 passed**, missing persisted rejected attempt.
5. Identical reupload oracle: **1 failed / 16 passed**, erroneous invalidation of
   unchanged content. Fixed version equivalence and preserved earlier readiness.

Initial npm/Powershell policy failure was environmental and is not RED evidence.
An integration fixture initially used a nonexistent JobContract.dataset_id; corrected
it to the existing repository details method. That fixture error was not product RED.

## Observed verification

Python **3.14.10**, Node **24.21.0**; existing locked dependencies, no install or
dependency/lock changes. Commands run from repository root:

| Command/scope | Observed result |
|---|---|
| `python -m pytest backend/tests/coverage ...` initial GREEN | 10, then 32, 50 and 51 passed as scope grew |
| `python -m pytest backend/tests/coverage backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py backend/tests/unit/test_investigation_knowledge.py backend/tests/unit/test_investigation_retrieval.py backend/tests/integration/test_investigation_knowledge_api.py -q -p no:cacheprovider --basetemp .pytest-tmp/coverage-regressions-1` | **491 passed**, 235.30s; intermediate broader regression run |
| Coverage + CSV storage/upload + knowledge unit/API focused regression | **111 passed**, 43.58s; intermediate affected-store verification |
| Coverage + knowledge unit/API after safe failure receipt and metadata changes | **80 passed**, then **82 passed**, 36.64s after duplicate/partial-quality cases |
| Final focused coverage rerun, `.pytest-tmp/coverage-final-handoff` | **56 passed**, 31.94s |
| `npm.cmd --prefix web test -- --run` | **361 passed**, 25 files, 11.85s |
| `npm.cmd --prefix web test -- --run tests/coverage.test.tsx` | **8 passed** |
| `npm.cmd --prefix web run build` | typecheck + production build passed |
| Ruff on coverage source/tests and modified backend files | passed |
| `git diff --check` | passed |

All Python commands used `.venv/Scripts/python.exe` and distinct workspace basetemp
paths, with pytest cache disabled after the first run's existing cache-path warning.
Counts overlap and must not be summed. Broader runs precede later focused changes;
the final focused rerun identifies current coverage-service verification.

The full frontend run first exposed **6 inherited assertions / 353 passing tests**:
prior Data workspace UI changed labels/count cards without updating assertions.
QualityPanel/PredictionPanel were unchanged here. Updated tests assert actual
current counts/rejection rows/status/progress/polling and added filename-header
verification. No application behavior was weakened to pass them. Subsequent full
suite passed. A new mock's inferred one-argument TypeScript signature initially
failed typecheck; corrected its optional RequestInit parameter and rebuilt.

The Vite build retains its existing large Three.js chunk warning. No bundle-size
claim or unrelated performance refactor is made.

## Limits and review

This is local single-workspace authorization. There is no authentication/tenant
implementation to reuse; browser users remain unknown, system imports are distinct,
and entity labels do not grant isolation. Historical indexing times and some RAG
stage completion times remain unknown rather than inferred from review/receipt.
Rejected corpus attempts are batch events, not fabricated individual failed docs.

No original detector, restricted labels, holdout answers, native prediction/model
evaluation, provider calls, hosted CI or actual new container drill was executed.
The full backend suite was not run. Fixture predictions used invented bytes and
an invented predictor through actual existing stores/workers/API boundaries.
No real browser, mobile or assistive-technology review was executed this turn;
human review remains pending. Existing Feature 008 unfinished tasks stay open.

## Final review / convergence

Reviewed all 16 FRs, 6 SCs, 13 acceptance scenarios, 18 tasks, 9 design decisions
and 10 constitution principles against present code and the checks above.

| Requirements | Implementation evidence |
|---|---|
| FR-001/003/005/015 | Coverage page/route/nav, backend query/detail, 8 UI tests |
| FR-002/006/007 | SQL projections and totals, actual quality and corpus receipts |
| FR-004/011/012 | Atomic first receipt, additive migrations, immutable audit, unknown historical metadata |
| FR-008/009/010 | Validated expectations/associations, seven-state oracle, interval row counts, stored execution API round trip |
| FR-013/014 | Host/origin/identity tests, closed inputs, formula-safe filtered exports |
| FR-016 / SC-001–006 | Intended RED receipts, current focused GREEN and scoped regressions; review limits explicit |

No remaining buildable gap found in the specified local-workspace implementation.
Convergence outcome: **converged**, no appended tasks. Task file left unchanged
by convergence. Human browser/accessibility review remains pending and is not a
software completion or model-evaluation claim. All 18 implementation tasks have
their actual verification scope in this receipt.

Changed-file groups: backend coverage module (models/service/API), V007 migration,
CSV upload repository/API, knowledge publication metadata, FastAPI router; web
coverage API/contracts/page, navigation/routes/styles and upload filename header;
coverage backend/UI tests, CSV migration inventory and stale prior-UI assertions;
feature artifacts, README, user guide, original prompt, this receipt and next_work.
`.gitignore` now explicitly unignores the source/test directories called coverage
that the repository's generic `coverage/` output rule would otherwise hide.

Concrete next step: a human opens `/coverage` with API/worker enabled, reviews
desktop/mobile tables and keyboard drawer behavior, then reviews this scoped diff.
