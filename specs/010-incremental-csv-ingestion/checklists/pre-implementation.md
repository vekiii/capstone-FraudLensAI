# Pre-implementation checklist — candidate Feature 010

**Status:** review aid; no decision below is represented as approved. This checklist recommends **NO GO** until blocking decisions are recorded.

## 1. Decisions for team review

| Decision | Recommendation | Reason / what to verify | Status |
|---|---|---|---|
| Canonical implementation base | Feature 008 at a refreshed, canonical branch | Directly matches request to reuse SQLite/blob/worker; Feature 007 is divergent and its approval defers general CSV parsing. Verify branch owner and current accepted SHA. | Open; blocking |
| Feature allocation and scope | Candidate Feature 010, separately scoped; explicitly approve benefit and estimated 5–8 contributor-days plus review | Feature 009 was historically used for data coverage/history in the Feature 008 line. Verify canonical registry and Bootcamp/MVP boundary. | Open; blocking |
| Event ID namespace | Collection plus generation | Separates independently managed collections and permits rebuild. Confirm producer event IDs are stable and non-null. | Open |
| Canonical fingerprint | Existing normalized row fields encoded by a named version; define Decimal scale, nulls, timestamp normalization | Prevents accidental false duplicate/conflict. Approve examples before tests freeze. | Open |
| Source identity/repeats | Producer identity + exact byte hash + occurrence; repeated bytes are an auditable no-op | Avoids path/filename identity and prevents reapplying same bytes. Confirm policy for same producer ID with changed bytes. | Open |
| Conflict disposition and run status | Preserve original registry; record conflict; require explicit terminal status/CLI exit semantics | Conflict must never overwrite accepted data. Decide whether run can finish as `succeeded_with_conflicts` or is blocked. | Open |
| Run retries/audit | Reuse existing job attempts for quality; no separate run-attempt table initially | Avoid duplicated retry state. Verify audit need can be answered from runs, jobs and source outcomes. | Open |
| Transaction boundary | Existing quality publication then one atomic reconciliation transaction | Preserves quality behavior and ensures ledger/checkpoint consistency. Accept visible intermediate state and recovery rule. | Open |
| Ordering/concurrency | Frozen manifest order, contiguous sequence, one mutating run per collection | Simple checkpoint and SQLite-compatible serialization. Decide cancellation and whether source sequence allocation can leave gaps. | Open |
| Retention/capacity | Retain generations until explicit local retention policy | Failed/successful rebuilds need forensic and rollback state. Set storage bounds/cleanup policy. | Open |
| Interface | Local CLI/internal contract, no HTTP change | Current request needs operator ingestion, not public API. Confirm intended operator entry point. | Open |

## 2. Technical assumptions to verify

- Canonical Feature 008 ref contains reviewed `6e171e5` plus any accepted later changes; this checkout is not that branch.
- Existing migration order ends at V008; clean initialization and upgrade from populated V008 database are supported.
- `source_blobs` digest, `jobs` idempotency/attempt/fencing, `datasets`, `row_outcomes`, and normalized record representation can be linked without changing their semantics.
- Worker retry and deterministic job submission can recover a completed quality dataset when collection reconciliation has not committed.
- SQLite constraints support the composite scope/FK design proposed in `data-model.md`; admission locking is adequate for the one-worker local workload.
- Existing lineage/report paths can supply safe blob→job→dataset links without exposing absolute paths or row content.
- Synthetic source producer can provide stable source identities and event IDs.

## 3. Required baseline tests before implementation

Run on the selected canonical base and record exact SHA/commands/results before feature edits:

1. Existing CSV pipeline quality, parser/normalization, upload API, storage/blob, worker retry/fencing and lineage tests.
2. Existing migration clean-install and upgrade checks, including V008 historical database behavior.
3. Existing API, contract, preparation, prediction/scoring and replay regression suites.
4. Relevant full backend regression (as defined by canonical feature evidence), with environment limitations recorded.
5. Existing Feature 008 integration/evidence gates reviewed independently; baseline test success does not clear T074–T078 or PR #13 review gates.

No baseline tests were run in this documentation task.

## 4. Expected database changes

One additive migration after V008, only after model approval. Proposed entities: `ingestion_collections`, `collection_generations`, `ingestion_runs`, `run_sources`, `event_registry`, `incremental_record_outcomes`. Checkpoint resides on generation; source occurrence references existing blob and quality job, with dataset derived through the job. Add scoped composite foreign keys, unique keys for idempotency/event identity/source sequence, status/disposition checks, and indexes for collection status, run occurrence order, job lookup and report disposition queries. Do not rewrite V001–V008 or add source catalog, checkpoint, run attempt, cached summary or queue tables without new evidence and approval.

## 5. Implementation dependencies

1. Team architecture/scope decision and feature-number registry confirmation.
2. Refresh canonical Feature 008 implementation and migration/worker audit.
3. Resolve identity, fingerprint, conflict, ordering, retention and transaction questions; freeze internal contract.
4. Establish baseline tests and isolated migration fixtures.
5. Begin with RED contract/repository tests, then additive migration, run admission and source occurrence path; cross-batch behavior follows only after constraints are proven.

## 6. Remaining risks and blockers

- **Blocking:** Feature 008 versus divergent Feature 007 architecture selection and explicit scope approval.
- **Blocking:** missing requested `implementation-readiness-review.md` at task start; this task creates a new synthesis review, it is not evidence that an earlier review was read.
- Feature number 010 is provisional and registry needs confirmation.
- Event/source ID availability and canonical fingerprint semantics are not yet verified against producer fixtures.
- Split quality/reconciliation transactions expose an intermediate state that requires recovery and operator status behavior.
- SQLite single-writer capacity, source order gaps, cancellation semantics, and generation retention need explicit bounds.
- Feature 008 T074–T078 and PR #13 gates are still separate, unchanged gates; incremental proposal cannot satisfy them.

## 7. Recommended first implementation task

After the blocking decisions and baseline run, start with contract and repository **RED tests** for a closed manifest, request-digest idempotency, scoped uniqueness/FKs, immutable event identity, and checkpoint rollback in an isolated SQLite database. Tests should fail for the intended missing behavior before implementation. Then add the smallest approved additive migration; do not start by changing the worker or public API.
