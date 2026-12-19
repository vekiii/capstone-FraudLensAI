# Proposed data model — candidate Feature 010

**Status:** approved conceptual model; still not migration SQL. See [approval decision](approval-decision.md).  
**Compatibility:** additive entities only; existing Feature 008 V001–V008 and per-file data remain unchanged.

## Ownership and reuse

Existing Feature 008 entities remain authoritative:

- `source_blobs(digest)` stores exact immutable bytes.
- `jobs(id)` stores one quality request’s status, retry count, execution fence and optional `dataset_id`.
- `datasets(id)` and `row_outcomes(dataset_id, record_number)` store each file’s immutable quality result.

Candidate Feature 010 adds only collection state, generation state, logical runs, manifest occurrences, persistent event identity and incremental row dispositions. A **run source is an occurrence of a source in a particular manifest**, not a source catalog object. Repeated source occurrences get separate sequence and audit rows but may point to the same blob and existing successful quality job.

## Proposed additive entities

| Entity | Proposed key and fields | Constraints and indexes | Responsibilities / not responsible for |
|---|---|---|---|
| `ingestion_collections` | PK `collection_id`; `source_namespace`; `active_generation_no`; created time | Namespace unique if team chooses one collection per namespace; composite FK `(collection_id,active_generation_no)` → generation (nullable before initial generation) | Owns dedupe scope and active pointer. Does not store transaction rows or checkpoint. |
| `collection_generations` | PK `(collection_id,generation_no)`; status; policy/version digest; `last_committed_sequence` default 0; `rebuild_of_generation_no`; created/completed time | FK collection; self-FK rebuild parent; one active generation per collection; index on collection/status | Owns event namespace and the single source-level checkpoint. Do not add a separate checkpoint table. |
| `ingestion_runs` | PK `run_id`; collection/generation; mode; idempotency key; request and manifest digests; status; safe error code; created/updated/completed times | Composite FK generation; unique `(collection_id,idempotency_key)`; unique active mutating run per collection for statuses holding the lock; index `(collection_id,generation_no,status)` | Owns frozen logical operation. No independent run-attempt table in v1; source execution attempts remain existing jobs. |
| `run_sources` | PK `(run_id,ordinal)`; collection/generation (for scoped uniqueness); `generation_sequence`; producer `source_identity`; source SHA; nullable `quality_job_id`; status; commit time; safe error | FK run with matching collection/generation; FK source digest → `source_blobs`; FK quality job → `jobs`; unique `(collection_id,generation_no,generation_sequence)`; index on `(run_id,status,ordinal)` and `quality_job_id` | One row per manifest occurrence, including exact-source no-ops. Dataset is derived through `jobs.dataset_id` to avoid duplicate dataset linkage. Same identity/different hash conflicts within a collection/generation; same hash under another identity is still a no-op. |
| `event_registry` | PK `(collection_id,generation_no,event_id)`; canonical fingerprint; first-seen run/source ordinal/record number | Composite FK to generation; composite FK to first source occurrence; index first-seen source for lineage | Stores immutable identity, comparison hash and minimal provenance only. No raw transaction payload and no upsert. |
| `incremental_record_outcomes` | PK `(run_id,source_ordinal,record_number)`; disposition; event ID nullable; fingerprint nullable; matched first-seen run/source/record nullable | FK to `run_sources`; index `(run_id,disposition)` and `(event_id)`; disposition CHECK enum | One incremental disposition per source record, including linkage to existing quality row result. Counts are derived from this ledger. |

### Key and constraint details

- UUIDs follow existing repository conventions; source and content digests are lowercase SHA-256 hex with length/character checks.
- Use composite candidate keys/FKs for collection/generation/run-source scope. Carrying `collection_id` and `generation_no` in child rows is acceptable when needed to enforce scope in SQLite, but all copies must have composite foreign keys back to their parent.
- `run_sources.ordinal` is 1-based manifest position and unique only within a run.
- `generation_sequence` is a contiguous commit order across all run-source occurrences within a generation, including repeated-source no-ops. The checkpoint is the highest contiguous committed sequence.
- A run freezes manifest bytes/digest, source order, schema/normalization/dedupe policy versions and mode. Existing job idempotency remains per quality job; run idempotency is separate.
- Registry uniqueness enforces first writer for `(collection_id,generation_no,event_id)`. A racing insert must reread the committed winner and classify the row; it must never update it.
- Source identity is not a primary key. An enforced policy check rejects a prior identity with changed source SHA while allowing a repeated same-identity/same-hash occurrence. Exact hash from a different identity is also a repeated-source no-op.
- Do not persist a separate run summary snapshot, source catalog, run attempt ledger or checkpoint table unless a measured or audited requirement is approved.

## Event classification

Only rows the existing per-file quality result marks `accepted` participate in collection event identity:

| Existing file outcome | Collection state | Incremental disposition |
|---|---|---|
| rejected | any | `quality_rejected` (references existing reason; no registry insert) |
| duplicate within file | any | `duplicate_within_file` (do not count again as prior duplicate) |
| accepted with event key absent | no prior key | `new`; insert event registry and first-seen provenance |
| accepted with event key present and equal canonical fingerprint | prior key | `duplicate_prior`; registry unchanged |
| accepted with event key present and changed fingerprint | prior key | `conflict_prior`; registry unchanged |

Existing per-file report `accepted`, `rejected`, and `duplicate` counts do not change. Collection report counts incremental dispositions separately. Fingerprint serialization reuses the existing normalized canonical row representation and binds to an explicit policy version; exact Decimal scale equality remains unresolved until team review.

## Relationships

```mermaid
erDiagram
  INGESTION_COLLECTIONS ||--o{ COLLECTION_GENERATIONS : owns
  INGESTION_COLLECTIONS ||--o{ INGESTION_RUNS : serializes
  COLLECTION_GENERATIONS ||--o{ INGESTION_RUNS : receives
  INGESTION_RUNS ||--|{ RUN_SOURCES : freezes
  SOURCE_BLOBS ||--o{ RUN_SOURCES : supplies
  JOBS o|--o{ RUN_SOURCES : quality_job_for
  JOBS ||--o| DATASETS : publishes
  DATASETS ||--|{ ROW_OUTCOMES : file_quality
  COLLECTION_GENERATIONS ||--o{ EVENT_REGISTRY : indexes
  RUN_SOURCES ||--o{ INCREMENTAL_RECORD_OUTCOMES : yields
  EVENT_REGISTRY o|--o{ INCREMENTAL_RECORD_OUTCOMES : prior_identity_match

  INGESTION_COLLECTIONS {
    text collection_id PK
    text source_namespace
    int active_generation_no FK
  }
  COLLECTION_GENERATIONS {
    text collection_id PK,FK
    int generation_no PK
    int last_committed_sequence
    text policy_digest
    text status
  }
  INGESTION_RUNS {
    text run_id PK
    text collection_id FK
    int generation_no FK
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
  SOURCE_BLOBS { text digest PK }
  JOBS { text id PK; text status; int attempt; text dataset_id FK }
  DATASETS { text id PK; text source_digest FK; text quality_digest }
  ROW_OUTCOMES { text dataset_id PK,FK; int record_number PK; text outcome }
```

## State and transaction invariants

1. The occurrence at sequence `last_committed_sequence + 1` is the only occurrence eligible for reconciliation.
2. In one transaction, commit all its incremental dispositions, event-registry first-seen inserts, source occurrence status, and generation checkpoint. The run becomes complete in this transaction only when all manifest occurrences are committed and rebuild verification passes if applicable.
3. Existing quality publication is a separate existing transaction. Quality job success without incremental occurrence completion is a valid recoverable intermediate state.
4. Queueing the next quality job happens after checkpoint commit through existing deterministic job idempotency. A crash in between is repaired by resubmitting the same job request.
5. Rebuild event state is generation-scoped. A new generation starts with checkpoint 0 and an empty registry; old generations are retained.
6. Active pointer update is a compare-and-swap transaction after successful rebuild verification and while the collection mutation lock is held.
