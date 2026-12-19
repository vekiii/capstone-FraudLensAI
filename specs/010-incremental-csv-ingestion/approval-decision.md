# Candidate Feature 010 scope and policy decision

**Decision:** approved to implement.  
**Decision date:** 2026-12-19 (Europe/Budapest).  
**Approver:** user in this project session, explicitly acting on behalf of the whole team and confirming that the team approved the proposal and requested implementation. The individual team member who owns delivery was not named; implementation is team-owned pending assignment.  
**Status:** team scope/policy approval recorded; code review, convergence and release acceptance remain open.

## Approved scope and schedule

The team approves candidate Feature 010, subject to final registry allocation, as a separate additive synthetic CSV ingestion feature based on Feature 008's local SQLite database, immutable blob store and existing quality worker. Expected benefit is a reproducible incremental ingestion, deduplication, restart, replay and rebuild workflow for synthetic bounded CSVs. Planning estimate remains 5–8 focused contributor-days plus review/integration; it is an estimate, not a delivery commitment. No new service/dependency, real data, incremental scoring, or changes to existing CSV, HTTP, quality or scoring contracts are approved.

The available implementation baseline is Feature 008 ref `6e171e5af2b0ce5a978a22adc330a33ae763e462`. The separate Feature 007 PostgreSQL/MinIO work is not mixed into this change. Feature 008 T074–T078 and PR #13 gates remain independent and open.

## Approved policy resolutions

| Topic | Resolution | Rationale / limit |
|---|---|---|
| Event identity | `(collection_id, generation_no, event_id)` | Collection isolation and rebuild isolation; event ID identifies a logical transaction. |
| Canonical content | Reuse Feature 008 `CanonicalRecord.canonical_sha256` and its exact normalized payload serialization/version. UTC timestamps normalize as Feature 008 already does. Decimal scale remains significant because `format(Decimal, 'f')` is already part of its canonical payload (`10.0` and `10.00` differ). | Avoid changing Feature 008 equality semantics or reimplementing normalization. Freeze with policy ID `event-id-canonical-v1`. |
| Event conflict | First accepted event is immutable. Later same ID/equal fingerprint is `duplicate_prior`; changed fingerprint is `conflict_prior`. Process the whole frozen manifest and finish as `succeeded_with_conflicts`; conflicts are never upserts. | Makes the handled conflict visible without retrying a deterministic record conflict forever. |
| Source identity | Producer `source_identity` is unique in a collection generation: same identity/same hash is a repeat; same identity/changed hash is rejected before run admission. Exact source SHA repeated under any identity is a committed `duplicate_source` no-op. | Separates producer identity, bytes and manifest occurrence. |
| Ordering/checkpoint | Manifest order assigns a contiguous generation sequence at run admission. Checkpoint advances only with an occurrence's atomic outcome/registry commit; event time never controls it. | Enables ordered restart and preserves late events. |
| Mutation concurrency | At most one unfinished append/rebuild run mutates a collection. SQLite `BEGIN IMMEDIATE` and unique constraints enforce local serialization; no distributed locking. | Fits current local single-worker architecture. |
| Failure/resume | Resume the same immutable run/manifest/policy. No post-admission cancellation in v1. A run blocked by an exhausted/terminal quality job remains an operator-visible blocker; it cannot be silently skipped. | Avoids data loss and checkpoint gaps; this is a deliberate operational limitation. |
| Publication/recovery | Preserve existing quality publication transaction. Reconcile one source's dispositions, event inserts, occurrence completion and checkpoint in one second SQLite transaction. Recovery reuses the existing successful quality dataset. | Avoids altering Feature 008 report semantics and keeps checkpoint atomic. Not exactly-once across the filesystem/database boundary. |
| Run attempt audit | Reuse existing quality job attempt, lease generation and failure evidence; no separate run-attempt table. | Avoids duplicate retry tracking for local workload. |
| Retention and bounds | No automated purge in v1; retain source blobs, manifests, runs and generations. Apply Feature 008's 10 MiB per-file and 100,000-row limits; cap one manifest at 100 sources and 100 MiB aggregate source bytes. Local CLI accepts only relative paths beneath the configured operator root. | Supports replay/rebuild/audit while bounding a single request. Cumulative local storage remains unbounded. |
| Interface | Local CLI/internal closed contract only; no new HTTP route. | No public consumer requirement. |

## Remaining non-approval gates

The candidate feature number must still be reconciled with the canonical feature registry during convergence. The implementation requires tests, independent code/contract review, task convergence and a release decision. This approval does not merge or publish anything and does not change the Feature 008/PR #13 gates.
