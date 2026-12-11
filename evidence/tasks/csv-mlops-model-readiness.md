# Feature 008 model readiness receipt (T021)

## Current follow-up - 2026-12-11

T021/T028/T062 **passed locally** with the supplied original model and matching
manifest. Both independent pins match unchanged constants; supported native
runtime and required exact-matrix/score parity passed. See the
[transfer receipt](original-lightgbm-transfer-2026-12-11.md) and
[actual browser/recovery receipt](csv-remaining-implementation-2026-12-11.md).
Original-artifact container/trusted-runner execution remains unverified; new
independent calibration data is absent. The December 9 receipt below is retained
as a historical record, not the current availability claim.

## Historical receipt - 2026-12-09

Date: 2026-12-09 (Europe/Budapest)  
Branch: `feature/csv-mlops-pipeline`  
Status: **T021 open; B1 unresolved; B3 partially verified locally only**.

## Independent pins and artifact availability

The application pins the selected artifact as `selected-unweighted-lightgbm` in `backend/src/fraudlens/scoring/model_scorer.py`:

- Expected native model SHA-256: `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`.
- Expected manifest SHA-256: `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45`.
- Required manifest source/protocol/feature pins are also enforced by that verifier; the feature manifest pin is `63873b79a1ff875c5702a62c40c7a9cb3faef6bb7e0bb658739abac35274c05f`.

Checked expected selected bundle locations using existence checks and filenames only:

- Runtime-configured root: `data/eval/ibm-day-lightgbm-unweighted-freeze-001/artifacts/selected-unweighted-lightgbm/` — absent; `model.txt` and `manifest.json` absent.
- Conventional local root: `data/artifacts/selected-unweighted-lightgbm/` — absent; `model.txt` and `manifest.json` absent.
- No original custodian receipt, provenance record or matching bundle was available in this checkout.

An alternate file `data/artifacts/aml_lgbm_model.txt` exists (9,281,152 bytes). Prior read-only Feature 008 inspection measured SHA-256 `5c20d22e5e395d3b7e1f2741583f350bdac10d43afcc697ccbcd5373efcfd798`, which differs from the selected model pin. This task did not open or load it. The adjacent `aml_lgbm_preproc.joblib` was not opened or loaded and is not a substitute. No labels or evaluation data were accessed.

## Runtime verification

The verifier pins Python `3.14.10` and LightGBM `4.7.0` in `backend/src/fraudlens/scoring/artifacts.py`. Read-only local check:

```powershell
.\.venv\Scripts\python.exe -c "import sys; from importlib.metadata import version; print('python='+sys.version.split()[0]); print('lightgbm='+version('lightgbm'))"
# python=3.14.10; lightgbm=4.7.0
```

The local interpreter and installed package metadata match those two pins. The loader/verifier was not used with an artifact. `infra/csv-pipeline/Dockerfile` and `infra/csv-pipeline/compose.yaml` are absent, so container base image/runtime digests and target execution are unverified. No direct-vs-batch original-artifact check ran.

## Resolution and task disposition

**B1 remains unresolved.** The artifact custodian must provide the original selected native text model, matching manifest and provenance/receipt. Verify both file hashes against the independent pins and the manifest's source/protocol/feature/runtime/vocabulary/matrix declarations, then execute the existing required positive original-artifact verification. Do not update expected hashes to fit the available alternate model.

**B3 remains partially open.** Local Python and LightGBM versions match. Verify pinned container/runtime images and real artifact execution when the T052 container work and original artifact are available. T022/T023 now implement and fixture-test the CSV vector inference boundary; **B4 remains open for original-model score parity**. T021 remains unchecked; T028 and actual inference remain open. Calibration labels were not read.

Related T020 implementation and test evidence: [M2 persistence evidence](csv-mlops-m2-preparation-persistence.md).
