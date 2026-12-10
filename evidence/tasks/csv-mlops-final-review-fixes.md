# Final review fixes: T059 and T070

Date: 2026-12-10. Base commit: `b0d0476` on `feature/csv-mlops-pipeline`.
Request: [original prompt](../../prompts/development/2026-12-10-csv-mlops-final-review-fixes.md).

## Changes and scope

- F01/T059: reproduced evaluator-to-storage rejection, then replaced the
  context-free key whitelist with `FrozenEvaluationReportV1`, a nested closed
  Pydantic contract. It accepts complete evaluator output, including
  `auto_promoted` and explicit SHA-256 base hash fields. It requires full
  metrics, minimum support, ten fixed reliability bins, consistent denominators,
  unchanged base hashes, fixed raw policy and closed candidate reasons.
- New publication rejects eligibility-only dictionaries, unknown/misplaced
  keys, labels/membership/paths, arbitrary reason strings, nonfinite values,
  numeric values masquerading as booleans and altered hash receipts. Validation
  errors use fixed text without input values. Existing stored reports remain
  readable and are not rewritten; canonical encoding/hashing is unchanged.
- Invented eligible and rejected reports exercise authorized attempt creation,
  publication/digest, duplicate refusal, database reopen and real aggregate API
  retrieval. Public responses omit authorization references and base hashes.
  Updated the existing activation/rollback fixture to publish a complete report.
- F12/T070: reconciled current status in spec/tasks/architecture/readiness,
  quickstart, data-model and plan summaries. Preserved normative requirements,
  original planning context and dated execution receipts. `/releases` exists;
  actual model/calibration, operator execution and human gates remain open.

The v1 validator checks structure and aggregate consistency. It does not prove
independent datasets, verified fitting or model effectiveness. The evaluator's
hardcoded candidate assurances and blocked operator commands remain explicitly
tracked by T060; this fix does not make them actual execution receipts.

## RED and GREEN

Environment: existing locked `.cache/t056-venv`, Python 3.14.10, uv 0.13.8,
Node 24.21.0 / npm 11.19.0. Feature explicitly selected with
`SPECIFY_FEATURE_DIRECTORY=specs/008-csv-mlops-pipeline` and
`SPECIFY_FEATURE_NO_PERSIST=1`; prerequisite script succeeded. Requirements
checklist: 13/13 checked, no markers changed. No extension hooks configured.

RED: `pytest backend/tests/csv_pipeline/test_calibration_storage.py -q
--basetemp=.cache/t059-red-temp -o cache_dir=.cache/t059-red-cache`:
**1 failed, 18 passed**. Full evaluator report failed in
`complete_calibration_evaluation` at the base-hash key validation, the intended
missing behavior. The initial negative cases also passed because the old
validator rejected that valid outer receipt; they establish useful regression
coverage only after the valid report succeeds.

GREEN after contract and negative-case expansion: calibration storage/API/math
modules **58 passed**, including eligible/rejected publication/retrieval and
23 malformed-report cases plus eligibility-only rejection. No real model or
dataset was used. A separate temporary-state evaluator/storage/API response
was accepted by the actual compiled web `decodeCalibrationEvaluation` with
1,000 invented rows. ESNext TypeScript compilation succeeded; only the generated
temporary import suffix was adapted for Node ESM. An initial CommonJS experiment
failed on the existing `require` identifier and shell quoting; corrected ESM
execution passed without application changes.

The deterministic mapping diagnostic also ran successfully:
`python evidence/tasks/csv-mlops-m4-fixture-check.py`. Its publication probe now
reports `serialization_passed_only_not_authorized_publication`. Mock base bytes
were unchanged; actual independence remains `unverified_B2`, actual model hash
check remains missing, actual execution authorized=false and activated=false.
A first attempt to parse PowerShell's redirected UTF-16 output as default text
failed; parsing with UTF-16 succeeded and the diagnostic itself exited successfully. This is invented mapping
software evidence, not actual calibration verification or a reused holdout run.

## Final checks

Commands used the existing locked environment with absolute `PYTHONPATH` pointing
to `backend/src`. Private inputs and generated state stayed in ignored `.cache`.

```powershell
.cache/t056-venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline backend/tests/unit/test_model_scorer.py backend/tests/unit/test_temporal_features.py backend/tests/unit/test_scoring_boundary.py backend/tests/integration/test_risk_api.py -q -ra --import-mode=importlib -o 'pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration' --ignore=backend/tests/csv_pipeline/test_actual_model.py --basetemp=.cache/t059-regression-temp -o cache_dir=.cache/t059-regression-cache
npm.cmd --prefix web run test -- --run
npm.cmd --prefix web run build
uv lock --check --offline
.cache/t056-venv/Scripts/python.exe -m ruff check backend/src/fraudlens/csv_pipeline backend/src/fraudlens/main.py backend/tests/csv_pipeline infra/csv-pipeline
node web/node_modules/typescript/bin/tsc --noEmit --strict --target ES2022 --module ESNext --moduleResolution Bundler --types node --typeRoots web/node_modules/@types --skipLibCheck evals/csv_pipeline/browser.ts
.cache/t056-venv/Scripts/python.exe infra/csv-pipeline/audit.py
git diff --check
```

Results: **457 backend passed in 166.14s**, no skips in the selected fixture
lane; **353 web passed / 24 files**. Production build/typecheck passed (existing
Three.js chunk-size advisory remains). Ruff and strict browser-harness
TypeScript passed. Offline uv lock check resolved 56 packages successfully;
all four project/lock digests below match the review baseline. Privacy audit and
diff whitespace checks passed. The audit was repeated after staging new files.

No dependencies, lockfiles, database schema, private data or model artifacts
changed. Hashes remain:

| File | SHA-256 |
|---|---|
| pyproject.toml | `771299201c21cc1b8d04df5233d6a9e128d957e1a8622757fb34e0699e8c6cb8` |
| uv.lock | `d3673491e9c1b0e5080f121486f8379b95426215ce7a52a1e4127c6768a928e1` |
| web/package.json | `dc23d1dcaa2e1b6b73992a3951b1600ffee0a600fe0f251616eb6503cf4fd209` |
| web/package-lock.json | `f385bd7caffd10d7d188d262d34191d2e3eb811dfaf63e957bac20e90bf0540a` |

## Remaining work and honest handoff

T059 and T070 close F01 and F12 only. T060-T069 remain open: restricted
calibration/evaluation and delayed-label executors; original artifact/native
parity; actual score/lineage/release positives; owner-approved independent
datasets/authorization and one actual calibration evaluation; full stable/shift
browser/resource observations; real second contributor and hosted/trusted CI.
T042/T044/T049 and other original gated tasks are not marked complete.

Real browser/Compose/image/recovery/rollback checks were not rerun for this
aggregate-contract change; previous receipts describe previous source/image
versions. No refreshed image or delivery claim is made. The required actual
model module was deliberately excluded from the standard fixture lane, not
reported as skipped/passed. No original model, real labels, reused validation
or consumed T230 evaluation was opened. No production volume, migration,
activation, remote publish, workflow dispatch or push occurred. All new database
state was temporary/invented. Human review remains pending.

Next step: implement T060's restricted executor with invented RED/GREEN
authorization/hash/isolation/recovery cases before any actual label execution.
