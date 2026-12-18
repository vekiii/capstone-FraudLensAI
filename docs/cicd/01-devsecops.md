# DevSecOps current findings and workflow

## What was present before this change

- `pyproject.toml` and `uv.lock` define Python runtime, optional, and development dependencies. There was no Python vulnerability audit configured.
- `web/package.json` and `web/package-lock.json` define the frontend dependency set. The CI workflow already uses `npm ci` for installation, but neither CI nor repository configuration ran an npm advisory audit.
- No repository Gitleaks configuration, secret-scanning workflow, or equivalent local secret scanner was found.
- The existing workflows declare read-only `contents: read` permissions and use `pull_request` (not `pull_request_target`). The original-model workflow is separately protected by manual dispatch, a `main` ref check, and a dedicated self-hosted environment in `.github/workflows/csv-pipeline-model-release.yml`.
- At initial setup, several CI workflows referred to actions by mutable version tags. Feature 010 below records the follow-up migration of all workflow action references to full commit SHAs and Node.js 24-compatible releases.

## What the new workflow does

`.github/workflows/devsecops.yml` runs on every branch push, pull request, a weekly Monday schedule, and manual dispatch. Three independent jobs run concurrently:

1. **Secret scanning:** Gitleaks scans full Git history. Full history catches secrets that were committed and later deleted. Checkout is pinned and does not persist credentials. The scanner runs from an official GHCR image pinned by immutable SHA-256 digest and scans the checkout read-only. `--redact=100` keeps secret values out of logs; no report is uploaded and no GitHub token is needed by the scanner.
2. **Python dependency audit:** uv exports all locked dependency groups from `uv.lock`, excluding the editable project itself. Pinned `pip-audit` reads the hash-locked requirements with `--no-deps --disable-pip`, so it checks advisory data without installing or executing the dependencies listed in an untrusted pull request. Scanner/network errors and reported vulnerabilities fail the job. No dependency is upgraded.
3. **Frontend dependency audit:** npm's built-in `npm audit --package-lock-only --audit-level=moderate` checks `web/package-lock.json`; it does not install packages or update the lockfile. Moderate, high, and critical findings fail this job; low findings are reported but do not fail this threshold.

Each job declares only `contents: read`. Triggers use `pull_request`, so fork PRs do not receive repository secrets. No deployment secrets, protected model artifacts, private datasets, or artifacts are referenced or uploaded. The Gitleaks action receives only the read-only `GITHUB_TOKEN` required by its interface; comments are disabled.

Third-party actions are pinned to immutable commits in this workflow:

- `actions/checkout` v6.0.3: `df4cb1c069e1874edd31b4311f1884172cec0e10`
- `actions/setup-python` v6.3.0: `ece7cb06caefa5fff74198d8649806c4678c61a1`
- `actions/setup-node` v6.3.0: `53b83947a5a98c8d113130e565377fae1a50d02f`
- `astral-sh/setup-uv` v10.4.2: `36300bab3f61b84e19f32b6bd26b7897f3c7e951`
- `ghcr.io/gitleaks/gitleaks:v8.30.1` image digest: `sha256:b109bc5f8f76a38196a3e413704fc5b9e3c32360bce4e4b603bd6f45b3721dbb`

## How to run the checks locally

From the repository root:

```powershell
gitleaks git --redact=100
uv export --locked --all-groups --no-emit-project --format requirements-txt --output-file $env:TEMP/python-requirements.txt
uvx --from pip-audit==2.10.1 pip-audit --no-deps --disable-pip --require-hashes --strict --requirement $env:TEMP/python-requirements.txt
Push-Location web
npm.cmd audit --package-lock-only --audit-level=moderate
Pop-Location
```

The workflow linter command is `actionlint .github/workflows/devsecops.yml` when actionlint is installed. For local secret scanning, install the Gitleaks CLI and run `gitleaks git --redact=100`. This check should run before relying on hosted results.

## Interpreting failures

- A Gitleaks match is blocking: confirm it is a real credential, rotate/revoke it immediately, and treat the historical copy as exposed even if it was later removed. Review possible false positives without adding broad allowlists.
- Any Python advisory reported by pip-audit is blocking this security gate. Review package, advisory, affected version, and fixed version; make any dependency change separately and update lockfiles deliberately.
- npm advisories at moderate, high, or critical severity block this gate. Low-severity entries are informational under the explicitly configured threshold. Do not use `npm audit fix` as part of this workflow.
- Scanner failures, inability to query the advisory source, malformed lock input, or unpinned/unhashable Python requirements are gate failures, not clean scans.

An audit only reports known advisories in the selected package ecosystems; it does not prove packages are safe, scan native operating-system libraries, or replace review. The weekly run helps find newly published advisories even when source code is unchanged.

## Validation and manual review

Local validation should include `actionlint`, the two dependency audit commands, and a redacted Gitleaks run. A first hosted run is still needed to verify the pinned scanner image can be pulled, advisory-service connectivity, and the actual current findings. The initial action-pin review item below is now addressed; the protected model-validation scope and Gitleaks configuration were not changed.

## Update 2026-12-18: immutable Node.js 24 action pins

All actions in `.github/workflows/` are now pinned to full commit SHAs. Checkout
v6.0.3, setup-python v6.3.0, setup-node v6.3.0, setup-uv v10.4.2,
upload-artifact v6.0.0, and download-artifact v7.0.0 were verified against
official release commits; the selected action metadata declares `node24`. These
releases require Actions runner 2.327.1 or later. Confirm that minimum on the
self-hosted original-model runner before dispatching that workflow.
