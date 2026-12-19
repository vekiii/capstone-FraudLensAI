# Incremental ingestion design for Feature 008

**Status:** design proposal only; no implementation authorization implied.  
**Reviewed source:** `feature/csv-mlops-pipeline` at `6e171e5`; Feature 008 contract, design, code, tests, evidence, and `docs/data-engineering/current-pipeline-review.md`.  
**Compatibility goal:** retain `csv-transactions-v1`, all current upload/job/dataset/quality API behavior, and existing single-file results.  
**Scope boundary:** incremental ingestion and quality only. This proposal does not add or alter model scoring, calibration, monitoring, or downstream feature semantics.

## 1. Functional requirements

The extension should:

- **IR-01** Let an operator define a stable synthetic source collection (a source namespace) and submit an ordered manifest of bounded synthetic CSV sources with producer-stable source identities.
- **IR-02** Create a durable logical ingestion run with a frozen manifest digest, policy/version bindings, generation, status, and retryable execution attempts.
- **IR-02a** Allow at most one unfinished append/rebuild run per collection generation so source ordering and its checkpoint cannot fork.
- **IR-03** Process each source file once per collection generation; distinguish request retries, repeated source files, repeated records, and conflicting event identities.
- **IR-04** Keep a durable event identity index across file runs. Do not mutate an accepted event when a later record has the same identity and different contents.
- **IR-05** Checkpoint at a source-file boundary. Publish all record dispositions for one source, update the collection ledger and advance its checkpoint in one SQLite transaction.
- **IR-06** Resume a failed logical run from its last committed source. A committed source must never be applied twice; an uncommitted source is safe to retry.
- **IR-07** Keep each existing file-level dataset, row outcome and quality report unchanged. Add a separate collection/run report that makes its aggregation scope explicit.
- **IR-08** Preserve original CSV bytes and source/dataset/run/attempt/event lineage. Keep logs and operational summaries free of raw account values.
- **IR-09** Support a deliberate full rebuild in a new collection generation from a frozen historical source manifest. Keep the old active generation available until the rebuild succeeds.
- **IR-10** Preserve existing HTTP/API contracts. The smallest first delivery is an operator-only CLI that accepts a local manifest and submits ordinary quality jobs through the existing repository/worker path; no browser or API change is required.
- **IR-11** Keep the current full-file parser and its 10 MiB / 100,000-record bounds. The checkpoint unit is a file, not a CSV row or byte offset.
- **IR-12** Keep this boundary separate from feature preparation and inference. A cumulative incremental ledger is not automatically a new Feature 008 scoring dataset.

A source manifest entry must provide a stable `source_identity` from the producer (for example, an export batch ID) and a local source path or an existing content-addressed source reference. The system computes `source_sha256`; callers cannot assert it in place of hashing the bytes. A display filename is not a source identity. A manifest also fixes order, collection/source namespace, append or rebuild mode, and the contract, normalization, and deduplication policy versions. Local paths are accepted only by the operator CLI, never by the HTTP API.

## 2. Approach comparison and decisions

| Choice | Options and trade-off | Proposed choice |
|---|---|---|
| **Full batch vs incremental** | Full batch is simple and already supported, but reparses/recounts each input independently. Incremental processing adds persistent state and recovery rules, but can add new files without rebuilding prior identity state. | Keep the existing full batch path as the immutable per-file intake and recovery layer. Add a separate append-only collection reconciliation stage across completed files. Continue to use full rebuild for deliberate policy changes or repair. |
| **Append-only vs upserts** | Upserts silently replace history and make prior reports depend on current values. Append-only preserves what was first accepted but needs an explicit way to report a conflicting revision. | Append immutable event identities. A later same-identity, different-content event becomes a conflict record; it never overwrites the accepted event. Corrections/supersession are a future separately specified feature. |
| **File vs record deduplication** | File hashes are cheap and suppress whole-file retries, but do not catch overlaps between different files. Record keys catch overlaps, but need persistent identity scope and conflict rules. | Use both for different scopes: source SHA-256 prevents the same exact file being applied twice in a collection generation; the event registry handles overlaps between distinct files. Keep request idempotency separate. |
| **Event identity vs content fingerprint** | Identity answers “which event is this?” A content fingerprint answers “are these normalized values equal?” Using content hash as identity would collapse distinct events with equal values; using event ID alone would hide revisions. | Collection namespace + `event_id` is the event key. Canonical normalized record SHA-256 is a comparison fingerprint. Same key/same fingerprint is a duplicate; same key/different fingerprint is a conflict. Different event IDs remain different events even when all other values match. |
| **Idempotency vs deduplication** | Idempotency protects an operation retry. Deduplication applies a domain rule to equal files or events. Reusing one for the other confuses transport retries with repeated source data. | Use separate keys: run idempotency key bound to frozen manifest/policy digest; source identity and source digest for file identity; event key/fingerprint for record identity/content. A retry returns/resumes the same run. |
| **Event time vs processing time** | Event time is the transaction timestamp from the CSV. Processing time is when the system observes/commits it. Event time can arrive out of order; processing time is monotonic operational evidence but not transaction order. | Keep both. Event time remains the normalized transaction field and is used for any existing batch temporal behavior. Processing/commit timestamps measure ingestion and lineage. Do not use processing order to rewrite timestamps or decide event identity. |
| **Checkpoint vs watermark** | A checkpoint says which input work is durably committed. A watermark claims completeness up to an event-time boundary and can cause late data to be dropped or treated specially. | Use a source-sequence checkpoint only. Do not introduce an event-time watermark in v1: inputs are finite CSV files, and the project has no source guarantee proving time completeness. Late events are accepted/deduplicated by identity, not discarded by a guessed watermark. |
| **At-most-once / at-least-once / exactly-once** | At-most-once can lose work after a crash. At-least-once retries work but may repeat effects. End-to-end exactly-once across a file system and database is not available without a shared transaction protocol. | Accept at-least-once execution and make SQLite publication idempotent/unique, giving one durable effect per source/event within the database. Describe this as **effectively-once database publication**, not exactly-once execution. Immutable source blobs and idempotent jobs make retry safe. |
| **Full rebuild vs incremental replay** | Rebuild recomputes state from all historical immutable sources and is easier to audit after policy changes, but costs time. Replay resumes only work after a known committed point, but requires the same manifest and policy to be frozen. | Resume a failed run from its last committed source checkpoint. For changed policy, corrected history, or deterministic reconstruction, create a new generation and full rebuild; atomically switch the active generation only after success. Never reset a checkpoint or rewrite the old generation in place. |

## 3. Proposed architecture and data flow

The extension reuses the FastAPI CSV intake, existing bounded parser/quality worker, immutable blob store, SQLite database, and local worker. It introduces an operator-side collection reconciler and additive persistence. No Kafka, Spark, cloud queue, distributed lock, external database, or new service is justified by the current local single-worker workload.

```text
Existing path, unchanged for every file
CSV → POST /uploads → immutable source blob + quality job
    → current worker → dataset + existing per-file row outcomes/report
                                      │
Operator manifest of synthetic CSV sources (new CLI, closed JSON)
                                      │
             create/resume logical collection ingestion run
                                      │
   store immutable source blobs + source order; enqueue next source as
   an ordinary quality job (existing job kind and worker)
                                      │
   current csv-transactions-v1 parse + per-file quality result
             → compare accepted rows to generation event registry
             → classify new / prior duplicate / prior conflict
             → one SQLite transaction:
                  source dispositions + new registry rows
                  + collection counts + source checkpoint
                                      │
                    separate collection run report
```

**Why use the existing quality job path?** The CLI creates a logical run and stores its frozen source manifest, then queues only the next source as an ordinary `quality` job using the existing bounded blob store and request idempotency machinery. It links that job internally to the logical run. The existing worker parses and validates with the existing CSV contract. For an opted-in job only, it also publishes collection dispositions in the same transaction as the normal dataset and row-outcome publication, and enqueues the next source in the run. This preserves per-file reports and uses the existing singleton lease, worker attempts, and recovery without changing the public job kind or HTTP response. Ordinary API uploads have no collection link and continue through the unchanged path.

Historical source blobs/datasets can be referenced for rebuilds. An exact source already registered in the same collection generation can reuse its stored per-file quality result and become a `duplicate_source` outcome without adding another quality job; if a duplicate source first appears during a run, the existing worker can still publish the normal per-file result while skipping collection row insertions. In both cases the original quality report remains available.

## 4. Existing versus proposed data model

### Existing

- `source_blobs`: exact bytes, SHA-256 address, size and relative path.
- `jobs` / `execution_lease` / `retry_operations`: individual quality/preparation/prediction/monitoring jobs, idempotency, attempts, lease fencing and retry.
- `datasets` / `row_outcomes`: immutable per-file schema/cleaning/config/source/canonical/quality digests, counts and record-number-scoped outcomes.
- Preparation, feature, prediction, release, lineage and monitoring tables: downstream batch work and its immutable references.

There is no collection identity, durable cross-dataset event registry or incremental checkpoint. The existing `dataset_id` means one file’s quality result; it must not be repurposed to mean a cumulative collection.

### Additive proposal

| Proposed table/entity | Key fields and constraints | Problem solved |
|---|---|---|
| `source_collections` | `collection_id`, stable `source_namespace`, policy versions, `active_generation`, created time | Defines the scope in which an `event_id` is unique. Avoids accidental global deduplication across unrelated synthetic sources. |
| `collection_generations` | `(collection_id, generation)`, mode, frozen manifest/policy digests, status, optional `rebuild_of_generation` | Isolates full rebuilds and allows atomic active-generation switching without deleting history. |
| `ingestion_runs` | `run_id`, collection/generation, append or rebuild mode, manifest digest, status, idempotency key, `replay_of_run_id`, created/completed times | Gives a stable logical operation separate from HTTP jobs and execution attempts. Same key + same frozen request returns the same run; changed request conflicts. |
| `ingestion_run_attempts` | `attempt_id`, `run_id`, attempt number, start/end, lease generation/reference, outcome and safe reason | Records each actual execution/retry without changing existing quality-job attempt meanings. |
| `collection_sources` | `source_id`, collection/generation, stable identity, blob digest, dataset ID | Catalogs immutable source objects. Unique source identity prevents changed bytes under the same identity; a non-unique digest index locates exact repeated files. |
| `ingestion_run_sources` | `run_id`, source ID, monotonically increasing source sequence, nullable current `quality_job_id`, per-file dataset ID and processing/commit times | Binds each manifest occurrence to the ordinary quality job currently processing it without changing public job kinds or response shapes. Exact repeats still get a source sequence and a `duplicate_source` disposition. Only the next new source has a queued job; the prior source transaction queues its successor. |
| `collection_checkpoints` | `(collection_id,generation)`, last committed source sequence/source ID, last run, policy digest, update time | Marks the last fully published source across append runs. New sources receive monotonically increasing sequence numbers within a generation. It advances in the same transaction as that source’s normal quality result, incremental outcomes, registry changes and job status. |
| `event_registry` | `(collection_id,generation,event_id)` primary key; canonical fingerprint/payload, event time, first dataset/source/record provenance | Persistent event identity and immutable first accepted content. Unique key gives a concurrency-safe final duplicate guard. |
| `ingestion_record_outcomes` | `(run_id,source_id,record_number)`, dataset outcome, incremental disposition, matched first-seen provenance and fingerprint | Preserves per-run explanation of new, duplicate, conflict and invalid rows without modifying `row_outcomes`. |
| `collection_generation_summary` (or stored run report) | Run/collection/generation IDs, explicit scope, input counts, delta counts, source/event digests | Gives collection-level quality independently from existing per-file quality semantics. |

The smallest implementation may combine `source_collections` and `collection_generations`, or keep summaries derived from immutable outcomes instead of storing them. Source identity metadata and run membership may be combined if the schema still supports a source being referenced by a later rebuild manifest. It must not combine event identity with source identity or use filename as the primary key.

### Identity and fingerprint definition

- **Source identity:** `(collection_id, producer_source_identity)` identifies a submitted export/file as a source object. The producer identity must be stable across retries. Exact source bytes are independently identified by `source_sha256`.
- **Event identity:** `(collection_id, generation, event_id)`. The collection’s configured namespace prevents unrelated producers with overlapping IDs from colliding. Do not use account IDs or fuzzy transaction values as identity.
- **Record fingerprint:** SHA-256 over the same normalized, canonical record payload used by the current CSV contract, including `event_id`, canonical UTC instant and exact decimal strings. It is a content comparison, not a key.
- **Generation:** a rebuild gets a new generation with an initially empty registry; an append run targets only the active generation. A new generation is activated only after complete rebuild verification.

## 5. Run and checkpoint lifecycle

Logical run lifecycle:

```text
created → queued → running → succeeded
                         ├→ succeeded_with_conflicts
                         ├→ failed_retryable → running (new attempt)
                         └→ blocked (manifest/source/policy mismatch; operator action)
```

1. Validate the closed operator manifest and source byte/record limits. Compute each source digest and freeze the ordered manifest and its digest before processing. Historical sources must resolve to an existing immutable blob and successful quality dataset.
2. Create/reuse a logical run by idempotency key and request fingerprint. An identical request returns the same run; changed source membership/order/policy under the same key conflicts. Freeze any newly registered source identities and assign monotonically increasing source sequence numbers after the generation checkpoint.
3. Create a numbered logical-run attempt. Record any already-seen source hashes as `duplicate_source` no-ops in source order; enqueue only the first unseen source as a normal quality job. Create later jobs only after the preceding source commits (consuming any following duplicate-source no-ops in sequence), so source order is deterministic and existing worker queue ordering does not need to change.
4. Start at the first source after the stored checkpoint. Verify immutable blob bytes; the existing worker parses and normalizes with the current schema/cleaning versions and computes the existing per-file quality result.
5. In generation source-sequence order, classify rows. Do not queue a later source before all earlier source entries have a committed disposition; order defines “first accepted event” deterministically. An append run contains only sources registered after the current checkpoint; a full rebuild has its own sequence starting at one.
6. For an opted-in incremental quality job, in a single SQLite transaction for the bounded source file: publish the normal dataset and row outcomes; persist collection dispositions; insert newly accepted `event_registry` entries; retain duplicate/conflict references; update source status, job status and delta counts; advance the checkpoint; consume immediately following duplicate-source no-ops; enqueue the next unseen source job if one remains; commit. Ordinary quality jobs use their existing publication path. A uniqueness collision is resolved by re-reading the winner and comparing fingerprints, never by overwrite.
7. After all sources are committed, compute/store the immutable run report and mark the run complete. A run with conflicts is complete-with-conflicts, not silently successful without a warning.

The checkpoint is **source-level**, not record-level. Existing files are bounded to 100,000 data rows and existing parsing is full-file. This avoids introducing row-offset/parser checkpoint complexity. A crash during parse costs a whole file reparse; a crash during SQLite publication rolls back that file’s dataset, row outcomes, event changes and checkpoint together. If publication commits but the worker/operator loses the acknowledgement, resume sees the committed source checkpoint and skips it.

For a duplicate file hash within the same collection generation, record the manifest occurrence as `duplicate_source`, attach it to the existing source provenance, advance the occurrence checkpoint atomically and do not reclassify its rows. The existing per-file report remains accessible. If the same producer `source_identity` arrives with different bytes, block it as `SOURCE_ID_CONFLICT`; require a new source identity or separately approved correction flow.

## 6. Idempotency and deduplication rules

| Situation | Decision |
|---|---|
| Same run key, manifest digest and policies retried | Return/resume the same logical run and checkpoint. |
| Same run key with changed manifest/order/policy | Conflict; require a new key/run. |
| Same producer source identity and same source hash in a later manifest | Reuse the catalog entry; this manifest occurrence is `duplicate_source` and advances the run checkpoint without processing rows again. |
| Different source identity but same source hash in one generation | `duplicate_source`; blob is shared and rows are not applied twice. |
| New source, unseen event ID in this collection generation | Insert immutable event registry row; disposition `new`. |
| New source, same event ID and same canonical fingerprint | Disposition `duplicate_prior`; keep original event and record the duplicate’s source provenance. |
| New source, same event ID and different canonical fingerprint | Disposition `conflict_prior`; retain both source references and conflicting fingerprint, do not replace original registry row. Run completes with conflicts. |
| Different event IDs with identical non-ID values | Both are new events; no content-based coalescing. |
| Invalid or within-file duplicate row in existing quality result | Keep its existing `rejected` or `duplicate` disposition; it does not enter the persistent event registry. |

Idempotency is operational: it prevents a submitted run/job from being created twice. Source deduplication is file-level. Event deduplication/conflict is record-level. The source SHA-256 and canonical row SHA-256 are integrity/comparison fingerprints, not authorization or proof of who produced the data.

### Incremental quality report semantics

Do not change the existing `GET /datasets/{dataset_id}/quality` response or the invariant `source_count = accepted_count + rejected_count + duplicate_count`. It remains a per-file contract. The incremental run report is a new internal/versioned report with a clearly named scope and counts, for example:

- files in manifest, files newly reconciled, duplicate source files, failed/unavailable source files;
- rows in those files, per-file invalid rows, within-file duplicates;
- `new_event_count`, `duplicate_prior_count`, `conflict_prior_count`;
- generation totals such as current unique event count and retained conflict count, reported separately from this run’s delta counts;
- collection/generation, run/attempt IDs, manifest/policy/source digests, checkpoint and status.

Each source’s incremental row dispositions must still reconcile to that source’s existing `source_count`; the run report must document that `accepted_count` on a per-file report is not the same as `new_event_count` in a collection report. API exposure, if needed later, must be additive and explicitly versioned; it is not part of this no-contract-change first slice.

## 7. Transaction boundaries and recovery behavior

### What the existing components can support

- **SQLite:** sufficient for the current bounded, local, single-writer workload. Its unique constraints and transactions can atomically publish registry rows, source outcomes and checkpoints.
- **Immutable blob store:** sufficient as the durable input source. It already content-addresses and verifies bytes. Blob write + SQLite commit is not atomic; a failed submit/reconcile may leave an unreferenced blob, which is safe but may need measured cleanup later.
- **Worker/lease:** the existing bounded single worker, lease generation/fencing, retry cap and recovery model provide a suitable execution boundary. The new reconciler should share this single-writer boundary rather than add a second independently mutating worker.
- **Missing pieces:** collection/generation/run/attempt/checkpoint/event-ledger tables, repository operations, deterministic reconciliation logic, an operator manifest/CLI surface, report contract, and tests. Existing infrastructure alone does not provide incremental semantics.

### Failure matrix

| Failure point | Durable state | Recovery |
|---|---|---|
| Before source blob/job exists | No accepted source request | Submit through existing upload API again. |
| Quality worker crashes before per-file publication | Existing job is fenced/reclaimable; no dataset quality result | Existing worker retry reparses that complete CSV. |
| Quality job succeeds; logical run has not reconciled file | Per-file dataset/report exists; collection checkpoint unchanged | Resume run; verify blob and quality digest, then reconcile. |
| Reconciler crashes before source transaction commit | SQLite rolls back registry/outcomes/checkpoint for that source | Retry that source from its verified blob. |
| Reconciler commits but loses acknowledgement | Registry/outcomes/checkpoint all durable | Retry reads checkpoint/source state and skips the committed source. Unique constraints provide a second guard. |
| Source/policy/hash no longer matches frozen run | No new publication | Mark blocked; never reinterpret old checkpoint under different semantics. Create a new run or full rebuild. |
| Disk full / SQLite busy / integrity failure | Current source transaction does not commit; prior source checkpoints remain | Retry within bounded policy; expose safe error and preserve prior committed files. |

**Semantics:** execution is at least once. Atomic SQLite transactions plus unique event/source keys make committed database effects effectively once. We do not promise end-to-end exactly once across filesystem blobs and SQLite. At-most-once is rejected because a crash after acknowledging but before persisting a checkpoint could lose data.

## 8. Late-arriving and out-of-order data

- Keep `occurred_at_utc` from the source as event time; record ingestion/commit UTC separately as processing time.
- Accept files in deterministic manifest source order, not event-time order. This makes first-seen conflict ownership reproducible and keeps checkpoint order unambiguous.
- An older event timestamp arriving in a later file is **late**, but it is not rejected or discarded. If its event ID is new, append it; if already present, classify by fingerprint; if content differs, report conflict.
- Do not infer completeness from maximum timestamp. No trustworthy source contract currently says timestamps arrive in order or that an event-time gap is missing data.
- Do not add a watermark now. A future watermark would require explicit allowed-lateness, correction/backfill and feature-history recomputation policies. It is not needed to reconcile event identity/quality and must not gate ingestion.
- This extension does not recompute Feature 008 temporal features or scores across a collection. Existing preparation remains based on its existing per-dataset coverage declaration and strict-prior batch contract.

## 9. Replay and recovery strategy

- **Retry/resume:** same logical run ID, identical frozen manifest and policy; new execution attempt starts after the last committed source checkpoint. Previously committed sources remain immutable and are skipped.
- **Replay from a checkpoint:** resuming a failed logical run uses the same run ID and exact manifest/policy digest and starts after its recorded source checkpoint. For an explicit verification replay, link a new run to the original and recompute/check its recorded outcome digest without changing the active registry. To reprocess source files into a fresh logical state, use a new generation/full rebuild; reapplying the same source in the active generation is not a substitute for rebuild.
- **Full rebuild:** freeze the complete source manifest and ordering, allocate generation N+1, replay every immutable source into an empty generation registry, compare input/quality/outcome counts and deterministic generation digest, then atomically point `active_generation` to N+1. Keep generation N and all source datasets/reports for audit/rollback. If any source is missing or the build fails, N remains active.
- **Changed policies/contracts:** never resume an old checkpoint under changed parser, normalization, identity or conflict behavior. Create a new generation, bind new policy versions and run the historical source set through a full rebuild. Existing v1 datasets and reports are not rewritten.

There is no requirement for change-data capture or a separate event broker. The immutable manifest and source blobs are the replay log for this bounded synthetic workflow.

## 10. Synthetic examples and state changes

Assume collection `synthetic-ledger-A`, generation 1, and policy `event-id-v1`. Event fingerprints below are symbols for hashes of normalized rows.

### Run 1: new CSV `batch-001.csv`

```csv
event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,amount_received,receiving_currency,amount_paid,payment_currency,payment_format
e-100,2026-12-01T09:00:00Z,B1,A1,B2,A2,10.00,EUR,10.00,EUR,SEPA
e-101,2026-12-01T09:01:00Z,B1,A3,B2,A4,20.00,EUR,20.00,EUR,SEPA
```

Existing quality report: source=2, accepted=2, rejected=0, within-file duplicates=0. Incremental dispositions: `e-100 new`, `e-101 new`. Registry size becomes 2; checkpoint becomes source sequence 1.

### Run 2: overlapping `batch-002.csv`

```csv
event_id,timestamp,sender_bank,sender_account,receiver_bank,receiver_account,amount_received,receiving_currency,amount_paid,payment_currency,payment_format
e-101,2026-12-01T09:01:00Z,B1,A3,B2,A4,20.00,EUR,20.00,EUR,SEPA
e-102,2026-12-01T09:02:00Z,B1,A5,B2,A6,30.00,EUR,30.00,EUR,SEPA
```

Its unchanged file-level quality report also says accepted=2 because it assesses that file independently. Incremental dispositions are `e-101 duplicate_prior`, `e-102 new`. Registry size becomes 3; report delta has new=1, duplicate_prior=1; checkpoint becomes 2.

### Run 3: changed content under existing ID

`batch-003.csv` contains `e-100` with amount `11.00` instead of `10.00`. Per-file quality remains accepted=1. Incremental processing reports `conflict_prior=1`; the registry still stores the original `e-100` fingerprint and amount. The new content and provenance are retained in the run outcome, not promoted as the current event. The run is `succeeded_with_conflicts`.

### Run 4: same values, different event ID

`batch-004.csv` contains `e-200` with the same values as `e-101`. Because identity is `event_id`, `e-200` is new. Registry size becomes 4; no content-based duplicate is inferred.

### Repeated file, late row and recovery

- Submitting the exact `batch-001.csv` digest again in the same collection marks that manifest occurrence `duplicate_source`; it does not add events. Its source sequence is recorded and the checkpoint advances across that no-op occurrence. The normal upload path may still retain/reuse its source blob and per-file job/dataset according to its existing idempotency key.
- A later file with timestamp `2026-11-30T08:00:00Z` and unseen ID `e-300` is accepted as new despite being out of event-time order. No watermark drops it; event time is not the checkpoint.
- If the worker crashes while reading this source, no incremental source transaction commits. On retry, it processes the bounded file again. If it crashes after the source transaction commits, the source outcome, registry row and checkpoint are all present, so resume skips it. No second event is inserted.
- If publication fails before commit (for example, a transient SQLite busy/IO failure), mark the attempt failed-retryable and leave the source checkpoint at its prior value. The next attempt verifies and reprocesses the whole file; its source outcomes, registry changes and checkpoint commit together. A repeated failure is visible and bounded by the normal retry policy, not treated as success.

## 11. Compatibility and migration requirements

- Add an additive migration such as `V009__incremental_ingestion.sql`, following the repository’s migration runner ordering and full-filename migration identity. Do not rename, rewrite or delete V001–V008 migrations.
- Add new tables and indexes only; do not alter current `datasets`, `row_outcomes`, `jobs` status/kind constraints, upload/poll/retry routes, CSV schema, reason codes, or existing quality report fields/invariants.
- Keep old batch jobs, dataset IDs, source hashes, reports, preparation/prediction references and stored lineage readable exactly as before.
- Bind every new collection run to the existing schema/cleaning versions and the new event-identity/deduplication policy version. A future policy change requires a new generation, not an in-place reinterpretation.
- Add closed internal report/manifest contracts and deterministic serialization. If an API is later needed, add a separate explicitly versioned route; it is not required for the initial CLI design.
- Existing uploads remain independent batches unless an operator explicitly submits their source in a collection manifest. No implicit global dedupe or behavior change occurs for existing users.
- Before implementation, create/update the Feature 008 specification, plan and tasks with this additive scope and obtain any required team scope approval. This proposal itself is not authorization to implement a new feature.

## 12. Component choices, alternatives, trade-offs and failure modes

| Component | Proposed minimum | Alternative | Trade-off / failure mode and mitigation |
|---|---|---|---|
| Logical run and attempts | SQLite run row plus immutable attempt rows; closed manifest digest and stable run ID | Treat every upload job as the logical run | Job IDs currently describe one file/stage; conflating them obscures multi-source progress. Extra rows are small and auditable. A changed manifest under same key must conflict. |
| Source collection/identity | Explicit collection namespace, stable producer source identity, exact source digest and manifest order | Filename, upload key, or global source hash | Filenames can change/collide; upload idempotency keys are request-scoped; global keys can combine unrelated sources. Require stable producer identity and scope it to collection/generation. |
| Persistent dedupe | Unique event registry key plus canonical fingerprint and first-source lineage | Re-scan all prior CSVs on every run; content-hash every event as key | Historical rescan grows linearly; content key collapses distinct events. Registry is compact and indexed. A conflict never overwrites first-seen data; emit an explicit outcome. |
| Checkpoint | Last committed source sequence/digest, updated with source publication | Byte/row cursor or event-time watermark | Row cursor requires parser state for quoted multiline CSV and partial staging; watermark is not a commit marker and can lose late rows. Source checkpoint fits bounded files; crash cost is one-file reparse. Only the next sequence is eligible, preventing out-of-order first-seen conflicts. |
| Atomic publication | One SQLite transaction per source for event outcomes, registry inserts, counts, source status and checkpoint | Separate commits per table or whole multi-file run transaction | Separate commits create “checkpoint advanced but rows missing” or duplicate effects. One large transaction per file may hold SQLite’s writer lock; existing one-worker limit and 100k row cap bound this. Measure before adding chunked staging. |
| Replay/rebuild | Resume immutable run at checkpoint; full rebuild into shadow generation and atomically switch pointer | Mutate active ledger in place or clear data before rebuild | In-place rebuild risks losing the last good state. Shadow generation costs temporary local disk/SQLite space but preserves rollback and deterministic comparison. Missing blobs block activation. |
| Incremental report | Separate versioned collection report derived from persisted outcomes | Change existing quality response to include collection totals | Changing existing response/count meaning would break clients and historical interpretation. Separate report avoids ambiguity; derived totals must be deterministic and scope-labeled. |
| Lineage/observability | Link collection, generation, run, attempt, source dataset/hash, record number, event ID/fingerprint and first-seen source; aggregate counters and safe reason codes | Log each transaction row or rely on current job logs only | Row-level raw data logging leaks account values; current jobs cannot explain cross-file outcomes. Persist safe row dispositions and log only aggregate counts/reason codes. |
| Execution infrastructure | Reuse SQLite, blobs, current single worker/lease boundary and operator CLI | Add Redis, Kafka, Spark, cloud object storage or separate worker service | No current scale/availability requirement justifies added operations. SQLite remains single-host/single-writer; if throughput or concurrent tenants become a requirement, revisit the architecture via separate approval. |



