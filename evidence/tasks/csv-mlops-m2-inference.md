# Feature 008 M2 inference verification (T028/T029)

Date: 2026-12-09 (Europe/Budapest)
Branch: `feature/csv-mlops-pipeline`
Disposition: **T028 and T029 remain open. Actual-model verification is blocked by B1; browser execution is unverified.**

## T028 required actual-artifact lane

Added `backend/tests/csv_pipeline/test_actual_model.py`, separate from fixture
CI. It uses only the label-free synthetic `clean.csv` fixture (3 rows across 48
hours), applies the frozen preparation path, and requires the original artifact
under the existing Feature 2 artifact root. It authenticates the independently
pinned model and manifest through `VerifiedVectorPredictor.load`, uses the
existing frozen `TrainingPreprocessor`, checks exact 32-column matrix equality
between per-row and batched transforms, and compares native per-row scores with
the CSV batch inference outputs at absolute tolerance `1e-12`. No training,
effectiveness evaluation, or label access is part of the test.

The test was executed and **failed explicitly as required** because both
`selected-unweighted-lightgbm/model.txt` and `manifest.json` are absent. The
failure states the expected original SHA-256 pins and instructs the operator to
provide the custodian-approved bundle. It does not skip and does not inspect or
load the mismatching `aml_lgbm_model.txt`.

```text
python: 3.14.10
pytest: 9.2.0
numpy: 2.5.5
lightgbm: 4.7.0
Expected original model SHA-256:    3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c
Expected original manifest SHA-256: c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45
```

The local Python/LightGBM versions match the pins, but the authenticated loader
could not be exercised without the original bundle. **No feature or score parity
was measured against the actual model.** T021/B1 and T028 remain open.

## T029 regressions and UI status

### User browser follow-up — preparation result (2026-12-09)

The user exercised the Data page with `clean.csv`. Quality processing succeeded
with 3 accepted, 0 rejected and 0 duplicates. With the declared UTC coverage
`2024-01-01T00:00:00Z` through `2024-01-03T00:00:00Z` and continuous coverage
confirmed, the browser displayed a successful-but-incomplete preparation with
0 features, 0 warm-up rows and 0 scoreable rows. This does not satisfy the
expected preparation journey; T029 remains open and no scoring result is
claimed.

Independent local check of the tracked synthetic fixture and current preparation
implementation, using the same coverage declaration, returned 3 accepted, 3
features, 1 warm-up row, 2 scoreable rows and `scoring_eligible=true`. Command:

```powershell
$env:PYTHONPATH='backend/src'
.\.venv\Scripts\python.exe -c "from pathlib import Path; from fraudlens.csv_pipeline.ingestion import parse_csv; from fraudlens.csv_pipeline.quality import assess_records; from fraudlens.csv_pipeline.preparation import prepare; p=parse_csv(Path('data/fixtures/csv_pipeline/clean.csv').read_bytes()); q=assess_records(p.records,p.source_sha256); r=prepare(q,coverage_start_utc='2024-01-01T00:00:00Z',coverage_end_utc='2024-01-03T00:00:00Z',continuous=True,synthetic=True); print({'source':q.counts.source_count,'accepted':q.counts.accepted_count,'features':len(r.features),'warmup':sum(x.warmup for x in r.features),'scoreable':sum(x.is_scoreable for x in r.features),'eligible':r.scoring_eligible})"
# {'source': 3, 'accepted': 3, 'features': 3, 'warmup': 1, 'scoreable': 2, 'eligible': True}
```

The discrepancy points to the live API/worker process or its persisted run, not
to the fixture timestamps or model readiness. Restart API, worker and Vite from
the same checkout without deleting the CSV pipeline database/blob directory,
then repeat the journey with a newly uploaded fixture. The worker must be
running as a separate process. If the result still differs, capture the
preparation run ID and the JSON responses from `GET /runs/{run_id}` and
`GET /runs/{run_id}/features?offset=0&limit=100` before further changes.

### Runtime check after restart attempt

The user reported that Vite could not start because port 5173 was occupied and
that the worker command could not import `fraudlens`. Direct checks then showed
HTTP 200 at `/api/health` on ports 5173 and 8000 and HTTP 200 for
`/api/csv-pipeline/v1/operations` (`queue_size=0`), but the live API returned
404 for `/api/csv-pipeline/v1/releases`, although that route is present in this
checkout. Thus the existing API process is serving stale code. Port 5173 is
already serving the frontend; do not launch a second Vite instance. The worker
startup also needs `PYTHONPATH` to include `backend/src`. Browser retest remains
pending until the existing API and worker are restarted from this checkout.

The stale API was identified as Python PID 7004 listening on 127.0.0.1:8000
from this checkout's `.cache/python` runtime and was stopped. The first restart
attempt hit the restricted global uv cache lock; setting
`UV_CACHE_DIR=.cache/uv` allowed startup. Current API process PID 13508 is
running with `CSV_PIPELINE_ENABLED=true`; `/api/health` returned `ok` and
`/api/csv-pipeline/v1/releases` returned HTTP 200 with `no_active_release`.
The existing frontend server remained on port 5173 and its
`/src/csv-pipeline/PredictionPanel.tsx` module returned HTTP 200. A CSV worker
is now running in the current checkout with `PYTHONPATH=backend/src` (tool
session 32899). Browser re-upload and feature inspection have not yet been
repeated, so the preparation discrepancy and T029 remain open.

### Current API/database trace (2026-12-09 12:58 UTC)

After restart, the newest database preparation is
`cb70442c-ecee-4ed0-8e17-90468da6bed1` for dataset
`9b3f1c9e-31f1-4a43-8dd3-f57e295a087c`. SQLite reports job `succeeded`, run
`complete`, `accepted_count=3`, `feature_count=3`, `warmup_count=1`,
`scoreable_count=2`, and three persisted feature records (`clean-001` through
`clean-003`). The run uses the exact Jan 1–Jan 3 UTC coverage.

Read-only HTTP checks returned the same result through both origins:

```text
GET http://127.0.0.1:8000/api/csv-pipeline/v1/runs/cb70442c-ecee-4ed0-8e17-90468da6bed1
  status=complete, feature_count=3, warmup_count=1, scoreable_count=2
GET http://127.0.0.1:8000/api/csv-pipeline/v1/runs/cb70442c-ecee-4ed0-8e17-90468da6bed1/features?offset=0&limit=100
  total=3, events=clean-001,clean-002,clean-003
```

The identical requests through `http://127.0.0.1:5173` (Vite proxy) returned
the same counts and rows. Current backend and proxy therefore agree; the
browser's displayed 0-feature incomplete run is not the newest run returned by
the active API. It may be a stale page/run or the browser may be using a
different run ID. Compare the page's `GET /runs/{run_id}` response in DevTools
Network with the run ID above. T029 remains open until the user-visible page
shows the same completed run and a human review is recorded.

Correction: the feature endpoint URL previously supplied in chat mistakenly
encoded the query separator as `%26`, producing `offset=0&limit=100` as one
invalid `offset` value and a 422 `invalid_request`. Reproduction confirmed
that malformed URL returns the same error the user pasted. The correct URL uses
a literal `&` between parameters and returned HTTP 200 with `total=3` and rows
`clean-001`, `clean-002`, `clean-003`. This was an instruction/link error, not
a feature API defect. The correct URL is:

```text
http://127.0.0.1:5173/api/csv-pipeline/v1/runs/cb70442c-ecee-4ed0-8e17-90468da6bed1/features?offset=0&limit=100
```

### UI stale-preparation state fix

The screenshot still showed the old incomplete run while the API returned a
complete run. `PredictionPanel` had no reset when `datasetId` changed after a
new CSV upload, so its local run ID, counts, feature rows and coverage inputs
could remain associated with the previous dataset. Added a dataset-change
reset for preparation, prediction, readiness, coverage and error state.

Intended RED was observed in the focused prediction UI test: after rerendering
the panel for a different dataset, the previous `Coverage declaration` and
`0 features` state remained visible. After the implementation, the focused
prediction suite passed **7 tests**; the complete web suite passed **309 tests
across 21 files**; `npm.cmd --prefix web run typecheck` passed. This does not
replace the pending real-browser confirmation. The user must refresh `/data`,
upload the fixture, and confirm the visible panel displays 3 features, 1
warm-up, 2 scoreable, and the no-active-release block. T029 remains open until
that review is recorded.

Executed the CSV pipeline suite excluding the deliberately required actual-model
lane together with the existing IBM model scorer, temporal features, scoring
boundary, and risk API regression modules:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp data/processed/csv-mlops/test-tmp backend/tests/csv_pipeline -q --ignore=backend/tests/csv_pipeline/test_actual_model.py backend/tests/unit/test_model_scorer.py backend/tests/unit/test_temporal_features.py backend/tests/unit/test_scoring_boundary.py backend/tests/integration/test_risk_api.py
# 233 passed in 88.89s
```

Executed the complete current frontend suite:

```powershell
npm.cmd --prefix web run test -- --run
# 21 files, 307 tests passed
```

These frontend checks use Vitest/jsdom and mocked API responses; they exercise
synthetic preparation, raw-score and blocked UI states but are **not a real
browser run**. No Playwright/Puppeteer package is installed, the interactive
Computer Use runtime is not exposed in this session, and ports 5173/8000 had no
listening app processes. The current frontend also cannot obtain a trusted active
release because backend `GET /releases` remains absent (documented in T027
evidence). Therefore real browser preparation and score/blocked journeys were not
verified; no screenshot or human review is claimed.

Ruff validation:

```powershell
.\.venv\Scripts\ruff.exe check backend/tests/csv_pipeline/test_actual_model.py
# passed after import cleanup
```

An initial `uv run --locked --group ml` attempt could not acquire the user-level
uv cache lock due to Windows access controls. A first direct pytest attempt also
hit an inaccessible global temp directory before test setup. The successful
reruns above disabled pytest's cache plugin and placed temporary test data under
the ignored repository data root; no dependencies or lockfiles were changed.

## Blockers and next action

- Obtain the custodian-approved original model/manifest pair and provenance
  receipt matching the immutable pins. Do not substitute or repin the alternate
  artifact.
- Rerun T021, then the explicit `test_actual_model.py` lane. Only a passing
  actual-artifact run can establish matrix/score parity.
- Implement the missing trusted release discovery prerequisite and use an
  available interactive browser to verify preparation, raw scores, and the
  blocked-model state; retain the actual browser review record.
- No labels, calibration data, or evaluation data were accessed. No model was
  trained or loaded during this blocked run.

## T027 release-discovery follow-up

The former `GET /releases` blocker was addressed in the subsequent release
readiness implementation. The route and browser decoder now report whether an
active release matches the original pins, blob bytes, and runtime. See
[`csv-mlops-release-readiness.md`](csv-mlops-release-readiness.md). This resolves
the missing endpoint but does not resolve the absent original bundle or provide
interactive browser access; T028 and T029 remain open.
