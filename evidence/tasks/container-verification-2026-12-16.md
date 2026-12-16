# Fixture container verification evidence - 2026-12-16

## Implementation

Added `container-verification` to `.github/workflows/backend-ci.yml` with `needs: [backend, data-pipeline-quality, frontend]`. It validates `infra/csv-pipeline/compose.yaml`, builds the existing `infra/csv-pipeline/Dockerfile` image locally, exports it to a temporary archive, and scans that archive with Trivy 0.77.0 pinned by the official GHCR manifest digest. High and critical vulnerabilities fail; no ignore-unfixed or allowlist is used. The image is not published.

The job reuses `infra/csv-pipeline/verify_compose.py` and `evals/csv_pipeline/browser.ts`, which exercise readiness/health, non-root and read-only runtime properties, fixture mode with model readiness false, synthetic CSV row reconciliation, worker recovery, idempotency, state preservation, and a browser journey. Failure logs print the last 200 lines from the uniquely named Compose project. An unconditional cleanup removes that project, network, and only its synthetic named volume. No reports, image archives, restricted model files, or data artifacts are uploaded.

Moved the previous `isolated-container-journey` from `.github/workflows/csv-pipeline.yml` to avoid duplicate builds. That workflow retains source/lock/privacy hygiene and was renamed accordingly. Updated `infra/csv-pipeline/README.md`. The protected `.github/workflows/csv-pipeline-model-release.yml`, model Compose overlay, Dockerfile, and integrity checks remain unchanged.

## Local verification

- Docker CLI **28.3.2** and Compose **2.39.1** are installed.
- The Docker daemon is unavailable: `docker version` reports that `//./pipe/docker_engine` does not exist. A local image build, Compose startup, health checks, Trivy scan, synthetic container smoke test, and teardown could not be exercised.
- **Passed:** `docker --config "$env:TEMP\docker-config-empty" compose --project-name csv-verify-local --file infra/csv-pipeline/compose.yaml config --quiet` (exit 0). This validates the fixture Compose file without starting containers.
- `actionlint` is not installed, so GitHub workflow syntax and expression validation remain outstanding.
- No Trivy result or image vulnerability status is claimed.

## Review and limits

The job covers the fixture application image shared by `app` and `worker`. It does not build `compose.model.yaml`, mount restricted artifacts, or replace the manual trusted model-parity workflow. Trivy scans OS and application package vulnerabilities; HIGH/CRITICAL findings block while lower severities remain visible but do not fail the configured threshold. Hosted Docker daemon behavior, image DB download, health readiness, scan results, browser availability, and cleanup must be verified in the first GitHub Actions run.
