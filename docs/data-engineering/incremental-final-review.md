# Incremental CSV ingestion final review

**Review date:** 2026-12-19  
**Recommendation:** **NO GO** for the incremental feature. The repository contains a proposal, not an approved or implemented incremental feature. There is no incremental migration, runtime code, test suite, or execution evidence to independently review. This review does not infer approval from draft artifacts.

## 1. Implemented functionality

No incremental ingestion functionality is present in the inspected repository state. The candidate Feature 010 specification, plan, data model, internal contract, tasks, architecture and ADRs remain proposal artifacts with unchecked tasks. They do not establish that any requirement is implemented.

The recorded Feature 008 baseline is an independent batch CSV pipeline. Its available source ref is `origin/feature/csv-mlops-pipeline` at `6e171e5af2b0ce5a978a22adc330a33ae763e462`. It has bounded CSV validation/quality, immutable hash-addressed blobs, SQLite jobs/datasets/row outcomes, worker leases/fencing/retries, per-file lineage and existing scoring behavior. It does not provide the proposed persistent cross-file event registry, collection checkpoint, logical incremental run, source manifest reconciliation, or generation rebuild.

Current checkout is `docs/feature-008-pipeline-review` at `bee6ff9d255e323c2b9b6e97e634946d19600fc2`, based on `origin/main`. No Feature 008 implementation tree is checked out here. The Feature 008 source ref was exported to a temporary directory solely to run baseline tests; no application files were copied into the working tree. No approved incremental feature ref or hosted incremental execution evidence was identified.

## 2. Final architecture and execution flow

There is no final implemented incremental architecture. The proposed architecture, if subsequently approved, is documented in [candidate architecture](../../specs/010-incremental-csv-ingestion/architecture.md): local ordered manifest → durable logical run → existing Feature 008 quality job → existing dataset/file outcomes → atomic incremental reconciliation/checkpoint → derived report. Append and rebuild are serialized per collection; rebuild would populate a shadow generation and switch the active generation only after verification.

That flow is design intent only. The transaction boundary, recovery handling, worker retries, event conflict semantics and atomic generation activation have not been implemented or verified. Feature 008's existing single-file publication behavior must not be mistaken for incremental checkpoint atomicity. The proposal expressly does not claim exactly-once behavior across SQLite and filesystem storage.

## 3. Changed files and purpose

The current review task added only documentation:

- `docs/data-engineering/incremental-final-review.md` — this independent review and evidence classification.
- `next_work.md` — current review progress, results, blockers and next step.

The prior local proposal files under `specs/010-incremental-csv-ingestion/` are untracked proposal artifacts from earlier planning work, not approved code changes. No application code, migration, runtime contract, fixture, or dependency was changed in this review. No commit, push or merge was performed.

## 4. Database migration review

Feature 008's recorded migration set ends at V008. Its existing migrations and storage tests provide the baseline SQLite schema. No incremental V009 migration is present in the checkout, Feature 008 source ref, or candidate implementation evidence. Accordingly:

- No incremental primary/foreign keys, uniqueness constraints, indexes, triggers, transaction behavior, or rollback paths can be inspected in executable SQL.
- The proposed six-entity model (collection, generation, logical run, source occurrence, event registry, record outcome) remains conceptual. Its composite key/FK feasibility, partial indexes, active-run constraint and source-sequence allocation have not been demonstrated against SQLite.
- Clean Feature 008 database initialization and existing Feature 008 storage/migration tests were exercised as part of the baseline subset below.
- Migration from the existing Feature 008 schema **to an incremental schema was not run**, because such a migration does not exist. No claim of upgrade compatibility is made.
- No empty or half-published incremental state was tested because no implementation exists.

The design's separation of existing quality publication and incremental ledger publication is plausible but unverified. Its critical invariant requires source outcomes, registry inserts, occurrence completion and checkpoint to share one transaction. Worker job completion and the later reconciliation transaction would be separate; recovery must reuse the completed quality dataset after a crash between them. No test establishes those claims.

## 5. Requirement-to-test traceability

Candidate requirements and planned test IDs appear in the [specification](../../specs/010-incremental-csv-ingestion/spec.md) and [tasks](../../specs/010-incremental-csv-ingestion/tasks.md). The matrix below distinguishes planned coverage from executed evidence.

| Requirement area | Planned coverage | Actual status |
|---|---|---|
| Manifest validation and run idempotency | CT-01, IT-01/02, UT-01 | Not implemented; not run |
| Cross-file duplicate and conflict identity | UT-03, IT-05/06 | Not implemented; not run |
| Checkpoint atomicity and transaction rollback | IT-07/08 | Not implemented; not run |
| Quality-success/reconciliation crash recovery; worker retries | IT-09/10 | Not implemented; not run |
| Late/out-of-order records | UT-04, IT-11 | Not implemented; not run |
| Concurrent append/rebuild and identity races | IT-12 | Not implemented; not run |
| Failed/successful rebuild and active pointer swap | IT-13, E2E-02 | Not implemented; not run |
| Replay reproducibility | IT-14, E2E-01 | Not implemented; not run |
| Reports, lineage and privacy | CT-02, IT-15, REG-02 | Not implemented; not run |
| Existing CSV/API/quality/scoring compatibility | REG-01/03 | Incremental compatibility tests not implemented; Feature 008 baseline subset passed |

## 6. Actual test and benchmark results

**Locally verified — Feature 008 baseline only:** exported `origin/feature/csv-mlops-pipeline` at `6e171e5` to a temporary directory and ran with the repository's local Python 3.14.10 / pytest 9.2.0 environment. Command was `python -m pytest --basetemp <workspace>/.pytest-tmp/<unique> <five selected test files>` for `test_quality.py`, `test_upload_api.py`, `test_storage.py`, `test_worker.py`, and `test_lineage.py`. Result: **92 passed in 25.93s**. This covers existing parser/quality, upload, storage/migration, worker retry/fencing/publication and lineage cases at baseline scope; it does not test incremental functionality.

The first attempt used pytest's default system temp directory and failed all 92 cases during fixture setup with `PermissionError` scanning `AppData\Local\Temp\pytest-of-IsidoraPopovicLUKOWA`. Rerunning with `--basetemp` inside the writable workspace passed all 92. This setup failure is not counted as an assertion failure and is retained as an environment limitation.

An earlier harness attempt streamed `git archive` through the PowerShell native-command pipe; Windows `tar` reported a damaged archive, and `uv` could not acquire its default cache lock. No tests ran from that partial export. The export was repeated using `git archive --output` to a temporary archive, then the already available workspace virtual environment, and the passing run above. These were harness/environment failures, not product test failures.

**Hosted runners:** no hosted incremental run was found or executed. No hosted result is claimed.

**Clean database and migration:** the selected baseline `test_storage.py` suite passed, including its scoped migration/idempotency coverage. This is not an incremental clean-install/upgrade test. The proposed incremental migration is absent, so neither migration scenario can be tested for the feature.

**Full synthetic incremental scenario:** not run / not possible without implementation. There are no measured results for initial ingestion, overlap, repeated source, conflicting event, late arrivals, worker failure, checkpoint recovery, rebuild, or incremental-vs-rebuild equivalence.

**Performance and database growth:** not measured. No incremental code or schema exists to benchmark. Therefore duration, records/second, duplicate counts, and DB growth at bounded dataset sizes are **N/A**, not zero. Feature 008's 25.93-second test-suite duration is not an ingestion performance measurement. No production-scale claim is made.

## 7. Remaining risks and limitations

- There is no approved implementation to review; candidate feature scope, architecture base and candidate number remain subject to team decisions in the readiness review.
- Identity risks remain: event-ID scope, source identity stability, byte-repeat scope, canonical Decimal/null/timestamp representation, and the final conflict/run status.
- The proposed six-table model and indexes are not validated with migration SQL or concurrent SQLite tests.
- Checkpoint sequence reservation/cancellation, concurrent run admission, conflicting writers, rollback, lost acknowledgements and generation activation are unverified.
- The proposed quality-then-reconciliation transaction boundary can expose a successful file-quality job while collection state remains pending. Operator status and retry semantics need tests.
- No incremental lineage/report privacy tests, retention measurements, database growth measurements, or rebuild equivalence results exist.
- SQLite single-writer capacity remains an intended local-workload constraint, not a measured throughput limit.
- Feature 008 T074–T078 and PR #13 review gates remain separate, open, and unaffected by this review. The 92 baseline tests do not satisfy or close them.

## 8. Operational recovery instructions

There are no incremental recovery commands to operate today. Do not run the proposed manifest/report contract as if it were available.

Once an implementation is approved and exists, the proposed recovery sequence is: inspect the durable logical run and safe failure code; confirm the generation checkpoint identifies a contiguous committed source prefix; resume only the same frozen manifest and policy; if quality job succeeded but reconciliation did not, reuse its completed dataset and retry that occurrence; if reconciliation transaction rolled back, retry the uncommitted next sequence; for a failed rebuild, retain the prior active generation and retry/restart into a new isolated generation according to the approved policy. These are design requirements, not currently verified procedures.

Before that future procedure can be published as operational guidance, test process crashes at every transaction boundary, worker lease expiry/reclaim, lost acknowledgement, failed next-job submission, and active-generation swap; make instructions match actual CLI and persisted status values.

## 9. Recommended pull-request checklist

- [ ] Record team approval, owner, scope, schedule impact, canonical feature number and implementation base.
- [ ] Resolve and freeze source/event identity, fingerprint canonicalization, conflict status, source sequencing/cancellation, retention and transaction/recovery policies.
- [ ] Review additive migration DDL, foreign keys, uniqueness, indexes, idempotency and rollback on both clean install and populated Feature 008 V008 database.
- [ ] Run RED → GREEN → REFACTOR tests for duplicate/conflict classification, idempotency, concurrent ingestion, transaction rollback, worker crash/restart, failed checkpoint publication and replay.
- [ ] Run full synthetic scenario including late/out-of-order records, repeated source, failed worker recovery, full rebuild and incremental/rebuild digest equality.
- [ ] Record bounded dataset sizes, elapsed time, records/second, duplicate counts, SQLite growth, environment and limitations; make no production-scale claim.
- [ ] Verify unchanged existing CSV, upload/API, quality report, scoring and replay contracts and no incremental scoring side effects.
- [ ] Verify lineage and report privacy; confirm operational recovery steps against tested states/commands.
- [ ] Record actual hosted results separately from local runs.
- [ ] Keep Feature 008 T074–T078 and PR #13 review gates separately tracked; do not mark them complete based on this feature.
- [ ] Update `next_work.md` and evidence with exact SHA, commands, results, failures and remaining review decisions.
- [ ] Obtain human code/contract review before any merge/release decision; no automatic merge.
