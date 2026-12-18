# Restricted calibration and delayed-performance execution

Feature 008's offline operator boundary is implemented in `csv_pipeline/operator.py`.
It uses the existing SQLite/blob store; no new dependency, service or browser label
endpoint is introduced. Original detector training and parameter search are absent.
The supplied December 11 model bundle unblocks native scoring, **not** calibration:
new independent fit/evaluation datasets and complete exclusions are still missing.

## Freeze before execution

Use `CSV_PIPELINE_DATABASE` and `CSV_PIPELINE_STORAGE_ROOT` for the selected local
pipeline. Set `CSV_PIPELINE_OPERATOR_ROOT` to the restricted input directory.
Operator files must resolve beneath this root, be regular files, have no symlink
or junction components and be at most 1 MiB. Labels remain outside operational
CSV uploads, features, prediction APIs, logs, RAG and public reports.

1. `freeze-calibration --request-json <request.json>` retains its existing closed
   request: `protocol`, fit/eval prediction hashes, fit/eval target IDs, base
   fitting/selection IDs, consumed target IDs and reused validation IDs. The
   existing method validator enforces chronology, overlap and frozen parameters.
2. `freeze-execution --request-json <execution.json>` adds an immutable dataset-
   bound plan, referencing that frozen `protocol_id`. This reads no label file.

The plan has exactly these fields:

| Field | Value |
|---|---|
| `protocol_id` | Existing frozen method protocol |
| `parent_model_id` | Registered immutable base model identity |
| `purpose` | `calibration` or `performance`; cannot switch purposes |
| `prediction_run_id` | null for calibration; exact completed run UUID for performance |
| `base_hashes` | `model`, `manifest`, `feature`, `environment` SHA-256 values |
| `fit`, `evaluation` | Each contains `data_sha256` and a closed dataset `receipt` |
| `base_fit_selection_ids` | Base-fit/selection exclusion IDs |
| `consumed_target_ids` | Permanently consumed evaluation IDs |
| `reused_validation_ids` | Permanently reused validation IDs |

`feature` must equal the independently pinned original feature-manifest file hash.
`environment` is the canonical digest returned by `operator.environment_digest()`:
actual Python, LightGBM, scikit-learn, NumPy and SciPy versions. It is distinct
from the base detector's smaller model-loading environment receipt. Registered
model and manifest blobs are rehashed before and after computation.

Each dataset `receipt` contains exactly `dataset_sha256`, `label_manifest_sha256`,
`prediction_sha256`, `target_ids_sha256`, `base_exclusion_sha256`, `permission_ref`,
`provenance_ref`, `coverage_start_utc`, `coverage_end_utc`. Prediction, target-ID
and base-exclusion digests must match the method protocol. Coverage must respect
its frozen fit-end/evaluation-start cutoffs. These declarations require actual
owner provenance; their presence alone does not prove historical independence.

The restricted `fit-data-json` / `eval-data-json` (and performance `labels-json`)
is a JSON object containing exactly:

```text
receipt: the exact frozen dataset receipt
predictions: [{event_id, raw_score}, ...]
labels: [{event_id, label}, ...]
label_manifest: {schema_version, labels_sha256, dataset_sha256, target_ids_sha256, count}
```

The label manifest uses `schema_version=csv-restricted-labels-v1` and binds the
canonical label array digest, source dataset digest, sorted target-ID digest and
exact integer row count. `label_manifest_sha256` binds that canonical manifest;
`prediction_sha256` binds the canonical prediction array,
`target_ids_sha256` binds the sorted target-ID array, and `base_exclusion_sha256`
binds the sorted base-exclusion array. Canonical bytes are ASCII JSON with sorted
keys, compact separators, finite numbers and default ASCII escaping; SHA-256 is
over those bytes. `data_sha256` binds the **exact complete restricted file bytes**.
Do not confuse these content digests with arbitrary formatted JSON file hashes.
`dataset_sha256` refers to the immutable source, not the wrapper JSON file.

## Execute and recover

```powershell
python -m fraudlens.csv_pipeline.cli calibrate --protocol-id <id> --authorization-json <receipt.json> --fit-data-json <fit.json>
python -m fraudlens.csv_pipeline.cli evaluate --protocol-id <id> --authorization-json <receipt.json> --eval-data-json <evaluation.json>
```

The existing closed authorization receipt binds `reference`, `status=authorized`,
`protocol_digest` and `authorization_sha256`. An absent frozen execution plan
returns the existing safe blocked result without opening authorization/data files.
Invalid authorization, altered hashes, unavailable base bytes or changed runtime
are refused before restricted JSON/label decoding.

A SQLite claim precedes label decoding or fitting. Exact one-to-one label joins,
class support, exclusion membership and identity hashes are validated. Fitting
uses only fit scores/labels and the frozen sigmoid estimator. Evaluation loads
the exact saved coefficients; candidate eligibility uses the actual slope,
convergence, checked identity/exclusion receipts and before/after base hashes.
Only sanitized aggregates reach the existing evaluation API. Passing eligibility
does not activate anything: `activate-calibration` remains an explicit separate
revision-checked action creating a new release. Old predictions stay immutable.

The durable aggregate/fit checkpoint can be republished after interruption without
decoding labels again, fitting again or taking another evaluation look. A crash
**before** checkpoint publication leaves the attempt consumed and blocked. This
conservative failure mode cannot be reset through the CLI; it is not permission
to create a replacement protocol to tune against observed evaluation results.

## Delayed-label performance

Use a **separate**, frozen `purpose=performance` plan and authorization. The
evaluation partition must bind the actual completed prediction run: source,
model/manifest and ordered prediction content are checked against stored rows.

```powershell
python -m fraudlens.csv_pipeline.cli performance --protocol-id <id> --prediction-run-id <uuid> --authorization-json <receipt.json> --labels-json <restricted-performance.json>
```

Produces and persists raw-score aggregate performance under the same exact join,
support/exclusion/hash and one-attempt rules. It does not fit a calibrator or
activate a release. The `calibrated` comparison slot uses the same raw scores in
this raw-only performance format; it does not claim calibrated performance.
Results are operator-only, stored in `operator_execution_attempts.result_json`;
no new public performance endpoint or automatic attachment to drift reports is
introduced. Without `--protocol-id`, the existing unavailable result remains and
no data/DB/labels are opened. Existing monitoring UI stays explicit about absent
approved performance evidence; drift never establishes predictive degradation.

## Original-model/browser verification

After installing the pinned bundle and building the web application:

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'backend/src')
python -m pytest backend/tests/csv_pipeline/test_actual_model.py -q
python evals/csv_pipeline/verify_original.py --browser 'C:/Program Files/Google/Chrome/Application/chrome.exe'
```

The drill creates fresh ignored `.cache/original-model-drill-*` state, uses an
ephemeral loopback port, registers the exact original model, generates invented
label-free transactions, measures a 10k quality run and drives installed Chrome.
It checks actual score pagination/lineage, 1000-eligible stable/shifted monitoring,
stopped-worker queuing, an owned worker-tree crash, real lease expiry/retry,
API restart/replay and temporary verified release activation/rollback. All owned
processes are stopped; receipts/state remain ignored. This is software verification
with the original model, not an effectiveness evaluation or independent reproduction.
