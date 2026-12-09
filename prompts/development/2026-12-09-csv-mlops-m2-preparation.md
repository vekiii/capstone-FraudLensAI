# Feature 008 Phase 4 implementation request

Date: 2026-12-09

Continue implementation of Phase 4, US2, tasks T018 and T019 only.

- T018: Write independent intended-RED golden temporal/coverage tests in `backend/tests/csv_pipeline/test_preparation.py`. Cover C6 inclusive coverage bounds; scoring eligibility (`continuous=true`, `rejected_count=0`, `accepted_count>0`); warm-up ending at first accepted instant plus 24 hours; equal-time exclusion; inclusive 24-hour lower edge; bank/currency isolation; unsorted sorting; rejection history; and no future leakage (FR-005, SC-002).
- T019: Implement CSV-to-kernel preparation mapping, stable sort, coverage gate and feature-stage publication in `backend/src/fraudlens/csv_pipeline/preparation.py`, calling the existing normative kernel. Require exactly `FEATURE_ORDER`'s 11 features (8 history, 3 current), exact decimal sums serialized as text, nonnegative integer counts, finite nonnegative current log1p, nonempty categories excluding the reserved token, and no label. Do not change the kernel or version (FR-003/005/008).

Phase 4 preparation tasks T018-T020 do not require a model. Do not access actual calibration/evaluation data. Preserve existing work and branch. Do not implement T020 or later work.
