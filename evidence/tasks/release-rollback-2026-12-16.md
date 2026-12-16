# Release and rollback implementation evidence — 2026-12-16

## Implemented

- Added manually dispatched `.github/workflows/staging-release.yml`, limited to
  `main`, with `contents: read` and `packages: read`, pinned actions, timeout,
  non-cancelling concurrency and GHCR digest pulls. The default run performs a
  forced-failure rollback drill. A separate boolean opt-in attempts the
  requested release in a fresh disposable Compose project.
- Added `infra/csv-pipeline/release_metadata.py` to calculate stable SHA-256
  fingerprints for the complete migration set and model adapter/artifact
  verification boundary. CI images now carry version, schema and model-contract
  OCI labels. Release validation requires exact matching fingerprints and
  version labels; missing or different metadata blocks before deployment.
- Added `infra/csv-pipeline/release.py` to record the previous successful
  version/digest, wait for candidate app and worker health, run the synthetic
  CSV smoke test, collect failure logs, restore the previous digest when
  compatible, and remove only its uniquely named disposable Compose project
  and volume. The script refuses execution outside a GitHub-hosted runner.
- Added five fast guard tests and
  `docs/cicd/04-release-and-rollback.md`, including operator selection of the
  previous successful artifact, the limits of exact fingerprints, and manual
  recovery steps. The original model activation workflow and application code
  are unchanged.

## Local verification

- `.venv/Scripts/python.exe infra/csv-pipeline/test_release.py`: **5 tests
  passed**.
- `py_compile` passed for the release helper, metadata helper and tests.
- Ruff passed for all three new Python files.
- `docker compose ... compose.staging.yaml config --quiet` passed with the
  release runner's loopback port and fixture environment file.
- `release_metadata.py --version v1.2.3` produced a 64-hex migration-set
  fingerprint (`8d846a7f…2cef5`) and model-contract fingerprint
  (`e77f0b74…5358e2`).
- Live image pulling, health failure, rollback, artifact upload and cleanup were
  not run locally: Docker CLI is installed but the Docker Engine is unavailable
  in this environment. `actionlint` is not installed. The workflow's hosted
  drill remains the required end-to-end verification. No two semantic-version
  GHCR images exist in the local environment, and no image was published here.

No package was published, no persistent service/data was changed, and no
commit, push or merge was made.
