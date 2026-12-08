# Execute Phase 3: CSV Ingestion and Quality Pipeline (T008–T010)

Execute **Phase 3: CSV Ingestion and Quality Pipeline (T008–T010)** for `008-csv-mlops-pipeline`.

Implement, test, and validate. Do not generate another plan.

## Independent milestone objective

The overall first MVP must operate independently of any ML model:

- A user uploads a mixed-quality CSV file through the browser.
- The system parses, normalizes, validates, and deduplicates records.
- The user sees an exact, deterministic quality ledger.
- Upload retries are handled safely and idempotently.
- Stored results remain available after browser reload.
- Quality processing completes within 30 seconds for 10,000 records on the recorded workstation.

T008–T010 establish the parser, normalization, deterministic quality processing, and HTTP contract test foundations. Do not implement subsequent HTTP or frontend tasks prematurely.

## Initialization

Before any Spec Kit commands, set the following PowerShell environment variables:

```powershell
$env:SPECIFY_FEATURE_DIRECTORY = 'specs/008-csv-mlops-pipeline'
$env:SPECIFY_FEATURE_NO_PERSIST = '1'
```

Read and inspect:

- Repository instructions and architectural conventions.
- `next_work.md`.
- Phase 1 and Phase 2 implementation evidence.
- Feature specification.
- Implementation design and research decisions.
- Data model.
- `contracts/csv-and-quality-v1.md`.
- All relevant API and storage contracts.
- Feature `tasks.md`.
- Existing CSV pipeline contracts, settings, repository, blob storage, and migrations.

Verify that T004–T007 prerequisites have been satisfied before proceeding.

Inspect the current Git status and preserve all existing tracked and untracked work.

Do not silently bypass incomplete prerequisites, failed verification, or unresolved architectural blockers.

## Implementation sequence

### T008 — Parser, normalization, and row-quality tests (RED)

Create:

`backend/tests/csv_pipeline/test_quality.py`

Write intended-RED tests based strictly on `contracts/csv-and-quality-v1.md` and requirements FR-001, FR-002, and FR-003.

Cover the following areas.

**1. CSV parsing**

- Valid CSV files.
- Mixed valid and invalid records.
- Empty files and header-only files.
- Missing, unexpected, or duplicate headers according to the contract.
- Incorrect column counts.
- Malformed CSV syntax.
- Quoted fields and escaped quotation marks.
- Quoted newline characters.
- Blank physical lines and blank logical records.
- Invalid UTF-8 encoding.
- Source byte limits.
- Maximum logical record count.
- Maximum decoded UTF-8 field size.
- Correct logical record numbering.

Use the contract to distinguish row-level rejection from file-level failure. Do not invent alternative parsing behavior.

**2. C3 scalar validation**

Enforce the exact C3 constraints:

| Field | Constraint |
|---|---|
| `event_id` | ASCII `[A-Za-z0-9._-]{1,64}` |
| Bank/account fields | Nonempty, maximum 128 characters, no control characters or surrounding whitespace |
| Currency/format fields | Nonempty, maximum 64 characters |
| `amount` | `[0-9]{1,13}(\.[0-9]{1,6})?` |

Test minimum, maximum, and out-of-bound values.

Include explicit tests for:

- Unicode characters in ASCII-restricted identifiers.
- Control characters.
- Leading and trailing whitespace.
- Empty values.
- Negative and explicitly signed amounts.
- Scientific notation.
- Excessive decimal precision.
- Excessive integer length.
- Invalid numeric syntax.
- Exact Decimal representation without floating-point conversion.

Apply full-string validation and follow the contract's exact normalization rules.

Do not silently trim, truncate, coerce, round, or repair invalid values unless explicitly required by the contract.

**3. Deterministic quality ledger**

Test:

- Accepted records.
- Rejected records.
- Duplicate records.
- Conflicting records.
- Records containing multiple simultaneous validation errors.
- Exact rejection-reason precedence.
- Stable reason codes and ordering.
- Deterministic results across repeated executions.
- Correct handling of invalid records encountered before valid records sharing an identity.
- First-valid identity ownership.
- Exact duplicate detection.
- Conflicting duplicate identities.

Enforce C4:

```text
source_count = accepted_count + rejected_count + duplicate_count
```

Ensure every committed logical source record belongs to exactly one quality category.

**4. File-level failure and atomicity**

Test that file-level failures:

- Publish no dataset.
- Publish no partial quality ledger.
- Do not expose partially processed rows.
- Do not publish misleading or fabricated totals.
- Preserve repository and blob-storage consistency.
- Follow the failure-state and cleanup rules defined in the contracts.

Use failure injection where appropriate to verify rollback behavior.

**RED verification**

Run T008 before implementing production behavior.

Record:

- Exact test commands.
- Expected failures.
- Observed failures.
- Failure reasons.
- Which missing production behavior each failure demonstrates.

Do not manufacture RED by introducing artificial defects or breaking previously working functionality.

### T009 — Upload, polling, rows, and retry HTTP tests (RED)

Create:

`backend/tests/csv_pipeline/test_upload_api.py`

Write intended-RED HTTP contract tests for FR-001, FR-004, and FR-014.

Use the existing application test infrastructure and the specified API contracts.

**1. Upload request contract**

Test:

- Raw CSV request body.
- Required content type and headers.
- Valid and invalid idempotency keys.
- Missing required headers.
- Invalid or unsupported headers according to the contract.
- Disallowed origins.
- Custom-header rejection.
- Empty request bodies.
- Maximum permitted source bytes.
- Requests exceeding the source byte limit.
- Enforcement of byte limits even when request metadata cannot be trusted.

Verify that the upload endpoint does not silently accept alternative request formats.

**2. Idempotency and retry behavior**

Test:

- Identical requests with identical idempotency keys.
- Conflicting requests using the same idempotency key.
- Repeated uploads while execution is pending or running.
- Retries after execution failure.
- Maximum permitted execution attempts.
- Concurrent requests using the same identity.
- Prevention of duplicate dataset publication.
- Preservation of previously committed results.

Assert exact HTTP status codes, response schemas, and error codes from the contracts.

**3. Polling and execution states**

Test all contract-defined execution states, including applicable pending, running, completed, failed, and empty-result scenarios.

Verify:

- Uncommitted totals remain null wherever required.
- Polling does not expose partial datasets.
- Failed executions expose only permitted failure metadata.
- Completed results remain stable across repeated requests.
- Unknown identifiers receive contract-defined responses.
- Status transitions remain consistent with the storage layer.

Do not treat illustrative state names as authorization to introduce new enum values.

**4. Stored rows and pagination**

Test:

- Retrieval of committed quality records.
- Correct row ordering.
- Stable logical record numbers.
- Default page size of 100.
- Minimum page size of 1.
- Maximum page size of 500.
- Rejection of invalid pagination parameters.
- Empty result pages.
- Retrieval across multiple pages without missing or repeated records.
- Prevention of access to uncommitted rows.

**5. Capacity limits**

Verify the contract-defined limits:

- Maximum source size: 10,485,760 bytes.
- Maximum queue size: 10 pending/running entries.
- Maximum one active execution lease.
- Maximum three execution attempts.

Test exact boundaries and rejection behavior when capacity is exhausted.

**6. Disabled routes and security**

Verify:

- CSV pipeline functionality is disabled by default.
- Disabled routes behave exactly as specified.
- Origin restrictions are enforced.
- Invalid requests do not create unintended storage or execution side effects.
- Error responses never expose raw CSV cells.
- Error responses never expose internal filesystem paths.
- Internal exceptions and stack traces are not exposed through HTTP responses.
- Existing investigation API functionality remains unaffected.

**RED verification**

Execute T009 before implementing any corresponding HTTP behavior.

Record actual failures and distinguish between:

- Missing HTTP implementation.
- Missing execution infrastructure.
- Contract mismatches.
- Unexpected regressions.
- Test infrastructure failures.

T009 is a test-authoring task. Do not implement HTTP routes, background workers, retry handlers, or frontend functionality solely to make these tests GREEN during this implementation unit.

### T010 — Strict CSV ingestion and deterministic quality implementation (GREEN)

Implement:

- `backend/src/fraudlens/csv_pipeline/ingestion.py`
- `backend/src/fraudlens/csv_pipeline/quality.py`

Satisfy FR-001, FR-002, and FR-003 and make T008 pass without weakening its assertions.

**1. Strict, label-free CSV ingestion**

Implement production-grade CSV parsing that:

- Preserves the original source bytes.
- Preserves source-byte identity and trusted hashes.
- Enforces strict encoding and CSV syntax.
- Correctly handles quoted fields, escaped quotes, and quoted newlines.
- Enforces source, record, and field limits.
- Distinguishes logical records from physical lines.
- Applies the exact header contract.
- Distinguishes recoverable row failures from file-level failures.
- Produces deterministic results.

Reuse Phase 2 contracts, settings, repository, and blob-storage infrastructure where appropriate.

Do not introduce parallel implementations of existing storage or configuration behavior.

**2. Exact normalization and validation**

Implement the C3 scalar constraints exactly.

Use `Decimal` for monetary values.

Do not:

- Convert monetary values through binary floating-point representations.
- Round or truncate amounts.
- Silently sanitize prohibited identifiers.
- Accept values outside the specified grammar.
- Introduce undocumented normalization behavior.
- Depend on locale-specific numeric parsing.

Preserve precision through parsing, normalization, persistence, and serialization according to the contracts.

**3. Deterministic quality processing**

Implement:

- Exact validation-reason precedence.
- Stable reason codes.
- Deterministic classification.
- First-valid identity ownership.
- Duplicate detection.
- Conflicting identity handling.
- Stable logical record numbering.
- Exact aggregate quality counts.
- Contract-compliant normalized row representation.

Maintain the invariant:

```text
source_count = accepted_count + rejected_count + duplicate_count
```

Ensure invalid records do not incorrectly reserve identities or influence subsequent valid records contrary to the contract.

Do not use probabilistic classification, fuzzy matching, ML models, or LLM calls for quality decisions.

**4. Atomic publication**

Ensure file-level failures cannot publish a dataset.

Use the existing Phase 2 repository and blob infrastructure to maintain:

- Transactional consistency.
- Database-authoritative publication.
- Reliable rollback.
- No partial dataset visibility.
- Existing fencing and ownership guarantees.
- Connection lifecycle correctness.
- Contract-compliant failure cleanup.

Do not modify the investigation database or weaken Phase 2 storage guarantees.

**5. Model independence and label isolation**

The CSV pipeline must function without access to:

- Trained ML models.
- Model registries.
- Ground-truth labels.
- Calibration datasets.
- Evaluation datasets.
- Research validators requiring labels.
- Dummy or synthetic labels.
- Model inference services.
- LLM APIs.

Do not reuse a label-bearing research validator by injecting placeholder labels.

Shared utilities may only be reused if their independence from labels and restricted datasets can be demonstrated.

**6. Performance and resource usage**

Implement bounded and efficient processing appropriate for the specified limits.

Avoid:

- Quadratic duplicate detection.
- Repeated full-file scans without justification.
- Unbounded memory growth.
- Unnecessary database connections.
- Database commits per individual record where unnecessary.
- Repeated conversions of the same values.

Use efficient deterministic identity lookup and transaction-safe persistence.

Run a reproducible benchmark using 10,000 synthetic mixed-quality CSV records.

Record:

- Workstation CPU and available RAM.
- Operating system.
- Python version.
- Relevant dependency versions.
- Source file size.
- Input record count.
- Accepted, rejected, and duplicate counts.
- Parsing duration.
- Validation and quality-processing duration.
- Persistence duration, where applicable.
- Total measured processing duration.
- Peak memory usage, where reasonably measurable.

Use the specified measurement methodology if one already exists.

The overall MVP target is no more than 30 seconds for 10,000 records on the recorded workstation.

Clearly distinguish parser and quality-processing benchmarks from full HTTP-to-browser end-to-end benchmarks. Do not claim the complete performance acceptance criterion has been satisfied if the required integration path is not yet implemented.

## Execution constraints

- Execute in order: T008 → T009 → T010.
- Preserve the platform branch and existing application behavior.
- Preserve existing tracked and untracked work.
- Observe and record genuine RED before implementing corresponding GREEN behavior.
- Make T008 GREEN through T010 implementation.
- Preserve T009 assertions for subsequent HTTP implementation tasks.
- Treat specifications and contracts as the source of truth.
- Do not weaken tests, scalar constraints, reason precedence, trusted hashes, storage guarantees, or independence rules.
- Do not modify established contracts to accommodate an incorrect implementation.
- Do not fabricate benchmark results, test outputs, or evidence.
- Do not introduce unnecessary dependencies.
- No actual calibration or evaluation reads until B2 resolution and frozen authorization.
- Synthetic tests cannot close required positive original-model checks.
- No unrelated refactoring.
- No automatic commits, pushes, merges, or branch changes.
- Do not implement model registries, calibration, inference, drift detection, monitoring, or subsequent phases.
- Do not implement later HTTP handlers or frontend tasks.
- Do not suppress failures through skipped tests, unjustified xfail markers, or relaxed assertions.

If a genuine contract ambiguity or prerequisite blocker is discovered, document it explicitly and continue only with unaffected work.

## Verification and completion

After each implementation unit:

1. Validate the applicable acceptance criteria: FR-001, FR-002, FR-003, FR-004, FR-014, and the applicable quality-performance success criteria.
2. Record intended RED, observed RED/GREEN, commands, test counts, versions, limitations, and review findings in milestone evidence.
3. Update `next_work.md` with actual progress.
4. Update `tasks.md` only when the corresponding task's acceptance criteria are demonstrably satisfied.
5. Preserve traceability between requirements, tests, implementation files, and verification evidence.

After T010, execute:

- T008 parser and quality tests.
- T009 HTTP contract tests.
- Phase 2 contract tests.
- Phase 2 storage tests.
- Existing backend regression suite.
- Relevant frontend regression checks.
- The reproducible 10,000-record benchmark.

Separate expected T009 RED failures caused by intentionally unimplemented HTTP functionality from unexpected regression failures.

Run the existing regression suite independently of intentionally RED tests where necessary, without removing or weakening those tests.

Do not report the entire suite as GREEN while intended-RED tests remain failing.

## Evidence requirements

Record:

- Task-by-task implementation evidence.
- Requirement-to-test traceability.
- Observed RED/GREEN results.
- Boundary-value verification.
- Duplicate and conflict behavior.
- Exact reason-precedence verification.
- Decimal precision verification.
- File-failure rollback evidence.
- Model and label independence evidence.
- Security and error-disclosure findings.
- Performance benchmark results.
- Existing application regression results.
- Remaining blockers and limitations.

Use the established milestone evidence directory and naming conventions.

## Final report

Finish with:

1. **Task statuses:** T008, T009, T010.
2. **Changed files:** created and modified files with purposes.
3. **Implementation summary:** what was implemented and verified.
4. **RED/GREEN evidence:** expected and actual test outcomes.
5. **Regression results:** existing tests passed and failed.
6. **Contract compliance:** requirement-by-requirement status.
7. **Data quality verification:** parsing, normalization, rejection, deduplication, and reconciliation.
8. **Performance results:** measured 10,000-record processing time and benchmark limitations.
9. **Security and independence:** model absence, label isolation, and safe failure behavior.
10. **Unresolved blockers:** technical, contractual, or environmental.
11. **Next-task readiness:** prerequisites for subsequent HTTP and execution implementation.
12. **MVP readiness:** distinguish completed foundations from remaining browser-to-storage functionality.

**Stop after T010. Do not expand scope, bypass blockers, or generate another implementation plan.**