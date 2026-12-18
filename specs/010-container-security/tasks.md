# Tasks: Container Security and CI Evidence

**Input**: Design documents from `/specs/010-container-security/`

## Phase 1: Investigation and reporting

- [x] T001 Inspect every Dockerfile, compose image path, workflow action, Python group and lock entry; record inventory in `evidence/tasks/container-security-2026-12-18.md`.
- [ ] T002 [US1] Reproduce baseline and candidate image builds and current Trivy database scans for each fixture image; preserve raw reports and SBOMs outside historical evaluation evidence.
- [ ] T003 [US1] Map every finding to its actual filesystem path, Debian package source or Python distribution/layer; resolve the setuptools provenance and record fixed versions in `docs/cicd/05-container-security.md`.
- [ ] T004 [US1] Verify the full immutable Python 3.14 Trixie digest, ABI/ML compatibility, package fixes, and SQLite/zlib risks using full image scans; do not change base before evidence.

## Phase 2: CI action and evidence updates

- [x] T005 [US3] Upgrade all Node.js 20 workflow actions to verified Node.js 24 releases pinned by complete commit SHAs in `.github/workflows/backend-ci.yml`, `.github/workflows/csv-pipeline.yml`, `.github/workflows/csv-pipeline-model-release.yml`, `.github/workflows/devsecops.yml`, and `.github/workflows/staging-release.yml`.
- [x] T006 [US2] Generate a native Trivy CycloneDX SBOM and fail-closed HIGH/CRITICAL JSON report from every fixture image; upload reports on failures in `.github/workflows/backend-ci.yml`.
- [x] T007 [US2] Add regression checks for immutable action pins, unchanged Trivy blocking policy, required report generation, and failure-path artifact retention in `backend/tests/integration/test_container_security_workflow.py`.

## Phase 3: Remediation and verification

- [x] T008 [US1] Apply the patched setuptools version in `infra/csv-pipeline/Dockerfile`; preserve locked project dependencies, Python/ML support, SQLite behavior, and UID 10001.
- [ ] T009 [US1] Remove unnecessary final-stage installer/build artifacts only when filesystem and runtime checks prove they are not required; verify the setuptools CVE resolves by secure installed version or absence.
- [x] T010 [US1] Keep `pyproject.toml` and `uv.lock` unchanged because no project dependency requires remediation; validate `uv lock --check` and document the dependency origin.
- [ ] T011 [US1] Rebuild and scan every fixture image with the current Trivy database and retain before/after reports; do not mark complete while any required scan is unrun or failing.
- [ ] T012 [US1] Run backend regression tests, frontend tests, TypeScript checks, production build, synthetic data quality gates, container smoke tests, Compose checks, and action/workflow validation; record observed outcomes in `evidence/tasks/container-security-2026-12-18.md`.
- [x] T013 Update `docs/cicd/05-container-security.md` and `next_work.md` with the CVE matrix, remaining risks, evidence, blockers, and one concrete next step.

## Dependencies and execution order

- T001 precedes T002-T004.
- T005-T007 can proceed independently of base/package investigation.
- T008-T010 depend on T002-T004.
- T011-T013 depend on applicable implementation tasks.

## Independent acceptance checks

- Action/SBOM workflow changes: workflow regression tests prove SHA pins, exact blocking thresholds, report output, and `always()` upload behavior.
- Image remediation: every rebuilt image passes the unchanged scan threshold, or findings and failed gate remain explicit blockers.
- Compatibility: project test suites and container smoke tests pass against the actual candidate image.
