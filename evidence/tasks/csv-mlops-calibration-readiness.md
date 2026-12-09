# US4 calibration readiness and frozen protocol boundary

Date: 2026-12-09. Scope: T037 readiness record and T038 model-free acceptance
tests. No original labels, predictions, model artifacts, or calibration/evaluation
datasets were opened. No fitting, metrics, evaluation, or release activation was
performed.

## B2 status: unresolved

The inspected feature blocker record identifies B2 as unresolved: no approved,
independent calibration fit/evaluation pair has been established. Existing
validation was reused for model selection/diagnosis and the final test partition
was consumed; both are permanently ineligible. An original approved model and
manifest receipt is also still missing (B1), so no approved frozen-model raw
prediction set is available for calibration.

To resolve B2, the data/model owner must provide, for each new chronological
fit/evaluation partition:

- Exact source/dataset and label-manifest SHA-256 values, dataset revision,
  label meaning, synthetic-data provenance, licence/permission and custodian.
- Explicit UTC coverage and immutable fit/evaluation cutoffs, with
  `fit_end_utc < eval_start_utc`.
- The owner-supplied base fitting/selection exclusion manifest and evidence
  that both target-ID sets are disjoint from that manifest and each other;
  time separation by itself does not establish this.
- Label-free raw prediction identities/hashes produced by the approved base
  release, frozen before any labels are joined.
- At least 1,000 eligible rows in each partition and, independently in each,
  at least 20 positive and 20 negative labels at natural prevalence.
- Written permission for the named fit and single evaluation, plus one
  evaluation authorization reference. No retry may create a second look or
  permit tuning against evaluation results.

Until those items exist, `authorization_status` is **not granted** and the
authorization reference is **absent**. This record does not grant permission,
and no restricted label path should be configured or read. The T037 task remains
open for owner evidence, authorization, and a dataset-specific immutable
protocol receipt.

## Frozen v1 method and decision rules

These implementation parameters are copied from the approved
`calibration-and-monitoring-v1` contract. They constrain future software and do
not certify dataset readiness or authorize execution.

| Area | Frozen rule |
|---|---|
| Mapping | `x = logit(clip(raw_score, 1e-12, 1 - 1e-12))`; `p = sigmoid(a*x + b)`; epsilon is exactly `1e-12`. |
| Estimator | Existing scikit-learn `LogisticRegression`: `C=1e6`, `solver="lbfgs"`, `max_iter=1000`, `tol=1e-8`, `class_weight=None`, `fit_intercept=True`, `random_state=42`; only fit rows may call fit. No detector fit, resampling, class weighting, search, vocabulary fit, threshold change, or evaluation fit. |
| Fit eligibility | At least 1,000 eligible fit targets; at least 20 positive and 20 negative labels; natural prevalence; IDs disjoint from evaluation and base fitting/selection IDs. |
| Evaluation eligibility | At least 1,000 eligible evaluation targets; at least 20 positive and 20 negative labels; natural prevalence; IDs disjoint from fit and base fitting/selection IDs; strictly later than fit. |
| Join | Restricted schema exactly `event_id,label`; ASCII event IDs unique; labels are integer 0/1 (booleans are not integers for this contract); exact one-to-one match to the frozen eligible prediction IDs. Missing, extra, duplicate, invalid, or ineligible rows reject the join. |
| Exclusions | Existing reused validation and consumed final-test IDs are always excluded. No human review decision or model output may be treated as a label. |
| Metrics | Raw and calibrated Brier, log loss, 10-bin reliability, AP, ROC AUC, precision, recall, F1, confusion counts, prevalence, eligible/excluded and class counts. Undefined values are null with reasons, never zero substitutes. |
| Reliability bins | Ten fixed equal-width bins `[0,.1), ...,[.9,1]`; the final bin includes 1. Empty bins have count 0 and null predicted/observed means. |
| Decisions | Preserve raw threshold `0.2489517623052024` and raw review decisions. Calibrated classification metrics use those same decisions; no calibrated-0.5 decision. Candidate is eligible only if all integrity/isolation/convergence checks pass, finite `a > 0`, and evaluation Brier and log loss are each no greater than raw plus `1e-12`. |
| Activation | A passing candidate may be explicitly accepted by an operator into a new immutable CSV release. No automatic promotion or base-model mutation. A failed candidate remains rejected; no parameter/method search follows evaluation. No promised improvement. |
| Authorization | Dataset-specific protocol must bind all source/model/feature/environment/prediction/label/exclusion digests, permissions/provenance, cutoffs, method, metrics, bins and acceptance rule. It must reference one written evaluation authorization before labels are accessed. Current status: not granted. |

Operational CSV remains label-free. Restricted labels may be read only by the
future isolated offline calibration/evaluation boundary and must never appear in
features, prediction inputs, public row/API responses, logs, retrieval, or public
report membership IDs. T038's fixtures contain invented labels only.

## T038 intended-RED baseline

`backend/tests/csv_pipeline/test_calibration_protocol.py` is intended to define
the future protocol validation surface: closed frozen protocol inputs,
disjointness from fit/eval/base-selection IDs, strict one-to-one label joins,
consumed-holdout rejection, low-support rejection, and the operational
label-isolation boundary. Calibration-protocol production code is not present
yet; the protocol-specific tests should fail explicitly at the missing module
boundary. Existing ingestion/preparation tests already verify that operational
uploads reject a label column and prepared feature maps contain no label field.

## Task status

- T037: open. B2, owner provenance/permission evidence, actual dataset
  manifests, and authorization are missing. Method-level parameters are
  recorded above; the dataset-specific protocol cannot be frozen yet.
- T038: complete as an intended-RED test-writing task. The protocol-specific
  failures and passing isolation checks are recorded below. No production
  behavior is added in this phase.
- Actual fit/evaluation/activation: not run and not authorized.

**Next step:** obtain the owner-approved dataset/provenance/exclusion manifests,
the approved model/manifest and frozen raw prediction receipts, and explicit
one-time evaluation authorization; only then freeze a dataset-bound protocol
before any label access.

## T038 execution record

Environment: uv 0.13.8, Python 3.14.10. Commands and outcomes:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t038-red backend/tests/csv_pipeline/test_calibration_protocol.py -q --tb=short
# 17 failed, 2 passed. All 17 failures report the explicit missing
# functionality message for absent calibration_protocol behavior; collection
# and fixture setup succeeded. Both operational isolation/API cases passed.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t038-regression backend/tests/csv_pipeline/test_quality.py backend/tests/csv_pipeline/test_preparation.py -q
# 37 passed
uv run --locked ruff check backend/tests/csv_pipeline/test_calibration_protocol.py
# All checks passed
```

The RED is isolated to not-yet-implemented protocol behavior. The existing
operational CSV label rejection, non-echo behavior, and no-label feature/public
row API boundary pass on invented fixtures. No test read actual labels or real
model/data artifacts. T038 is complete as a test-writing task; T037 remains
open for B2 evidence, a dataset-specific protocol receipt, and written
authorization.
