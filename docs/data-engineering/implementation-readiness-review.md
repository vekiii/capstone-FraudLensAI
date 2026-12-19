# Incremental CSV ingestion implementation readiness review

**Review date:** 2026-12-19  
**Status:** synthesis review prepared for team review; implementation is **NO GO** pending decisions below.  
**Important provenance:** the requested `implementation-readiness-review.md` did not exist in the current checkout or in the inspected Feature 008 source inventory at the start of this task. This is a newly created review; it is not a previously recorded decision or approval.

## Scope and evidence inspected

Read the repository `AGENTS.md`, project constitution, current `next_work.md`, the existing Feature 008 specification/plan/tasks/contracts/implementation/tests/evidence through its Git ref, and the four pre-existing incremental design documents: [current pipeline review](current-pipeline-review.md), [incremental ingestion design](incremental-ingestion-design.md), [implementation plan](incremental-implementation-plan.md), and [incremental design review](incremental-design-review.md). Inspected current branch/status and revision history before documentation edits.

Current checkout is `docs/feature-008-pipeline-review` at `bee6ff9d255e323c2b9b6e97e634946d19600fc2`, based on `origin/main`; it does not contain Feature 008 implementation. The inspected Feature 008 source ref is `origin/feature/csv-mlops-pipeline` at `6e171e5af2b0ce5a978a22adc330a33ae763e462`; the recorded review found no changes from that revision in the source ref at that review point. Reconfirm current remote state and accepted branch before implementation.

A separate local worktree/ref, `feature/data-engineering-mlops-platform` at `36ddc24ce1963ad5778b0bd6c75dfd48ecd1504d`, is divergent from Feature 008 and proposes PostgreSQL/MinIO/platform workers. Its approval record is bounded: some ingestion/storage tasks were approved, but general CSV row parsing/processing and Bronze/Silver work are deferred pending later decision. The sibling worktree's working-tree cleanliness was not verified because Git ownership safety blocked status inspection; no Git safety configuration was changed. Do not infer that the Feature 007 approvals authorize this proposal.

Feature number 009 was historically used by a data-coverage/history proposal in the Feature 008 line. This draft is therefore placed at `specs/010-incremental-csv-ingestion/`, with candidate 010 still subject to canonical registry confirmation. Feature 008's T074–T078 and PR #13 gates remain independently open and unchanged.

## Architecture reconciliation

For a concrete proposal, the new Feature 010 artifacts select the Feature 008 architecture as an **assumption**, not an approved decision: SQLite, immutable source blobs, existing quality jobs/attempts/fencing, datasets and per-file row outcomes. This matches the user's explicit preference to reuse those components and the current bounded local workload. The Feature 007 architecture is not mixed in. If the team chooses Feature 007 instead, persistence, worker execution, transaction boundaries and contracts require a fresh design review; do not port this schema by assumption.

The proposed minimum is six additive tables: collection, generation, logical run, source occurrence, immutable event registry and incremental record outcome. The generation row owns the contiguous checkpoint. Existing job attempts represent per-file execution attempts; no separate run-attempt/source-catalog/checkpoint/summary table is justified without a measured requirement. Composite scope foreign keys and uniqueness are essential. Reconfirm SQLite's exact constraint/index feasibility in a reviewed migration design before writing SQL.

Quality publication and collection reconciliation are separate transactions. First, Feature 008 publishes its unchanged file quality result. Second, one transaction writes all source dispositions, event winners, occurrence completion and checkpoint. A process crash between those transactions recovers from the existing completed dataset; a crash before second-transaction commit leaves checkpoint and collection effects unchanged. This is idempotent at-least-once execution, not cross-filesystem exactly-once. Rebuild uses a new inactive generation and only swaps the active pointer after verified completion.

Identity remains deliberately separated: request/idempotency digest; exact source byte hash; producer source identity; manifest occurrence; event ID; canonical event-content fingerprint. Event-time ordering is not used for checkpoints; late unseen events are retained. Existing file quality counts remain intact and collection outcomes are reported separately. The internal manifest/report is local only; existing CSV, HTTP, quality and scoring contracts remain unchanged.

## Gaps, contradictions and unverified assumptions

- The prior draft was numbered Feature 009 despite historical use of 009; corrected to candidate 010, still pending canonical registry confirmation.
- Architecture documents previously assumed Feature 008 remained the base. The Feature 007 divergent work and bounded approval records make that assumption a blocking team choice.
- `data-model.md` was marked as six entities but had old Feature 009 wording in its body; that wording is corrected. The schema remains conceptual, not migration-ready SQL.
- The required `implementation-readiness-review.md` was missing; this new document fills the review role but cannot substitute for earlier approval.
- The source/event identity semantics are not confirmed against the synthetic producer. Canonical Decimal scale, null normalization, timestamp representation, conflict terminal status, source identity reuse, source sequence reservation/cancellation and retry audit requirements remain open.
- Requirements say exact source repeats are no-ops and different source identities with identical bytes also do not reapply records. Verify whether this should be scoped per generation and how the no-op occurrence links its prior source.
- The two-transaction boundary can leave a quality job complete while a logical run is pending. CLI/report state and operator recovery behavior need acceptance.
- Run status enumeration and whether conflicts are terminal, retryable, or successful-with-conflicts are provisional in the contract; resolve before closing contract tests.
- In-memory/local blob orphan behavior and cleanup must be understood before changing admission order. Avoid new garbage-collection semantics without evidence.
- SQLite single-writer concurrency, data retention, rebuild storage cost and practical dataset volume lack measured acceptance limits.
- No baseline tests or migration checks were run for this documentation task. No application behavior was modified.

## Proposal artifacts prepared

- [Candidate specification](../../specs/010-incremental-csv-ingestion/spec.md)
- [Implementation plan](../../specs/010-incremental-csv-ingestion/plan.md)
- [Ordered tasks and test traceability](../../specs/010-incremental-csv-ingestion/tasks.md)
- [Proposed data model](../../specs/010-incremental-csv-ingestion/data-model.md)
- [Architecture and decision comparison](../../specs/010-incremental-csv-ingestion/architecture.md)
- [Internal manifest/report contract](../../specs/010-incremental-csv-ingestion/contracts/incremental-ingestion-v1.md)
- [Architecture decision records](../../specs/010-incremental-csv-ingestion/adrs/)
- [Pre-implementation checklist](../../specs/010-incremental-csv-ingestion/checklists/pre-implementation.md)

Artifacts are proposed, not approved. Every task remains unchecked. Planned critical behavior tests follow RED → GREEN → REFACTOR. Existing Feature 008 and PR #13 review gates are not edited or claimed complete.

## Decision requested and recommendation

First decide which implementation architecture is canonical. Recommendation: use Feature 008's SQLite/blob/worker path for this bounded synthetic CSV extension because it satisfies the explicit reuse constraint and avoids duplicating platform infrastructure. This is conditional: the team must confirm the current Feature 008 branch/ref is still the intended integration base and approve the feature's scope/priority/schedule. Feature 007 approvals are not blanket approval for CSV parsing or incremental publication.

Then confirm candidate feature number 010; event/source identity and canonical fingerprint rules; conflict completion semantics; sequence/cancellation and collection serialization; the split transaction/recovery state; and retention/capacity. The pre-implementation checklist gives recommendations and the concrete verification questions.

## Readiness recommendation

**NO GO for application implementation or migration.** Documentation is coherent enough for team review, but implementation cannot begin until the architecture baseline and scope are approved and identity, conflict, sequencing, transaction and retention decisions are recorded. Feature number remains provisional. After decisions, refresh the selected base, run and record the baseline checks, reconcile proposal artifacts to accepted decisions, and begin with RED contract/repository tests followed by an additive migration. No code, migration, dependency or review-gate change was made here.
