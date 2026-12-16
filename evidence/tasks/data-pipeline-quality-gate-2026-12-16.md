# Synthetic data pipeline quality gate - 2026-12-16

Request: [original prompt](../../prompts/development/2026-12-16-data-pipeline-quality-gate.md).

## Implementation

Added a dedicated `data-pipeline-quality` job to `.github/workflows/backend-ci.yml`.
It runs on the workflow's existing all-branch push and pull-request triggers,
uses the locked Python/uv environment, audits tracked files for private or
generated data, runs configured Ruff checks, and executes the synthetic CSV
pipeline suite. The job writes `test-reports/data-pipeline-quality.xml` and
uploads it with `actions/upload-artifact@v4` as
`data-pipeline-quality-report` for seven days, including when a preceding test
step fails and has produced a report. `.gitignore` now excludes generated
`test-reports/` output.

The general backend regression job now excludes `backend/tests/csv_pipeline`,
so the suite is run by the dedicated quality job instead of being repeated in
the same workflow. The CSV-specific workflow retains its fixture source/lock
hygiene and dependent isolated container/browser journey; redundant test and
lint invocations were removed there. The backend, data-quality, and frontend
jobs have no dependencies and can run in parallel. Their test scopes remain
separate.

The pipeline suite excludes `test_actual_model.py` and uses synthetic fixtures.
No application logic, test files, dependencies, training, threshold
calibration, or restricted artifacts were changed or added. No new tests were
needed because the requested behaviors are covered already:

- CSV header/schema, row shape, scalar parsing, and rejection reasons:
  `backend/tests/csv_pipeline/test_quality.py` and `test_contracts.py`.
- Duplicate semantics and repeat determinism: `test_quality.py`; count
  reconciliation follows `source_count = accepted_count + rejected_count +
  duplicate_count`, with atomic publication tested in `test_storage.py`.
- Idempotency and changed-input conflicts: `test_storage.py` and
  `test_operations.py`.
- Warm-up, ordering, 24-hour history boundaries, and prevention of future
  leakage: `test_preparation.py`.
- Stable prediction digests, stored prediction replay/restart, and
  input/feature/model/release lineage: `test_lineage.py`.

## Local verification

Using the existing Python 3.14.10 `.venv` on Windows, the complete CSV pipeline
suite passed: **427 passed in 266.01s (4m26s)**. The `test_actual_model.py` test
was excluded exactly as in the new CI job. The complementary backend regression
scope (with `PYTHONPATH` set to `backend/src`, matching CI) passed **1480 tests,
2 skipped, 7 warnings in 275.13s (4m35s)**. Its JUnit report contains 1482
cases, zero failures/errors, and two skips. Ruff passed for the configured
pipeline source, main module, and tests. `infra/csv-pipeline/audit.py` passed its
tracked-file privacy/generated-output audit (**1277 files**).

The data-quality JUnit file parsed successfully: 67,878 bytes, 427 test cases,
zero failures/errors. The backend JUnit file is 222,073 bytes, with 1482 cases,
zero failures/errors, and two skips. Both local reports were written under
ignored `.cache/ci-quality/`; CI writes artifacts under ignored `test-reports/`.
An initial backend-split run omitted the workflow's `PYTHONPATH` and one worker
test failed to import its child process. With CI's `PYTHONPATH` set, that test
and the full backend regression scope passed. Pytest also reported an
environment-only warning because this Windows workspace could not write its
optional `.pytest_cache`; it did not affect tests or report generation.
`git diff --check` passed. A local YAML/action workflow linter is not installed,
so hosted workflow expression and artifact-service behavior still need an
Actions run.

## Release and scope limits

Configure the `data-pipeline-quality` job and relevant regression checks as
required branch-protection checks if their failures must block merges. A failed
required quality test, lint, or privacy audit should block release. This
fixture-only gate does not establish real-model parity, model effectiveness,
calibration quality, or trusted artifact validity; the protected
model-validation lane remains separate for releases that require those claims.
This workflow does not publish or deploy anything.
