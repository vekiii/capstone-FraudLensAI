# Disposable staging verification — 2026-12-16

## Implementation

Added `infra/csv-pipeline/compose.staging.yaml`, a no-build Compose definition
that requires a caller-supplied verified, SHA-tagged local image, uses the
fixture runtime configuration from `staging.env.example`, binds only to
127.0.0.1, and starts the app and worker with the existing non-root/read-only,
resource limits and health checks. Added `staging_smoke.py` to check fixture
health, upload the synthetic `clean.csv`, wait for worker completion and verify
exact quality counts. The receipt contains only status and counts.

Added a read-only `staging-verification` job after all quality/container checks
in `.github/workflows/backend-ci.yml`. It downloads the one-day artifact from
the verified container job, compares the loaded image ID to that job's output,
starts Compose without building or pulling, performs the smoke test, gathers
logs on failure and removes the run-scoped volume/containers in an always step.
The same image artifact can also be consumed by the existing manually gated
publisher job. No package write token is granted to staging. Added operator
explanation in `docs/cicd/03-disposable-staging.md` and linked it from the local
pipeline README. No app code, model workflow, infrastructure provider, commit,
push, publication or persistent service was added.

## Local validation

- `docker compose ... -f infra/csv-pipeline/compose.staging.yaml config --quiet`:
  passed.
- Parsed the resolved Compose JSON: exactly `app` and `worker`, one shared
  versioned local image (`fraudlens-csv-pipeline:ci-local-check`), app bind IP
  `127.0.0.1`, one named staging volume, and no `build` keys.
- `python -m py_compile infra/csv-pipeline/staging_smoke.py`: passed.
- `staging_smoke.py --help`: passed.
- Focused existing API/package tests:
  `pytest backend/tests/csv_pipeline/test_upload_api.py backend/tests/csv_pipeline/test_packaging.py -q --basetemp %TEMP%/fraudlens-staging-pytest -p no:cacheprovider`:
  **32 passed**. The first attempt with the default temp/cache path failed during
  pytest fixture setup because this workstation denied writes there; the
  explicit temporary base resolved the environment issue.
- `git diff --check`: passed (only existing LF/CRLF conversion warning for the
  workflow).
- Live staging build/start/health/smoke/cleanup could not run: local Docker
  Engine is unavailable (`//./pipe/docker_engine` missing). actionlint and a
  local workflow YAML parser are not installed. Hosted artifact handoff and
  execution remain unverified.

## Review items

The first GitHub Actions run should confirm artifact transfer, health timing and
the synthetic accepted count. Confirm failure logs are sufficient and the
`fraudlens-stage-*` containers, network and volume disappear after both success
and failure. This run is disposable verification only; it is not persistent
staging or production evidence.
