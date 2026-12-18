# Feature 008 Phase 7 review — 2026-12-09

## Scope and conclusion

Request: [original review prompt](../../prompts/development/2026-12-09-csv-mlops-phase7-review.md).
Reviewed the current handoff, FR-012/013/014/015 and SC-005/007, the frozen
calibration/monitoring and HTTP contracts, plan/task dependencies, monitoring
math/storage, immutable requests, worker supervision, routes/logging, CLI,
frontend decoding/polling/Data integration and M5 evidence. Git was clean at
start on `feature/csv-mlops-pipeline`; no nested backend/web AGENTS were found.

**Phase 7 is not fully complete.** The label-free drift path works; missing
authorization is safely blocked. A safe unavailable command is not the full
delayed-performance executor. T049 is reopened as partial to represent that
missing implementation; T050 stays open for real-browser verification.

| Task | Review disposition |
|---|---|
| T045 | Complete: intended-RED monitoring tests exist; golden bin/distance/rate/sample/version cases are exercised by regression. |
| T046 | Complete for software: explicit immutable references/reports, stored policy/version/semantic digests, frozen bins and base-2 distances; original score-source positives remain artifact-gated. |
| T047 | Implemented; fixed the repeated-request missing-reference defect below. Scoped worker processes, deadlines, heartbeat fencing, queue bounds, atomic publication and closed safe operational projections/logs remain covered. |
| T048 | Complete: original 13 acceptance tests plus subsequent regression cases; new review cases strengthen aggregate integrity and unavailable/recovery behavior. |
| T049 | **Partial:** Data UI, closed decoders, polling, operations and reference CLI work. `performance` always returns unavailable before reads; authorized delayed-label execution/persistence is not implemented. Requires frozen B2 authorization and a test-first restricted executor; no fitting/promotion permitted. |
| T050 | **Partial:** isolated API/process drift/recovery and actual-response decoding are measured. Real browser reference/shift and worker-stop/restart observations remain unrun. No interactive browser/node_repl tool is available. |

No actual labels or model bundles were opened. T021/T028/T029/T035/T037/B2/
T042/T044 and human/peer checks remain as previously recorded. This review
does not claim predictive effectiveness or actual score monitoring.

## Reproduced defects and fixes

1. **Repeated monitoring request changed meaning after reference registration.**
   The same key/source/reference returned 409 when a missing reference appeared,
   because its fingerprint was recomputed from the newer reference resolution.
   The transaction now finds a repeated request first, verifies the same explicit
   immutable source/reference identities and returns the original job/status.
   New requests still freeze digests/config/versions and enforce bounds. Changed
   explicit inputs still conflict. Tests cover before/after publication and
   retain `reference_missing` for the original request; no silent refresh.
2. **Frontend accepted inconsistent aggregate records.** Reproduced accepted
   dropped histogram rows without matching missing rates, a categorical bin on
   a numeric field, duplicate/descending high-precision edges, and finite distance
   for an empty observed distribution. Decoder now checks field-specific bin
   kind, exact decimal edge ordering/deduplication, histogram/missing-rate
   reconciliation and null-distance consistency. Valid missing values and exact
   increasing high-precision edges remain accepted. Frozen backend policy,
   trusted digests, bins, thresholds and scalar limits are unchanged.
3. **Transient GET failure discarded the useful recovery action.** Added a
   read-only Refresh monitoring status button for an accepted job. It retries
   the same receipt and resumes polling without sending another POST or creating
   a job; source/reference changes still cancel obsolete work.
4. **Entirely unobserved distributions were described as stable.** An all-null
   distance report now says distribution comparison is unavailable, while
   retaining missing rates. Warnings from observable rate changes remain visible.

## RED/GREEN and regression commands

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-phase7-review-red backend/tests/csv_pipeline/test_operations.py -k idempotent_missing -q --tb=short
# Intended RED: 1 failed / 18 deselected; observed 409 instead of 202.
npm.cmd --prefix web test -- --run tests/csv-pipeline-monitoring.test.tsx --reporter=dot
# Review RED: 6 failed / original 17 passed. Five corrupt reports were accepted;
# recovery button missing. Collection/imports/normal fixtures succeeded.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-phase7-review-green backend/tests/csv_pipeline/test_operations.py -k 'idempotent_missing or idempotency_capacity or reference_missing' -q --tb=short
# GREEN: 3 passed / 16 deselected.
npm.cmd --prefix web test -- --run tests/csv-pipeline-monitoring.test.tsx -t 'entirely unobserved' --reporter=dot
# Separate intended RED: stable wording for unobserved distributions.
# 1 failed / 24 not selected by this focused command.
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-phase7-review-regression backend/tests/csv_pipeline --ignore=backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 331 passed (124.59s), including 52 monitoring and 19 operations cases.
npm.cmd --prefix web test -- --run --reporter=dot
# 350 passed across 24 files, including all 25 monitoring UI cases (12.15s).
npm.cmd --prefix web run build
# TypeScript and Vite build passed.
node evidence/tasks/csv-mlops-m5-decode-check.mjs .cache/t050-t4r6u3px
# Revised production decoders accepted earlier actual stable/shifted/operations receipts.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline backend/tests/csv_pipeline/test_operations.py
# Passed.
git diff --check
# Passed, line-ending notices only.
```

No new dependency or migration, no manual production database change. Existing
React SSR/EDA act and large Three.js chunk warnings remain nonfatal. Actual-model
test module is explicitly excluded and remains unverified, not skipped as a pass.
Versions remain Python 3.14.10, uv 0.13.8, Node 24.21.0, npm 11.19.0 and the
existing locked web packages; no environment upgrade was performed.

## Fresh controlled process recovery on the reviewed revision

```powershell
$env:PYTHONPATH='backend/src'
uv run --locked python evidence/tasks/csv-mlops-m5-recovery-check.py
# Passed; fresh isolated root .cache/t050-u3oiko6u.
node evidence/tasks/csv-mlops-m5-decode-check.mjs .cache/t050-u3oiko6u
# stable / shifted / operations: accepted by current production decoders.
git check-ignore .cache/t050-u3oiko6u/pipeline.sqlite .cache/t050-u3oiko6u/stable.json .cache/t050-u3oiko6u/blobs
# All ignored.
```

1001 source/accepted records, 0 rejections/duplicates, 1 warm-up and 1000 eligible
per batch. Identical distances all 0; amount-shift current log amount distance 1
and warning=true; other 10 distances 0. Frozen policy digest remains
`a1d2b87c2af15bacf5506bcf826fcea5b59179e8400e609b8e6b596850a8b70f`;
schema/cleaning/features remain `csv-transactions-v1` / `csv-cleaning-v1` /
`hi-small-temporal-v1`, with null model/calibration identities. After terminating
only the owned lease holder and waiting 61 real seconds, the restarted API/worker
published the shifted report on attempt 2; queue 0, retried jobs 1, lease-expiry
errors 1. Earlier stable report/digest remained exactly unchanged. Stage totals:
quality 3 attempts / 5.393010377883911s; preparation 3 / 5.718013644218445s;
monitoring 3 / 66.82100147008896s (includes expired attempt/downtime).
Performance remains unavailable/null; no label/model reads. This fresh repeat
uses TestClient and subprocesses, not a browser, and does not close T050.

## Remaining completion requirements

- T049: implement the authorized delayed-performance executor through the
  frozen hash/authorization/one-to-one-label-join/exclusion boundary and safe
  aggregate storage. Prove with invented inputs first that it cannot fit,
  tune, mutate releases or expose labels; actual execution requires B2 and
  separate authorization. Resolving artifacts/receipts alone will not create
  the currently missing executor.
- T050: execute and record the documented real browser drill and human review
  with an isolated persistent root. API/jsdom/Node checks cannot close it.
- Actual score monitoring needs independently verified approved model/prediction
  sources. The useful data-only path does not close those external gates.
