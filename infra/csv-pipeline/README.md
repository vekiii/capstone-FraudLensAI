# Local CSV pipeline image and Compose

Run from the repository root. Docker Desktop must use Linux containers. The
verified workstation used Docker Engine 28.3.2 / Compose 2.39.1 on linux/amd64.

```powershell
docker compose -f infra/csv-pipeline/compose.yaml config
docker compose -f infra/csv-pipeline/compose.yaml build
docker compose -f infra/csv-pipeline/compose.yaml up -d --wait
```

Open `http://127.0.0.1:8000/data`. The same app serves the built React assets and
API. `CSV_PIPELINE_PORT` can select another loopback port; Compose adjusts the
allowed origin. API errors/method handling remain JSON, missing assets remain
404, and static serving is opt-in via `CSV_PIPELINE_WEB_ROOT` outside this image.

App and worker use the same image and one project-scoped named state volume.
App has 512 MiB memory; worker 1 GiB; each has one CPU, 128 PIDs, dropped
capabilities, non-root UID/GID 10001, read-only root and a bounded tmpfs. Persistent
SQLite and blobs are separate siblings under `/var/lib/fraudlens`. App health
checks the normal health route and pipeline operations. Worker health checks an
atomic heartbeat (150-second freshness covers the existing 120-second stage
deadline). Operational health does not imply model or calibration readiness.

```powershell
docker compose -f infra/csv-pipeline/compose.yaml stop worker
# Upload a synthetic CSV: it remains queued until the worker returns.
docker compose -f infra/csv-pipeline/compose.yaml up -d --wait worker
docker compose -f infra/csv-pipeline/compose.yaml stop
# Recreating containers retains the same named volume and reports.
docker compose -f infra/csv-pipeline/compose.yaml up -d --force-recreate --wait
```

## Build inputs and versions

The root context is filtered by `Dockerfile.dockerignore`; it intentionally
mirrors `.dockerignore` here, since Docker selects the Dockerfile-specific file
for a Dockerfile outside the root context. Both files must remain identical.
Only source files, locks, needed contract schemas, reviewed public assets and
existing synthetic case/simulation fixtures are admitted. Raw/processed/evaluation
datasets, calibration labels, models, secrets, local dependencies and Git state
are excluded. Public simulation fixture outcomes retain their existing separate
post-selection boundary; they are not calibration labels or CSV inference input.

| Base | Verified immutable index digest |
|---|---|
| Python 3.14.10 slim-bookworm | `sha256:e60ad028afdcdd14772a3d46decf0eaf616720f9102aeb4397a2045ff6718c3d` |
| Node 24.21.0 bookworm-slim | `sha256:d6aa754f16b3197301076f047b5def2f02ea1dbbc2ca920407d46d7ec7f87b20` |
| Dockerfile frontend 1 | `sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183` |

The builder uses uv 0.13.8 and `uv sync --locked` for existing runtime groups;
frontend uses `npm ci` from its lock and a typechecked build. Runtime includes
the verified `libgomp1=12.2.0-14+deb12u1`. No detector training or artifact loading
occurs during build. `jsonschema` was already used by runtime contracts; it is
now correctly a base dependency rather than dev-only. Lock regeneration retained
all resolved package versions and distribution hashes. Dev test tools are not
installed in the final image.

## Optional original model mount

After original-artifact receipt verification, operators can add
`compose.model.yaml` with `CSV_PIPELINE_MODEL_ROOT` pointing at the approved
bundle root. It adds only a read-only `/opt/fraudlens-models` mount to each service.
It does not register, activate, load a model or change APP_MODE. Labels have no
default mount. Model/calibration positives remain governed by their own gates.

## CI and required model verification

`backend-ci.yml` runs independent backend regression, synthetic data quality,
and frontend validation jobs. Its `container-verification` job waits for all
three to pass, then validates the fixture Compose file and builds this existing
image once for both app and worker services. It scans the local image archive
with a digest-pinned Trivy image; high and critical vulnerabilities fail the job
without an ignore-unfixed rule. It then reuses `verify_compose.py` for readiness,
non-root/read-only and health checks, synthetic CSV upload/reconciliation,
idempotency, worker recovery, and persisted state across container recreation.
The existing Chrome/CDP journey runs against the same local image and synthetic
fixture. On failure the workflow prints recent Compose logs, then always removes
only its run-specific containers, network, and synthetic volume. The image and
verification receipts are not published or uploaded. Hosted execution remains
unverified until the workflow runs on GitHub.

`csv-pipeline.yml` now retains the source/lock/private-data hygiene audit for
its existing branch scope. It no longer runs a duplicate container journey.
Neither ordinary workflow runs `test_actual_model.py`; actual-model coverage
remains UNVERIFIED in fixture CI. The separate model-release workflow remains
manual, main-only and restricted to its dedicated runner/environment and
operator-provisioned read-only artifact mount. This container job does not read
or mount model artifacts and does not replace model integrity/parity checks.

After the verified container job succeeds, `backend-ci.yml` transfers its
one-day image artifact to a disposable `staging-verification` job. That job
checks the same image ID, starts the app and worker with `compose.staging.yaml`,
waits for both health checks, and runs `staging_smoke.py` against only the
synthetic `clean.csv` fixture. Staging configuration lives in
`staging.env.example`; no credentials are needed. The project binds only to
loopback and its containers, network and volume are removed after the run. This
is a staging verification exercise, not a persistent deployment. See
[`docs/cicd/03-disposable-staging.md`](../../docs/cicd/03-disposable-staging.md)
for the local steps and environment distinctions.

The separate model-release workflow is manual, main-only, contents-read-only,
and uses the dedicated `self-hosted,linux,x64,csv-model-release` runner. Repository
administrators must provision the `csv-model-release` environment with required
reviewers and main-only deployment branches, restrict runner access to this
reviewed workflow, and supply a read-only approved original artifact mount outside
the checkout via `CSV_ORIGINAL_ARTIFACT_ROOT`. It expects the
`selected-unweighted-lightgbm/{model.txt,manifest.json}` bundle. Missing inputs
fail; the required T028 module is explicitly selected with no skip fallback.
No PR trigger, calibration/label run, artifact promotion, image publishing or
external deployment is included. GitHub execution and actual parity are separate
unverified checks until those prerequisites are supplied.

## Reproducible isolated T053 check

The supplied `verify_compose.py` defaults to project `csv-t051-t053` on port
18080 and image `fraudlens-csv-pipeline:t051-t053`. It starts the project using
the existing locally built image, with no implicit build or pull. It verifies live
HTTP upload/quality, worker-down queuing, idempotency and container recreation
without deleting the state volume, writes safe receipts under ignored `.cache`,
then stops only its own project, including on failure. CI or another isolated
review can select a `csv-verify-*` project, an unprivileged loopback port and an
inspected local image ID:

```powershell
uv run --locked python infra/csv-pipeline/verify_compose.py --project csv-verify-review --port 18082 --image <local-image-id> --output .cache/csv-review.json
```

Output paths must stay under `.cache`; unrelated project names and invalid ports
are rejected before Docker runs. This harness is not itself a browser or
second-person check. See [manual local delivery](../../docs/csv-mlops-delivery.md)
for the independent browser and compatible-image rollback instructions.
