# Backend CI implementation - 2026-12-16

Request: [original prompt](../../prompts/development/2026-12-16-backend-ci.md).

## Change

Added `.github/workflows/backend-ci.yml`. It triggers on every branch push and
pull request, has `contents: read` permission, cancels superseded runs per ref,
and runs one Ubuntu job with Python 3.14.10 and uv 0.13.8. It installs all
dependency groups from `uv.lock`, runs the existing CSV pipeline Ruff check,
then the full backend pytest suite in the same importlib mode and explicit
pythonpath used by `csv-pipeline.yml`. The original-artifact test remains
excluded from normal CI and owned by the protected manual workflow.

No application code, dependencies, lockfiles, infrastructure or existing
workflow were changed. `pyproject.toml` configures Ruff lint rules but does not
configure or invoke a Ruff formatting check; no separate formatter is configured.
The protected `.github/workflows/csv-pipeline-model-release.yml` is unchanged.

## Local verification

Versions: Python 3.14.10, uv 0.13.8, Ruff 0.17.4, Windows 11.

The first `uv sync --locked --all-groups` failed before installing because uv
could not acquire the machine-wide cache lock. Retrying with workspace-local
`UV_CACHE_DIR` and `UV_PROJECT_ENVIRONMENT` created an isolated environment but
could not download the locked wheel `arrow==1.4.0`; this sandbox denies network
access. The existing project `.venv` already had the locked environment, so lint
and tests were run there.

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'backend/src')
.venv/Scripts/python.exe -m ruff check backend/src/fraudlens/csv_pipeline backend/src/fraudlens/main.py backend/tests/csv_pipeline
.venv/Scripts/python.exe -m pytest backend/tests -q -ra --import-mode=importlib -o 'pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration' --ignore=backend/tests/csv_pipeline/test_actual_model.py --basetemp .cache/backend-ci-pytest
```

Observed results:

- Ruff: **passed** (`All checks passed!`).
- Backend tests: **1907 passed, 2 skipped, 7 warnings** in **539.22 seconds**.
- Skips: result API needs the frozen model/manifest/authorized aggregate files;
  Windows symlink creation is unavailable. Warnings: six existing LightGBM
  `eval_set` deprecations and one pytest cache write permission warning. Exit code
  was 0.
- `actionlint` is not installed; no action was taken to add tooling. Hosted
  workflow execution has not occurred because no commit or push was requested.

No original-model lane, frontend checks, Docker run, commit, push or merge was
performed as part of this backend CI task.
