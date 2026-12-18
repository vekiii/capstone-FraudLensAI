# Feature 008 T022 and T023 implementation request

Date: 2026-12-09

Write intended-RED verified-vector, old IBM namespace and new CSV namespace tests in `backend/tests/csv_pipeline/test_inference.py`. Reject matrix/order/runtime/hash/nonfinite violations and enforce C5: finite raw/calibrated scores in `[0,1]`; calibrated score null iff calibration status is unavailable; warm-up/incomplete rows produce no Prediction; raw threshold exactly `0.2489517623052024` (FR-006/007).

Extract authenticated shared vector prediction in `backend/src/fraudlens/scoring/vector_predictor.py`, adapt `scoring/model_scorer.py` while retaining the old IBM ID/snapshot checks, and add `csv_pipeline/inference.py`. Pass T022 and existing scoring regressions, reuse the frozen transform/matrix, and never invoke training or label readers. Preserve unresolved original-model and manifest blockers; do not substitute local artifacts or access labels.
