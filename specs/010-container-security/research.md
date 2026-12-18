# Research: Container Security and CI Evidence

## Decisions

- Retain Trivy's exact HIGH/CRITICAL blocking threshold and nonzero failure behavior.
- Retain a three-stage builder/runtime design and non-root UID 10001; the existing image already keeps Node/npm and uv build dependencies out of the final runtime.
- Install pinned pip 26.3.1 and patched setuptools 78.1.1 with PyPI SHA-256 hashes, then remove both package installers from the final runtime. Setuptools 78.1.1 is fixed for CVE-2025-47273 per the upstream advisory; image verification is still required because the report source is SBOM-only.
- Do not switch to Trixie without a complete official manifest digest and a current scan of the exact candidate; Docker Engine is unavailable locally.
- Generate Trivy CycloneDX and JSON outputs and upload them with an always condition after image creation. Do not use a fail-open scanner option.
- Use official Node.js 24 action releases pinned by commit SHA for all workflow actions.

## Alternatives and trade-offs

- Keeping Bookworm and only pinning packages is lower compatibility risk but the December 17 report lists deferred/unfixed SQLite, zlib, and other OS advisories.
- Trixie may contain newer SQLite/zlib and Debian security updates, but distro changes require a full compatibility and vulnerability scan; selecting by tag alone would violate digest-pinning and evidence requirements.
- Removing setuptools would minimize runtime contents if it is actually installed, but the prior report has no filesystem path for it. Installing the verified patched version makes the SBOM record resolvable by version; a fresh image scan must confirm.
- Replacing SQLite or zlib is outside scope and would risk database/runtime compatibility. Only distro-supported package fixes or proven safe removal are acceptable.

## Sources

- Prior local Trivy report and exact findings: `evidence/tasks/trivy-remediation-2026-12-17.md` and cached raw JSON in workstation TEMP.
- Upstream setuptools advisory: https://github.com/advisories/GHSA-5rjg-fvgr-3xxf (fixed in 78.1.1).
- Official Python image tags include Python 3.14 Trixie variants; full candidate digest and scan are not verified.
- Official action metadata confirms the selected releases declare `runs.using: node24`; official release refs are linked in the task evidence notes/CI comments.
