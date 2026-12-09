# Feature 008 release readiness discovery (T027 follow-up)

Date: 2026-12-09 (Europe/Budapest)
Branch: `feature/csv-mlops-pipeline`
Scope: trusted read-only release discovery and frontend gating; no actual model run.

## Intended RED

Added backend release API tests for empty registry, unapproved active registry,
verified pin/blob/runtime readiness, and tampered blobs. Before implementation,
all three API tests failed because `GET /api/csv-pipeline/v1/releases` returned
HTTP 404. This was the intended missing-route RED.

## Implementation

- Added `GET /releases` to the CSV pipeline API. The response is path-free and
  closed by `ReleaseReadinessContract`; it includes safe immutable release
  summaries, the active CSV release ID, readiness, integrity status, and a
  closed reason code.
- Active readiness requires the independent Feature 2 model/manifest/source/
  protocol/feature/order/threshold pins, matching content-addressed blob keys,
  streaming SHA-256 verification of model and manifest blobs, and the pinned
  Python/LightGBM versions. The route never constructs a Booster or loads
  model bytes into memory. The prediction worker still repeats full artifact
  authentication before native scoring.
- Missing active release, unapproved active model, tampered/missing blob, and
  runtime mismatch return explicit not-ready states. The API exposes no bundle
  paths, blob keys, or arbitrary model-selection control.
- Added a closed TypeScript readiness decoder and wired `PredictionPanel` to
  discover the active verified release before enabling raw-score requests. If
  no release is active or checks fail, the UI explains the block and does not
  submit a score request.
- Updated the bounded fixture CI command to exclude the required
  `test_actual_model.py` lane and explicitly report that actual model coverage
  remains unverified in fixture CI.

## Verification

Environment: Python 3.14.10, pytest 9.2.0, Node 24.21.0, npm 11.19.0,
Vitest 5.1.0, TypeScript 7.0.2, LightGBM 4.7.0. No dependencies or lockfiles
were changed.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp data/processed/csv-mlops/test-tmp backend/tests/csv_pipeline/test_release_api.py backend/tests/csv_pipeline/test_storage.py -q
# 20 passed

.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp data/processed/csv-mlops/test-tmp backend/tests/csv_pipeline -q --ignore=backend/tests/csv_pipeline/test_actual_model.py backend/tests/unit/test_model_scorer.py backend/tests/unit/test_temporal_features.py backend/tests/unit/test_scoring_boundary.py backend/tests/integration/test_risk_api.py
# 237 passed in 69.94s

npm.cmd --prefix web run typecheck
# passed

npm.cmd --prefix web run test -- --run tests/csv-pipeline-predictions.test.tsx
# 1 file, 6 tests passed

npm.cmd --prefix web run test -- --run
# 21 files, 308 tests passed

npm.cmd --prefix web run build
# passed; existing large Three.js chunk advisory remains

.\.venv\Scripts\ruff.exe check backend
# passed
```

The API tests use synthetic artifact bytes and patch the native loader to fail
if called. They prove safe registration/readiness plumbing only; the verified
status branch in this test uses temporary synthetic pins and does not establish
original-model readiness. No actual model, label, calibration or evaluation
data was loaded or read.

## Browser and remaining blockers

The UI is covered by jsdom tests and the API by FastAPI `TestClient`; neither is
a real browser journey. This session has no interactive Computer Use runtime or
installed Playwright/Puppeteer package. No live browser upload/prepare/raw-score
journey or human review is claimed. The original model and manifest remain
absent, so actual score production is still blocked by T021/B1/T028. T029
remains open until the browser journeys and existing regressions are recorded in
the milestone evidence with the approved original artifact where scores are
claimed. The app path stays fail-closed without an active matching release. A
Python YAML package, Ruby and `actionlint` were also unavailable for parsing the
updated workflow locally; the workflow diff was reviewed, but CI execution was
not performed remotely.
