# Candidate Feature 010 — Incremental synthetic CSV ingestion

**Status:** team-approved for implementation on 2026-12-19; see [approval decision](approval-decision.md). Final human code/contract review remains open.  
**Feature number:** candidate `010`; Feature 009 was used by the historical data-coverage/upload-history proposal in the Feature 008 line. Confirm the canonical registry during convergence.  
**Basis:** [pipeline review](../../docs/data-engineering/current-pipeline-review.md), [incremental design](../../docs/data-engineering/incremental-ingestion-design.md), [implementation plan](../../docs/data-engineering/incremental-implementation-plan.md), and [architecture review](../../docs/data-engineering/incremental-design-review.md).  
**Scope boundary:** additive local ingestion and quality reconciliation for bounded synthetic CSV sources. This proposal does not change Feature 008’s public APIs, CSV contract, per-file quality meaning, preparation/scoring behavior, or model contracts.

**Architecture gate:** this proposal targets Feature 008’s SQLite, content-addressed blob store and single worker. The current checkout does not contain Feature 008; a separate, divergent Feature 007 worktree uses PostgreSQL/MinIO and has recorded limited batch approvals while deferring general CSV row processing. The team must choose the canonical base before implementation. This proposal does not silently port to Feature 007.

## Context and user value

Feature 008 accepts each `csv-transactions-v1` CSV as an independent batch. It already provides bounded parsing and quality checks, immutable content-addressed source blobs, SQLite jobs/datasets/row outcomes, an idempotent upload boundary, a single leased worker, retries and fenced publication. It does not retain event identity across different files. This proposal adds an explicit operator-managed collection so a new file can be reconciled against prior files without rescanning all historical CSV rows or changing ordinary upload behavior.

**Expected benefit:** demonstrate durable incremental ingestion, cross-file event identity, restartable checkpoints, lineage, and deterministic rebuild using the project’s existing local stack.  
**Expected schedule impact:** proposal estimate of 5–8 focused contributor-days after scope approval, with additional time for human review, integration against the canonical Feature 008 branch, and existing independent acceptance gates. This is a planning estimate, not a commitment.  
**Main risks:** incorrect event/source identity assumptions; mismatched decimal canonicalization; coupling incremental state to the existing worker’s quality transaction; inconsistent conflict/abort semantics; limited SQLite single-writer capacity; migration/rebuild complexity.  
**Dependencies:** team scope/priority approval; stable synthetic producer IDs; reviewed policy decisions in §Open decisions; access to the canonical Feature 008 branch; existing source blobs and worker/repository behavior. No new infrastructure is proposed.

## User stories and independent checks

### US1 — Operator appends a source collection (Priority: P1)

As a local operator, I submit a closed ordered manifest of synthetic CSV files and receive a durable logical run whose source-level progress can be resumed.

**Independent check:** submit a new file, restart during processing, and show that the same run continues from its last committed source occurrence without changing existing per-file quality results.

**Acceptance scenarios:**

1. Given a valid ordered manifest, when the operator starts it, then the system creates/resolves one run and retains each source’s existing per-file quality report.
2. Given quality publication succeeded but collection reconciliation did not, when the operator resumes, then the same dataset is reconciled and the checkpoint advances only after atomic ledger publication.

### US2 — Operator understands repeated and conflicting records (Priority: P1)

As a local operator, I can distinguish a repeated request, repeated source file, repeated event, changed event under an existing ID, and distinct IDs with equal values.

**Independent check:** process two overlapping files and a conflicting file; inspect immutable first-seen identity, per-run dispositions, collection counts and lineage.

**Acceptance scenarios:**

1. Given a later file repeats an event ID with the same canonical content, when it is reconciled, then it is counted as a prior duplicate and the first-seen registry row is unchanged.
2. Given a later file reuses an event ID with changed content, when it is reconciled, then a conflict disposition is recorded and the original registry content/provenance remains unchanged.
3. Given equal transaction values with different event IDs, when they are reconciled, then both identities remain distinct.

### US3 — Operator replays or rebuilds reproducibly (Priority: P2)

As a local operator, I can resume an identical run and deliberately rebuild a new generation from frozen historical sources without losing the previous active generation.

**Independent check:** replay a failed run; compare deterministic outcome digests; fail a shadow rebuild and show the old active generation remains active; complete a rebuild and compare it with incremental results.

**Acceptance scenarios:**

1. Given a failed run and the exact same manifest/policy, when resumed, then committed sources are skipped and the next uncommitted source is processed.
2. Given a failed shadow rebuild, when inspected, then the prior active generation remains active.
3. Given the same source order/policy processed incrementally and by full rebuild, when complete, then deterministic business outcome digests match.

## Functional requirements

- **FR-001 — Explicit collection scope.** The operator MUST create/use a collection namespace. Event identity MUST be scoped to a collection and generation; ordinary Feature 008 uploads MUST remain independent unless explicitly included in a manifest.
- **FR-002 — Frozen source manifest.** The operator MUST submit an ordered, closed, versioned manifest of bounded local synthetic CSV sources. Each entry MUST identify producer `source_identity`; the system MUST compute SHA-256 from immutable source bytes. Filename MUST NOT be an identity. Manifest order, mode, schema/normalization/deduplication policy versions and source hashes MUST be frozen by a digest before work starts.
- **FR-003 — Durable logical run.** The system MUST persist a stable `run_id`, collection/generation, append or rebuild mode, manifest/request digests, status and timestamps. A changed request under a reused idempotency key MUST conflict. Recovery MUST resume the same run and frozen inputs.
- **FR-004 — Reuse Feature 008 quality.** Each source MUST use the existing `csv-transactions-v1` parser, normalization and per-file quality path. Existing per-file dataset, row outcomes, reason codes, counts, reports and job semantics MUST remain unchanged.
- **FR-005 — Persistent cross-file event identity.** Within one collection generation, `(event_id)` MUST identify an event. A new valid identity is `new`; the same identity and same canonical fingerprint is `duplicate_prior`; the same identity with a different fingerprint is `conflict_prior`. A conflict MUST NOT replace the first accepted registry entry. Different IDs MUST remain distinct even when canonical values match.
- **FR-006 — Source repeat and identity conflict.** Exact source SHA repeated within a generation MUST be recorded as a no-op occurrence and MUST NOT apply its records twice. Same producer source identity with changed source bytes MUST be rejected/blocked. Different producer identities with identical bytes MUST still not apply the same source twice. Repeated occurrences remain auditable.
- **FR-007 — Incremental outcomes.** The system MUST persist a disposition per source occurrence and logical record, linked to the existing per-file outcome. Collection-level counts MUST distinguish file-level accepted/rejected/within-file duplicate counts from cross-file `new`, `duplicate_prior`, `conflict_prior`, and `duplicate_source` counts.
- **FR-008 — Source-level checkpoint.** Sources MUST reconcile in frozen generation sequence. The checkpoint MUST advance only with successful atomic publication of the source occurrence’s incremental outcomes and registry changes. It MUST identify a fully committed prefix and MUST never advance over an uncommitted occurrence. Duplicate-source no-ops count as committed occurrences.
- **FR-009 — Late and out-of-order records.** A valid unseen event MUST be accepted regardless of event timestamp order. Event time and processing/commit time MUST remain distinct. No event-time watermark or completeness claim is required or permitted in v1.
- **FR-010 — Recovery and idempotency.** Execution MAY occur more than once. Reconciliation MUST be retry-safe: repeating an already committed occurrence MUST NOT create duplicate committed effects. A crash after per-file quality succeeds but before collection reconciliation MUST allow reconciliation to reuse the existing dataset. A failure before reconciliation commit MUST leave the checkpoint and all ledger writes for that occurrence unchanged.
- **FR-011 — Rebuild and replay.** Resume MUST use the same run, manifest and policy. A deliberate full rebuild MUST use a new generation and frozen historical source order, recompute generation event dispositions, and activate only after complete verification. A failed rebuild MUST leave the prior active generation unchanged. Replay verification MUST not mutate active collection state.
- **FR-012 — Local reporting and lineage.** An operator MUST be able to inspect run/generation status, source checkpoint, safe failures, aggregate dispositions and lineage from source blob/hash through existing job/dataset and record outcome. Initial reporting MUST be local CLI/internal only; no new public endpoint is required.
- **FR-013 — No incremental scoring.** Collection state MUST NOT be interpreted as a Feature 008 scoring dataset. Preparation, scoring, calibration, monitoring and their contracts are outside this feature.

## Non-functional requirements

- **NFR-001 — Bounded inputs:** preserve Feature 008’s current 10 MiB/source, 100,000-record, and field limits. Process complete files; no row-offset parser or streaming service.
- **NFR-002 — Determinism:** same immutable ordered sources and policy MUST produce the same business dispositions/digests. Wall-clock timestamps, job UUIDs and retry numbers MUST NOT affect semantic equality digests.
- **NFR-003 — Local reliability:** use SQLite transactions, unique constraints, existing singleton worker lease/fencing and bounded retries. Do not claim end-to-end exactly-once across filesystem and database.
- **NFR-004 — Compatibility:** existing public upload, job, dataset, quality and scoring contracts MUST remain compatible. Additive migration only; never rewrite V001–V008.
- **NFR-005 — Privacy:** do not put raw transaction/account values or local absolute paths in logs, errors, CLI summaries, or any API output. Store only hashes, IDs, safe reason codes, required existing quality data and minimal event fingerprints/provenance.
- **NFR-006 — Auditability:** preserve immutable source blobs, manifest digest, policy versions, run/source/job/dataset references and first-seen event provenance. Reports MUST state their aggregation scope.
- **NFR-007 — Resource fit:** use existing local SQLite/blob storage and one worker. No Kafka, Spark, Redis, cloud queue/object store, distributed locks or multi-node worker is justified by current requirements.

## Invariants

1. A generation checkpoint references only a contiguous, committed prefix of its source occurrences.
2. A source occurrence cannot be marked committed unless all its incremental record outcomes and event-registry inserts have committed in the same SQLite transaction.
3. A conflicting event never overwrites or mutates the original accepted registry fingerprint/provenance.
4. Same immutable manifest/policy/idempotency key resolves to the same logical run; a different request under that key conflicts.
5. Retrying a committed source/run cannot create a second committed occurrence or second event effect.
6. Every event-registry row has exactly one first-seen source/record provenance within its collection generation.
7. Different event IDs are not collapsed solely because content fingerprints match.
8. Existing per-file quality counts remain unchanged and continue to satisfy `source_count = accepted_count + rejected_count + duplicate_count`.
9. Collection disposition counts are separate from the existing per-file quality counts; reports never add cross-file duplicates into historical `duplicate_count`.
10. No uncommitted source is included in a run’s committed checkpoint or completed generation digest.
11. An inactive/failed rebuild cannot change the collection’s active-generation pointer.
12. Event time does not advance or retreat source checkpoints; no late record is dropped by a watermark.
13. Existing HTTP and scoring contracts remain unchanged; no score is generated by incremental ingestion.
14. Only existing safe job failures, policy codes and digests may be reported; raw transaction data and local paths remain private.

## Key entities

- **Collection:** stable synthetic event-identity namespace and active generation pointer.
- **Generation:** isolated event registry and contiguous source-occurrence checkpoint; a rebuild creates a new generation.
- **Logical ingestion run:** idempotent operation bound to a frozen manifest, policy and mode.
- **Run source occurrence:** one ordered appearance of a source in a manifest, linked to immutable source bytes and an ordinary quality job.
- **Event registry row:** first accepted event identity, canonical fingerprint and source/record provenance for one generation.
- **Incremental record outcome:** collection disposition linked to the source occurrence and existing file-level row outcome.

## Measurable success criteria

- **SC-001:** Identical manifest/policy inputs produce one stable logical run identity; changed content under its idempotency key produces a conflict.
- **SC-002:** For every committed occurrence, incremental outcomes, event registry changes, occurrence status and generation checkpoint are transactionally consistent; injected rollback leaves the prior committed prefix intact.
- **SC-003:** All repeated/conflicting/different-ID scenarios produce the specified dispositions without changing first-seen event state or existing per-file counts.
- **SC-004:** Recovery after every documented crash boundary produces no duplicate committed effect and preserves a contiguous checkpoint.
- **SC-005:** Failed rebuild leaves old generation active; successful rebuild and incremental processing of the same ordered sources/policy produce equal business digests.
- **SC-006:** Existing HTTP/CSV/quality/scoring contract regressions pass unchanged; no incremental scoring rows are produced.
- **SC-007:** Run/report lineage counts reconcile to stored outcomes and contain no raw transaction values or local absolute paths.

## Acceptance criteria and planned test mapping

| Acceptance ID | Measurable acceptance criterion | Requirement(s) | Planned test(s) |
|---|---|---|---|
| AC-001 | New collection/run accepts a closed ordered manifest, freezes its digest and creates no run on invalid manifest. | FR-001–003, NFR-002 | CT-01, IT-01 |
| AC-002 | Same key/request resolves same run; same key with changed source/order/policy conflicts without mutation. | FR-003, NFR-003 | UT-01, IT-02 |
| AC-003 | Existing quality parser/report outputs for identical CSV are unchanged on both ordinary and manifest-linked jobs. | FR-004, NFR-004 | REG-01, IT-03 |
| AC-004 | Exact source repeat and same identity/same bytes are recorded no-op; same identity/changed bytes blocks; same bytes under another identity still applies once. | FR-006 | UT-02, IT-04 |
| AC-005 | Cross-file same-ID/same-fingerprint becomes prior duplicate; same-ID/changed-fingerprint becomes conflict; original event remains unchanged; different ID/equal facts is new. | FR-005 | UT-03, IT-05, IT-06 |
| AC-006 | Source N+1 checkpoint is not visible until all its dispositions/registry writes commit; injected rollback leaves prior checkpoint and no partial source writes. | FR-008, FR-010, invariants 1–2 | IT-07, IT-08 |
| AC-007 | Crash after quality publication but before reconciliation resumes from the existing dataset; crash after reconciliation commit does not duplicate effects. | FR-010 | IT-09, IT-10 |
| AC-008 | Event older/out-of-order by event time is retained; checkpoint follows source sequence and retry has same disposition. | FR-009, invariant 12 | UT-04, IT-11 |
| AC-009 | Concurrent append/rebuild admission serializes at collection scope and cannot create two writers or stale generation activation. | FR-003, FR-011, NFR-003 | IT-12 |
| AC-010 | Failed rebuild preserves old active generation; successful rebuild switches once after digest/count verification. | FR-011 | IT-13, E2E-02 |
| AC-011 | Replay with frozen inputs reproduces deterministic outcome digest and leaves active state unchanged. | FR-011, NFR-002 | IT-14, E2E-01 |
| AC-012 | Run report reconciles to persisted dispositions and lineage resolves blob → job → dataset → source record without raw data/path leakage. | FR-007, FR-012, NFR-005–006 | CT-02, IT-15, REG-02 |
| AC-013 | Existing CSV, HTTP, quality, preparation, prediction and replay contracts pass unchanged; no score rows are produced by this feature. | FR-004, FR-013, NFR-004 | REG-01, REG-03, E2E-01 |
| AC-014 | Same ordered source set yields equal deterministic event/outcome digest via incremental append and clean full rebuild. | FR-011, NFR-002 | E2E-02 |
| AC-015 | The feature uses existing local SQLite/blob/worker infrastructure and current input bounds; it adds no runtime service or dependency. | NFR-001, NFR-007 | REG-01, REG-04 |

### Requirement-to-acceptance/test traceability

| Requirement | Acceptance criteria | Planned tests |
|---|---|---|
| FR-001 | AC-001, AC-009 | CT-01, IT-01, IT-12 |
| FR-002 | AC-001, AC-004 | CT-01, IT-01, IT-04 |
| FR-003 | AC-001, AC-002, AC-009 | UT-01, IT-01, IT-02, IT-12 |
| FR-004 | AC-003, AC-013 | IT-03, REG-01 |
| FR-005 | AC-005 | UT-03, IT-05, IT-06 |
| FR-006 | AC-004 | UT-02, IT-04 |
| FR-007 | AC-005, AC-012 | UT-03, CT-02, IT-05, IT-06, IT-15 |
| FR-008 | AC-006, AC-007 | IT-07, IT-08, IT-10 |
| FR-009 | AC-008 | UT-04, IT-11 |
| FR-010 | AC-002, AC-006, AC-007 | UT-01, IT-02, IT-07–IT-10 |
| FR-011 | AC-009–AC-011, AC-014 | IT-12–IT-14, E2E-02 |
| FR-012 | AC-012 | CT-02, IT-15, REG-02 |
| FR-013 | AC-013 | REG-03, E2E-01 |
| NFR-001 | AC-015 | Existing parser/upload limit regression in REG-01 |
| NFR-002 | AC-001, AC-011, AC-014 | UT-01, UT-03, IT-14, E2E-02 |
| NFR-003 | AC-006, AC-007, AC-009 | IT-07–IT-10, IT-12 |
| NFR-004 | AC-003, AC-013 | REG-01, REG-03 |
| NFR-005 | AC-012 | CT-02, IT-15, REG-02 |
| NFR-006 | AC-012 | IT-15, REG-02 |
| NFR-007 | AC-009, AC-015 | IT-12, REG-04 |

## Resolved decisions and implementation bounds

- Team approval, architecture base and technical policy choices are recorded in [approval-decision.md](approval-decision.md). The selected base is Feature 008; event identity is collection+generation+event ID; canonical content reuses the existing exact canonical payload; conflicts preserve first-seen data and produce `succeeded_with_conflicts`; source sequence is manifest order; unfinished mutations serialize per collection; retry resumes the same frozen run; no post-admission cancel or automated retention applies in v1.
- Candidate number 010 is supported by historical Feature 009 usage and remains subject to the canonical registry check at convergence.
- Owner is team-owned; an individual delivery owner was not identified in the approval message and remains an operational assignment.
- Current per-file limits are preserved; manifest maximum is 100 source occurrences. Cumulative generation storage has no automated purge and is not production scale.

## Out of scope

Real/customer data, arbitrary CSV schemas, source auto-discovery, CDC/event streaming, event-time watermarks, upserts/corrections, cross-collection/global dedupe, multi-tenant concurrency, distributed workers, new infrastructure, public incremental API/UI, incremental feature preparation/scoring, model training, calibration/evaluation changes, monitoring changes, and changes to Feature 008’s open review gates.
