# Feature 008 T030 intended-RED baseline — 2026-12-09

## Scope and constraints

Executed T030 only. Read `specs/008-csv-mlops-pipeline/spec.md` (FR-008/009,
SC-003), `data-model.md`, `contracts/api-v1.md`, `tasks.md`, and the current
CSV pipeline repository, blob store, registry, inference code, and adjacent
registry/prediction tests. No production code, migration, original model, labels,
or calibration/evaluation data were accessed or changed. Test artifacts use
deterministic mock bytes and metadata.

## Test-first RED result

Added `backend/tests/csv_pipeline/test_lineage.py`. The initial pytest invocation
could not access the machine-level pytest temp root. Re-running with a workspace
temp root isolated the environment issue; tests collected and executed normally.

Command:

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t030 backend/tests/csv_pipeline/test_lineage.py -q
```

Result: **9 failed, 2 passed**. Failures are explicit missing-functionality
assertions: `fraudlens.csv_pipeline.lineage` does not exist, replay is not
implemented, registered artifacts lack a parent model reference, and prediction
runs lack a semantic digest. No collection/import or fixture failures occurred
in the successful run. Existing content-addressed blob tampering detection and
stale activation revision fencing passed.

The test payloads cover stable equality, changed input/configuration/model
identity, volatile timestamp/UUID exclusion and stored replay. Registry checks
cover immutable identities, parent lineage, stale compare-and-swap activation,
and retained prediction identity over activate/rollback. Tampering uses only a
temporary mock blob.

## Checks and environment

- Python: **3.14.10** (`uv run --locked python --version`).
- Ruff: `uv run --locked ruff check backend/tests/csv_pipeline/test_lineage.py` —
  passed.
- `git diff --check -- backend/tests/csv_pipeline/test_lineage.py` — passed.
- Full backend regression suite not run; this task is the intended-RED test
  authoring milestone.
- No model, label, calibration or evaluation files were opened.

## Review and status

The first test run failed at pytest's default machine temp directory due to
Windows access denial. It was not recorded as product RED; the successful
workspace-local rerun above is the test result. Two tests pass because safeguards
were already implemented by earlier tasks. T030 remains unchecked until its
lineage cases pass with T031/T032 implementation. Human review remains pending.

**Next step:** execute T031/T032 against this test file, preserving the semantic
canonicalization and immutable-history requirements in the spec.
