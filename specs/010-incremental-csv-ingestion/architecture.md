# Proposed architecture — candidate Feature 010

**Status:** proposal only; the architecture baseline and feature scope are not approved. This document assumes the Feature 008 implementation at `6e171e5` solely to make the proposal concrete.

## Context and boundary

Feature 008 treats uploads as independent bounded batches. The proposed extension adds an explicitly opted-in collection namespace, persistent event identity across source files, a source-sequence checkpoint, and rebuildable generations. Ordinary CSV uploads continue through the existing path. The implementation remains local and uses Feature 008's SQLite database, immutable content-addressed blobs, quality jobs, worker lease/fencing, datasets and row outcomes. It adds no service or runtime dependency.

The Feature 007 platform worktree is divergent and describes PostgreSQL/MinIO/platform-worker components. Its recorded approvals are bounded to specific tasks; the records defer general CSV row processing. They do not approve this feature or authorize combining its components with Feature 008. Team selection of a canonical base and scope approval are prerequisites.

## Data flow

```mermaid
flowchart LR
  O[Local operator] --> M[Closed ordered manifest]
  M --> R[Run admission and idempotency]
  R --> S[Immutable source blob]
  S --> J[Existing Feature 008 quality job]
  J --> D[Existing dataset and row outcomes]
  D --> T[Atomic source reconciliation transaction]
  T --> E[Generation event registry]
  T --> Q[Incremental dispositions and checkpoint]
  Q --> P[Derived local report and lineage]
  Q --> G[Verified generation activation on rebuild]
```

The manifest freezes source order, source identity, computed byte digest, processing mode and policy versions. A run source is an occurrence in that manifest, not a new source catalog. Quality processing completes using the current parser and publishes the same per-file report as today. Reconciliation reads accepted normalized records plus existing file outcomes. One SQLite transaction writes the occurrence dispositions, inserts previously unseen event identities, marks the occurrence committed and advances the generation checkpoint. Only after this transaction is the next ordinary quality job submitted using existing job idempotency. If the process stops between quality publication and reconciliation, recovery reuses the completed dataset; if it stops after reconciliation commit, retry sees the committed occurrence and does not repeat effects.

Append and rebuild mutations serialize per collection. Append targets the active generation. Rebuild writes to a new inactive generation and only changes the active pointer after completion, count/digest verification and a compare-and-swap transaction. Verification replay reads frozen inputs into isolated results and does not mutate the active ledger.

## Responsibilities and proposed persistence

See [data model](data-model.md) for keys, relationships and constraints. Existing `source_blobs`, `jobs`, `datasets`, and `row_outcomes` remain authoritative for bytes, per-file execution, file quality and existing reports. The proposed additive model has six entities: collections, generations, logical runs, manifest source occurrences, event registry, and incremental record outcomes. It deliberately omits a source catalog, independent checkpoint table, run-attempt table, cached summary, and new queue: current requirements do not justify their duplicated state.

The generation row owns the contiguous source-sequence checkpoint. A run represents the logical request and remains stable over job retries. Existing job attempts, leases and fencing represent execution attempts for each per-file quality job. Whether separate run-attempt audit is needed is unresolved; add one only for a reviewed requirement that existing job evidence cannot satisfy.

## Identity, idempotency and quality semantics

Run idempotency binds `(collection_id, idempotency_key)` to a digest of the complete ordered request. Same key and same digest returns the same logical run; same key and changed request conflicts. Source SHA-256 identifies exact bytes and reuses immutable blobs; producer source identity detects changed bytes under a claimed source identity; manifest `(run_id, ordinal)` identifies an occurrence. Event identity is `(collection, generation, event_id)`, while a versioned canonical fingerprint compares normalized transaction content. These identities solve different problems and are not interchangeable.

Only accepted rows from the existing quality output enter the event registry. Existing within-file duplicate and rejected rows retain their current quality outcomes and are not silently reclassified. Cross-file dispositions are separate counts. Conflicting content under an accepted event identity is recorded as conflict and never overwrites the first accepted registry row. Distinct event IDs remain distinct even if values match. Exact event-key scope, canonical decimal encoding, and conflict run status are open decisions in the specification.

Event time is descriptive; source sequence is the checkpoint order. A valid unseen older event is accepted. There is no event-time watermark and no claim of event-time completeness. Processing time is retained for operations but omitted from deterministic result digests.

## Transaction and recovery boundary

1. Existing Feature 008 quality work and its dataset/report publication remain unchanged and transactional as currently implemented.
2. Incremental reconciliation is a second SQLite transaction. Before writes, it verifies the expected next source sequence and completed job/dataset. It atomically persists all per-record dispositions and event registry inserts, source occurrence completion, checkpoint advancement, and any terminal run transition justified by that occurrence.
3. Rebuild activation is a separate short transaction after verification. It compares the expected prior active generation and swaps the pointer once.
4. Queue submission is an idempotent side effect after commit. Recovery can derive and resubmit the same next job from the run manifest and checkpoint.

This is at-least-once execution with idempotent committed effects, not end-to-end exactly-once across SQLite and the filesystem. Immutable blobs can be orphaned if database admission fails; existing blob garbage-collection policy must be inspected and preserved. SQLite remains a single-writer local store; this design does not promise distributed concurrency.

## Compatibility and migration

The proposal preserves existing CSV, HTTP, quality-report, preparation, scoring, calibration and replay contracts. The new manifest/report are internal local contracts (CLI or internal module); no existing endpoint is widened. The migration is additive after V008, with foreign keys, uniqueness checks and indexes only for the approved entities. Existing migration files and historical rows are not rewritten. Upgrade from a populated V008 database and clean initialization must both be verified before implementation acceptance. No migration is part of this proposal.

## Operational reporting

Reports are derived from durable run-source and outcome rows. File-quality totals and collection dispositions are separately named and scoped. Lineage resolves collection → generation → run → occurrence → blob/job/dataset → file row outcome → event fingerprint/disposition and first-seen occurrence. Output excludes raw transaction/account values, absolute local paths and exception text. Reports distinguish run deltas from generation totals and represent unresolved checkpoint/failure state explicitly.

## Design decision summaries

| Decision | Selected proposal | Alternatives | Trade-off and what reviewers should verify |
|---|---|---|---|
| Architecture base | Feature 008 local SQLite/blob/worker | Feature 007 PostgreSQL/MinIO platform; hybrid | Matches explicit reuse requirements and current bounded workload. Team must choose canonical branch; do not infer Feature 007 approvals cover this parser/ingestion scope. |
| Run and attempt identity | One durable logical run; existing job attempts | New run-attempt table / new worker queue | Avoids duplicate retry state. Verify existing job fencing and source-to-job recovery are sufficient for audit needs. |
| Source identity | Exact byte hash plus producer identity plus manifest occurrence | Filename/path identity; content hash only | Separates byte reuse, producer claims and ordered appearances. Requires stable producer IDs and safe local source resolution. |
| Event equality | Event ID plus versioned canonical normalized fingerprint | Content-only dedupe; mutable upsert | Preserves distinct events and immutable first-seen evidence. Canonical Decimal and optional-field rules need human review. |
| Checkpoint | Contiguous manifest source sequence stored on generation | Event-time watermark / separate checkpoint table | Simple restart boundary, supports late data. Does not claim event-time completeness; verify one serialized writer. |
| Publication | Existing quality transaction then atomic reconciliation transaction | Combine both transactions; outbox/service | Reuses current quality semantics and allows recovery by dataset reuse. A visible quality-success/collection-pending interval remains. |
| Rebuild | Shadow generation then verified active-pointer swap | In-place truncate/recompute | Failed rebuild cannot damage active state; retains historical generations and consumes local storage. |
| Concurrency | One mutating run per collection using SQLite transaction admission | Parallel writers/distributed lock | Fits single worker/SQLite and lowers race complexity; throughput is intentionally bounded. |
| API | Local internal manifest/report contract | New HTTP endpoint | No public API migration. CLI path safety and operator experience still need design. |
| Quality counts | Preserve existing file counts; separate incremental counts | Redefine duplicate/accepted totals | Protects historical consumers; reports contain more distinct measures. |

Detailed approval questions and recommendations are in [pre-implementation checklist](checklists/pre-implementation.md). The architecture may be frozen only after the decisions there are recorded.
