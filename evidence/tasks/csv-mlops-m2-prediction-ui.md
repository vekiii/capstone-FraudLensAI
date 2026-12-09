# T026/T027 prediction UI implementation evidence

Date: 2026-12-09 (Europe/Budapest)
Branch: `feature/csv-mlops-pipeline`
Scope: frontend T026 and T027 only.

## T026 RED and coverage

Created `web/tests/csv-pipeline-predictions.test.tsx` first. The intended RED collection failed because `../src/csv-pipeline/PredictionPanel` did not exist. The tests exercise closed preparation/score contracts, coverage declaration and warm-up zero-prediction behavior, partial feature inspection and score blocking, precise model-unavailable handling, raw-only scores, calibration-unavailable nulls, release snapshot display, and human-review language. All fixtures are synthetic and are not model evaluation.

## T027 implementation

Added `PredictionPanel.tsx`, closed preparation/feature/prediction decoders and API calls. The Data page supplies completed quality dataset identity and rejected-row count to the panel. Operators enter explicit ISO-8601 coverage instants with UTC offsets. Feature and prediction rows are paginated (100 default, maximum 500); the UI discloses CSV limits and exposes the 11 prepared values per source row. Warm-up records are retained for inspection and never initiate prediction requests. Rejected data, incomplete coverage, and no eligible scoreable feature block scoring. A queued prediction is polled through its job and only published results are read. The display shows raw risk, nullable calibration, frozen threshold, model/release identity and human-review language.

## Verification

Environment: Node 24.21.0 and npm 11.19.0 observed; Vitest 5.1.0, TypeScript 7.0.2, and Vite 8.3.8 are locked in `web/package-lock.json`.

- Intended RED: `npm.cmd test -- --run tests/csv-pipeline-predictions.test.tsx` -> failed during import resolution because `PredictionPanel` was absent (expected).
- Focused GREEN: same command -> **5 passed**.
- Full web suite: `npm.cmd test -- --run` -> **21 files, 306 tests passed**.
- Typecheck: `npm.cmd run typecheck` -> passed.
- Production build: `npm.cmd run build` -> passed; Vite emitted the existing large Three.js chunk warning.
- `git diff --check` -> passed (Git printed line-ending normalization warnings for modified TypeScript files only).

## Remaining blockers and review

The documented backend `GET /releases` contract is not implemented in the current `api.py`; the Data page therefore cannot obtain a trusted active release and keeps score submission disabled when no `releaseId` is provided. The component accepts only a server-provided immutable release ID; it exposes no artifact path or free-form model selection. T027 is therefore partial and remains unchecked pending a safe release-discovery API integration. The exact approved model/manifest/runtime receipt is still missing (T021/B1/B3/B4); no actual model, calibration data or labels were read, registered or scored. These UI tests verify only synthetic API responses. No interactive browser run or human review was performed.

T026 is complete. T027 remains open pending the release-discovery prerequisite and integrated browser validation. T028/T029 actual artifact/browser checks remain open; T016 resource measurement and independent contributor reproduction remain open.

## T027 release-discovery resolution

The missing backend `GET /releases` prerequisite was implemented in the
subsequent release-readiness follow-up. The Data page now obtains a closed,
path-free readiness response and only enables raw-score requests when the
active release passes pin, blob and runtime checks. See
[`csv-mlops-release-readiness.md`](csv-mlops-release-readiness.md). Real browser
validation remains open under T029; no original model artifact is present for
actual score production.
