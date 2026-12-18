# Feature Specification: Container Security and CI Evidence

**Feature Branch**: `010-container-security`
**Created**: 2026-12-18
**Status**: In Progress
**Input**: User request to investigate and remediate the failing fixture image vulnerability gate, harden CI action pins, retain Trivy reports/SBOMs, and verify application/container regressions.

## User Scenarios & Testing

### User Story 1 - Maintain a secure, reproducible fixture image (Priority: P1)

As a maintainer, I need the fixture image to use supported, patched runtime packages while keeping Python 3.14, ML dependencies, application contracts, and locked builds compatible.

**Why this priority**: The current HIGH/CRITICAL gate blocks the fixture container job.

**Independent Test**: Build every fixture image from its locked inputs, inspect its runtime packages and user, run smoke/regression checks, and scan against the current vulnerability database.

**Acceptance Scenarios**:

1. **Given** a supported base image and package fixes, **When** every fixture image is rebuilt and scanned, **Then** the unchanged HIGH/CRITICAL policy passes or unresolved findings are explicitly retained as blockers.
2. **Given** a runtime dependency is not needed, **When** it is removed from the image, **Then** application, ML, API, and database compatibility checks pass.

### User Story 2 - Preserve actionable security evidence (Priority: P1)

As a reviewer, I need image SBOMs and full vulnerability reports retained for successful and failed scans.

**Independent Test**: Cause a policy scan failure and verify that both report files are uploaded while the job remains failed.

**Acceptance Scenarios**:

1. **Given** the image was built, **When** Trivy runs, **Then** a native SBOM and a JSON vulnerability report are generated from that image and the current database.
2. **Given** Trivy exits nonzero for a HIGH or CRITICAL result, **When** the job completes, **Then** artifacts are retained and the job remains failed.

### User Story 3 - Use pinned compatible CI actions (Priority: P2)

As a maintainer, I need workflow actions pinned to immutable full commit SHAs and compatible with the supported Node.js 24 runner runtime.

**Independent Test**: Inspect every workflow action reference and verify immutable pins, Node.js 24 action metadata, and supported runner requirements.

**Acceptance Scenarios**:

1. **Given** an action is used in any workflow, **When** its reference is reviewed, **Then** it is a full commit SHA and its runtime is compatible with Node.js 24.

## Edge Cases

- The Docker Engine or registry is unavailable locally, preventing build or scan reproduction.
- A CVE has no supported fixed package in the current Debian suite.
- Trivy reports a package only from an SBOM layer with no corresponding final filesystem distribution.
- The vulnerability scan fails before producing its report; evidence upload must still run and clearly report missing outputs.
- The image is multi-architecture; the reviewed digest and scan platform must be recorded.

## Requirements

### Functional Requirements

- **FR-001**: The container build MUST preserve Python 3.14 compatibility, locked dependencies, API/database contracts, ML functionality, and non-root execution.
- **FR-002**: The vulnerability gate MUST retain HIGH and CRITICAL blocking behavior without blanket exclusions or unfixed suppression.
- **FR-003**: CI MUST generate native Trivy SBOMs and JSON vulnerability reports for each fixture image scan.
- **FR-004**: CI MUST upload generated SBOM and vulnerability artifacts on both successful and failed scan outcomes.
- **FR-005**: GitHub Actions references MUST use complete immutable commit SHAs and reviewed Node.js 24-compatible releases where applicable.
- **FR-006**: The verification record MUST include package provenance, installed and fixed versions, actual scan counts, commands, test outcomes, and unresolved risks.
- **FR-007**: The implementation MUST not modify historical evaluation evidence or weaken existing security checks.
- **FR-008**: Backend, frontend, TypeScript, synthetic data quality, and container smoke gates MUST remain required and retain their existing behavior.

### Key Entities

- **Image scan**: Image identity, platform, scanner/database versions, policy, findings, and exit status.
- **SBOM**: Component inventory for an exact built image.
- **CVE finding**: Vulnerability identifier, package, installed and fixed versions, severity, status, source layer, and disposition.

## Success Criteria

### Measurable Outcomes

- **SC-001**: Every fixture image is rebuilt and scanned under the unchanged HIGH/CRITICAL blocking policy.
- **SC-002**: Each scan retains both a native SBOM and JSON report, including on scan failure.
- **SC-003**: Backend regression, frontend tests, type checks, production build, synthetic data gates, and container smoke checks have explicit observed results.
- **SC-004**: No unresolved HIGH/CRITICAL finding is represented as remediated; final recommendation is GO only when all required gates pass.

## Assumptions

- The current branch contains the latest approved fixture image and workflow configuration.
- GitHub-hosted runners use a version that supports Node.js 24 actions.
- The production image remains a fixture-only image and continues to use the existing locked application dependencies.
