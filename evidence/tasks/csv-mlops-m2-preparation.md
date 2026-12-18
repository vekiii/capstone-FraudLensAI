# Feature 008 M2 preparation evidence (T018-T019)

Date: 2026-12-09 (Europe/Budapest)  
Branch: `feature/csv-mlops-pipeline`  
Scope: T018 golden temporal/coverage tests and T019 in-memory preparation/feature-stage result. T020 and later tasks were not started.

## Scope and inputs

- Re-read `next_work.md`, root `AGENTS.md`, the Feature 008 specification, plan, data model, CSV/quality contract, task list, constitution and original product context.
- Existing authoritative kernel is `fraudlens.data.features`, version `hi-small-temporal-v1`, with `FEATURE_ORDER` made from 8 history and 3 current features. Its strict-prior semantics, category mapping, decimal arithmetic and version were not changed.
- Mapped CSV `event_id`/`record_number` and transaction fields into the kernel's `transaction_id`/`source_row_number` vocabulary. No model or label input exists in this path.
- B1-B4 remain open. No model artifacts, calibration labels or evaluation data were read. No dependency, migration, route, worker, UI, commit or push was added.

## T018 RED and golden coverage

Initial intended-RED command:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline/test_preparation.py -q -p no:cacheprovider
```

Observed RED: collection failed with `ModuleNotFoundError: No module named 'fraudlens.csv_pipeline.preparation'`, the missing implementation under test.

The new golden tests check inclusive UTC coverage bounds and rejection when either accepted endpoint lies outside; warm-up through the first accepted instant plus 24 hours; strict exclusion of equal-time peers; inclusion at exactly the 24-hour lower edge; bank-qualified account isolation and currency-qualified sums; stable timestamp/source-row ordering on unsorted input; preservation of rejection rows and scoring block when rejection exists; incomplete/empty gates; exact 11-feature order and scalar types; and absence of label fields.

During the first GREEN run, one hand-authored expected receiver count was wrong because the prior event shared that receiver. The observed count matched the frozen kernel's semantics; the independent golden expectation was corrected to 1. This was a test oracle correction, not a production behavior change.

## T019 implementation and checks

`preparation.py` validates explicit-offset coverage instants, inclusive accepted-time containment and synthetic declarations; maps canonical CSV records into the existing kernel; delegates chronological ordering and temporal arithmetic to `build_temporal_features`; validates exact feature order/types, serializes `Decimal` sums as fixed-point text, and returns immutable feature mappings with the original quality rows. It exposes warm-up and scoring eligibility separately. A canonical JSON feature-stage digest is generated from the source digest, quality ledger, coverage, counts, version and ordered feature rows; database publication remains T020.

GREEN and regression commands/results:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline/test_preparation.py backend/tests/unit/test_temporal_features.py -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-preparation-final
# 34 passed in 1.07s

.\.venv\Scripts\python.exe -m pytest backend/tests/csv_pipeline -q -p no:cacheprovider --basetemp data/processed/.pytest-csv-pipeline-m2
# 140 passed in 33.85s

.\.venv\Scripts\ruff.exe check backend/src/fraudlens/csv_pipeline/preparation.py backend/tests/csv_pipeline/test_preparation.py
# All checks passed (ruff 0.17.4)

git diff --check
# passed
```

Runtime: Python 3.14.10; uv 0.13.8. One attempted pytest run using the machine default temp directory failed during setup with Windows access denied while scanning the user's pytest temp root; rerunning with the repository's ignored `data/processed/` basetemp succeeded. No application test failures remain in the scoped suite.

## Acceptance and limits

- T018/FR-005: exercised coverage, warm-up, leakage/order, isolation, rejection and empty/incomplete behavior with independent expected values.
- T019/FR-003/005/008: uses the frozen kernel/version; preserves quality row history; publishes an immutable in-memory stage result and digest; features have the specified 8+3 order and scalar rules.
- SC-002 actual model score parity is not applicable to T018-T019 and remains unverified; no original-model score was generated. Feature-stage persistence and HTTP/UI integration belong to T020.
- No human review or second-contributor reproduction is claimed. T016 browser reload/resource checks remain open. B1-B4 remain open.

## Task status

T018 and T019 are complete for the scoped software behavior and tests. T020 remains open; M2 is not complete. Next: write T020 persistence/API/worker tests first, then implement its V002-backed durable preparation publication and frontend exposure without changing the Feature 2 kernel.
