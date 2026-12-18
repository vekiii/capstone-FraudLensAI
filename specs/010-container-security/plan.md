# Implementation Plan: Container Security and CI Evidence

**Branch**: `010-container-security` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)

## Summary

Investigate all image findings, establish exact package provenance, use a supported Python 3.14/Debian runtime, and keep the HIGH/CRITICAL gate blocking. Upgrade workflow actions to immutable Node.js 24-compatible commits. Generate native Trivy CycloneDX SBOM and JSON reports, then retain both regardless of scan outcome. Rebuild and execute required regression gates before making a GO recommendation.

## Technical Context

**Language/Version**: Python 3.14.10; Node.js 24.21.0
**Primary Dependencies**: Existing uv-locked FastAPI, LightGBM, scikit-learn, and npm lockfile
**Storage**: Existing SQLite and synthetic fixture files
**Testing**: pytest, Ruff, Vitest, TypeScript, Vite, Compose smoke verifier, Trivy 0.77.0
**Target Platform**: GitHub-hosted Linux runner, linux/amd64 fixture image
**Project Type**: Web application with backend worker and fixture container
**Constraints**: Preserve immutable digests, build locks, non-root UID 10001, exact API/database/ML contracts, and security thresholds. Docker Engine unavailable in this workstation at task start.
**Scale/Scope**: All Dockerfiles and workflows, Python lock/dependency groups, existing fixture image and required gates.

## Constitution Check

- Security gate remains blocking; no exclusions, ignore-unfixed option, or zero exit override.
- Existing application, ML and database contracts remain unchanged.
- Generated reports are CI artifacts, not committed historical evaluation evidence.
- Build and scan evidence must be actual; missing Docker/GitHub execution remains a blocker.

## Research Decisions

- Existing runtime image is already multi-stage and non-root, so changes should target concrete runtime contents and provenance rather than redesigning its stages.
- The December 17 Trivy evidence has 18 remaining findings: 17 Debian-package records and one SBOM-derived setuptools record. A current database scan is required before choosing a base or package set.
- Official Python 3.14 Trixie slim tags exist, but registry digest and vulnerability outcome must be verified before changing a digest-pinned base.
- `setuptools` CVE-2025-47273 is fixed at 78.1.1; project runtime groups do not declare it. The existing report traces it to a base-image SBOM layer, so filesystem/package provenance is required before claiming removal or upgrade.
- SQLite and zlib findings are on the Debian runtime image. Do not change databases or suppress scanner records; evaluate supported distro updates or removal only after confirming required runtime linkage.
- Node.js 24 compatible official action releases are available for checkout, setup-python, setup-node, upload-artifact, and download-artifact. Preserve the exact existing workflow inputs while updating immutable commits.

## Project Structure

```text
infra/csv-pipeline/Dockerfile
.github/workflows/*.yml
backend/tests/integration/test_container_security_workflow.py
specs/010-container-security/{spec.md,plan.md,tasks.md,research.md,quickstart.md}
evidence/tasks/container-security-2026-12-18.md
docs/cicd/05-container-security.md
next_work.md
```

**Structure Decision**: Extend the existing fixture image and CI jobs; retain feature-local design, test, operator documentation, and evidence.

## Verification Strategy

Run locked dependency checks; validate Docker/Compose configuration; build and inspect each fixture image; scan using the exact pinned Trivy image with current database and unchanged HIGH/CRITICAL failure policy; retain SBOM and JSON reports on failure; run backend regression, frontend tests/typecheck/build, strict browser harness TypeScript, synthetic data quality and container/browser smoke tests. If Docker or hosted execution is unavailable, record those checks as unrun and recommend NO-GO.
