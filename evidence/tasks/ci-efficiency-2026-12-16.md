# CI efficiency optimization - 2026-12-16

Request: [original prompt](../../prompts/development/2026-12-16-ci-optimization.md).

## Changes

- `.github/workflows/backend-ci.yml`: retain built-in setup-uv cache and set
  explicit dependency inputs (`pyproject.toml`, `uv.lock`); retain setup-node
  npm cache keyed from `web/package-lock.json`; add shared per-branch workflow
  concurrency with cancellation; name backend/frontend jobs and steps; retain
  backend's 20-minute timeout and set frontend to 10 minutes; write backend and
  frontend JUnit reports and upload each as a seven-day artifact. The frontend
  job creates the report directory before Vitest writes into it.
- `.github/workflows/csv-pipeline.yml`: set explicit uv cache dependency inputs
  and use branch-scoped concurrency with cancellation. Preserve the existing
  job timeouts and the dependent container journey. The Node setup formerly
  used only for frontend checks was already removed when those checks moved into
  the independent frontend job; the container journey still sets up Node.
- No application code, dependencies, lockfiles, test assertions, or deployment
  behavior changed. The protected model-validation workflow was not changed.

## Local validation

- Frontend Vitest with the new JUnit reporter: **376 passed across 27 files**;
  generated and parsed `test-reports/frontend-junit.xml`.
- Frontend typecheck: passed.
- Frontend production build: passed, with existing large-chunk and ineffective
  dynamic-import warnings.
- Strict browser harness TypeScript check: passed.
- Ruff check: passed.
- Backend `test_contracts.py` with the same import/path settings as CI and JUnit
  output: **54 passed**; report XML generated and parseable. The full backend
  suite had already passed in the prior backend CI work (1907 passed, 2 skipped).
- Initial focused pytest attempts failed because this workstation's protected
  `AppData\Local\Temp\pytest-*` location denies access; setting `--basetemp`
  under the workspace allowed the focused report verification to pass. Pytest
  also reported that its optional `.pytest_cache` could not write in this
  environment. The GitHub Ubuntu runner uses pytest's default temporary path.
- `git diff --check`: passed. `actionlint`, Ruby, and a YAML parser are not
  installed locally, so workflow expression/hosted-action behavior is not
  validated by a local workflow linter.

## Hosted verification still required

On a GitHub Actions run, confirm cache restore/save and lockfile invalidation,
that a newer same-branch run cancels a superseded run, timeout enforcement,
and successful artifact upload/download with both JUnit reports present.
Compare full job and workflow durations against earlier runs under similar
runner and cache conditions.
