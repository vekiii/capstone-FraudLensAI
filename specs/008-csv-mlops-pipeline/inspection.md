# Main inspection and readiness receipt

2026-12-07. Read-only inspection preceded planning. No application/module was executed, artifact deserialized, dataset processed, label values read, dependency installed or migration run.

## Branch and configuration

- Actual Git branch: `feature/csv-mlops-pipeline`, created directly from local `main` at `156e25b524f035522c228d64ce824065c3890939`. Local main was 34 commits behind locally recorded `origin/main` (`bee6ff9`); no fetch/update/merge occurred. Those upstream differences are outside this planning baseline and must be reviewed before a later integration decision.
- Existing platform branch stayed at `36ddc24`; its separate worktree was not switched, modified or imported. Existing untracked ZIPs/directories were preserved.
- Spec Kit 1.4.0; `.specify/init-options.json` uses sequential **feature directories** independent of branch names. `008` avoids known `006` evaluation and `007` platform identities. Requested Git branch name is retained. Scripts report a logical numbered feature name; that is not the actual Git branch.
- No `.specify/extensions.yml`: no before/after hooks. Explicit `SPECIFY_FEATURE_DIRECTORY=specs/008-csv-mlops-pipeline` selects this work. `SPECIFY_FEATURE_NO_PERSIST=1` preserves the shared existing `.specify/feature.json` selection and avoids editing shared tooling.
- PowerShell initially refused local scripts under its execution policy; rerunning with process-only `-NoProfile -ExecutionPolicy Bypass -File` worked. No persistent machine policy changed. Git branch creation required the available sandbox escalation and succeeded.

## Existing application and reuse boundaries

| Inspected source | Observed behavior | Planning consequence |
|---|---|---|
| `backend/src/fraudlens/main.py`, `settings.py` | FastAPI app factory; fixture default, explicit model mode; cases, bridge, investigation, EDA, simulation routes | Add opt-in CSV router/service; keep default and old response schemas |
| `web/package.json`, `web/src/AppRoutes.tsx`, `pages/Data.tsx` | Current main serves React 18/TypeScript/Vite; Node 24; Data and EDA pages already exist | Extend `/data`; reuse routing and components; do not build another frontend in `frontend/` |
| `data/source.py`, `data/validation.py` | IBM-specific exact positional header with two `Account` columns; validator requires `is_laundering` | Do not call the label-bearing research parser/validator or invent dummy labels for browser upload |
| `data/features.py` | `hi-small-temporal-v1`; 8 history and 3 current features; bank-qualified identities; strict prior 24h, inclusive lower edge; equal-time peers excluded; warm-up | Reuse normative kernel behind new label-free validation and coverage boundary |
| `training/boundaries.py` | Frozen vocabulary mapping, unknown bucket, Decimal-to-float only at matrix boundary; 32-column selected matrix | Reuse transform/matrix; never invoke `prepare_training_views` or fit vocabularies |
| `scoring/model_scorer.py` | Trusted selected artifact and manifest; `ModelScorer.score` accepts IBM snapshot namespace only; `FeatureStore` hashes fixed train/validation/test snapshots | New identities cannot call the old score method directly. Extract a shared verified vector predictor without weakening old namespace/snapshot checks |
| `scoring/artifacts.py` | Native text loader verifies independent manifest digest; Python **3.14.10**, LightGBM **4.7.0**, schema, feature/vocabulary/provenance | Preserve exact integrity/runtime requirements; no joblib/pickle load |
| `training/results.py`, Feature 2 evidence T229/T230/T252 | Read-only authorized historical aggregates; uncalibrated score; validation reused for selection/diagnosis; final test consumed | No rerun or calibration on these partitions; new protocol and new eligible labels required |
| `.gitignore`, tracked infrastructure inventory | Local generated roots ignored; no tracked Dockerfile/Compose/CI on this baseline (`infra/compose/.env.local` is machine-local) | Plan small new dedicated container/CI files; never read/copy local secrets |

## Inspected local files (availability is not approval)

| Item | Observation | Readiness |
|---|---|---|
| `data/artifacts/aml_lgbm_model.txt` | 9,281,152 bytes; measured SHA-256 `5c20d22e5e395d3b7e1f2741583f350bdac10d43afcc697ccbcd5373efcfd798` | Does not match selected artifact; not loaded |
| Selected model | Expected `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c` | Matching pair not found in inspected artifact locations |
| Selected manifest | Expected `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45` | Matching pair not found; must arrive with original model |
| `data/artifacts/aml_lgbm_preproc.joblib`, metrics JSON | Present by name/size only; joblib not opened | Not an approved substitute |
| `data/raw/HI-Small_Trans.csv` | Present, 475,664,283 bytes; no data rows opened or current digest measured | Labeled research source, exceeds upload cap; not browser input or automatically available calibration data |
| `data/processed/t219-ibm-day-60-20-20-v1/manifest.json` | Metadata read; label-free train/validation/test file names/sizes present; historical counts 1,169,261 / 482,650 / 233,070 | Does not establish new calibration independence; data contents not reread/rehash-verified |
| Local label directories | Train/validation label directory names exist | Contents not inspected; not approved or proven suitable for calibration |

Model constants also pin source `b19d39f515523373f991b689c07e11e7b0b95c17a2c27a87d91584ae16c5b040`, protocol `7fd4e7349b2ef4921166d008f5c3b7e147c21a6554eae5160f33948d323bac32` and feature manifest `63873b79a1ff875c5702a62c40c7a9cb3faef6bb7e0bb658739abac35274c05f`. These are historical base-model provenance, not a claim that a new upload has the same source hash.

No universal absence claim is made about other machines, transfer archives or inaccessible caches. Resolving a blocker means obtaining original approved bytes and provenance, not changing expected hashes to match an available file.
