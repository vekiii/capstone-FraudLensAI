# PR #13 — Controlled Integration, Conflict Resolution and Verification

Act as a senior software engineer, MLOps engineer, DevOps engineer, and independent QA reviewer.

## 1. Objective and authorization

You are explicitly authorized to inspect, modify, merge, resolve conflicts, and test the local `feature/csv-mlops-pipeline` branch of `vekiii/capstone-FraudLensAI`.

This is an implementation task, not a planning-only or documentation-only task. Execute the steps below rather than asking for further confirmation.

The objective is to make PR #13 safely mergeable into `main`, preserve existing functionality from both branches, retain the latest UI/UX implementation, and address outstanding technical verification gaps where possible.

## 2. Non-negotiable constraints

- Do not modify `main` directly.
- Do not force-push, rebase shared history, or push changes remotely.
- Do not delete existing functionality.
- Do not introduce unnecessary architectural changes or dependencies.
- Do not retrain, replace, or modify the original frozen model.
- Do not fabricate datasets, evaluation results, or verification evidence.
- Do not weaken security controls, authorization boundaries, test assertions, or CI requirements.
- Do not expose secrets, credentials, personal information, model artifacts, or sensitive transaction data.
- Do not perform unrelated refactoring.
- Preserve backward compatibility wherever possible.
- Preserve the latest UI/UX from `feature/csv-mlops-pipeline` as the primary visual baseline.
- Integrate functionality introduced by other contributors without reverting the current interface to an older design.

## 3. Phase 1 — Establish baseline and recovery point

1. Confirm the current branch and working tree status.
2. Read `README.md`, `next_work.md`, relevant specifications, implementation evidence, security reports, and blocker documents.
3. Fetch the latest remote branches.
4. Create a local backup branch with a unique name before merging.
5. Identify the common ancestor of `origin/main` and the feature branch.
6. Analyze changes introduced independently by both branches.
7. Identify functionality that must be preserved from each branch.
8. Record the current frontend routes, components, workflows, and visual design.
9. Where possible, capture baseline browser screenshots of the latest UI before integration.

Do not stop after producing the analysis. Continue with implementation.

## 4. Phase 2 — Resolve merge conflicts

Merge `origin/main` into `feature/csv-mlops-pipeline`.

The currently known conflicting files are:

- `README.md`
- `next_work.md`
- `web/src/pages/Cases.tsx`
- `web/src/pages/Data.tsx`
- `web/src/styles/site.css`

Discover any additional conflicts introduced since the PR was created.

Resolve conflicts semantically using the common ancestor and both branch versions.

Do not blindly use `--ours`, `--theirs`, Accept Current, Accept Incoming, or Accept Both.

### Frontend conflict resolution

The feature branch's latest UI/UX is the primary design baseline.

Preserve:

- Navigation and page structure
- Existing visual hierarchy
- Typography, colors, spacing, and design tokens
- Responsive behavior
- Tables, cards, charts, and dashboard layouts
- Loading, empty, error, and retry states
- Upload and prediction workflows
- Data coverage and upload history
- Case findings and related alerts
- RAG evidence and sourced explanations
- Calibration identity and persisted prediction displays
- Accessibility and existing interactive behavior

Integrate functionality from `main` into the latest interface rather than replacing the interface with an older implementation.

Inspect shared components and CSS dependencies beyond the explicitly conflicting files.

Avoid duplicate CSS selectors, conflicting design tokens, redundant components, broken imports, and inconsistent responsive layouts.

### Documentation conflict resolution

Merge documentation so that:

- Existing contributors' instructions are retained.
- Completed functionality is accurately described.
- Outstanding work remains visible.
- Obsolete instructions are removed only when demonstrably superseded.
- Setup and execution commands match the integrated implementation.
- No unverified functionality is described as verified.

## 5. Phase 3 — Semantic integration review

Git conflict resolution alone is insufficient.

Inspect the integrated application for cross-branch incompatibilities involving:

- Backend API contracts
- Frontend API clients
- Request and response schemas
- TypeScript types
- Database schemas and migrations
- Authentication and authorization
- Environment variables
- Configuration management
- Storage paths
- Background workers
- Dependency versions
- Docker configuration
- CI workflows
- Error handling
- Idempotency and concurrency

Identify and fix integration defects introduced by combining both branches.

Preserve the following existing capabilities:

- CSV ingestion and validation
- Data quality reports
- Duplicate detection
- Temporal feature preparation
- Persistent feature runs
- Frozen-model scoring
- Immutable predictions
- Model release management
- Activation and rollback
- Prediction lineage and replay
- Calibration
- Drift monitoring
- Delayed-performance monitoring
- Worker recovery
- Data coverage and reporting gaps
- RAG-powered case insights
- Security hardening

If functionality from the two branches overlaps, consolidate it only when necessary for correctness. Do not create parallel implementations unnecessarily.

## 6. Phase 4 — MLOps verification

Review all existing MLOps blockers and distinguish implementation defects from unavailable external prerequisites.

### Original frozen model

- Verify model artifact integrity and manifest hashes.
- Verify feature names, order, data types, and preprocessing compatibility.
- Run existing original-model matrix and score parity tests where artifacts are available.
- Preserve the established numerical tolerance.
- Verify that scoring decisions continue to use the intended raw threshold.
- Verify that calibration does not silently change classification decisions.
- Verify prediction immutability, lineage, replay, release activation, and rollback.

### Calibration and evaluation

Review and test:

- Dataset separation
- Historical exclusions
- Temporal leakage
- Exact prediction-to-label joins
- Duplicate records
- Frozen evaluation input hashes
- Calibration identity and provenance
- Aggregate evaluation reports
- Controlled executor recovery

Do not use synthetic fixtures as evidence of real-world model performance.

If independent datasets or complete historical exclusions are unavailable, explicitly mark the corresponding verification gates as BLOCKED. Do not fabricate substitutes or claim production readiness.

### Monitoring

Verify:

- Frozen reference distributions
- Drift calculations
- Delayed label handling
- Monitoring report persistence
- Worker interruption and recovery
- Idempotent execution
- Bounded resource consumption

## 7. Phase 5 — CI/CD and container verification

Inspect existing GitHub Actions workflows and improve them only where necessary.

Preserve the separation between:

1. Fixture-based automated validation.
2. Trusted original-model verification.

Ensure that fixture-based success cannot be misrepresented as successful original-model verification.

Review:

- Dependency locking
- Python and Node version compatibility
- Backend and frontend test discovery
- Coverage of newly integrated features
- Production frontend build
- Docker image reproducibility
- Non-root container execution
- Health checks
- Persistent volumes
- Resource limits
- Container restart and recovery
- Secure handling of model artifacts and secrets

Run the original-model container verification if the necessary trusted artifacts are available.

Do not enable privileged runners, change repository-level permissions, modify branch protection, or expose secrets without explicit authorization.

If trusted-runner configuration requires repository-owner action, document the exact manual steps and leave the gate BLOCKED.

## 8. Phase 6 — UI/UX regression and performance testing

Start the integrated application using the existing documented development or container environment.

Use real browser automation where available.

Verify the complete user journey, including:

- Authentication
- Navigation
- CSV upload
- Invalid and duplicate upload handling
- Quality report generation
- Feature preparation
- Prediction execution
- Prediction pagination
- Page refresh and persisted state
- Upload history
- Data coverage
- Case management
- Model findings
- Related alerts
- RAG evidence
- Prediction lineage
- Monitoring reports
- Release activation and rollback
- Error recovery

Compare the resulting UI against the feature branch baseline.

The latest UI/UX must not regress as a consequence of merging `main`.

Inspect desktop and responsive layouts for visual regressions, overflow, inconsistent spacing, broken styles, duplicate elements, and missing functionality.

Investigate the previously reported high browser memory consumption.

Distinguish between browser memory, Node process memory, JavaScript heap, RSS, and shared memory.

Check for:

- Unbounded client-side collections
- Unnecessary API requests
- Polling intervals that are not cleared
- Retained component state
- Unnecessary React re-renders
- Large datasets loaded entirely into memory
- Missing pagination or virtualization
- Event listener and timer leaks

Make targeted performance fixes only when supported by reproducible evidence.

Review frontend bundle warnings and apply low-risk improvements where appropriate. Do not redesign the application or introduce speculative optimizations.

## 9. Phase 7 — Full regression and security validation

Run all applicable existing checks using the repository's documented commands and locked environments:

- Backend regression suite
- Frontend regression suite
- Integration tests
- API contract tests
- Security tests
- Authorization tests
- Original-model parity tests
- Browser acceptance tests
- Linting
- Typechecking
- Production build
- Privacy checks
- Container verification

Add focused regression tests for defects discovered during integration.

Do not modify existing tests merely to make them pass.

If a test expectation must change because of an intentional integration decision, document the reason and prove that the new expectation preserves the required behavior.

Do not silently skip failing tests.

Classify every verification result as:

- PASS
- FAIL
- BLOCKED
- NOT RUN

Include the reason and supporting evidence for every result that is not PASS.

## 10. Phase 8 — Independent review

After implementation, perform a separate review of the complete integration diff.

Review the changes against both the pre-merge feature branch and `origin/main`.

Specifically look for:

- Accidentally removed functionality
- UI/UX regressions
- Broken API contracts
- Security regressions
- Data leakage
- Incorrect model behavior
- Lost persistence or lineage
- Race conditions
- Duplicate processing
- Unsafe database operations
- Resource leaks
- Incorrect CI success reporting
- Misleading documentation
- Unnecessary code complexity
- Unrelated modifications

Fix confirmed defects and rerun affected checks.

Do not describe your own review as independent human verification. Keep the external contributor review requirement visible.

## 11. Execution controls

Work through the phases sequentially.

At the end of each phase:

1. Record what was inspected.
2. Record what changed.
3. Record the verification performed.
4. Record unresolved issues.
5. Continue automatically to the next phase when safe.

Stop only when:

- Continuing would require destructive operations.
- Required credentials, artifacts, or external datasets are unavailable for a particular task.
- A repository-level configuration change requires explicit authorization.
- A critical unresolved defect makes subsequent verification unreliable.

A blocker in one verification task must not prevent execution of unrelated tasks that remain safe.

Do not stop merely because an implementation phase is complex.

## 12. Final deliverables

Create the following reports using the existing project documentation conventions:

### `pr13_integration_report.md`

Include:

- Initial and final branch state
- Backup branch and commit references
- Merge conflict resolutions
- Functionality preserved from both branches
- Integration defects discovered and corrected
- Files modified and reasons
- Architecture decisions
- Remaining blockers

### `pr13_verification_report.md`

Include:

- Commands actually executed
- Test results and counts
- Failed, skipped, blocked, and unexecuted checks
- Original-model verification results
- Container verification results
- Browser verification evidence
- UI/UX regression findings
- Resource measurements
- Security verification findings

### `pr13_release_readiness.md`

Provide separate assessments for:

- Merge readiness
- Development readiness
- Demonstration readiness
- Production readiness
- Model validation readiness
- CI/CD readiness
- Security readiness

Use GO, CONDITIONAL GO, NO GO, or NOT VERIFIED, with supporting explanations.

Update `next_work.md` to reflect the actual integrated state and remaining work.

## 13. Final acceptance criteria

The task is complete when:

- All merge conflicts are resolved.
- Functionality from both branches is preserved.
- The latest UI/UX remains intact.
- No unresolved conflict markers remain.
- Relevant regression tests have been executed.
- Confirmed integration defects have been addressed.
- Security and model integrity are preserved.
- All remaining blockers are explicitly documented.
- The local merge is completed and the working tree is clean.

Complete the local merge commit after successful integration validation. If critical integration checks fail, preserve the recovery point and report the incomplete merge state instead of presenting it as ready.

Do not push any changes to GitHub.

Do not merge the PR remotely.

Provide the final commit hash, verification summary, remaining risks, and recommended next action for my review.

Begin execution now.