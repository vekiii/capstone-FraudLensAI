---
description: "Proposed implementation and verification tasks for incremental synthetic CSV ingestion"
---

# Implementation tasks — Feature 010: incremental synthetic CSV ingestion

**Status:** team-approved for implementation; task status is tracked by checkboxes and evidence. Approval: [decision](approval-decision.md).  
**Inputs:** [specification](spec.md), [plan](plan.md), [data model](data-model.md), [internal contract](contracts/incremental-ingestion-v1.md), [design review](../../docs/data-engineering/incremental-design-review.md).

Task IDs and file paths are reconciled to `feature/010-incremental-csv-ingestion`. A checked task has implementation evidence; subsequent tasks remain open.

## Phase 0 — Team decision and scope gate

- [x] **T001** Confirm candidate feature number against historical registry evidence; record team scope/priority approval, benefit, schedule estimate and decision in [approval-decision.md](approval-decision.md). Individual delivery owner remains a team assignment. Feature 008 and PR #13 gates remain unchanged.
- [x] **T002** Resolve source/event identity, exact Feature 008 canonical fingerprint, source repeat/conflict behavior, conflict completion, manifest-order sequence, no-cancel rule, collection serialization, transaction boundary, audit reuse and v1 retention/manifest bounds in [approval-decision.md](approval-decision.md).
- [x] **T003** Select Feature 008 ref `6e171e5af2b0ce5a978a22adc330a33ae763e462`; inspect migrations, repository/worker transaction and fencing behavior, current handoff, and baseline tests. Refresh the selected remote base before release/convergence if it has advanced.

## Phase 1 — Contracts and additive persistence

- [x] **T004** Write contract RED tests for closed manifest/report shapes, unknown fields/enums, invalid digest/version/mode, invalid source reference, repeated/empty entries, path safety, and count scopes in `backend/tests/csv_pipeline/test_incremental_contracts.py`. Implement contract models in `contracts.py` only after observing the intended missing-behavior failures. Refactor while preserving existing contract tests. (FR-002, FR-012; CT-01, CT-02.)
- [x] **T005** Add repository integration RED tests for collection, generation, run, source occurrence, event registry and outcome constraints: scoped keys/FKs, source sequence uniqueness, run idempotency, event uniqueness, status enums, and rollback. (FR-001–008; IT-01, IT-02, IT-07.)
- [x] **T006** Add one additive migration after V008 under `backend/migrations/csv_pipeline/` for only the approved minimal model; preserve all historical migration files. Verify clean initialization and upgrade from a V008 database in isolated temporary SQLite files. Add required indexes and composite foreign keys. (NFR-003–004; REG-01, IT-07.)
- [x] **T007** Add canonical manifest digest, policy binding, response/report decoding and safe error-code helpers; prove unknown contract versions are rejected and local paths are not serialized or logged. (FR-002, FR-012, NFR-002, NFR-005; UT-01, CT-01, CT-02.)

## Phase 2 — Collection and run admission

- [x] **T008** Add collection/generation repository operations and transactionally admit one mutating run per collection. Enforce active-generation selection and serialize append/rebuild admission using existing SQLite transaction conventions. Add controlled concurrent admission test; no distributed lock. (FR-001, FR-003, FR-011, NFR-003; IT-12.)
- [x] **T009** Add run idempotency tests first: repeated identical key/digest returns same `run_id`; changed manifest order/source/mode/policy conflicts and leaves the original run unchanged. Implement deterministic run creation/reuse. (FR-003, FR-010; UT-01, IT-02.)
- [x] **T010** Implement CLI-only manifest path/blob resolution, system-computed source SHA-256, source size checks and safe path handling by reusing `BlobStore`. Persist one `run_sources` row per occurrence and contiguous generation sequence. Test changed bytes under same producer identity, same identity/same hash, different identity/same hash and repeat occurrences. (FR-002, FR-006, NFR-001, NFR-005; UT-02, IT-04.)
- [x] **T011** Link each source occurrence to a deterministic ordinary Feature 008 quality job using existing job submission/idempotency; do not create a new public job kind or alter upload response. Test crash before/after job submission and retry resolving to one job. (FR-002–004, FR-010; IT-03, IT-09.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).

## Phase 3 — Cross-batch reconciliation and checkpoint

- [x] **T012** Add pure classifier RED tests for accepted new event, same identity/equal canonical fingerprint, same identity/changed fingerprint, different IDs/equal values, invalid record, and within-file duplicate; bind examples to approved canonicalization policy. Implement classification by reusing Feature 008 canonical normalized records. (FR-004–007; UT-03.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T013** Implement the generation event registry with immutable first-seen fingerprint and source/record provenance. Verify a uniqueness race rereads the committed winner and never overwrites it. Test first accepted record remains unchanged after conflict and only valid accepted rows enter the registry. (FR-005; IT-05, IT-06.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T014** Implement the per-source reconciliation transaction in existing repository boundary or a narrowly scoped repository component: verify completed quality job/dataset and expected next sequence; write per-record dispositions; insert event winners; mark source committed; advance generation checkpoint; set final run status when complete. Inject failure between writes and prove rollback. (FR-007–008, FR-010; IT-05, IT-07, IT-08.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T015** Add compatibility regression tests proving file quality report JSON, row outcomes, counts, reason codes, HTTP upload/job semantics and ordinary uploads do not change. Keep collection deltas separately scoped and do not alter Feature 008 `duplicate_count`. (FR-004, FR-007, NFR-004; AC-003, AC-013, REG-01.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T016** Add recovery tests for quality success followed by process crash before reconciliation, reconciliation rollback, commit with lost acknowledgement, and crash before next job submission. Verify dataset reuse, checkpoint safety and no duplicate committed effects. Use existing worker retry/lease/fencing rather than a second worker. (FR-008, FR-010; IT-07–IT-10.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).

## Phase 4 — Ordering, late events, and run lifecycle

- [x] **T017** Implement and test `queued → running → … → succeeded/blocked/failed` logical run state transitions, final conflict status, explicit retry, and approved abort/terminal rules. Keep job state as per-file quality status; run state is collection reconciliation status. (FR-003, FR-010; UT-01, IT-09.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T018** Test simultaneous append, append during rebuild admission, and duplicate event ID races with deterministic barriers. Prove one mutating run per collection, single ordered writer, generation sequence contiguous and unique event effect. (FR-003, FR-008, FR-011; IT-12.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T019** Add out-of-order/late event tests: old timestamp with new identity is retained; existing identity follows fingerprint comparison; checkpoint advances by source sequence only; no watermark or timestamp-based drop exists. Add `late` reporting only if team approved a deterministic definition. (FR-009; UT-04, IT-11.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).

## Phase 5 — Replay, backfill, rebuild

- [x] **T020** Implement resume of the same failed run only with matching frozen manifest/policy; reject changed policy and preserve checkpoint. Add verification replay with separate run linkage and no active ledger mutation. (FR-003, FR-010–011; IT-14.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T021** Implement full rebuild into a new inactive generation from ordered historical source occurrences. Reuse verified blobs/compatible existing quality datasets; recompute all generation-scoped event dispositions; preserve old generations and active pointer on failure. (FR-011; IT-13.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T022** Implement atomic active-generation compare-and-swap after rebuild completeness and deterministic digest/count verification. Test crash before, during and after activation transaction; prior generation remains readable. (FR-011; IT-13.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).
- [x] **T023** Test incremental-versus-full-rebuild equivalence over identical source manifest order and policy, comparing business outcomes, registry fingerprints/counts and generation digest while excluding timestamps/UUIDs. (FR-011, NFR-002; E2E-02.) Evidence: [T011–T023 execution receipt](../../evidence/tasks/feature-010-t011-t023-2026-12-19.md).

## Phase 6 — Reports, lineage and end-to-end verification

- [ ] **T024** Add derived run report from persisted source/outcome state; prove quality totals and incremental totals reconcile independently, duplicate-source is occurrence-level, run delta is not mislabeled as generation total, and unresolved runs expose safe checkpoint/errors. (FR-007, FR-012; CT-02, IT-15.)
- [ ] **T025** Add lineage resolution from collection/run/source occurrence to source digest/blob, quality job, dataset, file row outcome, event fingerprint/disposition and first-seen occurrence. Add privacy negative tests for account values, raw rows and absolute paths in reports/errors/logs. (FR-012, NFR-005–006; REG-02, IT-15.)
- [ ] **T026** Add operator CLI end-to-end fixture covering new file, repeated submission, two-file overlap, conflicting event identity, late/out-of-order event, worker restart, report and lineage. Capture deterministic digest and no scoring side effects. (FR-001–010, FR-012–013; E2E-01, REG-03.)
- [ ] **T027** Run full relevant Feature 008 backend regression, migration upgrade, contract, CLI, worker crash/recovery, rebuild equivalence and end-to-end checks on the approved base; verify runtime dependencies/services remain unchanged; record exact revision/commands/results/limitations and ensure T074–T078/PR #13 gates remain separately tracked. Update evidence and `next_work.md`. (All requirements; REG-01–04, E2E-01–02.)
- [ ] **T028** Converge spec/plan/data model/contracts/tasks against actual implementation and evidence; record remaining missing requirements as tasks and obtain human review before any release/merge decision. No review gate is inferred from local fixture tests. (NFR-006; acceptance traceability.)

## Test inventory and requirement traceability

| Test ID | Test kind | Planned behavior | Requirement(s) | Tasks |
|---|---|---|---|---|
| UT-01 | Unit | Request/manifest digest, idempotency binding, run states | FR-003, FR-010 | T007, T009, T017 |
| UT-02 | Unit | Source identity/hash rules and manifest sequence | FR-002, FR-006, FR-008 | T010 |
| UT-03 | Unit | Event identity/fingerprint classification matrix | FR-005–007 | T012 |
| UT-04 | Unit | Event-time normalization vs source sequence | FR-009 | T019 |
| CT-01 | Contract | Closed manifest/version/negative validation | FR-002–003, NFR-005 | T004, T007 |
| CT-02 | Contract | Path-free report and explicit count scopes | FR-007, FR-012, NFR-005–006 | T004, T024 |
| IT-01 | Integration | Valid/invalid collection/run admission | FR-001–003 | T005, T008 |
| IT-02 | Integration | Same idempotency request and conflicting reused key | FR-003, FR-010 | T005, T009 |
| IT-03 | Integration/regression | Ordinary quality job and linked file quality compatibility | FR-004, NFR-004 | T011, T015 |
| IT-04 | Integration | Repeated source hash and source identity conflict cases | FR-006 | T010 |
| IT-05 | Integration | Cross-file duplicate and immutable event conflict | FR-005–007 | T013–T014 |
| IT-06 | Integration | Different event IDs with equal values; invalid/within-file duplicate exclusions | FR-005, FR-007 | T012–T015 |
| IT-07 | Integration | Transaction rollback leaves checkpoint/ledger unchanged | FR-008, FR-010 | T005–T006, T014, T016 |
| IT-08 | Integration | Failed checkpoint publication and retry | FR-008, FR-010 | T014, T016 |
| IT-09 | Integration | Worker crash/restart before reconciliation and before enqueue | FR-010 | T011, T016–T017 |
| IT-10 | Integration | Crash after commit/lost acknowledgement does not duplicate effects | FR-008, FR-010 | T016 |
| IT-11 | Integration | Late and out-of-order events | FR-009 | T019 |
| IT-12 | Integration | Concurrent append/rebuild admission and identity race | FR-003, FR-008, FR-011 | T008, T018 |
| IT-13 | Integration | Failed/successful rebuild and atomic pointer swap | FR-011 | T021–T022 |
| IT-14 | Integration | Replay reproducibility and no active-state mutation | FR-010–011 | T020 |
| IT-15 | Integration | Run counts, lineage, blob verification and privacy | FR-007, FR-012, NFR-005–006 | T024–T025 |
| REG-01 | Regression | Existing upload, quality, storage, worker, API/schema, preparation/prediction behavior | FR-004, NFR-004 | T006, T015, T027 |
| REG-02 | Regression/privacy | Existing lineage/replay behavior; no sensitive output leakage | FR-012, NFR-005–006 | T025, T027 |
| REG-03 | Regression | No collection scoring or changes to scoring contracts | FR-013 | T026–T027 |
| REG-04 | Regression/review | Feature adds no runtime dependency/service and reuses SQLite/blob/worker with current bounds | NFR-001, NFR-007 | T003, T006, T027 |
| E2E-01 | End-to-end | Local manifest → quality → incremental outcomes → retry/report/lineage | FR-001–010, FR-012–013 | T026–T027 |
| E2E-02 | End-to-end | Incremental append equals full rebuild on deterministic business state | FR-011, NFR-002 | T023, T027 |

Tests for event classification, idempotency, transaction atomicity, retry, concurrency and rebuild equality follow RED → GREEN → REFACTOR. A RED result is accepted only when it fails for the intended missing behavior. Migration setup uses direct validation and need not be artificially made to fail first.

## Dependencies and review blockers

- T001–T003 are complete. Team policy approval is recorded in [approval-decision.md](approval-decision.md).
- Implementation is based on Feature 008 source SHA `6e171e5af2b0ce5a978a22adc330a33ae763e462`; refresh the source ref before release/convergence if it has advanced.
- Existing Feature 008 T074–T078 and PR #13 gates remain independently pending as recorded in their canonical artifacts; no task here closes them.
- Final feature-number registry reconciliation, technical review, convergence and release acceptance remain open. They do not block the requested T001–T010 implementation slice.
