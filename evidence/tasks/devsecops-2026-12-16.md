# DevSecOps implementation evidence - 2026-12-16

## Scope

Added `.github/workflows/devsecops.yml` and `docs/cicd/01-devsecops.md`; recorded the prompt in `prompts/development/2026-12-16-devsecops.md`. No application logic, workflow behavior outside the new file, dependency files, infrastructure, or original-model protected workflow changed. Existing dirty changes were preserved.

## Local checks

- Environment observed: Python 3.13.3, uv 0.13.8, Node v24.21.0. The repository's supported CI Python remains 3.14.10.
- **Passed:** `uv export --locked --all-groups --no-emit-project --format requirements-txt --output-file <temp>/python-requirements.txt`; exported 56 locked packages and package hashes without changing `uv.lock`.
- **Not completed:** `uvx --from pip-audit==2.10.1 pip-audit --no-deps --disable-pip --require-hashes --strict --requirement <temp>/python-requirements.txt`; uv could not connect to `pypi.org` in this sandbox (socket access denied), so this is not a clean audit result.
- **Not completed:** `npm.cmd audit --package-lock-only --audit-level=moderate` from `web`; npm could not reach `registry.npmjs.org`'s audit endpoint, so no vulnerability status is claimed.
- **Not run:** Gitleaks and actionlint are not installed. Gitleaks must run over the full local Git history, and actionlint should validate the workflow in an environment where it is available.
- **Passed:** `git diff --check` on the new workflow and documentation.
- **Not verified locally:** Hosted action behavior, read-only token behavior, weekly schedule, Gitleaks account/license requirements, and GitHub advisory-service results.

## Review notes

- Python export covered the locked runtime and all dependency groups. Audit was configured to avoid installing untrusted PR requirements.
- npm threshold is moderate and above; low findings are informational. Python advisories, Gitleaks matches, scanner failures, and malformed lock input are blocking.
- No scan report artifacts are uploaded. Secret matches in logs must be treated as exposed and rotated if genuine.
- Gitleaks runs from the official GHCR image pinned by digest, with a read-only repository mount and 100% output redaction. This avoids giving a secret-scanning action any GitHub token or requiring the action's organization license secret.
- Existing CI workflows still use movable action tags; this is documented for a separate reviewed update. The manual trusted model-validation lane was left unchanged.
