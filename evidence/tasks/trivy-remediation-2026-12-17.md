# Trivy runtime image remediation — 2026-12-17

## Scope and environment

Worked on `ci-cd-implementation` at `aed3160401385b07137e8d44c7e4b791c6e19733`. Docker Engine was accessed through the existing `desktop-linux` context (Docker Desktop 4.44.3, Engine 28.3.2, linux/amd64). No global Docker configuration or Windows permissions were changed. The user-authorized change is limited to `infra/csv-pipeline/Dockerfile`; `pyproject.toml` and `uv.lock` are unchanged.

## Findings and provenance

The existing workflow uses Trivy 0.77.0 pinned to `sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36`, scans the image archive with `--scanners vuln --severity HIGH,CRITICAL --exit-code 1`, and therefore correctly fails on remaining findings.

The baseline local scan reproduced 40 findings: Debian 35 (33 HIGH, 2 CRITICAL) and Python 5 (5 HIGH). A direct scan of the exact pinned official Python base image reproduced the same counts. The mutable official `python:3.14.10-slim-bookworm` tag resolved to the same pinned digest (`e60ad028...`), so no refreshed official base was available to test.

Trivy's Python records were SBOM-derived and all mapped to the Python base image layer. `msgpack` 1.1.2 and `urllib3` 2.7.0 are pip-vendored components under `/usr/local/lib/python3.14/site-packages/pip/_vendor`; they are not project dependencies in `uv.lock`. The base had pip 26.2.2. A disposable pip 26.3.1 test showed its vendored versions are msgpack 1.2.4 and urllib3 2.8.0. `setuptools` 70.3.0 is reported by Trivy against the same base layer, but the base and final runtime have no installed setuptools distribution or corresponding setuptools files. This remains an unresolved SBOM-derived finding; it was not suppressed or treated as harmless.

## Change

In the runtime stage, the Dockerfile now upgrades only the 18 Debian packages for which the scan listed Bookworm fixed versions, pinning each fixed version. It retains the existing exact `libgomp1` package version and upgrades the base Python installer to `pip==26.3.1`. Python 3.14.10, Bookworm, the multi-stage build, the uv-managed venv, ML package versions and UID/GID 10001 are preserved.

## Scan comparison

| Scan | Debian | Python | Total HIGH/CRITICAL | Exit |
|---|---:|---:|---:|---:|
| Baseline full image | 35 (33 HIGH, 2 CRITICAL) | 5 (5 HIGH) | 40 | 1 |
| Final rebuilt image | 17 (15 HIGH, 2 CRITICAL) | 1 (1 HIGH) | 18 | 1 |

The 22 cleared findings were 18 Debian package findings and four pip-vendored Python findings (two msgpack advisories and two urllib3 advisories). Remaining Debian findings are dpkg, gzip, libacl1, ncurses-base/ncurses-bin/libncursesw6/libtinfo6, libsqlite3-0 (six advisories), libsystemd0, libudev1, perl-base and zlib1g. Trivy lists these as affected, fix-deferred or will-not-fix with no Bookworm fixed version. The remaining Python finding is `setuptools` CVE-2025-47273, reported as version 70.3.0 with fix 78.1.1; its actual source remains unlocated in the filesystem and requires scanner/SBOM provenance confirmation. The unchanged HIGH/CRITICAL gate therefore remains blocked.

Private JSON reports were written outside the repository under `%TEMP%\fraudlens-trivy-remediation\` (`baseline.json`, `python-base.json`, `candidate.json`, `remediated.json`). They were generated with the pinned scanner and exact existing severity/exit policy.

## Verification

- `uv lock --check`: passed (56 packages resolved; no lock edits).
- Image build: passed from the repository Dockerfile; locked dependency and frontend stages were cached, runtime Debian upgrades and pip 26.3.1 were installed.
- Final image identity: UID/GID 10001; Python 3.14.10; LightGBM 4.7.0; global installer pip 26.3.1.
- Backend regression: 1,480 passed, 2 skipped, 6 warnings. A first attempt hit workstation pytest temp-directory permissions; the successful rerun used a unique `%TEMP%` basetemp, disabled pytest cache, and exported `PYTHONPATH=backend/src` for a supervised child process.
- Data-pipeline tests: 427 passed in 229.22s; `test_actual_model.py` excluded as in ordinary CI.
- Existing Compose verifier: passed. Both containers healthy, UID 10001, read-only root, synthetic mixed counts 4/1/2/1 and clean counts 3/3/0/0, queued-worker recovery, idempotency and data preservation passed. The unique `csv-verify-trivy-remediation` project, network and synthetic volume were removed afterward.
- `git diff --check` and Compose config validation: passed.
- Trivy final scan: 18 findings, exit 1, as required. No finding or threshold was suppressed.

## Commands and limitations

Docker context check: `docker context ls`, `docker context show`, `docker --context desktop-linux version`, `docker --context desktop-linux ps`. The isolated verifier's repository config directory had no context metadata, so only that process used `DOCKER_HOST=npipe:////./pipe/dockerDesktopLinuxEngine`; global Docker configuration remained unchanged.

Baseline image build: `docker --context desktop-linux build --file infra/csv-pipeline/Dockerfile --tag fraudlens-csv-pipeline:trivy-baseline .`

The baseline and final images were exported with `docker --context desktop-linux save`; the pinned Trivy image scanned each tar with the workflow's existing `--scanners vuln --severity HIGH,CRITICAL --exit-code 1 --timeout 10m` policy and JSON output directed to TEMP.

Backend tests used the backend CI selection with `--basetemp <unique TEMP path> -p no:cacheprovider` and `PYTHONPATH=backend/src`. Data tests used `backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py` with the same temp/cache accommodations. Container verification used `python infra/csv-pipeline/verify_compose.py --project csv-verify-trivy-remediation --port 18080 --image fraudlens-csv-pipeline:trivy-remediated --output .cache/ci-trivy-remediation-container.json`.

The browser automation smoke step was not run. The remediation is locally verified but is not a clean Trivy gate: unresolved Debian advisories and the setuptools SBOM discrepancy remain. Do not merge as a passing security gate until package advisories have fixed Bookworm versions and the setuptools SBOM provenance is explained or corrected without suppression.