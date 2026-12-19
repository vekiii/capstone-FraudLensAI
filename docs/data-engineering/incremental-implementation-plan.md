# Incremental CSV ingestion: staged implementation plan

**Status:** planning proposal only; implementation and migration are not authorized by this document.  
**Basis:** [current pipeline review](current-pipeline-review.md) and [incremental ingestion design](incremental-ingestion-design.md), which inspected Feature 008 source branch `feature/csv-mlops-pipeline` at `6e171e5`.  
**Compatibility boundary:** preserve `csv-transactions-v1`, existing upload/job/dataset APIs and single-file quality report meaning. This plan covers ingestion and quality only; it excludes incremental model scoring.

## Scope and feature placement

Recommend a **separate feature specification**, using the next available feature number after checking the team’s canonical feature registry. The proposed collection ledger introduces multi-file state, cross-upload event identity, source manifests, checkpoints, generation switching, and a new report lifecycle. These are meaningful new behaviors beyond Feature 008’s independent bounded CSV batch contract; implementing them as untracked additions to Feature 008 would blur its reviewed acceptance boundary and risk its existing gates. The existing code, SQLite, blob store, and worker can be reused, so this is not a recommendation for new infrastructure.

The constitution’s team-controlled-scope principle and repository instructions require explicit team approval before implementing out-of-scope functionality, with benefit and schedule impact recorded. Team approval is therefore a **pre-implementation gate**, whether the team ultimately amends Feature 008 or creates a separate feature. The present request authorizes this plan, not that implementation. No Feature 008 checklist, PR #13 review gate, API, or existing task is waived. Since this checkout is based on `origin/main` at `bee6ff9` and does not contain the Feature 008 specification/task tree or local PR #13 integration, those records must be reconciled against the canonical feature branch before implementation planning is accepted.

## Requirements and implementation sequence

The units below are ordered by dependency. Each should be a reviewable task group with its own acceptance evidence. Names of likely files are based on the Feature 008 source inspected by the review and must be confirmed on the selected implementation branch.

### Unit 1 — Durable logical ingestion runs and attempts

- **Objective / learning outcome:** distinguish a multi-file business operation from its worker jobs and retry attempts; learn durable state-machine design and idempotent command handling.
- **Requirements:** create a stable `run_id`; freeze manifest and policy digests; record status and timestamps; bind run idempotency key to the request digest; same key/same request resumes or returns the run, while same key/different request conflicts; record immutable attempts separately from ordinary quality-job attempts; allow only one active append/rebuild run per collection generation.
- **Dependencies:** approved feature scope and lifecycle/status vocabulary. No manifest execution is needed yet; a minimal closed run request fixture can exercise persistence.
- **Likely files:** `backend/src/fraudlens/csv_pipeline/repository.py`, `contracts.py`, `cli.py`; new `incremental.py` or `collections.py`; additive migration under `backend/migrations/csv_pipeline/`; new `backend/tests/csv_pipeline/test_incremental_repository.py` and contract tests.
- **Database:** additive run and attempt tables with foreign keys, unique idempotency scope, digest checks, and a partial/transactional active-run guard. Do not rewrite V001–V008.
- **API/contracts:** no public HTTP changes. Add a closed, versioned internal run/manifest contract; retain all existing upload and report shapes.
- **Approach:** repository transaction creates-or-resolves a run, validates digest binding, and appends an attempt on execution start. Reuse current SQLite transaction conventions and worker lease fencing; do not confuse `job_id` with `run_id`.
- **Failure modes:** key reused with changed manifest/policy; duplicate active run; crash between run creation and attempt start; stale worker attempting status publication; malformed state transition.
- **Acceptance:** stable run identity on exact retry; deterministic conflict for changed request; attempt history survives retry; invalid transitions are rejected; concurrent creation cannot yield two active runs for one generation.
- **Required tests:** unit state-transition/digest tests; contract tests for closed versioned request; SQLite integration tests for uniqueness, transaction rollback, concurrent create, and retry resolution.

### Unit 2 — Source identity and immutable ingestion manifests

- **Objective / learning outcome:** distinguish request identity, producer source identity, content identity, and display filename; learn reproducible, ordered input manifests.
- **Requirements:** collection namespace; producer-stable `source_identity`; system-computed SHA-256 and byte length; ordered manifest entries with source sequence, schema/normalization/dedupe policy versions, and append/rebuild mode; local path accepted only by operator CLI; exact source repeats in the same generation become explicit no-op manifest outcomes.
- **Dependencies:** Unit 1; existing `blobs.py`, upload idempotency and verified blob reads.
- **Likely files:** `contracts.py`, `cli.py`, `blobs.py`, `repository.py`; additive source/collection tables and indexes; `test_incremental_contracts.py`, `test_incremental_sources.py`.
- **Database:** additive collection, generation, source, and run-source association records; unique producer source identity within its defined namespace/generation; source digest and manifest ordinal persisted.
- **API/contracts:** no HTTP impact. Versioned closed JSON CLI manifest and internal report fields; never expose local filesystem paths in API responses or logs.
- **Approach:** validate manifest before creating work; hash bytes in the application, put bytes through existing content-addressed blob store, persist immutable manifest order/digest and source-to-blob relation. Reuse existing source blobs and ordinary quality jobs where possible.
- **Failure modes:** identity collision with different bytes; duplicate manifest ordinal; changed file after manifest creation; missing/corrupt blob; path traversal or path leakage; partial blob write leaves an orphan.
- **Acceptance:** identical manifest hashes identically across invocations; changed source bytes/policy/order change manifest digest; rejected manifests create no runnable partial run; blob verification and path-safe errors hold; same file can be represented in two unrelated collections without global suppression.
- **Required tests:** unit hash/manifest canonicalization; contract invalid/unknown-field tests; integration tests for blob verification, repeated sources, changed identity bytes, and safe orphan behavior; regression tests for existing upload blob reuse.

### Unit 3 — Persistent cross-batch record deduplication

- **Objective / learning outcome:** separate event identity from content fingerprint and request idempotency; learn append-only event registries and conflict accounting.
- **Requirements:** event key scoped by collection and generation plus `event_id`; canonical normalized content fingerprint; unseen key is new; same key/same fingerprint is prior duplicate; same key/different fingerprint is conflict and never overwrites first accepted event; distinct event IDs with equal values remain distinct; existing within-file duplicate/rejection semantics remain unchanged.
- **Dependencies:** Units 1–2; existing normalization/quality outputs and stable canonical row serialization in `quality.py`.
- **Likely files:** `quality.py` (reuse canonicalization only; avoid changing public quality behavior), new `incremental.py`, `repository.py`, additive event registry and per-source record outcome tables; `test_incremental_dedup.py`, existing `test_quality.py` regression.
- **Database:** unique `(collection_id, generation, event_id)` registry; immutable first-seen fingerprint and source lineage; row disposition/outcome keyed to run/source/record ordinal. Do not retrofit a global unique constraint onto `row_outcomes`.
- **API/contracts:** public per-file quality report remains byte/meaning compatible. New collection report adds separately named counts such as `new`, `duplicate_prior`, `conflict_prior`, and `duplicate_source`.
- **Approach:** consume only accepted normalized rows from the existing per-file quality result; classify deterministically against the generation registry; insert registry and safe dispositions in one source publication transaction. Persist enough references to re-explain each classification without storing sensitive values in logs.
- **Failure modes:** canonicalization drift; two concurrent sources race for an event key; same ID conflict mistaken for duplicate; equality by content incorrectly collapses distinct events; invalid row inserted into registry.
- **Acceptance:** the same input sequence always produces the same classifications and digest; one first-seen identity wins deterministically by manifest order; conflicts never mutate it; different IDs remain separate; ordinary uploads retain their existing behavior.
- **Required tests:** unit classification table; integration tests for duplicate across two files, conflicting event IDs, different IDs/equal values, invalid first occurrence followed by valid event, concurrency/unique-key race, and rollback. Regression suite proves existing quality counts and reason codes unchanged.

### Unit 4 — Incremental source checkpoints and atomic publication

- **Objective / learning outcome:** distinguish a commit checkpoint from an event-time watermark; understand atomic publication and effectively-once database effects under at-least-once execution.
- **Requirements:** process manifest entries in deterministic sequence; checkpoint only after a source is fully committed; one source’s quality dataset/row outcomes, incremental outcomes/registry, source completion, counters, checkpoint, and next-job enqueue publish atomically; retry resumes after last committed source; never promise exactly-once across filesystem and SQLite.
- **Dependencies:** Units 1–3; current worker lease/fencing, repository transaction and queue behavior.
- **Likely files:** `repository.py`, `worker.py`, new `incremental.py`, migration for checkpoint state; `test_incremental_checkpoints.py`, `test_worker.py`, `test_storage.py`.
- **Database:** one checkpoint per collection generation with last committed sequence and source digest; source publication metadata. All rows required for an outcome must share the commit transaction.
- **API/contracts:** no public API change; run report exposes checkpoint sequence/digest and safe state. Existing job status remains authoritative for the ordinary per-file job.
- **Approach:** reuse singleton worker and lease fencing; enqueue only the next file after commit. Reparse a whole bounded file after an uncommitted crash. A committed source retry is a no-op verified against source and outcome digests.
- **Failure modes:** worker crash before/after commit; stale lease publication; SQLite busy/disk-full; checkpoint ahead of data; job published but checkpoint not; duplicate enqueue; filesystem blob and DB non-atomicity.
- **Acceptance:** injected failure before commit leaves all source publication state/checkpoint unchanged; failure after commit followed by restart does not duplicate effects; checkpoint always identifies a fully published prefix; existing worker retry cap/fencing still holds.
- **Required tests:** repository integration tests with fault injection at transaction boundaries; worker integration tests for crash/restart and stale lease; concurrency tests for competing run requests; regression tests for existing worker failure and atomic quality publication.

### Unit 5 — Late-arriving and out-of-order events

- **Objective / learning outcome:** keep event time distinct from processing time and avoid treating a watermark as a commit marker.
- **Requirements:** accept an unseen event regardless of whether its event timestamp precedes prior events; record commit/processing time separately; classify duplicates/conflicts by event identity and fingerprint; preserve manifest order for deterministic first-seen conflict outcomes; no guessed watermark or dropping rule.
- **Dependencies:** Units 3–4; approved late-data and timestamp comparison semantics.
- **Likely files:** `incremental.py`, report contract, `repository.py` timestamp fields; `test_incremental_time_order.py`.
- **Database:** event time remains in existing accepted row representation/reference; incremental publication adds processing/commit timestamp if absent. No watermark table in v1.
- **API/contracts:** new run report may expose late/out-of-order aggregate counts only if definitions are approved; do not change CSV timestamp fields.
- **Approach:** compare event time with prior observed maximum for an explanatory late flag only; never use that maximum to reject or skip. Use manifest source sequence for checkpoints.
- **Failure modes:** timezone-naive comparison, clock changes affecting processing order, timestamp normalization differences, accidental late-event suppression, conflict result varying with file execution order.
- **Acceptance:** older unseen event is appended; out-of-order source does not move checkpoint backward; repeated/conflicting old identities follow identity rules; outputs remain deterministic under retry.
- **Required tests:** unit boundary tests for timestamp normalization and late classification; integration tests for late/out-of-order file sequence and restart; contract test for report semantics. No test should imply a completeness guarantee.

### Unit 6 — Replay, recovery, and full backfill/rebuild

- **Objective / learning outcome:** distinguish resume from replay verification and full rebuild; learn immutable input replay and safe generation activation.
- **Requirements:** resume same run only with exact frozen manifest/policy from last checkpoint; verification replay links to original and compares deterministic outcome digest without mutating active state; full rebuild processes a frozen historical manifest into a new generation; switch active generation atomically only after complete success; failed rebuild leaves old generation active; changed policy requires a new generation.
- **Dependencies:** Units 1–5; durable blobs, checkpoints, generation model, outcome digests.
- **Likely files:** `repository.py`, `worker.py`, `cli.py`, `lineage.py` (additive links), new replay/rebuild orchestration in `incremental.py`; migration for generation activation; `test_incremental_replay.py`.
- **Database:** generation status, rebuild parent, active-generation pointer, replay lineage, immutable run digest. Avoid deleting old generation rows.
- **API/contracts:** CLI commands and closed run report only; existing `/replay` prediction semantics must not be repurposed. Use a distinct ingestion replay name/contract.
- **Approach:** resume committed prefix; verify replay into isolated/non-active run state; rebuild in shadow generation; validate completeness and digest then update active pointer in one transaction.
- **Failure modes:** missing historical blob; manifest/policy drift; digest mismatch; process crash during activation; partial generation erroneously marked active; disk capacity during shadow rebuild.
- **Acceptance:** same source manifest/policy reproduces stable outcome digest; replay does not mutate active generation; failed rebuild leaves prior generation active; successful rebuild digest equals incremental generation for identical ordered sources.
- **Required tests:** integration replay from checkpoint and crash points; replay reproducibility test; full-rebuild-vs-incremental equivalence test using synthetic fixtures; rollback/activation transaction tests; regression of current prediction replay endpoints and contracts.

### Unit 7 — Incremental observability, reports, and lineage

- **Objective / learning outcome:** make every derived classification traceable while keeping operational evidence privacy-safe and aggregation scopes explicit.
- **Requirements:** link collection/generation/run/attempt/source/blob/hash/dataset/job and row ordinal/event identity/fingerprint/disposition; report per-run deltas separately from generation totals; expose source checkpoint, safe failure reason and retry counts; preserve per-file quality report and lineage; avoid raw account data in logs.
- **Dependencies:** Units 1–6; stable report and lineage contracts.
- **Likely files:** `lineage.py`, `repository.py`, `api.py` only if an already reviewed internal read path is chosen (otherwise CLI report), `contracts.py`, `cli.py`; additive lineage/outcome columns/tables; `test_incremental_lineage.py`.
- **Database:** immutable lineage references and derived aggregate snapshots or deterministic queries; no duplicate raw transaction store unless a concrete query need is approved.
- **API/contracts:** initially CLI-only, versioned internal report; existing API responses unchanged. Any public endpoint is a separate scope decision.
- **Approach:** derive counts from persisted dispositions and scope every count (file, run, generation); redact local paths and transaction fields; provide safe reason codes and content digests for reproduction.
- **Failure modes:** counts drift from ledger; raw-value/path leakage; report reflects uncommitted data; lineage points to missing blob; current quality duplicate counts conflated with cross-file duplicates.
- **Acceptance:** report counts reconcile to persisted outcomes; lineage resolves to verified source and original file dataset; failed/uncommitted work is clearly distinguished; scans for sensitive fields/path do not find them in logs/API; historical reports unchanged.
- **Required tests:** unit aggregation/reconciliation; contract snapshots and privacy-negative tests; integration lineage resolution/blob verification; regression tests for existing quality and prediction lineage routes.

### Unit 8 — End-to-end verification and review closeout

- **Objective / learning outcome:** demonstrate the whole staged lifecycle and verify historical compatibility, determinism, recovery, and equivalence without overclaiming scale.
- **Requirements:** exercise manifest → run → existing quality jobs → incremental dispositions → checkpoint → retry/restart → replay/rebuild → reports; record exact revision, environment, command, results and limits; retain existing review gates.
- **Dependencies:** Units 1–7 complete and approved; all earlier unit acceptance evidence; canonical Feature 008 tree available.
- **Likely files:** new `backend/tests/csv_pipeline/test_incremental_e2e.py`; existing `test_delivery_harness.py` only if the current harness can support this without weakening it; `docs/data-engineering/` evidence and feature-specific `evidence/`/`next_work.md` handoff.
- **Database:** migration upgrade from V008 and clean DB test; no schema changes in this verification unit.
- **API/contracts:** assert frozen public contracts, old CLI/API behavior, and additive CLI contract.
- **Approach:** run deterministic synthetic scenarios on temporary SQLite/blob roots; include restart at controlled fault points; compare normalized ledger/report digests for incremental and full rebuild; record but do not conflate fixture verification with model evaluation or hosted/reviewer approval.
- **Failure modes:** tests accidentally use shared/local state; nondeterministic timestamps included in equality digest; unrelated existing gate failures misreported as this feature; skipped tests treated as passing.
- **Acceptance:** all named scenarios pass on a clean environment; migration and historical regression pass; report/digest equality is explicitly scoped to deterministic business outputs; evidence includes revision and unrun external gates.
- **Required tests:** full unit/integration/contract/regression suite plus one operator-level end-to-end synthetic run and rebuild equivalence; no model scoring added.

## Test strategy and requirement traceability

Use **RED → GREEN → REFACTOR** for each critical behavior: first add the focused intended-behavior test and observe it fail for the missing capability; implement the smallest passing behavior; refactor while keeping focused and regression tests green. Do not manufacture a failing test for mechanical migration scaffolding. Concurrency and failure tests must use deterministic barriers/fault injection, not timing guesses.

| Test ID | Type | Requirement / scenario and rationale | Planned coverage / unit |
|---|---|---|---|
| T-UNIT-01 | Unit | Run digest/state transitions (U1) | Same manifest retry resolves same run; illegal transition and changed digest fail. |
| T-CONTRACT-01 | Contract | Manifest/report closed schemas (U1–2, U7) | Unknown fields, missing identity, invalid mode/order and path-free report rejected; version frozen. |
| T-INT-01 | Integration | Repeated identical submissions (U1–2) | Same idempotency key/request returns same run; exact source repeat is a no-op; different operation key does not duplicate collection effects. |
| T-INT-02 | Integration | Conflicting idempotency keys (U1) | Reusing key with changed manifest/policy conflicts without mutating prior run. |
| T-UNIT-02 | Unit | Identity/fingerprint matrix (U3) | Same ID/same content duplicate; same ID/changed content conflict; different IDs/equal values distinct. |
| T-INT-03 | Integration | Duplicate records across files (U3) | First file inserts; later overlapping event produces prior duplicate; counts/registry reconcile. |
| T-INT-04 | Integration | Conflicting event identities (U3) | Existing event ID with changed content is recorded as conflict and first value remains immutable. |
| T-INT-05 | Integration | Concurrent ingestion requests (U1–4) | Barrier-controlled concurrent starts cannot create two active runs or double insert an event; unique constraint and transaction behavior verified. |
| T-UNIT-03 | Unit | Late/out-of-order event classification (U5) | Old timestamp is accepted; timestamp does not set checkpoint; manifest order determines first seen. |
| T-INT-06 | Integration | Late and out-of-order events (U5) | Older unseen event and out-of-order file persist; no watermark drop; retry yields same disposition. |
| T-INT-07 | Integration | Worker failures/restarts (U4, U6) | Crash before source commit reprocesses one file; crash after commit resumes without second effect; stale lease is fenced. |
| T-INT-08 | Integration | Transaction rollback (U3–4, U6) | Inject failure between registry/outcome/checkpoint writes; none of that source’s writes survive. |
| T-INT-09 | Integration | Failed checkpoint publication (U4) | Failed commit leaves checkpoint at prior prefix; retry advances it only with all source effects present. |
| T-INT-10 | Integration | Replay reproducibility (U6) | Same frozen manifest/policy reproduces digest; changed policy is rejected for resume; verification replay does not mutate active generation. |
| T-INT-11 | Integration | Full rebuild and activation (U6) | Failed shadow rebuild leaves old active pointer; successful activation is atomic and retains old generation. |
| T-REG-01 | Regression | Historical batch/API behavior (all units) | Existing CSV contract, upload idempotency, within-file duplicate rules, report counts, worker retry, lineage, prediction replay unchanged. |
| T-E2E-01 | End-to-end | Incremental lifecycle (U8) | Synthetic manifest with two overlapping files, conflict, late row, retry, report and lineage through operator workflow. |
| T-E2E-02 | End-to-end | Rebuild equivalence (U6, U8) | Incremental append and clean full rebuild over identical ordered sources yield equal deterministic registry/outcome/generation digests. |

**Why these test types:** unit tests isolate deterministic normalization, identity classification and state transitions; contract tests freeze manifest/report compatibility and negative validation; integration tests exercise real SQLite transactions, blob verification, repository/worker leases and restart boundaries; regression tests protect the established Feature 008 API and batch semantics; end-to-end tests demonstrate the operator workflow and rebuild equivalence across components. E2E coverage complements rather than replaces focused failure tests.

## Decisions requiring human review before implementation

1. **Team scope and feature placement:** approve a separate incremental-ingestion feature or explicitly amend Feature 008; record benefit, schedule impact, owner, and decision under the constitution. Confirm the next feature number from the canonical branch.
2. **Identity governance:** confirm the producer’s `event_id` stability and uniqueness scope, collection namespace ownership, and whether event IDs can repeat across unrelated producers.
3. **Canonical equality:** decide whether numerically equal decimal representations such as `10.0` and `10.00` have identical event fingerprints, consistent with the existing normalization contract; freeze that policy version before persistent dedupe.
4. **Conflict and correction policy:** confirm immutable first-seen conflict behavior and that corrections/supersession are out of scope; determine whether conflicts produce a successful-with-conflicts terminal status or a distinct review-required state.
5. **Source repeat semantics:** confirm exact source-hash reuse within a generation, treatment of same producer identity with changed bytes, and whether a repeated source should reuse a historical per-file quality dataset.
6. **Run operations:** approve one active run per generation, append ordering, cancellation behavior, retry cap, and how operators resolve permanently blocked sources.
7. **Late data/reporting:** confirm acceptance without watermark and whether “late” is an informational count only; no event-time completeness claim should be made.
8. **Interface and limits:** approve operator-only local manifest CLI, source retention expectations, maximum manifest size/source count, and local storage/performance target. No public API or multi-user scale target is assumed.
9. **Migration/rebuild policy:** review additive migration, retention of old generations, activation/rollback behavior, and disk capacity requirements for shadow rebuild.
10. **Verification gates:** agree the reviewer/second-contributor expectations and how existing Feature 008/PR #13 gates remain independently tracked.

Until decisions 1–5 and 8–9 are recorded in the feature artifacts, implementation must not begin. No application tests were run for this planning document; the tests above are requirements, not reported results.

## Source and limits

This plan derives from the two linked reviews and repository governance read on 2026-12-19. Feature 008 artifacts and PR #13 state were inspected on their source branch per the current review, but are absent from this `origin/main`-based documentation checkout. Confirm exact file paths, outstanding gates, schema migration ordering, and current branch/PR state before turning these proposed units into normative feature tasks. No code, database migration, contract, or existing review gate was changed by this plan.
