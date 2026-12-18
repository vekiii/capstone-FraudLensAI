# Fixture container security status

## Scope and current gate

The fixture image is built by `infra/csv-pipeline/Dockerfile`. It already uses
three stages (frontend build, locked Python dependencies, runtime), copies only
the application/venv/assets into the final image, includes only the runtime
`libgomp1` apt package in addition to Python's base packages, and runs as UID/GID
10001. The container Compose profiles add read-only root filesystems, dropped
capabilities, bounded resources, and synthetic-only state. The CI gate remains
Trivy `--scanners vuln --severity HIGH,CRITICAL --exit-code 1`; no ignore-unfixed,
allow-failure, or threshold reduction is used.

## Finding provenance from the December 17, 2026 image report

Evidence: [prior Trivy investigation](../../evidence/tasks/trivy-remediation-2026-12-17.md).
That current-at-the-time scan found 18 HIGH/CRITICAL records after a previous
targeted update (40 before that update): 17 Debian 12.15 package records and one
Python SBOM record. The scan is now stale and is not represented as the current
database result. Its raw reports remain in the workstation TEMP directory and
are not committed.

| Package | Installed | Finding(s) | Fixed version in that report | Notes |
|---|---|---|---|---|
| dpkg | 1.21.23 | CVE-2026-91094 HIGH | none | fix deferred in report |
| gzip | 1.12-1 | CVE-2026-41992 HIGH | none | fix deferred in report |
| libacl1 | 2.3.1-3 | CVE-2026-54369 HIGH | none | fix deferred in report |
| ncurses-base, ncurses-bin, libncursesw6, libtinfo6 | 6.4-4 | CVE-2025-69720 HIGH (4 package records) | none | affected in report |
| libsqlite3-0 | 3.40.1-2+deb12u2 | CVE-2025-7458 CRITICAL; CVE-2026-11822 HIGH; CVE-2026-11824 HIGH; CVE-2026-119373 HIGH; CVE-2026-119379 HIGH; CVE-2026-119586 HIGH | none | Debian package used by Python SQLite; cannot remove without breaking required database compatibility |
| libsystemd0, libudev1 | 252.39-1~deb12u2 | CVE-2026-16742 HIGH (2 package records) | none | fix deferred in report |
| perl-base | 5.36.0-7+deb12u4 | CVE-2026-9538 HIGH | none | fix deferred in report |
| zlib1g | 1:1.2.13.dfsg-1+deb12u1 | CVE-2023-45853 CRITICAL | none | marked will-not-fix in report; required system library |
| setuptools | 70.3.0 | CVE-2025-47273 HIGH | 78.1.1 | Trivy reports `pkg:pypi/setuptools@70.3.0`, analyzed by SBOM in a base-image layer; prior filesystem review did not locate an installed distribution, so exact provenance is unresolved |

The eight Debian package rows represent 17 findings because SQLite has six
advisories and ncurses/systemd packages share advisories across multiple
packages. The Python project does not declare setuptools in `pyproject.toml` or
`uv.lock`. The Dockerfile now explicitly installs pip 26.3.1 and upstream-patched
setuptools 78.1.1 wheels using their PyPI SHA-256 hashes, then removes
setuptools, pip, pip's vendored packages, and
`ensurepip` from the final runtime because the application does not install
packages at runtime. This addresses the SBOM record through a verified patched
install followed by removal of unnecessary package-management tooling. It is a
remediation attempt only until a rebuilt image proves both distributions absent
and a current scan clears their findings.

## Base image evaluation and remaining remediation

The official Python image publishes `3.14.10-slim-trixie`, so Python 3.14 and
Trixie are compatible in principle. The currently available Docker Hub metadata
was not enough to independently verify the full immutable manifest digest or
candidate findings. The workstation Docker CLI reports that the
`dockerDesktopLinuxEngine` named pipe is absent. Therefore no safe digest-pinned
base switch, apt package removal, image rebuild, or fresh Trivy comparison is
claimed. Trixie may update SQLite/zlib and deferred Bookworm packages, but only
an actual image scan can establish that; Debian release change can also alter
ABI/runtime behavior. Keep the current failing gate until candidate images are
built, scanned, and the existing SQLite/API/ML smoke checks pass.

References: [setuptools CVE advisory](https://github.com/advisories/GHSA-5rjg-fvgr-3xxf),
[PyPI setuptools 78.1.1 wheel and checksum](https://pypi.org/project/setuptools/78.1.1/),
[official Python tags](https://hub.docker.com/_/python/tags?name=3.14.10-slim-trixie),
[upload-artifact v6 Node.js 24 release](https://github.com/actions/upload-artifact/releases/tag/v6.0.0),
and [download-artifact v7 Node.js 24 release](https://github.com/actions/download-artifact/releases/tag/v7.0.0).

The final runtime is already separated from Node/npm and the uv build stage;
the only explicit apt runtime install is `libgomp1`, required by LightGBM. The
Dockerfile now removes Python's package installation tooling after using it for
the pinned base-image remediation. The inherited Python image still carries
base OS packages, including SQLite and zlib. Further removal requires
dependency/linkage and runtime proof, which is blocked by the absent Docker
engine.

## CI changes

All workflow actions now use complete commit SHA references and official
Node.js 24 releases. The container job creates a Trivy CycloneDX SBOM and a
JSON vulnerability report from the exact saved image archive, then uploads
available reports with `if: always()` and 30-day retention. The vulnerability
scan still exits 1 on HIGH/CRITICAL findings. Reports are not historical model
evaluation evidence.

The official Node.js 24 action releases require Actions runner 2.327.1 or
newer. GitHub-hosted runners satisfy the managed runtime requirement; the
separate self-hosted original-model runner must be confirmed at or above that
version before its manual workflow is dispatched.

## Required closeout

Run on a Docker-enabled host or GitHub Actions against current Trivy DB:

1. Rebuild every fixture image for its supported target platform and record
   digest/image ID, package list, and Python/LightGBM/SQLite versions.
2. Retain before/after Trivy JSON and CycloneDX outputs and compare all 18 prior
   records by CVE and package, including SQLite, zlib, and setuptools.
3. Run backend regressions, 427 synthetic data quality checks, frontend tests,
   TypeScript checks, production build, browser harness, Compose smoke and
   worker recovery.
4. Record scan exit codes and reports in the task evidence. Recommend GO only
   when every required scan and gate passes; otherwise retain NO-GO.
