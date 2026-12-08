# Feature 008 Phase 1 setup evidence

Date: 2026-12-08
Feature selected: `specs/008-csv-mlops-pipeline`
Git branch: `feature/csv-mlops-pipeline`
Baseline HEAD: `6842ccd0a90f7a8bf2bcd992ead7d5afb494fbc3`

## Scope and preservation

The selected feature specification, design, data model, contracts, task list, blocker register, inspection report, research and quickstart were read before setup. `SPECIFY_FEATURE_DIRECTORY=specs/008-csv-mlops-pipeline` and `SPECIFY_FEATURE_NO_PERSIST=1` were set in the PowerShell session. No Spec Kit command was needed or run. Work is limited to Phase 1 T001-T003; no application behavior, dependency, migration, calibration/evaluation data, model artifact, or shared Spec Kit selection was changed.

At baseline, `git status --short --branch` showed the tracked tree clean on the requested branch, tracking `origin/feature/csv-mlops-pipeline`, plus these pre-existing untracked entries, left untouched: `T230-snapshot-completion-files.zip`, `T230-snapshot-completion-files.zip.sha256`, `fraud-demo/`, `output/`, and `~/`. Git emitted a warning that the user-level ignore file under `.config/git/ignore` was inaccessible; no global ignore contents were read. The separate worktree for `feature/data-engineering-mlops-platform` remained at `36ddc24ce1963ad5778b0bd6c75dfd48ecd1504d`.

Local `main` is `156e25b524f035522c228d64ce824065c3890939`; the locally available `origin/main` reference is `bee6ff9d255e323c2b9b6e97e634946d19600fc2`, 34 commits ahead of local main. `git log main..origin/main` showed subsequent integration/evidence/demo changes, including Feature 006 evaluation and investigation/retrieval updates. These refs were inspected only. Nothing was fetched, merged, rebased, or copied; the available remote-tracking ref may not reflect the live remote.

## B2 blocker receipt

Per [blockers.md](../../specs/008-csv-mlops-pipeline/blockers.md), B2 remains **unresolved**: no eligible approved, independent calibration fit/evaluation dataset pair has been established. Reused validation and the consumed final test are not substitutes. Resolution requires owner-supplied data manifests, permissions, label meaning, provenance and immutable hashes; exclusions from base training/selection; continuous temporal history; newly frozen chronological fit/evaluation cutoffs; at least 1,000 eligible records and at least 20 examples of each class in each required partition; and one evaluation authorization before label use. No calibration labels or evaluation data were opened for this setup task.

## Environment and locked dependencies

Observed local versions: Python 3.13.3 on `PATH`; project `.venv` Python 3.14.10; uv 0.13.8; Node v24.21.0; npm 11.19.0 (`npm.cmd`, because PowerShell blocks `npm.ps1`). Project requires Python `>=3.14,<3.15` and Node `>=24,<25`.

No dependency was added. `pyproject.toml` declares runtime `fastapi>=0.115,<1`, `pydantic>=2,<3`, `uvicorn>=0.30,<1`; dev `pytest>=8,<10`, `httpx>=0.27,<1`, `ruff>=0.9,<1`, `jsonschema[format]>=4.23,<5`; ML `lightgbm==4.7.0`, `scikit-learn==1.9.1`; and investigation `openai==3.51.0`. `uv.lock` is locked for Python `==3.14.*`; locked direct versions are FastAPI 0.162.4, Pydantic 2.14.3, Uvicorn 0.54.0, pytest 9.2.0, httpx 0.28.1, Ruff 0.17.4, jsonschema 4.26.0, LightGBM 4.7.0, scikit-learn 1.9.1 and OpenAI 3.51.0. The frontend lock is lockfile v3; its root dependencies match `web/package.json`: React 18.3.1, React DOM 18.3.1, React Router 7.18.5, Vite 8.3.8, `@vitejs/plugin-react` 6.3.0, GSAP 3.15.1, Lenis 1.3.27 and Three 0.187.0; dev tools include TypeScript 7.0.2, Vitest 5.1.0, jsdom 31.0.0 and the pinned React/Node/Three types.

Existing `.gitignore` excludes environments, caches, build/test output, `.env*`, and `/data/raw/`, `/data/processed/`, `/data/artifacts/`, `/data/eval/`. It does not exclude `/data/fixtures/`; these small, deterministic, synthetic contract fixtures are intended to be reviewable and tracked. A probe using `git check-ignore` confirmed neither the fixture path nor this evidence path is ignored. The command also emitted the inaccessible user-level ignore warning noted above.

## Pre-change test baseline

Commands run before adding package/fixture files:

- `& .venv/Scripts/python.exe -m pytest -q` — **collection blocked**, 23 collection errors; representative missing optional/runtime packages included `numpy` and `httpx2`. Pytest also reported an access error under the existing `data/artifacts/pytest-mapping-gate` path and cache warnings. No tests were collected to completion; this is not a pass.
- `node web/node_modules/vitest/vitest.mjs run` — **failed baseline**, 19 test files: 6 passed, 13 failed; 290 tests: 149 passed, 141 failed. Visible failures include missing `public/data/*.json` inputs and `document is not defined` in motion tests. These are pre-existing baseline observations and were not repaired in Phase 1.

No install was run. Exact backend baseline should be rerun in a correctly provisioned locked environment before attributing failures to a later implementation. Baseline does not satisfy any required positive original-model checks.

## Phase 1 task evidence

### T002 package and dependency boundary

Created `backend/src/fraudlens/csv_pipeline/__init__.py` with only a package docstring and created `data/fixtures/csv_pipeline/`. No dependency or ignore rule was added. The existing ignore patterns cover private/raw/generated locations; synthetic contract fixtures remain reviewable. The package and evidence paths are not ignored by the repository rules.

Command: `$env:PYTHONPATH='backend/src'; & .venv/Scripts/python.exe -c "import fraudlens.csv_pipeline as p; print(p.__file__)"` — **passed**, importing the intended new module from the repository. `git check-ignore -q data/fixtures/csv_pipeline/probe.csv` and the evidence-path probe both returned 1 (not ignored); Git repeated its user-level ignore-file permission warning. Locked dependency details are recorded in the environment section above. No RED test applies to package/directory setup. FR-008/FR-015 setup criteria are satisfied.

### T003 synthetic fixtures and frozen ledgers

Created `data/fixtures/csv_pipeline/{README.md,mixed.csv,clean.csv,empty.csv,header-only.csv,invalid.csv}`. Fixture hashes and expected file/row outcomes are frozen in the README. The mixed ledger has four rows: one accepted, one `INVALID_AMOUNT_PAID`, one `DUPLICATE_IDENTICAL`, and one `EVENT_ID_CONFLICT`; `4 = 1 + 2 + 1`. The clean ledger has three accepted distinct IDs; `3 = 3 + 0 + 0`, with a 48-hour timestamp span. The two empty inputs produce the specified zero-row/empty expectations. The malformed quoted record is expected to fail the whole file with `MALFORMED_CSV` and null row totals. The CSV files contain no target, label, holdout or calibration data.

Verification commands: `Get-ChildItem data/fixtures/csv_pipeline -Filter *.csv | Get-FileHash -Algorithm SHA256`; an inline standard-library Python audit via `@' ... '@ | & .venv/Scripts/python.exe -` checked exact hashes against README, header and row widths, strict malformed parsing, timestamps/amount syntax, mixed duplicate/conflict/rejection outcomes, clean counts and >24-hour span, and that only the five CSVs plus README exist. **Passed**. The first audit attempt itself stopped on the intentionally malformed amount because its check converted every amount unconditionally; the corrected audit excludes that expected rejected field and passed. A subsequent independent contract-order ledger audit compared every mixed/clean row outcome to the README and **passed**. No RED test applies to deterministic fixture setup; no application regression test was rerun after this docs/fixture-only change. The baseline regressions above remain the available comparison.

FR-001/FR-002 fixture schema, limits and ledger cases are represented; the clean timestamp span is a fixture precondition relevant to FR-005, while coverage declaration/preparation behavior remains unimplemented and unverified. SC-001 (10,000-row report within 30 seconds) was not measured and remains unverified; these small fixtures do not claim that performance result. These fixture checks do not satisfy original-model, calibration or evaluation checks. T001-T003 setup acceptance is complete; Phase 2 remains outside this execution.

Final hygiene: `git diff --check` returned 0; a UTF-8 text whitespace scan across the package marker, fixture README, five CSVs and this evidence file passed. Git status confirms only the two expected tracked documentation files are modified, with the new package, fixture and evidence paths untracked for review; the five pre-existing untracked user entries remain present and untouched.
