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
