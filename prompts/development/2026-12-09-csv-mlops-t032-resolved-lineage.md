# T032 resolved lineage and reproduction

Implement Feature 008 T032 only. Resolve immutable prediction lineage in the
CSV pipeline, expose safe read-only lineage/replay HTTP receipts, and provide a
local `reproduce --prediction-run-id` CLI. Preserve canonical semantic hashing
(sorted JSON keys, fixed-point decimal text, normalized UTC, ordered records),
do not expose filesystem paths, and do not claim original-model parity from
synthetic fixtures. Verify T030, registry, release API, new endpoint/CLI tests,
and the model-free CSV pipeline regressions. No model, labels, or calibration
data may be accessed.
