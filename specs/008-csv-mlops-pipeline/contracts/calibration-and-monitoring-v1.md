# Calibration, evaluation and monitoring contract v1

## Frozen detector and independent data

Calibration is a supervised mapping fit, not detector training. No detector `.fit`, refit vocabulary, hyperparameter search or threshold retuning. Read verified raw scores and join binary labels inside the restricted offline evaluation module only. Uploaded operational CSV rejects labels. Restricted label schema is exactly event_id,label; label integer0/1; IDs unique and must match all eligible prediction IDs one-to-one. Label rows never enter features, inference, public row resources, retrieval, logs or aggregate report membership lists.

Protocol includes base model/manifest/feature/environment hashes; input and label hashes; permissions/provenance; disjoint identity set digests and explicit overlap check against model fitting/selection IDs; chronological cutoffs; coverage; minimum support; algorithm parameters; metric definitions; bins; activation rule; one evaluation authorization reference. Fit interval ends strictly before eval begins. Source-owner exclusion manifest must prove no base fitting/selection overlap; time-only assertions are insufficient when provenance cannot establish exclusion. Existing T230 consumed test and reused validation are permanently excluded here. Partitions may share legitimately earlier label-free history, but never fit/eval target IDs or labels. Freeze exact prediction hashes before evaluating. One report per protocol/evaluation authorization; retries may recover the same immutable attempt, never tune or search on results.

Minimum fit and eval support independently: >=1000 eligible target rows, >=20 positives, >=20 negatives, natural class prevalence with no balancing/resampling. Missing/ineligible data blocks actual fitting/evaluation; fixture results remain software checks. Lower thresholds require a new approved protocol before any data execution.

## Fixed algorithm and report

Storage implementation of this v1 contract is `FrozenEvaluationReportV1` in
`csv_pipeline/evaluation_report.py`. New calibration publication requires the
complete aggregate shape (counts, both metric sets and ten bins, candidate,
unchanged base hashes and explicit activation rule); a bare eligibility flag is
insufficient. Base hash receipts have required `model` and optional `manifest`,
`feature`, `environment` SHA-256 fields. Unknown fields at every nesting level,
row membership, labels, paths and free-text reasons are rejected. The public API
omits base hashes and authorization references. Existing stored reports are not
rewritten. These structural checks do not establish data independence or a
verified fit; the restricted operator executor and actual data gates remain
required separately.

Mapping `x=logit(clip(raw,1e-12,1-1e-12))`, `p=sigmoid(a*x+b)`. Fit existing sklearn LogisticRegression with C=1e6, lbfgs, max_iter1000, tol1e-8, class_weight=None, fit_intercept=True, random_state42. Only fit partition supplies x/y. Finite a,b and a>0, successful convergence, unchanged base hashes and matching environment are mandatory. Store coefficient/epsilon/config JSON with independent manifest digest; no executable pickle/joblib. Stable sigmoid evaluation avoids exponential overflow.

Compute raw and calibrated Brier (mean squared error), log loss (probabilities clipped using same epsilon), AP, ROC AUC, precision/recall/F1 and confusion counts. Raw review threshold remains `0.2489517623052024`; calibrated classification metrics use the SAME raw-selected decisions, explicitly labeled policy-preserving, not calibrated p>=0.5. Also store prevalence, eligible/excluded counts, positive/negative counts, threshold/method and partition/time coverage. Undefined metric is null plus reason; never substitute zero.

Reliability uses 10 fixed equal-width bins [0,.1),...,[.9,1], with count, mean predicted score and observed positive fraction. Empty bins have count0 and null means. No sole Brier-based claim of good calibration; show reliability and limitations. Report supports comparison, not guaranteed improvement or production accuracy.

Candidate activation eligibility: all integrity/isolation checks pass, a>0 and convergence; evaluation Brier and log loss each <= corresponding raw metric +1e-12. Candidate failing this rule is retained as rejected; no method/parameter search follows from that evaluation. Passing permits explicit operator acceptance into a NEW CSV release, not automatic promotion. Calibrated probability remains an estimate for the stated synthetic population; raw ranking/review decisions persist. Failed/missing calibration leaves raw inference functional.

## Drift and operational monitoring

Reference is an explicit immutable approved completed clean preparation (data-only) or prediction run (score monitoring); record schema/cleaning/feature/model/calibration versions and lineage. Raw data comparisons require matching schema/cleaning/feature version. Score comparisons also require model/calibration identity. Reference and target each need >=1000 eligible records; otherwise unavailable `insufficient_sample`. Missing baseline => `reference_missing`; incompatible => `version_mismatch`. Never silently select the latest batch as reference.

Numeric fields: all nine numeric features; derive decile edges from reference using fixed linear quantiles, deduplicate edges, append -infinity/+infinity tail coverage. Save edges as explicit symbolic infinity tokens in JSON (not nonfinite numbers). Constant reference uses three bins (<value, =value, >value). Score bins fixed [0,.1),...,[.9,1]. Categorical currency/format use frozen vocabulary plus unknown; absent reference category bins remain present. Count missing/unknown/rejection rates separately. Do not pool cross-currency money amounts; sums remain currency-scoped features with the stated limitation that population currency mix influences their distribution.

Compare normalized histograms with base-2 Jensen-Shannon distance `sqrt((KL2(P||M)+KL2(Q||M))/2)`, M=(P+Q)/2; zero terms contribute0, no smoothing. Per-field warning if distance>0.1; batch warning if any field warns. Unknown/missing/rejection rate warning if target-reference>0.05 absolute. Thresholds frozen as `drift-policy-v1`; heuristic learning indicators, not significance tests. Controlled identical distributions yield distance0; disjoint histograms yield1. No automatic retraining, model switch or analyst decision.

Monitoring UI includes version, sample counts, bins/distance/rates, warning reasons, quality trends, queue depth, failed/retried jobs and stage durations. Logs contain only safe job/stage/code/version/duration/attempt fields. Never account IDs, event IDs as metric dimensions, raw CSV cells, labels, secrets or full filesystem paths.

Delayed-label performance uses the same restricted authorization/hash/join/isolation evaluation boundary and aggregate metrics; it cannot fit a calibrator or activate a release. Without eligible labels show `performance_unavailable`, not invented accuracy or zero quality metrics. Ground truth must come from an authorized source, never inferred from a human's review decision or model output.
