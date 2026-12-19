# Graph database investigation proposal

**Status:** exploratory proposal for team review; no graph database or projection is approved.
**Scope:** synthetic relationship analysis only. This document does not change Feature 008/010, scoring, APIs, contracts, or storage architecture.

## 1. Problem statement and user benefit

Investigators may benefit from seeing transaction counterparties, short paths between accounts, circular flows, counterparties shared by cases, and the source records that support each connection. A graph representation can make these relationship patterns easier to express and inspect. That benefit is concrete only if the product adds relationship-oriented investigation queries that are awkward or too slow in the current workflow.

The current repository does not establish a concrete unmet production query or latency target for graph exploration. Feature 008 is a batch CSV quality, preparation, scoring, and lineage pipeline. Feature 010 adds collection-scoped reconciliation and source checkpoints; it does not add graph traversal or change model scoring. The constitution explicitly excludes graph databases without team scope approval. Therefore, the proposal recommends no graph database in the approved MVP. A bounded, reproducible comparison can be authorized separately if the team identifies an investigation workflow and measurable service target.

## 2. Current relational capabilities

The CSV contract contains `event_id`, `timestamp`, sender/receiver bank and account identifiers, amounts, currencies, and payment format. Feature 008 stores exact source bytes by SHA-256 in `source_blobs`, per-file datasets in `datasets`, and per-row quality outcomes in `row_outcomes`. The source bytes remain the evidence for the normalized transaction fields; `row_outcomes` records accepted/rejected/duplicate status and does not itself constitute an account relationship index. Feature preparation has separate normalized feature records, but those are model inputs and are not a general transaction graph.

Feature 010 V009 adds collections, generations, logical runs, ordered source occurrences, an immutable event registry, and per-record incremental outcomes. `event_registry` keys an event by collection, generation and event ID, stores its canonical content fingerprint and first-seen source occurrence, and prevents update/delete. It does not store sender/receiver account endpoints, bank endpoints, or a queryable graph. Its rows can support source/event reconciliation and provenance, not answer account relationship queries alone.

Relational storage represents entities in tables and links them by keys. Indexed joins work well for known relationship shapes: direct counterparties, account-to-bank membership, case membership, and shared counterparties can all be represented in normalized tables and queried with joins. A recursive common table expression (CTE) can walk a graph stored as an edge table. SQLite documents recursive CTEs as a way to query trees and graphs; indexes help the planner find matching rows efficiently. The trade-off is that the traversal logic, cycle termination, depth limits and path evidence must be written explicitly in SQL/application code. [SQLite recursive CTE documentation](https://www.sqlite.org/lang_with.html) [SQLite query planner and indexes](https://www.sqlite.org/queryplanner.html)

**Important distinction:** the current pipeline can preserve and reproduce CSV quality/model work, but current schema does not provide an indexed normalized transaction edge table for investigator queries. A relational projection may be enough; lack of a graph database is not the same as lack of relational capability.

## 3. Conceptual graph model

The following is a conceptual derived read model only. Stable identifiers are namespaced so equal strings from different synthetic producers cannot merge unrelated entities.

```text
(:Account {namespace, account_id})
  -[:TRANSFERRED {event_id, occurred_at, amount_paid, currency,
                  payment_format, source_digest, dataset_id,
                  record_number, collection_id, generation_no}]->
(:Account)

(:Account)-[:HELD_AT {valid_from, valid_to, source_digest}]->(:Bank)
(:Case)-[:INVESTIGATES_ACCOUNT {linked_at, source_ref}]->(:Account)
(:Case)-[:INVESTIGATES_EVENT {linked_at, source_ref}]->(:TransactionEvent)
(:TransactionEvent {namespace, event_id, fingerprint, occurred_at,
                    source_digest, dataset_id, record_number})
```

An event node is useful when cases need to point to a transfer as an entity or when provenance/version metadata should be separated from the transfer relationship. Otherwise a directed, parallel-edge-capable transaction relationship can represent one event per transfer. Banks may be represented as nodes connected by `HELD_AT`; a bank identifier on a transaction alone is simpler if no bank traversal query exists. Cases are synthetic investigation records; case links must be sourced from an explicit synthetic case fixture and must not be inferred from a label or score.

In a property graph, **nodes** represent entities, **edges/relationships** represent named links, and **properties** hold attributes on either. A relationship has a start and end node and a type; directed edges preserve sender-to-receiver meaning. Temporal edges retain event time, while ingestion time and source/run metadata retain when and where the system observed the record. Temporal validity (`valid_from`, `valid_to`) is separate from an event timestamp: it models when a bank/account or case association is asserted to hold. Neo4j’s official overview describes this node/relationship/property model and index/constraint support. [Neo4j graph database concepts](https://neo4j.com/docs/getting-started/appendix/graphdb-concepts/)

## 4. Query comparison

| Query | SQLite relational form | NetworkX in-memory graph | Neo4j property graph |
|---|---|---|---|
| Direct counterparties | Two indexed lookups over `sender_account` and `receiver_account`, combined with `UNION`; filter `occurred_at` and provenance as required. Straightforward. | `DiGraph`/`MultiDiGraph` neighbor lookup after graph load. Simple, but edge multiplicity must be preserved for multiple transfers. | Start from indexed account identity and traverse one outgoing/incoming transfer relationship. Expressive and direct. |
| Multi-hop account relationship | Recursive CTE over indexed edge endpoints, with explicit max depth, visited path/cycle handling and time filters. Feasible at bounded depth; SQL gets less readable as path rules grow. | Standard graph traversal over adjacency structures; easy to prototype path rules. Whole graph must fit process memory and be rebuilt/loaded. | Variable-length path patterns and traversal filters are natural query constructs. Still needs depth/row/time bounds and index selectivity. |
| Circular transfer path | Recursive CTE or bounded self-joins; enforce return to start, minimum cycle length, distinct internal nodes, time window and direction rules. Correctness is manageable but query grows complex. | DFS/simple-cycle routines on a loaded directed multigraph; output can grow rapidly. Preserve event-level edges. | Bounded path matching can express cycles naturally; unbounded cycle/path enumeration can be expensive and must be capped. |
| Shared counterparties | Join account-to-event edge table to two case/account associations, group by counterparty, apply minimum count. Indexed joins suffice. | Intersections of neighbor sets. Straightforward after load. | Pattern matching across case/account/transfer relationships is readable. |
| Accounts connected to cases | Join case-account and case-event bridge tables to accounts/transfers. Clear referential integrity and filtering. | Attributes/edges in memory; easy to inspect but persistence/provenance are application responsibilities. | Traverse `INVESTIGATES_*` relationships, optionally several steps. Useful if relationship paths become a repeated product workflow. |

### Relational database versus graph database

Both can persist structured facts and enforce identity constraints. Relational systems make rows, foreign keys, constraints, set operations and aggregate reporting natural. Graph databases make relationship patterns and repeated adjacency traversal explicit in the data model and query language. An index in either system narrows the initial match; a graph database does not automatically make every query faster. Workload shape, degree distribution, path depth, data volume, cache state, indexes and implementation must be measured.

**Recursive SQL CTEs** iteratively join the current frontier to edge rows. With `UNION`, a CTE can suppress repeated rows in some reachability queries; path enumeration usually needs explicit path state and cycle checks. A hard hop limit, output cap and cancellation/time limit are mandatory for investigation queries because path counts may grow sharply.

**Graph indexing** is usually for finding starting nodes/relationships by stable properties and constraints; traversal then follows adjacency. Relational indexes on both edge endpoints plus time/event keys support joins and CTE expansions. More indexes improve some reads but add write/storage cost and do not eliminate traversal growth.

**In-memory graph analytics** is not a graph database. A library such as NetworkX supplies graph containers and algorithms inside one process. Its graph classes can represent directed graphs and parallel edges (`DiGraph`, `MultiDiGraph`), but persistence, transactionality, restart recovery, access control and synchronization are external responsibilities. It is suitable for a bounded offline prototype or batch analytics where the graph fits memory, not a durable authoritative ledger. [NetworkX graph types](https://networkx.org/documentation/stable/reference/classes/index.html)

**Derived read model** means the relational/source pipeline remains authoritative and the graph is rebuilt from committed source facts for traversal reads. This isolates graph-specific shape and allows rebuilding when projection code changes. It duplicates data and introduces synchronization, lag and recovery work. A derived view in SQLite (edge table and case bridges) is a lower-cost first step.

**Eventual consistency** is not inherent to every graph database. It describes the chosen synchronization boundary when source SQLite and a separate graph store commit independently. If graph publication follows source commit asynchronously, users can see a lagging projection; retries and reconciliation are required. An in-process graph built from a fixed snapshot is also stale after source changes. A graph write in a single database transaction can be atomic within that database, but cannot make SQLite-plus-external-graph a single atomic transaction without additional coordination.

## 5. Synthetic benchmark methodology and available evidence

### Benchmark design (no benchmark dependency is approved)

Use deterministic synthetic accounts and transfers only. First implement identical expected-result fixtures and one SQL edge-table schema; compare query outputs exactly before timing. Test sparse chains, branching, hubs, cycles, repeated counterparties, temporal cutoffs, late arrivals, and case links at bounded sizes such as 1k, 10k, and 100k edges, then increase only if local capacity permits. Do not use labels, restricted scores or holdout answers to construct graph inputs or queries.

For each SQLite, in-memory and (only after approval) Neo4j run, record machine/OS, versions, dataset seed and generator parameters, indexes/constraints, warm/cold cache method, query text, repetition count and output digest. Measure median and p95 elapsed time for direct lookup, 2/3-hop reachability, bounded cycle search, shared-counterparty query and case path query. Also record peak process RSS, Python allocation peak where relevant, on-disk database/graph size, import/build time, incremental update time, sync lag, and full rebuild/replay time. Compare query complexity through reviewed query length/steps and explain-plan/profile output; label this qualitative, not a universal score. Record explainability as whether each returned path includes event IDs, event timestamps, source digest, dataset/record location, ingestion run and generation.

Measure update/synchronization separately from query speed: append one source batch, duplicate source, duplicate event, conflict, late event, failed projection write/retry, and rebuild from the historical immutable source set. Correctness includes stable node identities, preserved parallel events, no duplicate effects on retry, no mutation on conflict, temporal filtering, and equivalent result sets after rebuild. NetworkX memory measurements must include the process and data materialization; SQLite page size is not process RSS. Graph DB measurements must include its server process and persisted files. No comparisons should be accepted from different fixtures or semantics.

NetworkX is not currently declared in project dependency manifests/lockfiles (repository search found no reference). Do not install it for this proposal. A stdlib implementation can provide a limited in-memory adjacency-list baseline; a future team-approved benchmark may add NetworkX as a development-only dependency if it materially improves comparison. Neo4j requires a separately approved runtime/dependency and is not part of this measurement plan until that approval exists.

### Actual available evidence

An exploratory, single-run probe was executed with Python’s built-in `sqlite3` against SQLite **3.49.1**, an in-memory indexed table, and 5,000 deterministic synthetic directed edges. A direct counterparty lookup returned 2 neighbors in **0.000109 s**; a depth-limited recursive CTE returned 3 reachable nodes in **0.000211 s**. Materializing all 5,000 rows in Python reported **1,254,484 bytes** peak under `tracemalloc`; SQLite’s in-memory page allocation was **434,176 bytes** (`page_count × page_size`).

These are smoke measurements only: one dataset shape, one execution per query, warm in-memory database, no p95, no comparison implementation, no on-disk storage measurement, no full application ingestion cost, and Python allocation excludes SQLite C allocations and process RSS. They demonstrate that simple bounded SQL probes execute locally; they do not demonstrate production throughput or that SQLite is faster/slower than graph alternatives. No NetworkX or Neo4j benchmark was run and no results are inferred for them.

## 6. Projection synchronization and consistency model

If the team approves a future projection, keep Feature 008/010 source bytes and SQLite records authoritative. The projection consumes only **committed, quality-accepted, first-seen event records** in a specified collection generation. It excludes quality-rejected rows, prior duplicates, conflicting event content, and labels/scores/holdout fields. Every projected relationship retains `collection_id`, generation, stable event ID, canonical fingerprint, source digest, dataset/record number, and source/run occurrence reference.

The Feature 010 `event_registry` is useful as an authoritative identity/conflict registry for the accepted event key and first-seen fingerprint. It is **not sufficient by itself** as the authoritative source for graph facts: it does not contain account/bank endpoints or the full canonical record. The projection must reread accepted normalized rows via the associated dataset/source blob and quality outcomes, or a future explicitly approved immutable normalized-record store. Current requirements do not justify introducing that store.

Suggested external projection protocol, only if approved:

1. Read committed sources in contiguous generation sequence; never advance a projection cursor past a source until all its eligible records and lineage links are durable in the graph.
2. Apply records idempotently under `(collection_id, generation_no, event_id)` and verify fingerprint on re-delivery. Same identity/same fingerprint is a no-op; different fingerprint is a conflict and cannot overwrite the accepted event.
3. Commit graph data first, then persist the projection checkpoint; if the checkpoint write fails, replay and rely on graph uniqueness/idempotency. If checkpoint commits before graph data, records can be skipped, so that ordering is forbidden.
4. Report projected-through sequence and lag separately from ingestion success. Never present the graph as current if its projection checkpoint trails the source generation.
5. Rebuild into an isolated generation/snapshot from immutable source history, compare deterministic node/edge/result digests, then switch a reader pointer. Do not clear the active projection before the replacement validates.

The two stores cannot share Feature 010’s SQLite transaction. This is at-least-once projection delivery with idempotent effects, not exactly-once cross-store publication. A failed graph update is retried from the last committed projection sequence; an incomplete graph rebuild remains inactive and may be discarded/restarted.

### Identity, corrections, temporal data and deletion

- Account keys must include a synthetic producer/collection namespace and account ID; bank keys need the same collision policy. Do not merge accounts merely because display identifiers match.
- Event identity uses the existing collection/generation/event ID scope. Content fingerprint is equality/conflict evidence, not an event key.
- A repeated event with identical canonical content does not create another transfer. A conflicting event does not overwrite first accepted content or edge endpoints.
- Feature 010 currently defines conflicts but not corrections/deletions. Future correction policy must be explicit: immutable superseding event/version with `supersedes_event_id`, or a tombstone; never silently edit historical event evidence. Deletion requests also need source/audit and retention rules.
- Store `occurred_at` (event time) separately from `accepted_at`/`projected_at` (processing time). Late/out-of-order event time does not roll a source checkpoint backward; it is included at its ingestion sequence and queried by event-time filters.
- Validity intervals for account-bank/case associations must specify inclusive/exclusive boundaries, timezone and correction behavior. Do not infer relationship validity from a transaction alone.

## 7. Infrastructure and operational costs

| Option | New runtime/dependency | Operational work | Best fit here |
|---|---|---|---|
| SQLite relational edge projection | No new infrastructure; may need an additive edge/read table and indexes after approval | Query design, bounded recursive CTEs, indexes, migrations, source-row reconstruction and replay | First test if a real relationship query is required; preserves current local architecture. |
| Python adjacency graph / NetworkX | NetworkX is a new dependency; stdlib adjacency map avoids it but needs custom algorithms | Full materialization, memory monitoring, rebuild-on-start or snapshot management, independent traversal correctness | Offline, bounded experiments or batch graph analytics; not durable source of truth. |
| Neo4j | New database runtime, client dependency, local/dev/CI lifecycle and likely deployment/backup/security configuration | Schema constraints/indexes, auth, migrations/imports, monitoring, backup/restore, patching, capacity, synchronization/replay and operator training | Consider only after repeated, measured relationship workloads exceed simpler options or graph-specific operational needs are demonstrated. |

Introducing either a graph projection or graph database is outside the approved MVP and requires explicit team scope approval before implementation. Estimated schedule impact is a proposal, not an accepted commitment: a bounded SQL-vs-in-memory benchmark likely adds 1–2 team days including review; a maintained SQLite derived edge model adds several days for specification, migration, query/API/access controls and recovery tests; a Neo4j-backed projection adds at least a separate feature-sized effort for deployment, synchronization, security, replay and operational verification. Exact estimates need team capacity and acceptance criteria.

## 8. Security, privacy and interpretation

The current project is synthetic. A future graph must continue to reject or exclude real customer data unless a separate reviewed scope and privacy plan authorize it. Account IDs and paths can still be sensitive in logs even when fixtures are synthetic; logs and benchmark artifacts should contain counts, safe IDs or hashes only. Apply dataset/collection authorization before traversal, parameterize queries, audit investigation reads, and enforce maximum path depth, node/edge result count, time range, execution time and cancellation. Do not expose unrestricted traversal endpoints.

Model labels, restricted scores and holdout answers must never enter graph nodes, edges, indexes, projections, or query context. If an analyst is given a path, return the contributing transaction event IDs, event timestamps, source provenance and direction so the result can be checked against source evidence. Shared accounts, a cycle, proximity in a graph, or an observed transaction pattern show a relationship in the supplied records; they do **not** prove fraud, guilt, intent, causation, or that money was illicit. Conclusions remain for human review and require corroborating evidence.

## 9. Benefits, risks and schedule impact

**Potential benefits:** a relationship-centered mental model; concise variable-depth path queries; clear way to return connected evidence; reusable exploration for multi-hop counterparties and case links if those become frequent product workflows.

**Risks:** duplicated facts; identity collision/over-merging; stale projection; corrections/deletions semantics; unbounded traversal cost; increased attack surface and case-data exposure; additional migration/runtime/backup burden; users mistaking associations for evidence of wrongdoing; and graph setup displacing approved MVP gates. A graph can make a path easier to express while making provenance and temporal semantics easier to lose unless they are explicit properties and constraints.

No graph capability is required to preserve Feature 008 or Feature 010 behavior. The smallest future experiment is a synthetic relational edge table queried with direct indexed joins and bounded recursive CTEs, compared against a small in-memory adjacency representation. Add NetworkX only if team-approved and needed to compare standard algorithms; consider Neo4j only if measured SQL/in-memory limitations correspond to a defined user-facing requirement.

## 10. Recommendation and required team decision

**Recommendation: NO GO for adding a graph database or graph projection to the approved MVP.** Current evidence does not show that SQLite is inadequate for an identified query or scale. Indexed relational joins handle known relationship patterns, and bounded recursive CTEs support multi-hop traversal. The local smoke probe is not a comparative benchmark and must not be used to claim performance adequacy at production scale.

**Team decision requested:**

1. Is there a named investigation workflow that requires multi-hop/cycle/shared-counterparty exploration, with expected data scale, query mix and latency target?
2. If yes, approve a separately scoped, synthetic-only benchmark of indexed SQLite versus an in-memory adjacency approach; decide whether a development-only NetworkX dependency is justified before adding it.
3. Require the benchmark to show a repeatable relational limitation against agreed thresholds before considering a persistent graph projection or Neo4j feature.
4. If a projection is later proposed, review correction/deletion policy, account namespace, case-link authority, source replay, lag visibility, privacy/access controls and human-facing explanation before implementation.

Until those decisions are recorded, no architecture change, dependency, database installation, application implementation, or graph projection is authorized by this proposal. Existing Feature 008 and PR #13 review gates remain independent and unchanged.
