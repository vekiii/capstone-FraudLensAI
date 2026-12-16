# CI/CD current-state audit

**Reviewed branch:** `ci-cd-implementation` (the branch name supplied as `ci-cd-implmentation` appears to be a typo). At review start it was clean at `7df8323`, the same commit as `feature/csv-mlops-pipeline` / `origin/feature/csv-mlops-pipeline`.

## What exists

There are two GitHub Actions workflows. The first is normal fixture CI; the second is a narrowly scoped, manually dispatched original-model parity lane. Neither deploys the application.

### `.github/workflows/csv-pipeline.yml` — fixture CI and isolated container journey

**Triggers:** pushes to `main` or `feature/csv-mlops-pipeline`; pull requests targeting `main`. It has repository `contents: read` permission and cancels an older run for the same ref when a new one starts.

1. **`bounded-fixture-validation`** runs on `ubuntu-latest` with Python 3.14.10, uv 0.13.8 and Node 24.21.0. It checks out source, installs Python groups with `uv sync --locked --all-groups`, audits tracked files for private/generated material, runs Ruff, runs CSV-pipeline tests excluding `test_actual_model.py`, then the full backend suite with explicit pytest import paths. It separately runs label-boundary checks, installs web dependencies with `npm ci`, runs Vitest, frontend typecheck, strict TypeScript checking for the browser harness, and the production frontend build. It finishes by checking lockfiles did not change and rerunning the hygiene audit.
2. **`isolated-container-journey`** waits for that job. It checks out source without persisted Git credentials, builds the Docker image locally, records its image ID, and runs `infra/csv-pipeline/verify_compose.py` against a dedicated Compose project. It then requires Chrome/Chromium, starts the same image, runs the real browser fixture journey, writes available receipts to the Actions summary, and stops its isolated project even on failure. It never pushes the image to a registry.

The general suite explicitly excludes the original-model test. Its success therefore means fixture/software checks passed; it does not establish actual-model parity, calibration quality, or effectiveness.

### `.github/workflows/csv-pipeline-model-release.yml` — protected manual parity lane

**Trigger:** `workflow_dispatch` only. A first job rejects a repository or ref other than the expected repository's `main` branch. The dependent job repeats that guard, requires the `csv-model-release` GitHub Environment and dedicated `[self-hosted, linux, x64, csv-model-release]` runner, and checks out the exact dispatch commit without persisted credentials. It installs locked `dev` and `ml` groups, attaches a custodian-provisioned read-only artifact bundle from outside the checkout, then runs the required `test_actual_model.py` parity test. Missing artifacts fail the run; the lane is not allowed to silently skip. A final status message states that calibration, label evaluation, promotion, image publishing, and deployment are outside this workflow.

This is a verification lane, despite “release” in its name. The workflow file describes the required runner/environment protections; those protections only work if repository administrators provision and restrict them correctly.

## Build, dependencies, tests, and operational rollback

- **Image:** `infra/csv-pipeline/Dockerfile` uses digest-pinned Node and Python base images, `npm ci`, and `uv sync --locked`; it builds the web app in a separate stage. The runtime is non-root and contains only required runtime groups and reviewed fixtures. `.dockerignore` and `infra/csv-pipeline/Dockerfile.dockerignore` constrain build inputs; the CSV delivery guide says they must stay aligned.
- **Compose:** `infra/csv-pipeline/compose.yaml` runs app and worker from the same image with a named persistent state volume, health checks, loopback-only app port, bounded resources, read-only root filesystems, dropped capabilities, and non-root UID. `compose.model.yaml` is an optional read-only model mount. These files support local/isolated operation, not a shared hosted environment.
- **Locks and test configuration:** Python dependencies and groups are declared in `pyproject.toml` and resolved in `uv.lock`; frontend dependencies are in `web/package.json` and `web/package-lock.json`. CI uses locked installs. Pytest's shared configuration is in `pyproject.toml`; the full-suite CI invocation adds explicit import paths. Vitest uses jsdom and `web/src/test-setup.ts` through `web/vite.config.ts`; frontend scripts define test, typecheck, and build.
- **Data/model checks:** `backend/tests/csv_pipeline/` covers ingestion quality, contracts, preparation, scoring, lineage, releases, monitoring, restricted execution and delivery. `test_actual_model.py` checks the pinned original artifact and native scoring, but is excluded from regular CI and belongs to the guarded manual lane. Calibration/evaluation executor tests use fixtures; CI does not access real labels or claim effectiveness. The CI privacy audit is `infra/csv-pipeline/audit.py`.
- **Deployment and rollback:** `docs/csv-mlops-delivery.md` describes a manual local image build, compatibility check, backup, container recreation, browser check, and image rollback on the same compatible volume. `infra/csv-pipeline/README.md` documents Compose and both workflows. `docs/csv-mlops-operations.md` documents model release activation and revision-based rollback, separately from image rollback. There is no automated registry push, staging deployment, production deployment, or release promotion. The local delivery runbook explicitly forbids using an older backup to erase newer history and requires schema compatibility before reusing a volume.

## Gaps and incomplete pieces

- **No continuous delivery:** CI builds and tests, but does not publish an immutable image, deploy to a shared environment, run post-deploy smoke checks, or coordinate promotion/rollback.
- **Trusted model lane readiness is external:** the self-hosted runner, protected environment reviewers, main-only restrictions, and read-only artifact mount need administrator provisioning and an observed successful hosted run. Until then, actual hosted parity is unverified.
- **No deployment target or release contract:** there are no staging/production environment definitions, image-retention policy, deployment credentials/identity, health-based promotion policy, or service-specific rollback automation. This is consistent with current docs, which place remote deployment outside the MVP.
- **Trigger coverage is intentionally narrow:** fixture CI does not run on every branch push; pull requests target only `main`. The model lane is manual and main-only. There is no scheduled dependency/security scan or automated lock-update workflow.
- **Evidence is not a deploy gate:** local receipts and CI summaries are useful, but no deployment workflow consumes signed build provenance or requires an approved release artifact.

## Preserve

Keep the two workflows' separation between untrusted/general fixture checks and restricted original-artifact access. Preserve read-only permissions, exact-main guards, no checkout credentials on the artifact runner, locked dependency installs, digest-pinned image bases, build-context/privacy audits, and explicit model/label boundaries. Keep the local Compose health/recovery drills and the documented rule that image rollback and model-release rollback are separate operations. Do not make fixture CI imply actual model or real-data readiness.

## Recommended implementation order

1. **Agree on scope and target first.** Decide whether the goal is only CI reliability or actual delivery, and name the first deployment target and its data/state constraints. Remote deployment is outside the currently documented MVP, so record team approval and schedule impact before adding it.
2. **Close the existing CI prerequisites.** Provision and protect the dedicated model runner/environment, run the manual parity workflow on reviewed `main`, and establish required branch checks for the fixture workflow. Confirm both ordinary and protected lanes produce reviewable receipts.
3. **Define a release artifact.** Build once after checks, tag by commit, retain the immutable image digest and lock/source metadata, and add provenance/security scanning appropriate to the selected registry. Do not rebuild separately for each environment.
4. **Add a staging deployment before production.** Use a least-privilege deploy identity, environment approval, health/readiness and smoke checks, and a rollback procedure tested against persistent state and schema compatibility. Keep secrets outside the repository and build logs.
5. **Promote the same artifact to production only after review.** Add a human approval gate, observable rollout status, an explicit rollback trigger/owner, and a recovery exercise. Keep model release activation governed independently from container release.

The highest-priority learning point is that **CI proves code and build checks; CD changes a running environment**. This repository has meaningful CI and local delivery exercises, but not automated CD.
