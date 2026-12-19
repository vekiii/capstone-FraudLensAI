# Proposed implementation plan — candidate Feature 010

**Status:** team-approved implementation baseline; final acceptance is still open. See [approval decision](approval-decision.md).  
**Spec:** [spec.md](spec.md) | **Architecture:** [architecture.md](architecture.md) | **Data model:** [data-model.md](data-model.md) | **Internal contract:** [incremental-ingestion-v1.md](contracts/incremental-ingestion-v1.md) | **ADRs](adrs/) | **Pre-implementation checklist:** [checklist](checklists/pre-implementation.md) | **Tasks:** [tasks.md](tasks.md)

## Summary

Add a local operator-managed append-only collection ledger around Feature 008’s existing per-file quality flow. Reuse the existing bounded parser, source blobs, SQLite repository, ordinary quality jobs, worker lease/retry/fencing, per-file datasets and reports. Persist logical collection/run/manifest-occurrence state and generation-scoped event identity/outcomes. The current public upload and scoring paths remain unchanged.

## Technical context and assumptions

| Area | Proposed approach |
|---|---|
| Runtime | Existing Python/FastAPI application, local SQLite and filesystem blob store; no new dependency or service. |
| Input | Local synthetic `csv-transactions-v1` files within existing byte/row/field bounds, named by a closed operator manifest. |
| Execution | Existing quality job and single worker; process manifest source order, only enqueue/reuse the next source after previous reconciliation. |
| Storage | Additive migration after V008 with collection/generation/run/run-source/event/outcome state. No V001–V008 edits. |
| Quality | Existing per-file quality publication remains transaction one. Incremental ledger publication is transaction two; successful quality dataset is reusable if reconciliation crashes. |
| Checkpoint | Source occurrence sequence stored on the generation row and advanced in same transaction as reconciliation outcomes/event inserts. |
| API | No existing HTTP route/schema change. First interface is local CLI plus versioned internal manifest/report. |
| Scoring | No cumulative collection is a dataset; no preparation, prediction, calibration or monitoring behavior changes. |

## Constitution and scope review

This is a separate additive Feature 010. The user explicitly recorded team approval in [approval-decision.md](approval-decision.md). Implementation remains subject to task evidence, independent review and release acceptance. Constitution III requires RED → GREEN → REFACTOR for identity, idempotency, checkpoint, conflict and replay behavior.

**Expected benefit:** a demonstrable, reproducible local incremental data-engineering workflow and explicit understanding of source/event identity and failure recovery.  
**Schedule estimate:** 5–8 focused contributor-days for implementation plus review/integration; uncertainty is medium because integration point in the canonical worker publication path and feature branch reconciliation need confirmation.  
**Risks:** ID/canonicalization ambiguity, larger SQLite state and lock duration, source retention/disk growth, interaction with open Feature 008 integration/review gates, and scope expansion beyond approved modules.  
**Dependencies:** team decisions in spec, Feature 008 source branch access, existing V008 migration/order conventions, immutable source blobs, repository quality publication and retry tests.

## Proposed minimal architecture

```text
Operator manifest (closed JSON; local paths only in CLI)
        │ validate, hash, freeze request digest
        ▼
Collection + generation + logical run + ordered source occurrences
        │ create/reuse next ordinary quality job (existing idempotency)
        ▼
Existing worker → existing parser/quality → existing dataset/row outcomes
        │ Transaction 1: existing atomic quality publication, unchanged
        ▼
Incremental reconciler loads accepted normalized records from dataset/source
        │ Transaction 2: dispositions + event registry + source committed
        │             + generation checkpoint + optional final run state
        ▼
Next quality job submitted idempotently after commit; local run report/lineage
```

Ordinary uploads do not acquire collection semantics. For a linked run, job success means per-file quality succeeded; logical run state means incremental reconciliation succeeded. A crash between transactions leaves a valid per-file dataset and a pending occurrence that can be reconciled again without reparsing or changing its report.

## Storage and transaction plan

1. **Schema/contracts:** additive migration only. Minimal additive entities: `ingestion_collections`, `collection_generations` (including source checkpoint), `ingestion_runs`, `run_sources` (one row per manifest occurrence), `event_registry`, and `incremental_record_outcomes`. Existing `source_blobs`, `jobs`, `datasets`, and `row_outcomes` remain authoritative for bytes, execution and per-file quality. Do not add separate source catalog, run-attempt, checkpoint, or summary snapshot tables unless a reviewed requirement justifies them.
2. **Run admission transaction:** check idempotency key/request fingerprint, lock collection mutation scope, validate active generation/mode, assign contiguous generation source sequences, and persist frozen run/occurrences. Hash/stage blobs with existing BlobStore before database references; safe orphan blobs are possible if admission fails.
3. **Quality transaction:** preserve existing worker quality publication and lease/fence behavior. Do not move collection publication into ordinary quality reports or alter API job semantics.
4. **Reconciliation transaction per source:** assert this is next sequence and the quality job/dataset matches frozen source; classify normalized accepted rows; insert first-seen event keys; write incremental outcomes including links to file outcome; mark occurrence committed; update generation checkpoint; complete logical run if final. Rollback leaves no partial incremental effect.
5. **Queue next:** after reconciliation commits, submit next quality job with deterministic idempotency key. Crash before submission is repaired by run recovery; repeat submission resolves to same job through existing job idempotency.
6. **Rebuild activation:** build new inactive generation from frozen historical source order, reusing verified blobs and compatible per-file datasets but recomputing event dispositions. Verify digest and counts; atomically compare-and-swap collection active generation. Failed build leaves prior generation active.

## Implementation sequence and gates

| Stage | Deliverable | Requirements | Gate / validation |
|---|---|---|---|
| 0. Scope and decisions | Team-approved feature number, owner/scope/priority, identity/fingerprint/conflict/sequence/cancellation/transaction decisions | All | No code/migration work until recorded; retain Feature 008 gates. |
| 1. Contracts and schema | Closed manifest/report; additive minimal schema, constraints, indexes, migration path | FR-001–003, FR-006–008, NFR-004–006 | Contract negative tests and migration upgrade tests; RED business assertions first where missing. |
| 2. Collection and run admission | Namespaced collection, active generation, idempotent frozen run, ordered occurrence admission, serialization | FR-001–003, FR-006 | Same request repeat and conflicting key integration tests; concurrent append/rebuild test. |
| 3. Quality-job orchestration | Reuse blob store and ordinary quality jobs, link jobs to occurrences, resume source work | FR-002, FR-004, FR-010 | Existing quality regressions; crash and repeated job-submission tests. |
| 4. Event registry and reconciliation | Cross-batch classification, immutable first seen, record dispositions, atomic source checkpoint | FR-005–008, FR-010 | RED/GREEN/REFACTOR duplicate/conflict/rollback/checkpoint tests. |
| 5. Late data and lifecycle | Out-of-order acceptance, logical run completion/failure/retry/blocked policy | FR-003, FR-009–010 | Timestamp ordering and restart/concurrency tests. |
| 6. Replay and rebuild | Resume, verification replay, shadow generation and atomic activation | FR-011 | Replay digest, failed activation, and incremental/rebuild equivalence tests. |
| 7. Reports and lineage | Derived local report, safe lineage and privacy filters | FR-007, FR-012, NFR-005–006 | Contract, reconciliation, path/data privacy and lineage tests. |
| 8. End-to-end/review | Synthetic lifecycle and compatibility receipts; review gates remain explicit | All | Full planned test matrix and human review, then Converge. |

No task is complete based only on planned tests. Record actual command, revision, result, limitations and pending human review in evidence and update `next_work.md` after implementation units.

## Test and acceptance approach

Follow RED → GREEN → REFACTOR for missing critical behavior: exact run-idempotency, source repeat, cross-file duplicate/conflict, event-key immutability, checkpoint rollback, crash recovery, serialization, replay and rebuild equivalence. The intended test must fail for the absent behavior, not environment setup. Mechanical additive migration scaffolding does not need artificial RED.

- **Unit:** canonical fingerprint policy, identity classification, manifest digest, state transitions, aggregate count derivation.
- **Contract:** closed versioned manifest/report decoding, negative fields, path-free output and unchanged Feature 008 API/CSV schemas.
- **Integration:** temporary SQLite/blob roots; migration, constraints, transaction rollback, quality-job link/retry, concurrency, lease/fencing, crash recovery, checkpoint and rebuild activation.
- **Regression:** existing upload, quality, storage, worker, lineage, preparation and prediction/replay tests unchanged.
- **End-to-end:** CLI manifest through source quality, cross-batch reconciliation, retry, report/lineage and rebuild equivalence on deterministic synthetic fixtures.

The acceptance/test mapping is normative in [spec.md](spec.md#acceptance-criteria-and-planned-test-mapping); test inventory and RED/GREEN sequence is in [tasks.md](tasks.md).

## Compatibility and migration

- Preserve `csv-transactions-v1`, existing schema/normalization and quality reason/count semantics.
- Preserve existing upload headers/idempotency, job types/status meanings, dataset/report endpoints and public response shapes.
- Preserve preparation/prediction/replay/scoring contracts; do not map a collection ID to `dataset_id` or score a cumulative registry.
- Add internal closed versioned manifest and report contracts only. CLI local paths are not accepted through HTTP.
- Add a new migration after V008; never rewrite historical migrations or existing database rows. Test clean initialization and upgrade from a V008 database.
- Existing uploads remain independent unless named in an explicit collection manifest.

**Reviewed exception:** none proposed. If implementation requires any public API, CSV, quality-count, or scoring-contract change, stop and obtain separate contract review and approval before altering the scope.

## Human review and unresolved decisions

Resolved policy decisions are listed in [approval-decision.md](approval-decision.md). Final feature-number registry reconciliation, technical review, test evidence and release acceptance remain open.

## Implementation boundary

No new infrastructure. Public API and scoring behavior remain unchanged. Feature 008 completion/review gates remain separate and unchanged.
