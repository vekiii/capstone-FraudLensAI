# Research decisions

2026-12-07. Repository evidence: [inspection](inspection.md). Sources below were read during planning; no packages were installed. Exact implementation APIs must stay compatible with the committed lock.

| Decision | Rationale | Alternatives considered |
|---|---|---|
| Existing FastAPI + React/TypeScript/Vite | Already serves the actual application; one additive feature package and Data page | Separate frontend/service adds no first-slice value |
| Standard-library `csv`, `Decimal`, `datetime`, Pydantic | Fixed small schema and upload limits; avoid materializing arbitrary tables; use explicit dialect and strict row rules. Python documents reader/dialect and field limits: [CSV 3.14](https://docs.python.org/3.14/library/csv.html) | pandas/Polars not required for <=100k rows; Pandera adds dataframe dependency; Great Expectations adds a validation framework beyond these finite rules |
| Separate SQLite DB + content-addressed local files | No extra server; existing app already uses SQLite, but investigation DB remains independent. [SQLite 3.14 docs](https://docs.python.org/3.14/library/sqlite3.html) describe embedded storage. One leased worker bounds writer contention | PostgreSQL/MinIO add service setup and cross-system consistency work. Reconsider for measured shared-writer/storage needs |
| One explicit Python worker process | Durable SQLite jobs and lease/retry; simple ordered stages; API does not hold request for inference | FastAPI background tasks alone lose work on restart; Celery/Redis/Airflow unnecessary for a finite local DAG |
| Existing temporal kernel + frozen matrix transform + native LightGBM | Reuse verified math; additive shared vector predictor leaves IBM identity checks intact | Passing forged IBM IDs or dummy labels silently changes contracts; copying the platform branch violates this request |
| JSON manifests and local release registry | One immutable detector plus calibrator versions; SHA-256, code/lock digests and explicit activation suffice | [MLflow Registry](https://mlflow.org/docs/latest/ml/model-registry/) provides lineage/version management; useful for multiple models/operators later, not needed as a server/dependency now. DVC adds remote/data-version workflow not needed for bounded local blobs |
| Fixed sigmoid-on-logit score calibration | Fit two mapping coefficients with existing sklearn LogisticRegression; never refit detector or vocabulary. Serialize coefficients as bounded JSON, not pickle | FrozenEstimator/CalibratedClassifierCV is supported for fitted estimators, but wrapping the native booster would add classifier plumbing. Isotonic is more flexible and higher variance; defer model/method search |
| Simple saved distributions and Jensen-Shannon distance | Explainable batch drift with fixed bins; implement formula using existing numeric primitives and test against independent examples | Evidently/Prometheus/Grafana services add dependencies/UI duplication. PSI can be sensitive to arbitrary bins and smoothing; no need for two drift measures |
| pytest/httpx, Vitest, existing browser method, Docker, GitHub Actions | Fits current testing stack; bounded fixtures in standard CI, real artifact release lane separate | No dependency/image versions guessed or installed during planning; implementation locks actual supported build inputs |

## Calibration feasibility

[scikit-learn calibration documentation](https://scikit-learn.org/stable/modules/calibration.html) requires fitted-model calibration data to be disjoint from classifier-fitting data, describes sigmoid assumptions and cautions about imbalance. Brier/log loss reflect more than calibration; reliability bins and independent evaluation are also required. A sigmoid may not improve this model and will not be presented as guaranteed improvement.

Use a predeclared scalar mapping `sigmoid(a * logit(clip(raw_score, 1e-12, 1-1e-12)) + b)` with [LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html), `C=1e6`, solver `lbfgs`, `max_iter=1000`, `tol=1e-8`, no class weighting/resampling, intercept enabled, random_state 42. This is supervised calibrator fitting, explicitly allowed by the requested calibration scope; the detector is never trained. Nonconvergence, nonfinite coefficients or `a <= 0` rejects the candidate. No fit/search/retry using evaluation feedback.

The exact same transform applies during evaluation and inference. Preserve raw decisions at threshold `0.2489517623052024`; calibration is a separate displayed probability estimate for the synthetic target. It does not introduce a new alert threshold or a calibrated guilt claim.

Require new approved chronological fit and evaluation partitions with natural prevalence; each has >=1,000 eligible rows, >=20 positive and >=20 negative labels. These are minimum eligibility checks, not a statistical power guarantee. The original validation was reused and test consumed, so neither is eligible. Author-created labels can test code but cannot supply independent effectiveness evidence.

## Drift definition

[SciPy's definition](https://docs.scipy.org/doc/scipy/reference/generated/scipy.spatial.distance.jensenshannon.html) distinguishes Jensen-Shannon **distance** (square root) from divergence. Use base-2 distance in [0,1], with zero-probability terms contributing zero. A fixed threshold is a learning heuristic, not significance or model failure evidence. No unlabeled metric proves accuracy deterioration.

## Resolved design decisions versus external blockers

All design choices are resolved here. Missing model bytes and independent calibration datasets are concrete execution blockers, described with resolution criteria in [blockers](blockers.md); they do not prevent US1 or contract/feature tests. No external infrastructure scope approval is needed to plan this minimal local stack. Implementation is not authorized in this turn.
