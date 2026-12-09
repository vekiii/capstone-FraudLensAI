# T024/T025 implementation request

Date: 2026-12-09
Branch: `feature/csv-mlops-pipeline`

Implement T024 verified raw-model registration and release selection, then T025 prediction-run snapshots, immutable prediction persistence, worker scoring, and request/read endpoints. Keep trusted hashes outside artifact bundles, preserve release and prediction immutability, enforce C5 and the frozen raw threshold, and do not expose a browser model path or mutate `APP_MODE`.

The approved selected-model artifact and matching manifest are unavailable. Keep production model scoring blocked until those receipts arrive. Use synthetic parser/predictor doubles for plumbing tests only; do not access labels/calibration/evaluation data or load the mismatching local model. Preserve unrelated user work, run focused and regression checks, document blockers, update `next_work.md`, and commit locally on the feature branch without pushing.
