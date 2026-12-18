# Tasks: Data Coverage & Upload History

All implementation tasks trace to [spec.md](spec.md). User stories: US1 history,
US2 expected coverage, US3 overview/export. Each task gives dependencies and proof.
Run feature commands with `SPECIFY_FEATURE_DIRECTORY=specs/009-data-coverage-history`.

## Phase 1: Repository discovery and specification

- [x] T001 Inspect existing stores/auth/UI in `inspection.md`; preserve original prompt in `prompts/development/2026-12-10-data-coverage-history.md`. Depends: none. Proof: file-level inventory (FR-001–016).
- [x] T002 Specify/clarify/design contracts in `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/api-v1.md`; verify quality checklist. Depends: T001. Proof: no unresolved critical ambiguity (all FR/SC).
- [x] T003 Generate `tasks.md` and analyze all FR/story/SC coverage before code. Depends: T002. Proof: in-session analysis and evidence receipt.

## Phase 2: Database and audit metadata

- [x] T004 [US1] Write intended RED migration/receipt/history tests in `backend/tests/coverage/test_history.py`. Depends: T003. Proof: fail on missing filename/coverage endpoint (FR-003/004/011/012/016).
- [x] T005 [US1] Add `V007__coverage.sql` and CSV atomic receipt metadata in `csv_pipeline/repository.py`, `csv_pipeline/api.py`; filename nullable/max180, actor unknown unless verified, immutable audit. Depends: T004. Proof: idempotency/legacy/migration/audit tests (FR-004/011/012).

## Phase 3: Backend coverage calculation and APIs

- [x] T006 [US2] Write RED expectation/state/interval tests in `backend/tests/coverage/test_periods.py`. Depends: T003. Proof: intended missing service behavior (FR-008/009/016).
- [x] T007 [US1] Implement SQL metadata projection/filter/page/detail in `backend/src/fraudlens/coverage/{models,service,api}.py`; limit1..100, closed filters and safe output. Depends: T005. Proof: history/detail/unknown tests (FR-002/003/005/012).
- [x] T008 [US2] Implement validated expectation/association API, entity/source1..80, label1..120, UTC start<end, unique required pairs, aligned calendar max120 periods in `coverage/models.py`, `service.py`, `api.py`. Depends: T006/T007. Proof: validation/idempotency/missing/unknown tests (FR-008/009).

## Phase 4: CSV and RAG processing integration

- [x] T009 [US1] Integrate real CSV counts/reasons and metadata-only bulk RAG reads plus publication receipt in `coverage/service.py`, `investigation/knowledge.py`. Depends: T007. Proof: extraction/chunking/retrieval/embedding states, historical unknown and unavailable-store tests (FR-006/007/011).
- [x] T010 [US1] Preserve original filename from `web/src/csv-pipeline/api.ts` through existing upload API; no client actor. Depends: T005. Proof: actual API metadata test and existing upload regression (FR-003/004).

## Phase 5: Screening coverage and missing data detection

- [x] T011 [US2] Implement centralized dimension/missing/stale/aggregation calculations over existing predictions in `coverage/service.py`. Depends: T008/T009. Proof: all seven states, no upload-only complete, new inputs stale, quarter/year preserve gaps (FR-009/010).
- [x] T012 [US3] Implement filtered overview and formula-safe CSV history/period exports in `coverage/api.py`, `service.py`. Depends: T011. Proof: totals/page/export reconcile and cap errors (FR-002/014).

## Phase 6: Frontend dashboard and detailed views

- [x] T013 [P] [US3] Write UI/contract RED tests in `web/tests/coverage.test.tsx`. Depends: T003. Proof: intended absent page/decoder failure (FR-001/015/016).
- [x] T014 [US3] Add `web/src/coverage/{api,contracts}.ts` and `pages/Coverage.tsx` with six views, filters, expectation/association forms, summary/matrix/detail and export. Depends: T012/T013. Proof: rendering/interaction/empty/error tests (FR-001/003/005/008/010/014/015).
- [x] T015 [US3] Wire `AppRoutes.tsx`, `SiteFrame.tsx`, responsive `styles/site.css`. Depends: T014. Proof: route/navigation/typecheck/build and textual statuses (FR-001/015).

## Phase 7: Authorization, security, and performance

- [x] T016 [US1] Verify local host/origin guards, forged actor/tenant rejection, safe errors/export and bounded bulk SQL in `backend/tests/coverage/test_security.py`. Depends: T012. Proof: isolation/privacy/negative/SQL query tests (FR-005/012/013/014/016).

## Phase 8: Automated testing and documentation

- [x] T017 Run relevant backend/CSV/RAG regressions, frontend suite, Ruff and build; record actual RED/GREEN commands in `evidence/tasks/data-coverage-history.md`. Depends: T005–T016. Proof: actual results with limitations (FR-016/SC-001–006).
- [x] T018 Update `docs/data-coverage-history.md`, README and `quickstart.md`; converge FR/SC/stories/tasks, then update `next_work.md`. Depends: T017. Proof: accurate user guide, review receipt and one next step (all FR/SC).

## Dependencies and parallel opportunities

T001→T002→T003; backend receipt and expectation test design can proceed independently.
T013 UI tests can run independently after contract design. One agent owns shared
service/API edits sequentially; parallel marker indicates safe file independence,
not a requirement to spawn agents. Complete US1, then US2, then US3 and final checks.

## Phase 9: Live availability and publication follow-up

- [ ] T019 Diagnose live API/proxy availability and add intended RED cases for missing routes, independent sections and functional retry in `web/tests/coverage.test.tsx`. Depends: T018. Proof: actual route probe and expected failures (FR-001/015/016).
- [ ] T020 Fix scoped request loading and safe actionable recovery in `web/src/coverage/api.ts` and `web/src/pages/Coverage.tsx`; preserve UTC/unknown semantics. Depends: T019. Proof: Retry/Refresh and partial availability tests pass (FR-002/005/015).
- [ ] T021 Run relevant regressions, lint, typecheck/build, review the complete feature diff, update evidence/handoff and create the explicitly requested local commit without pushing. Depends: T020. Proof: actual check results and commit receipt (FR-016/SC-006).
