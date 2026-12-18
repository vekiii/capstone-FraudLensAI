# Container security CI repair — 2026-12-18

## Follow-up: Trivy failure output diagnosis

The user supplied the hosted scan log from 2026-12-18. Trivy image pull and
vulnerability database update both completed; the scan identified Debian
12.15 and started Debian/Python package scanning. The final exit code 1 is
consistent with the unchanged `--severity HIGH,CRITICAL --exit-code 1` policy.
The excerpt contains no finding details because the gate writes JSON to a file.
The CycloneDX warning is separate: that first invocation did not pass
`--scanners vuln`, so it generated a package SBOM without vulnerability data.

Updated the workflow to explicitly include vulnerability data in the
CycloneDX report. The gated JSON scan now captures Trivy's exit code, prints
severity counts plus each HIGH/CRITICAL CVE/package/installed/fixed version
from the JSON report, and exits with Trivy's original status. Report upload
still runs after scan failure. The gate thresholds and suppression policy are
unchanged. Added regression assertions for these behaviors.

Verification: `backend/tests/integration/test_container_security_workflow.py`
passed (4 tests); `git diff --check` passed. The local host still has no Docker
Linux engine, so the edited workflow has not been run against an image here.
The provided excerpt alone does not identify the current CVE records. No
vulnerability remediation or passing Trivy result is claimed. The next hosted
run must provide its console summary/JSON artifact before package-level fixes
can be selected and validated.

## Request and scope

Investigate the failing fixture image Trivy gate, remediate findings without
weakening policy, update GitHub Actions to pinned Node.js 24 releases, retain
native SBOM/vulnerability reports on failure, and run the backend, data,
frontend, and container checks. No commit or push was requested or performed.

## Repository and prior scan evidence

- Branch: `ci-cd-implementation`.
- Current image: one fixture Dockerfile, `infra/csv-pipeline/Dockerfile`; Compose
  services and staging use this image. Existing build is multi-stage and uses
  UID/GID 10001.
- Python project dependencies: 56 locked packages; setuptools is not declared
  in `pyproject.toml` or `uv.lock`.
- Prior scan on 2026-12-17: baseline 40 (35 Debian, 5 Python), after targeted
  Bookworm/pip package updates 18 (17 Debian, 1 Python), exit 1. Exact package,
  CVE and installed-version matrix is in
  [container security status](../../docs/cicd/05-container-security.md).
- Setuptools record is SBOM-derived from an image base layer, installed 70.3.0,
  patched 78.1.1; prior filesystem inspection did not find the distribution.
- Existing cached JSON and archives are from December 17 and cannot count as a
  current-database rescan.

## Changes

- Upgraded GitHub workflow actions across all workflows to full SHAs for
  official Node.js 24 action releases: checkout v6.0.3, setup-python v6.3.0,
  setup-node v6.3.0, setup-uv v10.4.2, upload-artifact v6.0.0, and
  download-artifact v7.0.0. The selected SHAs were compared with official
  release tags; annotated checkout v6.0.3 was verified against its peeled
  commit. The self-hosted model-release runner must be >=2.327.1.
- The fixture scan now emits Trivy CycloneDX and JSON outputs to a runner-local
  report directory, preserving `--severity HIGH,CRITICAL --exit-code 1`.
  Artifact upload runs under `always()` after an image has been built and uses
  30-day retention.
- Added workflow regression checks. The runtime Dockerfile installs pip 26.3.1
  and setuptools 78.1.1 from only their SHA-256-pinned PyPI wheels, then removes
  pip, setuptools, their runtime package trees, and ensurepip; the application
  does not need package installers at runtime. This is not verified by an image
  rebuild. PyPI provides a publishing attestation for the pip wheel; the
  setuptools release lists no provenance.
- `pyproject.toml`, `uv.lock`, business/API/ML/database logic, and historical
  evaluation evidence were not changed.

## RED/GREEN and observed verification

- RED: first run of `backend/tests/integration/test_container_security_workflow.py`
  failed 2 checks because existing actions were mutable tags and the workflow
  did not emit/upload scan reports; the unchanged gate check passed.
- GREEN: focused security regression tests: 4 passed, including the hash-pinned
  package-install/removal guard.
- `uv lock --check`: passed after setting `UV_CACHE_DIR=.cache/uv-task010`.
- `git diff --check`: passed.
- Ruff: `uv run --locked python -m ruff check backend/src
  backend/tests/integration/test_container_security_workflow.py` passed after
  applying Ruff's import ordering fix.
- Frontend: Vitest 376 passed; typecheck passed; Vite production build passed
  with existing chunk-size and ineffective-dynamic-import warnings.
- Strict browser harness TypeScript check passed when run from repository root
  with the same compiler options as CI. An initial attempt from `web/` used an
  invalid doubled relative path and failed before the corrected run.
- Final full backend CI test selection: **1484 passed, 2 skipped, 6 warnings in
  167.83s**. Skips require the local frozen model/manifest/authorized reports
  and Windows symlink support.
- Synthetic data quality selection: **427 passed in 206.31s**.
- actionlint and a local YAML parser are unavailable; hosted workflow parsing,
  action execution, image build/current Trivy scan, container/browser smoke,
  and artifact failure-path behavior are not yet confirmed.
- Both fixture and disposable staging Compose configurations passed after
  supplying the required image and staging-env variables. The first staging
  config attempt without those mandatory variables failed as expected.
- Docker check: Docker CLI 28.3.2 exists, but the `desktop-linux` engine endpoint
  is absent (`dockerDesktopLinuxEngine` named pipe not found). The local baseline
  could not be rebuilt or rescanned.
- Direct rebuild attempt:
  `docker --context desktop-linux build --file infra/csv-pipeline/Dockerfile
  --tag fraudlens-csv-pipeline:security-2026-12-18 .` failed with exit 1 because
  `//./pipe/dockerDesktopLinuxEngine` does not exist. Consequently the configured
  Trivy scan, image package inspection, and container smoke/browser checks could
  not execute.

## CVE disposition

- Setuptools: patched upstream version requested in Dockerfile; remains
  unverified until rebuilt and rescanned.
- Debian SQLite/zlib and remaining Bookworm packages: unresolved; no supported
  fix is recorded by the prior scan. Trixie needs a full digest and scan before
  adoption; no OS/base change is claimed.
- Overall Trivy result: last observed exit 1; current result unrun.

## Commands and outcomes

| Command (repository root unless noted) | Outcome |
|---|---|
| `.venv/Scripts/python.exe -m pytest backend/tests -q -ra --import-mode=importlib -o "pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration" --ignore=backend/tests/csv_pipeline --basetemp <TEMP> -p no:cacheprovider` | 1484 passed, 2 skipped, 6 warnings, 167.83s |
| `.venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline -q -ra --ignore=backend/tests/csv_pipeline/test_actual_model.py --basetemp <TEMP> -p no:cacheprovider` | 427 passed, 206.31s |
| `.venv/Scripts/python.exe -m pytest backend/tests/integration/test_container_security_workflow.py -q --basetemp <TEMP> -p no:cacheprovider` | 4 passed |
| `uv run --locked python -m ruff check backend/src backend/tests/integration/test_container_security_workflow.py` | passed; `UV_CACHE_DIR=.cache/uv-task010` was required because the global uv cache was not writable |
| `uv lock --check` | passed; 56 packages resolved without lock changes |
| In `web/`: `npm.cmd run test -- --run`; `npm.cmd run typecheck`; `npm.cmd run build` | 376 passed; typecheck passed; build passed with existing chunk-size/dynamic-import warnings |
| `node web/node_modules/typescript/bin/tsc --noEmit --strict --allowImportingTsExtensions --target ES2022 --module ESNext --moduleResolution Bundler --types node --typeRoots web/node_modules/@types --skipLibCheck evals/csv_pipeline/browser.ts` | passed |
| `docker --config .cache/docker compose --project-name csv-security-check --file infra/csv-pipeline/compose.yaml config --quiet` | passed |
| With `CSV_PIPELINE_IMAGE`, `CSV_PIPELINE_RUNTIME_ENV_FILE=infra/csv-pipeline/staging.env.example`, and `CSV_PIPELINE_STAGING_PORT=18081`: `docker --config .cache/docker compose --project-name fraudlens-stage-check --file infra/csv-pipeline/compose.staging.yaml config --quiet` | passed |
| `git diff --check` | passed |
| Pinned Trivy scan / image build / `verify_compose.py` / browser journey | not run: Docker Linux engine endpoint absent |

## Recommendation

**NO-GO.** The last observed scan failed and the current scan/build could not run.
Do not merge as security-remediated until current image reports, every required
test, and the container smoke gate are captured.
