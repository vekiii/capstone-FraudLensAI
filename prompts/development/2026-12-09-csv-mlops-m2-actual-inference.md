# T028/T029 implementation request

Continue Feature 008 Phase 4 with T028 and T029. Add and execute the required
actual-artifact direct-vs-batch feature/matrix/native-score check in
`backend/tests/csv_pipeline/test_actual_model.py`. Require the original pinned
model and manifest plus pinned runtime, exact matrix equality, and absolute score
difference <= 1e-12. Missing artifacts must fail this explicit lane, never skip.
Keep fixture CI separate; do not evaluate effectiveness or access labels. Verify
browser preparation/raw-score/blocked flows and existing IBM scoring/feature
regressions. Record measured parity or the blocker in the M2 inference evidence,
update `next_work.md`, keep actual inference open until T021/T028 pass, and commit
the work when complete.
