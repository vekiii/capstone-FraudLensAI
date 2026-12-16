# Disposable staging verification

`Backend CI` now hands the image archive from its successful container
verification job to a separate `staging-verification` job. That job checks the
loaded image ID against the verified ID, then starts the same commit-SHA-tagged
image with `infra/csv-pipeline/compose.staging.yaml`. It runs only on a temporary
GitHub-hosted runner, binds the app to loopback, uploads one synthetic CSV, and
checks the processed row counts. On failure, Compose logs are printed; in all
cases the job removes its containers, network and staging volume. The image
archive is a one-day workflow artifact so the staging job can consume exactly
the image CI tested. The staging job has read-only repository permission and
does not publish, deploy externally, or access model artifacts.

## Environments and configuration

- **Development** is where contributors edit code and run fast, frequent local
  checks. Data and service state are disposable and owned by each developer.
- **Staging** is a production-like verification environment. This exercise is
  deliberately disposable: one hosted runner, an isolated Compose project,
  loopback-only access and synthetic fixtures. It is not a persistent staging
  deployment and provides no shared URL or retained database.
- **Production** is the persistent service used by real users and governed by
  availability, access, backup, monitoring, incident and change-management
  requirements. This task does not create it.

Build-time configuration selects dependencies and creates the image. The staging
Compose file does not rebuild: `CSV_PIPELINE_IMAGE` must identify an already
verified SHA-tagged image, and `pull_policy: never` prevents a replacement from
being downloaded. Runtime configuration is supplied separately through
`staging.env.example`, which selects fixture mode, the temporary state paths and
the loopback browser origin.

Environment variables configure the process when Compose starts it. The
committed staging environment file contains only non-secret settings. It is not
a place for credentials. If a later, approved stage needs credentials, inject
them from a protected environment/secret store at runtime, scope access to the
deployment job, and never write them into the image, Compose file, test report
or action logs. No secrets are required for this synthetic exercise.

## Health checks and smoke checks

Compose health checks run inside each container and answer whether the app and
worker are operational. The job waits until both report healthy. The separate
`staging_smoke.py` check crosses the running service boundary: it calls the
fixture health endpoint, uploads the checked-in synthetic CSV, waits for the
worker to process it, and checks the exact accepted/rejected/duplicate counts.
Health says a service can respond; the smoke test says a minimal user journey
works across the app and worker.

## Run locally

Use an image that already passed the existing fixture verification. For a
local run, tag that verified image with the full current Git commit SHA, then
run the staging overlay:

```powershell
$revision = (git rev-parse HEAD).Trim()
$sourceImage = 'fraudlens-csv-pipeline:t051-t053' # Replace with the verified local image tag.
$env:CSV_PIPELINE_IMAGE = "fraudlens-csv-pipeline:ci-$revision"
docker --config .cache/docker image tag $sourceImage $env:CSV_PIPELINE_IMAGE
$env:CSV_PIPELINE_RUNTIME_ENV_FILE = (Resolve-Path 'infra/csv-pipeline/staging.env.example').Path
$env:CSV_PIPELINE_STAGING_PORT = '18081'
$env:CSV_PIPELINE_STAGING_PROJECT = 'fraudlens-stage-local-review'
$compose = @('--project-name', $env:CSV_PIPELINE_STAGING_PROJECT, '--file', 'infra/csv-pipeline/compose.staging.yaml')

docker --config .cache/docker compose @compose config --quiet
docker --config .cache/docker compose @compose up -d --no-build --wait --wait-timeout 90
python infra/csv-pipeline/staging_smoke.py --base 'http://127.0.0.1:18081' --output .cache/staging-smoke.json
docker --config .cache/docker compose @compose logs --no-color --tail=200
docker --config .cache/docker compose @compose down --volumes --remove-orphans
```

If a command fails, inspect logs before cleanup. The application port is bound
only to `127.0.0.1`. Keep the same project name for the `up`, logs and `down`
commands; Compose scopes the disposable volume to that project. The workflow
always collects logs on failure and runs cleanup even after a failed smoke test.

A persistent deployment would need a separately managed host/cluster, stable
DNS and access control, durable and backed-up storage, secret provisioning,
monitoring/alerts, upgrade and rollback policy, a planned retention policy, and
an operator-owned lifecycle. Those concerns are intentionally outside this
one-run verification exercise.
