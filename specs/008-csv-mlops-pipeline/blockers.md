# Readiness blockers and resolution

Planning snapshot: 2026-12-07. The table preserves the original blockers and resolution requirements.

Current status, 2026-12-11: B1 is resolved locally by the supplied exact pinned
model/manifest pair. Original native direct/batch matrix/score parity passed, as
did real original-model browser pagination/lineage/restart/rollback. This proves
software behavior on invented inputs, not new-population effectiveness. B2 remains
unresolved: no new independent calibration partitions or complete historical
identity exclusions were supplied. T060/T061 restricted executors are implemented
and fixture-tested; actual calibration/performance remains gated. B3 has local
native verification and earlier fixture container receipts, but no new original-
model container execution (Docker daemon unavailable). T069's protected hosted
runner remains external. See [transfer receipt](../../evidence/tasks/original-lightgbm-transfer-2026-12-11.md),
[implementation receipt](../../evidence/tasks/csv-remaining-implementation-2026-12-11.md)
and [handoff](../../next_work.md). The table below is the original planning snapshot.

| ID | Blocks | Evidence | Resolution requirements | Responsible role |
|---|---|---|---|---|
| B1 | Actual inference parity and real model release | Selected model+manifest pair absent from inspected locations; available model digest mismatches | Obtain original `selected-unweighted-lightgbm` native text and manifest through authorized handoff; compare both independently pinned digests in inspection.md; verify feature/vocabulary/matrix/runtime, direct/batch parity <=1e-12. Never retrain or repin to a substitute | Feature 2 artifact custodian; contributor runs verification |
| B2 | Real calibration fitting, independent evaluation and activation | No eligible approved fit/eval dataset pair established; old validation reused and final test consumed | Supply dataset manifests, permissions, synthetic provenance, label meaning, immutable hashes, base-training/selection exclusion IDs/time ranges, continuous history and new chronological fit/eval cutoffs; each >=1000 eligible records and >=20 of each class; freeze protocol and one evaluation authorization before label use | Data/model owner supplies evidence; operator records protocol |
| B3 | Final native/container model execution claim | No runtime/build execution performed; loader requires Python 3.14.10 and LightGBM 4.7.0 | Reproduce locked ML runtime and verify pinned supported images/digests on actual target during implementation; record real checks. Do not weaken loader version checks | Implementation contributor |
| B4 | New uploaded-event model applicability claim | Existing public score method allows IBM IDs only; synthetic unseen inputs have no effectiveness evidence | Add shared verified vector boundary plus regression preserving old ID checks; golden feature/matrix and real score parity; disclose domain/category/coverage limitations. Software parity does not prove deployment accuracy | Implementation contributor, model reviewer |

At planning time, US1 and US2 feature-only work could proceed without B1/B2; those operational fixture slices now exist. US3 metadata and US5 data-only drift can be built/tested with clearly identified fixtures; actual model/reference claims remain gated. Missing labels do not block raw inference once B1/B3/B4 are resolved. No task can turn a blocker into success by skipping a required positive test.

Local main's recorded upstream lag is an integration consideration, not permission to merge any branch. A future request can review/rebase against newer main; the original planning baseline is `156e25b`; subsequent implementation commits and verification scope are recorded in the linked evidence.
