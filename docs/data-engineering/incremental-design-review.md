# Incremental ingestion design review

**Review date:** 2026-12-19  
**Status:** review only; no implementation or migration is authorized.  
**Checkout:** `docs/feature-008-pipeline-review` at `bee6ff9`; working tree contains the three prior data-engineering documents and a `next_work.md` planning update.  
**Feature 008 source checked:** `origin/feature/csv-mlops-pipeline` at `6e171e5af2b0ce5a978a22adc330a33ae763e462`. Its tree contains the Feature 008 spec/plan/tasks, V001–V008 migrations, implementation, tests and evidence. The current remote ref is exactly `6e171e5`; `git diff 6e171e5 origin/feature/csv-mlops-pipeline` is empty. Thus the feature is present in the referenced Git history but **not checked out in this branch**, and no changes since the reviewed revision were found. This is a point-in-time ref check, not a hosted PR merge-readiness check.

## 1. Review summary and identified inconsistencies

The proposed behavior is viable for the current bounded local workload, but the proposed relational model and transaction description carry more concepts than the workload needs and have unresolved identity and lifecycle semantics. Reuse the existing quality jobs, datasets, row outcomes, source blobs, job retry count, execution lease and SQLite transactions. Add only collection/generation/run state, source manifest occurrences, a persistent event index, and source-level incremental outcomes. Put the checkpoint on the generation row rather than in a separate table. Defer independent run-attempt storage, a source catalog, stored summary snapshots, dedicated checkpoint table, API work and distributed execution.

| Inconsistency or duplication | Why it matters | Recommended resolution |
|---|---|---|
| Quality processing is described as both atomically committed with incremental records/checkpoint and separately committed before reconciliation (design §3, §7 failure matrix, §5 step 6). | These are different failure guarantees and require different worker/repository changes. The existing worker publishes a normal quality dataset and row outcomes through its repository publication path. | Use two explicit transactions: (A) preserve the existing quality job transaction; (B) reconcile that completed dataset into the collection ledger, with event inserts, per-record dispositions, source occurrence completion and generation checkpoint in one transaction. Run completion occurs with the last occurrence reconciliation. A crash between A and B is recoverable: the quality job/dataset remains valid and the run retries only B using that dataset. Do not claim cross-stage atomicity. |
| `collection_sources` and `ingestion_run_sources` distinguish source objects from manifest occurrences, but the exact reusable object boundary is unclear. | A source digest, a producer’s source identity and a manifest occurrence are different identities. Conflating them makes repeated files and rebuild manifests hard to represent. | For this bounded workflow, persist one row per manifest occurrence (`run_sources`), with `run_id`, ordinal, generation sequence, producer source identity, blob digest, job reference and status. Repeated source occurrences are separate rows, but reference the same blob and, when already quality-processed, the original job/dataset. Apply source-identity conflict checks against prior occurrences in the same collection/generation. Add a source catalog only if independent source registration/reuse becomes a real requirement. |
| Proposed `source_identity` rules are simultaneously “unique source identity”, “same identity/same hash can recur”, and separate duplicate-by-hash behavior. | A uniqueness constraint directly on source identity would disallow repeated manifest occurrences; application-only ambiguity risks conflicting bytes being silently accepted. | Define source identity as producer metadata and occurrence attribute, not occurrence primary key. Policy: same `(collection, generation, producer_source_identity)` and same SHA is a repeat; same identity with different SHA is a conflict. Different identities with same SHA are an exact content repeat. Record each occurrence, but do not apply it twice. Enforce by scoped query/constraint strategy and one SQLite write transaction. |
| Manifest ordinal, source sequence and generation checkpoint are used as if interchangeable. | Manifest ordinal restarts for every run; a collection checkpoint spans runs; source sequence may count only unique files or every occurrence. A duplicate no-op can otherwise create holes or ambiguity. | Define `run_sources.ordinal` as 1-based order within one frozen manifest and `generation_sequence` as the monotonic commit order of **every occurrence**, including exact-source no-ops. Assign contiguous generation sequence when an append run is admitted. `generations.last_committed_sequence` is the committed prefix. Require the next occurrence to be exactly checkpoint+1. Rebuild generations start at 1. |
| A separate `collection_checkpoints` row duplicates generation identity and lifecycle state. | With one sequential mutation per collection, there is only one cursor per generation. A second table adds foreign keys and another update that must remain in sync. | Store `last_committed_sequence` on `collection_generations`; resolve the source digest through the corresponding `run_sources` row. Add an index on `(generation_id, generation_sequence)` and a guard in the transaction. A separate checkpoint entity is justified only if checkpoint history/partitioning is required. |
| `ingestion_run_attempts` duplicates worker attempt tracking without defining what constitutes a logical run attempt. | A run may process several source jobs. A run-level attempt is not equivalent to `jobs.attempt`; adding both creates two retry counts and ambiguous recovery ownership. | For v1, treat the durable logical `ingestion_runs` row as stable across recovery and reuse each existing source quality job’s attempt/fence state. Keep run state, last error code and timestamps on the run. Add an append-only run-attempt table only if operators need distinct whole-run invocations and audit requirements that existing job receipts cannot provide. |
| `collection_generation_summary` or stored run reports duplicate deterministic aggregates. | Counts are derivable from immutable `run_sources` and record outcomes; persisted totals can drift from the ledger. | Derive v1 reports from outcome/source tables in a consistent read transaction. Persist only if measured report cost or a frozen report snapshot requirement justifies it, and then bind it to an outcomes digest. |
| `active_generation`, generation state, one-active-run-per-generation and concurrent rebuild behavior lack a single serialization rule. | A rebuild on generation N+1 could activate over an append that changed generation N after the rebuild snapshot began, losing events from the newly active view. | Serialize all collection mutations, including append and rebuild, with one active mutation per **collection**, not merely per generation. In v1, SQLite’s `BEGIN IMMEDIATE` plus a partial unique active-run constraint can enforce admission. Rebuild reads a frozen source manifest and switches `active_generation` with compare-and-swap only after successful verification. No concurrent append while rebuild is running. |
| Rebuild activation and checkpoint definition conflict with reusing historical source rows/datasets. | Rebuild occurrence sequence is new-generation-specific; source file and quality dataset are reusable immutable artifacts, but registry outcomes must be recomputed under the new generation. | Reuse `source_blobs` and completed quality `datasets`; create new `run_sources` occurrences for the rebuild’s new generation sequence and recompute event dispositions. Never copy old generation registry outcomes as if they were recomputed. |
| `event_registry` proposes a canonical payload/fingerprint, while the design says not to persist a general transaction table. | Persisting a full payload duplicates source/canonical facts and increases sensitive-data retention; a fingerprint alone cannot reconstruct a transaction. | Store event key, canonical fingerprint, event time if needed for a defined report, and first-seen provenance (`run_source`, record number, dataset). Do not store account/transaction payload in the registry. Resolve values through the immutable source dataset/blob when needed. |
| Fingerprint canonicalization claims “exact decimal strings” but equality of `10.0` and `10.00` is unresolved. | Equivalent numeric values may be treated as conflict depending on serialization scale, and changing this later changes persistent identity behavior. | Freeze a canonicalization policy version and a reviewed table of examples before schema/task approval. Reuse the existing normalized accepted-record canonical serialization where possible; do not independently reimplement amount formatting. Make policy version part of run/generation identity. |
| “At-least-once plus SQLite uniqueness gives effectively-once” is stated broadly. | Unique event identity does not ensure every occurrence/report/job effect is once; it only guards selected durable effects. | State the guarantee narrowly: source reconciliation is retryable, and each committed generation occurrence/event has one durable database disposition under the selected keys. Worker execution remains at least once. Blob write and SQLite commit are not one atomic resource. |
| “Completed quality job” is treated as an incremental publication prerequisite, but the proposal also expects incremental failure to fail the job. | This changes an existing job’s completion semantics and may make an already valid per-file quality report appear failed or require second publication state. | Keep existing job meaning: it reports per-file quality completion. The logical ingestion run reports incremental reconciliation and collection completion. If the CLI blocks until reconciliation, it may report run state separately; do not change the public job contract. |
| Source-only checkpoint and no watermark are consistent, but proposed `late` counts depend on a maximum event time not otherwise required. | A “late” metric requires a stable baseline and policy, and system clock timestamps should not alter deterministic business digests. | Accept out-of-order events with no watermark and no mandatory `late` label in v1. If useful, define late relative to the maximum event time among prior committed valid events, compute it deterministically, and exclude processing timestamps from semantic digest. This is optional reporting, not ingestion logic. |

## 2. Relationships and keys

Existing entities remain authoritative for file quality and worker execution:

- `source_blobs(digest)` owns exact immutable bytes.
- `jobs(id)` owns a single stage request, bounded attempt count, lease fencing, status and optional `dataset_id`.
- `datasets(id)` and `row_outcomes(dataset_id, record_number)` own immutable per-file quality results.

The additive logical model should use these ownership rules:

- Collection owns deduplication namespace and active generation pointer.
- Generation owns the event registry namespace, append sequence and checkpoint.
- Run owns one frozen ordered manifest and mode (append or rebuild).
- A run source is a **manifest occurrence**, not a file identity. It references the source blob and ordinary quality job; dataset is obtained from `jobs.dataset_id`, avoiding a duplicate dataset foreign key.
- Event registry owns one first-seen event key/fingerprint per generation.
- Incremental outcome owns a disposition for each valid/invalid record in each source occurrence. Existing `row_outcomes` remains untouched.
- Job attempts/leases remain in existing job/lease machinery. No duplicate `ingestion_run_attempts` in the minimal design.

### Minimal additive schema proposal

This is a design outline, not migration SQL. Exact enum/check syntax should follow the canonical Feature 008 migration conventions.

| Table | Primary key and essential constraints | Relationships / indexes | Need and deferred behavior |
|---|---|---|---|
| `ingestion_collections` | `collection_id` PK; stable namespace; `active_generation` nullable | Unique namespace if one collection per namespace; active generation FK scoped to same collection (enforced with composite key) | Required namespace and active pointer. No user/tenant abstraction. |
| `collection_generations` | PK `(collection_id, generation_no)`; status; `last_committed_sequence >= 0`; policy digest; optional `rebuild_of_generation` | FK to collection; index/unique partial index to ensure at most one active generation per collection | Holds generation state/checkpoint; no checkpoint table. Keep old generations immutable after superseded. |
| `ingestion_runs` | `run_id` PK; collection/generation FK; idempotency key; frozen manifest digest; mode; status; timestamps; stable request fingerprint; optional replay/rebuild reference | Unique `(collection_id, idempotency_key)`; partial unique index on `collection_id` for statuses that hold the mutation lock; index `(collection_id,generation_no,status)` | Durable operation and state. Do not add run attempts in v1. Exact same key/digest resolves; changed digest conflicts. |
| `run_sources` | PK `(run_id, ordinal)`; `ordinal >= 1`; `generation_sequence`; producer source identity; source SHA; status; nullable `quality_job_id`; safe failure code; commit time | FK run; FK `source_sha256 → source_blobs.digest`; FK job; unique `(collection_id,generation_no,generation_sequence)` may require storing scope columns or a unique generation sequence via generation-scoped helper key; index on job and sequence | One row per manifest occurrence including source repeats; source sequence is assigned contiguously. Do not store `dataset_id` separately; join from job. A rebuild gets new occurrences. |
| `event_registry` | PK `(collection_id,generation_no,event_id)`; canonical fingerprint; first run/source ordinal/record number | Composite FK to generation; FK to first `run_sources`; optionally FK to dataset only if a stable direct dataset link is useful; index by first source for lineage | Required cross-batch identity. No payload copy and no upsert. |
| `incremental_record_outcomes` | PK `(run_id, source_ordinal, record_number)`; disposition enum; event ID nullable; content fingerprint nullable; matched first-seen source reference nullable | FK to `run_sources`; optional FK to `row_outcomes` composite `(dataset_id,record_number)` is difficult without dataset id in row; use run_source→job→dataset join or store dataset_id with FK if needed. Index `(run_id, disposition)` and event ID | Required per-record audit and report counts. Include valid accepted rows and source quality rejects; define treatment of within-file duplicates so no counts are double-counted. |

**Relationship note:** SQLite cannot express every scoped relationship cleanly without carrying redundant scope columns into child rows. Prefer composite candidate keys and composite FKs where practical. If a `run_sources` row repeats collection/generation keys for uniqueness, enforce consistency with a composite FK back to `(ingestion_runs.run_id, collection_id, generation_no)`. Do not rely on application-only foreign-key consistency for registry provenance.

No separate `collection_sources`, `ingestion_run_attempts`, `collection_checkpoints`, or summary/report table is needed for the present single-worker workload. If a source catalog later becomes necessary, it should identify reusable source artifacts and remain distinct from run-source occurrences.

### Entity relationship diagram

```mermaid
erDiagram
    INGESTION_COLLECTIONS ||--o{ COLLECTION_GENERATIONS : has
    INGESTION_COLLECTIONS ||--o{ INGESTION_RUNS : serializes
    COLLECTION_GENERATIONS ||--o{ INGESTION_RUNS : targets
    INGESTION_RUNS ||--|{ RUN_SOURCES : freezes
    SOURCE_BLOBS ||--o{ RUN_SOURCES : supplies
    JOBS o|--o{ RUN_SOURCES : processes
    JOBS ||--o| DATASETS : publishes
    DATASETS ||--|{ ROW_OUTCOMES : describes
    COLLECTION_GENERATIONS ||--o{ EVENT_REGISTRY : indexes
    RUN_SOURCES ||--o{ INCREMENTAL_RECORD_OUTCOMES : classifies
    EVENT_REGISTRY o|--o{ INCREMENTAL_RECORD_OUTCOMES : matched_by

    INGESTION_COLLECTIONS {
      text collection_id PK
      text namespace UK
      int active_generation
    }
    COLLECTION_GENERATIONS {
      text collection_id PK,FK
      int generation_no PK
      text status
      int last_committed_sequence
      text policy_digest
    }
    INGESTION_RUNS {
      text run_id PK
      text collection_id FK
      int generation_no FK
      text idempotency_key
      text manifest_digest
      text mode
      text status
    }
    RUN_SOURCES {
      text run_id PK,FK
      int ordinal PK
      int generation_sequence
      text source_identity
      text source_sha256 FK
      text quality_job_id FK
      text status
    }
    EVENT_REGISTRY {
      text collection_id PK,FK
      int generation_no PK,FK
      text event_id PK
      text fingerprint
      text first_source_ref FK
    }
    INCREMENTAL_RECORD_OUTCOMES {
      text run_id PK,FK
      int source_ordinal PK,FK
      int record_number PK
      text disposition
      text event_id
      text fingerprint
    }
    SOURCE_BLOBS {
      text digest PK
    }
    JOBS {
      text id PK
      text status
      int attempt
      text dataset_id FK
    }
    DATASETS {
      text id PK
      text source_digest FK
      text quality_digest
    }
    ROW_OUTCOMES {
      text dataset_id PK,FK
      int record_number PK
      text outcome
    }
```

The diagram intentionally reuses existing Feature 008 entities; it does not propose replacements for `jobs`, datasets, blobs or file-level row outcomes.

## 3. State diagrams

### Run lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued: validate and freeze manifest
    queued --> running: acquire collection mutation slot
    running --> waiting_for_quality: submit/reuse next quality job
    waiting_for_quality --> waiting_for_quality: quality job retry/restart
    waiting_for_quality --> reconciling: quality job succeeded with dataset
    reconciling --> running: occurrence transaction committed; more sources
    reconciling --> succeeded: final occurrence committed
    running --> failed_retryable: bounded execution/transient store failure
    failed_retryable --> running: retry same run and frozen digest
    running --> blocked: source/policy/identity conflict needs operator action
    blocked --> running: explicit resolution with same frozen inputs
    running --> failed_terminal: explicit abort/terminal failure policy
    succeeded --> [*]
    failed_terminal --> [*]
```

The final state vocabulary and whether `blocked` holds the collection mutation slot require team approval. A blocked run should not silently allow later appends to bypass its uncommitted source sequence. The simplest v1 is to retain the slot until the run is resumed or explicitly terminated; termination semantics must define skipped sequence handling.

### Generation checkpoint

```mermaid
stateDiagram-v2
    [*] --> PrefixN: last_committed_sequence = N
    PrefixN --> QualityPending: next occurrence N+1 has queued/running job
    QualityPending --> PrefixN: quality fails before dataset publication
    QualityPending --> QualityReady: existing quality transaction commits dataset/job
    QualityReady --> PrefixN: reconciliation rolls back; retry from same dataset
    QualityReady --> PrefixNPlus1: event outcomes + registry + occurrence + checkpoint commit atomically
    PrefixNPlus1 --> QualityPending: next occurrence exists
    PrefixNPlus1 --> RunComplete: final occurrence / rebuild verification
    RunComplete --> ActiveGenerationSwap: rebuild only; compare-and-swap
    ActiveGenerationSwap --> [*]
```

`last_committed_sequence` advances only in the reconciliation transaction. Quality success alone does not advance the incremental checkpoint. For a rebuild, the old active generation remains active until all new-generation occurrences reconcile and deterministic verification succeeds.

## 4. Transaction boundaries and recovery

### Recommended boundary

**Transaction 0 — source blob staging (existing behavior):** store/verify the immutable SHA-addressed blob. Filesystem rename and SQLite metadata are not one atomic resource; orphan blobs are safe and existing storage behavior already accounts for this.

**Transaction 1 — ordinary quality job (preserve existing path):** current worker parses and validates the complete bounded CSV. Existing repository publication atomically writes dataset metadata, row outcomes, successful job state and lease completion after fencing checks. Existing HTTP/API quality semantics stay unchanged. Do not enlarge this transaction to include collection work unless the canonical worker publication boundary can demonstrate a safe, isolated extension with no behavior change for ordinary jobs.

**Transaction 2 — incremental reconciliation (new):** verify job is successful and dataset/source/policy match frozen manifest; assert it is the next generation sequence; classify accepted normalized events; insert event registry winners; write all incremental dispositions; mark occurrence committed; advance `generation.last_committed_sequence`; update run state if final. These changes commit or roll back together. A unique-key collision is reread and classified as same-content duplicate or changed-content conflict; never overwrite.

**Queue next source:** after transaction 2, request/create the next existing quality job with a deterministic idempotency key derived from run/occurrence. If the process crashes before enqueue, run recovery sees the next incomplete occurrence and repeats the same submission; existing job idempotency returns the already-created job or creates exactly one. Do not require the enqueue to be part of the reconciliation transaction. This reduces coupling and avoids a partial “checkpoint plus queue publication” invariant.

### Recovery matrix

| Crash/failure point | Durable state | Recovery behavior |
|---|---|---|
| Before blob is durable | no source occurrence accepted | retry manifest submission |
| Blob stored, run/source transaction not committed | safe orphan blob possible | verify/reuse digest; create occurrence on retry |
| Quality job fails before publish | no dataset; generation checkpoint unchanged | existing worker retry/failure rules; retry same source job |
| Quality transaction commits, process dies before reconciliation | completed per-file dataset/job; occurrence not committed; checkpoint unchanged | resume run, obtain dataset from existing job, execute only transaction 2 |
| Reconciliation transaction fails | no incremental outcomes, event winners, occurrence completion or checkpoint advance from this occurrence | retry transaction 2 against same immutable dataset |
| Reconciliation commits, acknowledgement lost | all incremental effects and checkpoint are durable | compare occurrence sequence to checkpoint and skip; no duplicate event effect |
| Crash after reconciliation before next job enqueue | committed prefix is correct; next occurrence pending | idempotently enqueue next ordinary quality job |
| Rebuild fails before generation switch | new generation partial/inactive; old generation active | resume same rebuild or explicitly abandon under approved semantics |
| Crash during generation activation | SQLite CAS transaction gives old or new pointer, never half a pointer | read active generation and rebuild status; repeat/finish idempotently |

This boundary deliberately guarantees atomicity for the new collection ledger, not a distributed/atomic transaction spanning parsing, source filesystem, quality publication, reconciliation and worker queue. The ordinary quality report remains truthful even when collection reconciliation is pending or blocked.

## 5. Current-workload model versus distributed model

| Concern | Sufficient for this project now | Distributed/future design would require | Why not add it now |
|---|---|---|---|
| Concurrency | One local SQLite writer, existing singleton lease, one active mutation run per collection | Multi-writer coordination, partition ownership, lease expiry/fencing across hosts | No multi-host throughput or availability requirement; current worker deliberately serializes. |
| Checkpoint | One integer source sequence on generation; whole bounded CSV replay | Partition/offset per shard, durable consumer offsets, possibly per-stage checkpoint history | Inputs are ordered finite files capped at 10 MiB/100k rows, not a stream. |
| Identity state | Local indexed SQLite event table with unique key | Sharded key-value/event store, retention and compaction strategy | Data volume and concurrent ingest do not justify separate infra. |
| Source retention | Existing local immutable blobs and database references | Object storage lifecycle, replication, catalog and disaster recovery | No remote durability/HA requirement. |
| Execution | Existing process supervisor, lease, bounded retries and local queue | Distributed scheduler, durable broker, dead-letter queue, worker autoscaling | Would add operational complexity without measurable current benefit. |
| Atomic effects | SQLite transaction per reconciliation source; job idempotency handles queue retries | Outbox/inbox, idempotent consumers, distributed transaction/saga semantics | Keep effect claim scoped to SQLite; filesystem/blob atomicity remains separate. |
| Monitoring | Derived counts, safe reason codes, lineage query | Centralized metrics/traces, alerting, tenant-level service objectives | Current evidence needs reproducibility and operator diagnosis, not service operation. |

A model that is sufficient today is not “future-proof” by adding abstractions preemptively. Prefer explicit versioned policies, stable IDs, foreign keys, unique constraints and replaceable repository boundaries. Revisit distributed mechanisms only after concrete requirements for concurrent writers, throughput, availability, remote storage, or independently deployed workers are approved.

## 6. Design decisions: alternatives, trade-offs and complexity

| Decision | Recommended | Alternative | Advantages / disadvantages | Complexity |
|---|---|---|---|---|
| Source catalog vs occurrence rows | One `run_sources` occurrence row with source identity/hash; query prior occurrences for collision/reuse | Separate `collection_sources` catalog plus run-source association | Minimal model avoids an entity and dual lifecycle. A catalog makes independent source registration/reuse faster but complicates constraints and source status. | Low vs medium |
| Logical run attempts | Reuse per-file jobs, worker attempts and fencing; one durable run record | Add `ingestion_run_attempts` | Existing rows already recover file work. New table gives whole-run invocation audit but needs start/end/lease/status semantics across many jobs. | Low vs medium |
| Checkpoint | `last_committed_sequence` field on generation | Dedicated checkpoint table | One cursor per generation is simpler and commits with generation state. Dedicated table helps only with multiple partitions/checkpoint history. | Low vs medium |
| Summary report | Derive from immutable source/outcome rows | Persist report snapshot and digest | Derived state cannot drift; snapshots speed reads but add consistency/migration work. | Low vs medium |
| Quality/incremental atomicity | Two transactions; reuse successful dataset after crash | Extend quality publication transaction with incremental ledger | Two transactions preserve current batch boundary and failure recovery is simple. Single transaction avoids “quality ready, reconcile pending” but deeply couples worker/repository and can enlarge lock duration. | Low-medium vs high |
| Next job enqueue | After ledger commit, deterministic idempotent job submission | Insert next job in same transaction | Post-commit submit has a recoverable gap due existing idempotency. In-transaction enqueue couples source logic to queue internals. | Low vs medium |
| Append/rebuild concurrency | Serialize all collection mutations | Allow append on active generation while shadow rebuild runs | Serialization prevents stale rebuild activation from dropping appended events. Parallelism requires snapshot/catch-up or CAS restart logic and materially more state. | Low vs high |
| Source replay | Reuse immutable blob and successful file dataset; recompute generation dispositions | Reparse/requalify every file during every rebuild | Reuse is faster and keeps v1 contract interpretation; reparse is useful for policy changes but requires explicit schema/cleaning version routing and possibly new quality datasets. | Low-medium vs medium-high |
| Fingerprint | Existing canonical normalized row representation, policy versioned | New independent canonical serializer or raw source-row hash | Reuse avoids semantic drift; new serializer is more control but risks duplicate rules. Raw row hash confuses formatting with content equality. | Low vs high risk |
| Corrections | Immutable first seen; conflict outcome; no upsert | Upsert/supersede event versions | Append-only is auditable and fits historical report preservation. Supersession needs winner policy and downstream historical semantics. | Low vs high |
| Late records | Accept; no watermark; no mandatory late metric | Event-time watermark/drop/correction handling | Acceptance is correct without source completeness guarantee. Watermarks need allowed-lateness and recomputation semantics absent today. | Low vs high |
| Collection report interface | Local CLI report first | Public HTTP endpoint/UI | CLI respects operator-only local paths and avoids API changes. HTTP broadens auth/privacy/compatibility requirements. | Low vs medium/high |

## 7. Reuse of Feature 008 and compatibility

Feature 008 already supplies the pieces needed for this local extension: bounded `csv-transactions-v1` parsing/quality, canonical accepted-row hashes, content-addressed source blobs, SQLite jobs/datasets/row outcomes, request idempotency, worker attempts and fencing, repository transaction helpers, and safe lineage/report patterns. Reuse these rather than adding a second worker, blob system, generic scheduler, per-run quality engine, or duplicate transaction repository.

The Git source tree checked at `6e171e5` has `backend/src/fraudlens/csv_pipeline/{repository.py,worker.py,ingestion.py,quality.py,blobs.py,lineage.py,contracts.py,cli.py}`, tests under `backend/tests/csv_pipeline/`, and V001–V008 under `backend/migrations/csv_pipeline/`. The current branch lacks these working-tree paths, so exact integration points must be rechecked when the approved implementation feature branch is selected. No current API should repurpose `dataset_id` as a collection, change `row_outcomes`, change per-file quality counts/reason codes, or change `/replay` semantics.

Evidence of current execution semantics includes V001 job/dataset/outcome storage and the unique `(dataset_id,record_number)` key; V001 `jobs.attempt` and `execution_lease` fencing; `repository.py` quality publication; `worker.py` process supervisor; `test_worker.py` retry/crash/orphan/commit tests; `test_storage.py`; and current review references. The Feature 008 specification/task convergence still has T074–T078 open at the inspected source tip: actual calibration/evaluation data and execution, human review, second-contributor reproduction, and protected trusted CI. This incremental design review does not resolve or replace those gates.

## 8. Decisions requiring team approval

1. Approve separate feature scope and implementation priority, or explicitly amend Feature 008. Record benefit, schedule impact, owner and decision as required by the constitution; this document is not approval.
2. Confirm stable producer source identity scope and `event_id` uniqueness namespace; approve same identity/different hash as a blocking conflict and exact-hash repeat as a no-op.
3. Freeze decimal/canonical fingerprint equality examples and a policy version using existing normalization behavior.
4. Confirm append-only first-seen conflicts, no upserts/corrections, and the run result when conflicts exist (`succeeded_with_conflicts` versus blocked/review-required).
5. Confirm sequence counts every manifest occurrence, including duplicate-source no-ops, and define source/run cancellation or abandonment so a partially committed prefix cannot create sequence holes.
6. Approve one active mutation per collection, including serialization of shadow rebuild and append; no parallel append/rebuild in v1.
7. Accept two transaction boundaries and the intermediate state “per-file quality succeeded, collection reconciliation pending”. Confirm run status is the authoritative collection-level outcome.
8. Confirm whether `late` is omitted from v1 or informational only, with no watermark/completeness claim.
9. Confirm retention of blobs/datasets and old generations, maximum manifest size/source count, and local storage/performance expectations.
10. Confirm operator CLI only for the first release and whether whole-run attempt history is a genuine audit requirement beyond existing job attempt/fence evidence.
11. Reconcile the design with Feature 008’s existing T074–T078 gates and PR #13 review state on the canonical branch; none should be closed by this design work.

## 9. Revised implementation sequence

1. **Human decisions and feature artifacts first:** approve scope, IDs/fingerprint, conflict, sequence, transaction and cancellation rules. On the canonical branch, create the approved feature’s spec/plan/tasks and trace requirements to tests. No migration until those gates are satisfied.
2. **Additive minimal schema and contracts:** collection, generation, run, occurrence, event registry and per-record outcome entities; FK/unique/index/transition rules; closed operator manifest/report contract. RED contract and repository constraint tests first. Validate an upgrade from V008 without changing V001–V008.
3. **Logical run and source manifest admission:** stable request idempotency, freeze ordered manifest, compute source digests using existing blob store, allocate generation sequences, serialize collection mutation. Reuse existing source blob and ordinary quality job submission. Exercise repeat/conflicting identity/hash cases.
4. **Per-file reconciliation and cross-batch deduplication:** wait on existing successful quality dataset, use existing canonical normalized records, classify and atomically persist outcomes/event registry/checkpoint. Test duplicates, conflicts, different IDs/equal content, rollback, and quality-success/reconciliation-crash recovery.
5. **Run completion and bounded recovery:** idempotent queue-next behavior, restart from committed prefix, terminal/blocked/abort semantics, one active mutation. Test concurrent append and append-vs-rebuild admission and worker restart/fencing.
6. **Late/out-of-order policy:** verify late timestamp does not affect source sequence, does not drop events, and does not require a watermark. Add informational field only if approved.
7. **Rebuild and replay:** create a shadow generation from frozen source occurrences, reuse immutable quality artifacts where compatible, recompute event outcomes, compare deterministic result, atomically switch active pointer. Test failed rebuild preservation, replay digest and full-rebuild/incremental equivalence.
8. **Derived reports, lineage and end-to-end verification:** derive run/generation report from persisted outcomes; resolve source/job/dataset lineage; prove no existing API/quality regression; run the complete synthetic workflow and retain honest evidence. Keep T074–T078 and PR #13 gates separately visible.

The order removes a standalone “checkpoint manager” unit: checkpointing is part of atomic per-source reconciliation, not an independently useful subsystem. It also moves human scope and identity decisions before schema design, and defers optional observability snapshots until the minimal durable ledger exists.

## Review limits

This review did not run tests or migrations. It verified the branch ref, tree, migration and source excerpts read-only; remote Feature 008 ref was exactly `6e171e5`. The code is not checked out in the current working tree. Before implementation, re-read current canonical branch state and evidence, especially worker publication, branch-local tasks and PR #13 gates. No application code, API contract, schema or review gate was changed.
