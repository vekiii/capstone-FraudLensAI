# Feature Specification: CSV and Frozen-Model MLOps Pipeline

**Feature Branch**: `feature/csv-mlops-pipeline`
**Feature Directory**: `specs/008-csv-mlops-pipeline`
**Created**: 2026-12-07
**Status (2026-12-10)**: Operational fixture slices implemented; final review and convergence handoff recorded. Actual-model/calibration and remaining execution/human gates remain open in tasks.md and next_work.md. Normative requirements below remain unchanged.
**Input**: [Original request](../../prompts/development/2026-12-07-csv-mlops-pipeline-planning.md)

## Context and Scope

Give the existing educational FraudLensAI application a complete batch journey: upload a transaction CSV, understand its quality, prepare supported data, obtain verified pretrained-model scores, and inspect lineage and monitoring. Calibrate scores only when suitable labeled data exists. The target remains the synthetic AML label, not a legal finding or a general claim about all fraud.

The first deliverable is upload plus row quality reporting. Later vertical slices add preparation/inference, reproduction/artifact management, calibration/evaluation, monitoring and repeatable delivery. Preserve existing cases, investigation, simulation and read-only scoring. The separate platform branch is neither a source nor a dependency.

Included: local synthetic operational CSVs; deterministic validation/cleaning; temporal features; one approved Feature 2 model; optional supervised score calibration; independently authorized evaluation; predictions, lineage, local artifact versioning, drift, frontend integration, automated checks and local containers.

Excluded: base-model training/tuning; arbitrary customer data; browser model uploads; new batch-to-RAG handoff; automatic account actions; Kafka; Spark; Kubernetes; distributed processing; shared multi-user hosting; automatic external deployment.

## User Scenarios & Testing

### User Story 1 - Upload and understand quality (Priority: P1)

As an analyst, I upload a supported CSV and see which records are usable and what to fix.

**Why this priority**: Useful before model artifacts exist.

**Independent Test**: Upload mixed-quality synthetic records without a model, reload, and verify durable counts and stable record reason codes.

**Acceptance Scenarios**:

1. Given valid, invalid and duplicate records, when ingestion finishes, then source/accepted/rejected/duplicate counts reconcile and record numbers explain errors without echoing account values.
2. Given identical content/configuration and idempotency key, when retried, then the original job returns; changed requests conflict.
3. Given invalid headers, label fields, encoding, size or structural CSV errors, when uploaded, then a stable file error appears and no dataset publishes.
4. Given interruption, when restarted, then durable recovery does not duplicate published records; empty/header-only input yields an explicit empty report.

### User Story 2 - Prepare and score a batch (Priority: P1)

As an analyst, I prepare accepted data and receive verified raw risk scores for eligible transactions, with reasons for every unavailable row.

**Why this priority**: Completes the first model-backed journey.

**Independent Test**: A clean synthetic batch spans more than 24 hours with declared continuous coverage. Independently verify features; compare direct/batch scores only with the approved real artifact. Doubles demonstrate wiring only.

**Acceptance Scenarios**:

1. Given valid continuous coverage, when prepared, then strict-prior features exclude equal-time peers and future events, and the first 24 hours remain warm-up.
2. Given any rejected record or unknown/gapped coverage, when prepared, then inspection is allowed with incomplete status but no scores publish until a clean dataset and valid coverage exist.
3. Given approved model/manifest/runtime, when scored, then immutable raw scores and original threshold decisions agree with the reference within the declared tolerance.
4. Given missing/tampered artifacts or inadequate history, when scoring is attempted, then explicit unavailable reasons appear without fabricated scores.

### User Story 3 - Trace, reproduce and manage versions (Priority: P2)

As an operator, I trace predictions, reproduce a run, register a verified local release and roll back deliberately.

**Why this priority**: Establishes trustworthy origins before quality claims.

**Independent Test**: Replay identical inputs/configuration; compare semantic digests; tamper with an artifact and verify refusal. Old predictions retain original release references after rollback.

**Acceptance Scenarios**:

1. Given a prediction, when lineage opens, then input, cleaning, features, code, environment and artifact references resolve.
2. Given changed artifact bytes or metadata, when verified, then scoring refuses the artifact.
3. Given interrupted publication/activation, when reopened, then only a complete old or new result is active.

### User Story 4 - Calibrate and evaluate frozen scores (Priority: P2)

As a model operator, I fit a separate score mapping, compare raw/calibrated outputs on disjoint approved data and decide whether to activate it.

**Why this priority**: Supervised calibration requires independent labels and must not delay ingestion or raw scoring.

**Independent Test**: Invented fixtures verify algorithm/isolation only. Actual performance requires approved provenance-verified calibration-fit and evaluation partitions.

**Acceptance Scenarios**:

1. Given chronological fit/evaluation partitions disjoint from base-model training/selection and each other, when calibration runs, then only the mapping fits and detector bytes stay identical.
2. Given untouched evaluation predictions, when evaluated under the frozen protocol, then raw/calibrated Brier, log loss, reliability bins and discrimination metrics include denominators and limitations; improvement is not presumed.
3. Given missing labels, low class support, overlap or unverifiable provenance, when requested, then calibration blocks with resolution requirements while raw scoring remains usable.
4. Given an accepted candidate and explicit operator activation, when a subsequent run starts, then both scores and calibration identity persist; original raw-score review policy and past predictions remain unchanged.

### User Story 5 - Monitor data and pipeline behavior (Priority: P2)

As an operator, I inspect drift, quality trends, failures and latency, and evaluate performance only when delayed approved labels exist.

**Why this priority**: Explain changing inputs and operational failures after useful scoring exists.

**Independent Test**: Compare identical/shifted batches, fail a worker and remove a baseline; inspect precise outcomes without unlabeled model-quality claims.

**Acceptance Scenarios**:

1. Given a version-matched reference and sufficient data, when compared, then drift measures and warning thresholds are reproducible.
2. Given no reference, too few records or incompatible versions, when monitored, then comparison is unavailable with a reason.
3. Given no delayed labels, when performance opens, then metrics are unavailable; drift alone never establishes degradation or triggers retraining.

### User Story 6 - Run and deliver reproducibly (Priority: P3)

As a contributor, I run the local app/worker, verify the journey in automation and build a versioned container release.

**Why this priority**: Package demonstrated behavior.

**Independent Test**: A fresh supported environment runs the documented synthetic quality journey with locked dependencies; a separate real-artifact lane proves model capability.

**Acceptance Scenarios**:

1. Given a fresh checkout, when documented checks/builds run, then fixtures work without private data or provider access.
2. Given missing model/calibration inputs, when delivery checks run, then those capabilities remain unverified and cannot receive a complete model-release claim.
3. Given an explicitly requested local activation, when a verified container replaces the previous version, then persistent history remains and rollback uses recorded prior image/release references.

### Edge Cases

Empty CSV; BOM; invalid UTF-8; duplicate/unknown/label headers; quoted newlines; broken quoting; uneven/oversized records; interrupted upload; invalid decimal precision; missing identity; ambiguous time; unknown categories; duplicate/conflicting event IDs; unsorted/equal-time events; exact 24-hour boundary; coverage gaps; warm-up only; missing/tampered artifacts; incompatible runtime; nonfinite scores; disk full; worker crash; stale lease; simultaneous retries; database contention; single-class/overlapping calibration data; nonconvergence; empty bins; missing labels/reference; small drift samples.

## Requirements

### Functional Requirements

- **FR-001**: Accept only the versioned synthetic label-free CSV schema, maximum 10 MiB, 100,000 data records and 64 KiB per field; one active worker run. Unsupported files never publish a dataset.
- **FR-002**: Validate every parseable record deterministically; report source record number and stable error/warning codes. Reconcile `source_count = accepted_count + rejected_count + duplicate_count`; structural parse errors invalidate the entire file.
- **FR-003**: Preserve original bytes; apply only versioned whitespace normalization, exact decimals, UTC normalization, stable sorting and exact-duplicate suppression. Never impute identities/amounts, invent history or convert currencies.
- **FR-004**: Provide durable submit/poll/retry and crash recovery. Identical key/content/config returns the existing job; changed requests conflict. Publish complete immutable stages only.
- **FR-005**: Require declared continuous observation coverage containing all accepted times. Reuse unchanged Feature 2 strict-prior 24-hour semantics, feature order and frozen category mapping. Mark warm-up/incomplete history; any rejected record blocks dataset scoring.
- **FR-006**: Verify approved Feature 2 model, manifest, preprocessing, runtime and output constraints. Support upload identity through an additive adapter, never forged IBM IDs. Do not train/tune the detector, refit vocabulary or substitute artifacts.
- **FR-007**: Persist raw risk scores and original frozen-threshold decisions; add calibrated scores only with a verified active calibrator. Keep synthetic-data limits and human decision authority visible.
- **FR-008**: Persist row outcomes, preparation and predictions with input/config/code/environment/model/feature/calibration digests and immutable lineage. Same pinned inputs/environment yield identical semantic result digests.
- **FR-009**: Provide immutable local artifact registration, verification, explicit release activation and rollback. Snapshot release at run creation; preserve historical runs and existing app scoring configuration.
- **FR-010**: Fit only a versioned sigmoid score mapping using authorized labels outside inference. Chronological fit/evaluation partitions must be disjoint from base fitting/selection and each other, each with at least 1,000 eligible rows and 20 examples of each class. Consumed holdouts/reused validation are ineligible.
- **FR-011**: Freeze method/eligibility/acceptance before execution. Report raw/calibrated Brier, log loss, reliability bins, AP, ROC AUC and fixed-rule precision/recall with denominators and undefined reasons. No automatic promotion, retraining, threshold retuning or fitting on evaluation.
- **FR-012**: Compare data/score drift and quality to approved immutable version-matched references; show insufficient/unavailable reasons. Delayed-label performance stays inside separately authorized evaluation. Drift cannot establish predictive degradation.
- **FR-013**: Expose bounded status/error counts, retries, durations and artifact readiness with redacted structured logs; never expose raw account values, labels or secrets in logs/monitoring.
- **FR-014**: Integrate upload, quality, preparation, predictions, lineage, artifact status and monitoring in the existing frontend, with loading/empty/partial-quality/blocked/failed/retry states and accessible tables.
- **FR-015**: Use contract, negative, temporal, leakage, recovery, regression and browser checks with RED -> GREEN -> REFACTOR for critical behavior. Deliver locked local containers/CI and a separate required actual-artifact release lane. External deployment remains manual and separately requested.

### Key Entities

Upload/Dataset (immutable input, row outcomes and quality); PipelineRun/Stage (state, release, retries, digests); FeatureRecord/Prediction (coverage, features, scores, lineage); Artifact/Release (verified versions and activation history); CalibrationProtocol/EvaluationReport (restricted partitions, method and aggregate results); ReferenceProfile/MonitoringReport (distributions, comparisons and unavailable reasons).

## Success Criteria

### Measurable Outcomes

- **SC-001**: On the recorded reference workstation, a 10,000-record synthetic upload yields a durable quality report within 30 seconds after upload, with exact accounting and repeatable outcomes.
- **SC-002**: Every eligible record has exactly one prediction or explicit unavailable reason; warm-up/incomplete records receive zero predictions. Actual model parity absolute difference is at most `1e-12`.
- **SC-003**: All prediction lineage resolves; pinned replay has identical semantic digests; injected crashes never expose partially complete stages.
- **SC-004**: Calibration changes zero detector bytes and fits on zero evaluation records. Both score versions have complete comparison reports or explicit blockers; improved calibration is claimed only with independent evidence.
- **SC-005**: Controlled identical and shifted batches produce specified stable/warning outcomes; absent references/labels produce explicit unavailability.
- **SC-006**: A second contributor reproduces upload-to-quality and reloads stored results from the documented setup; model/calibration reproduction is evidenced separately when inputs exist.
- **SC-007**: All limit, negative, leakage, crash/retry and existing-flow regression scenarios pass before the respective capability is complete. Fixture substitution cannot complete model release verification.

## Assumptions and Dependencies

- Local single-operator educational synthetic workflow. Bind to loopback, validate request origin; shared hosting/authentication is outside scope.
- Canonical schema and fixed policies live in supporting contracts. Arbitrary column auto-mapping and labeled raw IBM upload are excluded.
- Operator coverage declarations state known observation boundaries; timestamp gaps alone cannot prove missing transactions. Disclose this limitation.
- The selected model/manifest pair was not found in inspected locations. A differently hashed local model cannot substitute.
- Existing local source/label partitions are not automatically valid calibration data: permissions, provenance, temporal coverage and independence require evidence.
- This request authorizes planning only. Future implementation follows ordered tasks and repository governance.