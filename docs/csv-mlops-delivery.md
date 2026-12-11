# Manual local CSV delivery

For the current restricted operator commands and the separately installed original
model/browser verification, see [restricted execution](csv-mlops-restricted-execution.md).
The December 11 local native/browser results are recorded in
[the implementation receipt](../evidence/tasks/csv-remaining-implementation-2026-12-11.md);
they do not replace the protected hosted model lane or new calibration data.

This runbook covers the standard fixture capability of Feature 008. Keep model
verification (T021/T028), calibration authorization (T037/B2), human review and
the second contributor receipt separate. A healthy worker does not establish
model readiness. Evidence: [M6 reproduction](../evidence/tasks/csv-mlops-m6-reproduction.md).

## Prepare and freeze a receipt

Run from the repository root with Python 3.14.10, Node 24.21.0, uv 0.13.8 and
Docker Desktop/Linux containers. Read `next_work.md` and the feature blockers.
Use locked installs; retain the prior local image. Record `git rev-parse HEAD`,
`git status --short`, SHA-256 of `uv.lock`, `web/package-lock.json` and the build
inputs. A dirty build must list the changed source and its hashes; its parent
commit alone is not source attestation. Never invent a post-build commit digest.

```powershell
$env:UV_CACHE_DIR = '.cache/uv'
$env:UV_PROJECT_ENVIRONMENT = '.cache/t056-venv'
uv sync --locked --all-groups
npm.cmd --prefix web ci
npm.cmd --prefix web run test -- --run
npm.cmd --prefix web run build
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend/src')
uv run --locked python -m pytest backend/tests -q -ra --import-mode=importlib -o 'pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration' --ignore=backend/tests/csv_pipeline/test_actual_model.py --basetemp=.cache/csv-delivery-tests -o cache_dir=.cache/csv-delivery-pytest-cache
uv run --locked python infra/csv-pipeline/audit.py
docker --config .cache/docker build -f infra/csv-pipeline/Dockerfile -t fraudlens-csv-pipeline:candidate .
docker --config .cache/docker image inspect fraudlens-csv-pipeline:candidate --format '{{.Id}}'
Get-FileHash uv.lock,web/package-lock.json -Algorithm SHA256
```

The inspected image ID is the immutable **local** selection. BuildKit's config,
platform manifest and index digests can differ; use the ID returned by Docker
image inspect, and verify each running container's `Image`. This does not imply
a remote registry digest or published release. Keep the exact prior ID too.

On Windows, an active Vite process may hold a native module open and make an
in-place `npm ci` fail with EPERM. Use an independent checkout/directory for the
clean install; preserve the active session. Workspace-local pytest temporary and
cache directories avoid restricted machine temporary/cache paths. Neither issue
justifies changing a dependency version or lockfile.

## Compatibility and retained state

Before switching an existing volume, stop app and worker, record current image
IDs and the CSV active release/revision/history, and make a complete backup of
the SQLite database, any WAL/SHM files, and sibling content-addressed blobs.
Inspect the copied DB with `PRAGMA integrity_check`. Preserve originals and
backup; do not restore an older backup over new history during rollback.

Compare the migration filenames **and hashes** in candidate and prior images
with the live `csv_pipeline_schema_migrations` inventory. This runbook permits
only identical schema sets for an existing database. Stop if either image needs
an upgrade/downgrade or cannot read the current schema. Migration planning and
execution require a separate reviewed operation. Application startup bootstraps
an empty isolated volume; it is not permission to migrate existing operator data.

## Isolated implementation exercise

Only project `csv-t054-t056`, loopback port 18081 and its new
`csv-t054-t056_pipeline-state` volume are used by the supplied drill. Do not
point it at a user volume. Pass the inspected 71-character `sha256:` IDs:

```powershell
uv run --locked python infra/csv-pipeline/verify_delivery.py --candidate <candidate-image-id> --prior <prior-compatible-image-id>
```

The drill rejects unequal migration bytes, checks mixed/clean uploads, stops the
worker to observe a durable queued upload, resumes it, stops writers and copies
state into a unique ignored `.cache/t056-delivery-*/backup`. It validates the
backup DB, checks both images become healthy, switches to the prior image and
back to the candidate while verifying stored reports and release readiness.
The finalizer stops the project. Keep the volume and receipts for review.

## Activate and check the browser

After compatibility succeeds, the operator explicitly selects the verified local
ID. In this implementation exercise use only the temporary project:

```powershell
$env:CSV_PIPELINE_PORT = '18081'
$env:CSV_PIPELINE_IMAGE = '<candidate-image-id>'
docker --config .cache/docker compose -p csv-t054-t056 -f infra/csv-pipeline/compose.yaml up -d --no-build --wait --wait-timeout 60
node evals/csv_pipeline/browser.ts --base http://127.0.0.1:18081 --browser 'C:\Program Files\Google\Chrome\Application\chrome.exe'
docker --config .cache/docker compose -p csv-t054-t056 -f infra/csv-pipeline/compose.yaml stop
```

The browser uses the existing CDP method and Node built-ins. It launches installed
Chrome with an independent temporary profile, a loopback debugging endpoint,
30-second condition bounds and a 150-second overall deadline. It does not reuse
a personal browser session. The JSON receipt records browser version, checks and
failures. Upload mixed CSV, save the displayed quality job ID, reload and enter
it under **Open saved quality job**. The default page starts fresh. Then inspect
clean preparation, blocked model scoring, empty lineage, missing calibration
report and missing-reference monitoring with operations. This fixture journey
does not verify populated actual scores or populated prediction lineage.

## Roll back without losing data

Stop app/worker, retain a fresh complete backup, repeat the compatibility check,
select the prior verified image ID and recreate both containers on the **same**
volume. Check health, operations, saved quality reports and historical release
references. If health fails, stop and retain evidence; do not reset the DB, delete
the volume, run down with `-v`, prune, apply SQL downgrades or rewrite history.

Model release activation is independent of image activation. Without a verified
original bundle the receipt must say `active_csv_release_id: null`, with model,
manifest, calibrator and release digests **unavailable**. Do not register a dummy
detector to complete this runbook. With approved artifacts, follow the existing
[operator runbook](csv-mlops-operations.md) and record trusted hashes, immutable
release ID, lineage/replay digest and expected activation revision. Model rollback
appends an activation to a prior verified release; it preserves historical runs.

No command here publishes an image remotely or deploys to a shared environment.
Keep scoped evidence and obtain a second contributor's own run output before
marking T056/SC-006 complete.
