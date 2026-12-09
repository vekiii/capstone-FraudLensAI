# CSV pipeline artifact and lineage operations

This runbook covers the local, opt-in CSV pipeline. It does not authorize model
training, evaluation-label access, calibration, or use of an unapproved model.
Kafka, Spark, Kubernetes, and remote deployment are outside this MVP.

## Persistent local state

Set `CSV_PIPELINE_ENABLED=true` to enable the API/worker. The local defaults are
`data/processed/csv-mlops/pipeline.sqlite` and
`data/processed/csv-mlops/blobs`. The database and blob root must be independent
paths. For a persistent deployment, set `CSV_PIPELINE_DATABASE` and
`CSV_PIPELINE_STORAGE_ROOT` to durable local volumes and back up both together.
The pipeline database is independent of the investigation database. Startup
applies only the scoped migrations under `backend/migrations/csv_pipeline/`.

Keep these roots private to the host. CSV uploads and derived feature/prediction
blobs may contain sensitive transaction data. Restrict filesystem access, disk
backups, and operator access accordingly. Preserve database and blob backups as
a consistent pair; restoring only one can leave lineage references unresolved.

## Artifact receipt and registration

The original model bundle must come from its authorized custodian with an
independent receipt containing the exact expected model SHA-256, manifest
SHA-256, source/protocol pins, feature version/order, runtime versions, and
provenance/approval. Verify the receipt out of band before registration. Never
derive trusted hashes from the candidate bundle being registered. The current
approved original model/manifest and provenance receipt are not available in
this checkout; release registration and actual-model verification therefore
remain blocked. Do not use the local mismatching artifact as a substitute.

Original bundles are read-only inputs. Keep them in a protected operator
directory, preserve their bytes, and do not modify or delete them during
registration. The CLI verifies the externally supplied bundle and independently
pinned hashes, then publishes immutable content-addressed copies to the blob
root and an immutable release record in SQLite. It does not replace the source
bundle. The browser has no artifact-path input or release mutation endpoint.

Configure the local database and blob roots, then use the operator CLI from the
repository root:

```powershell
$env:PYTHONPATH = 'backend/src'
$env:CSV_PIPELINE_DATABASE = 'D:\FraudLens\csv-pipeline\pipeline.sqlite'
$env:CSV_PIPELINE_STORAGE_ROOT = 'D:\FraudLens\csv-pipeline\blobs'
$env:CSV_PIPELINE_ENABLED = 'true'
uv run --locked python -m fraudlens.csv_pipeline.cli register-model `
  --bundle 'D:\ApprovedArtifacts\original-model' `
  --expected-manifest-sha256 '<custodian-provided-manifest-sha256>' `
  --release-id 'original-v1'
```

The operator CLI is local-only. Its registration command also validates the
trusted model digest and frozen feature/runtime pins embedded in the application.
It prints a safe receipt with identifiers and hashes, not absolute bundle paths.
Retain that receipt with the custodian approval and software revision.

## Activation and rollback

Activation is a compare-and-swap against the current activation revision. Read
the latest revision from the operator-controlled activation history/database,
confirm the release receipt, then activate with that exact revision:

```powershell
uv run --locked python -m fraudlens.csv_pipeline.cli activate-release `
  --release-id 'original-v1' --expected-revision 0
```

If another operator changed the active pointer, the stale revision is rejected;
inspect current history and retry only after reviewing the concurrent change.
Rollback selects a prior verified release by creating a new activation revision.
It never rewrites the earlier release or prediction snapshots. There is currently
no standalone rollback CLI subcommand. Use the reviewed repository operation
with the current active revision (shown by `get_active_release()`), as in this
operator-only Python invocation:

```powershell
$env:PYTHONPATH = 'backend/src'
uv run --locked python -c 'from fraudlens.csv_pipeline.blobs import BlobStore; from fraudlens.csv_pipeline.registry import rollback_release; from fraudlens.csv_pipeline.repository import CsvPipelineRepository; from fraudlens.csv_pipeline.settings import load_settings; s=load_settings(); r=CsvPipelineRepository(s.database_path, BlobStore(s.storage_root)); r.initialize(); active=r.get_active_release(); assert active is not None, "No active release; inspect history and stop"; print(rollback_release(r, "previous-verified-release", expected_revision=int(active["revision"])))'
```

Replace the target only with a release already present in activation history.
If there is no active release, stop and inspect history with the service
operator; do not manufacture a revision. Do not manipulate SQLite rows manually
to activate or roll back.

The Data page is read-only. It displays immutable lineage and current readiness,
but it cannot activate releases or accept filesystem paths. Keep activation in
the trusted local operator context.

## Reproduction and lineage

For a stored prediction run, replay its path-free receipt with:

```powershell
$env:PYTHONPATH = 'backend/src'
uv run --locked python -m fraudlens.csv_pipeline.cli reproduce `
  --prediction-run-id '<prediction-run-uuid>'
```

The command verifies the stored prediction blob and recomputes the semantic
digest from the persisted snapshot. Compare `original_semantic_digest`,
`semantic_digest`, and `matches`; a match proves saved semantic replay only. It
does not establish actual model/native-score parity, calibration quality, or
fraud-detection effectiveness. The browser exposes read-only lineage and replay
receipts from the prediction run's immutable snapshot.

## Retention and orphan inventory

There is no automatic deletion or retention cleanup. Establish a reviewed local
retention schedule before removing any data. Retain the database, referenced
blobs, artifact receipts, and approved original bundle for the same period, and
preserve a restorable backup. Do not delete a blob solely because it appears
unreferenced in one database snapshot.

Blob files are atomically published before the corresponding SQLite transaction
commits. A process crash at that boundary can leave a content-addressed orphan;
the SQLite transaction remains authoritative and will not report a partial
dataset/release. Inventory is read-only: enumerate blob digests under
`<storage-root>/sha256/`, compare each digest with all blob-digest references in
the pipeline database, and record unreferenced digest, byte size, observation
time, and database backup identity. Verify file content against its digest
before treating it as a valid blob. Review candidate orphans against every
retained database backup and active process before any separately approved
cleanup. Never delete automatically, and never expose local paths in a browser
receipt.

## Monitoring and incident handling

Monitor worker/job status, failed-stage reason, queue depth, SQLite/storage
availability, and integrity verification outcomes. Preserve logs and safe
receipts for investigation. Do not put raw CSV rows, local paths, secrets, or
evaluation labels in shared logs. If replay or blob verification fails, stop
using the affected prediction/release, preserve the state for investigation,
and request the custodian to re-issue a trusted artifact receipt where needed.
# Monitoring operator workflow (T049)

Prepare a clean source with at least 1000 eligible records after the first 24h.
Keep the explicit reference UUID and approval receipt; no automatic latest
baseline or silent refresh exists. Vocabulary JSON is a closed object containing
only `current_payment_currency` and `current_payment_format`, each a frozen list
of categories. Use the approved vocabulary for the selected population; score
references also require the verified prediction source and its pinned versions.
Do not derive categories by reading labels or refit the model vocabulary.

```powershell
# From repository root; set the already selected pipeline DB/storage environment.
$env:PYTHONPATH = 'backend/src'
$env:CSV_PIPELINE_OPERATOR_ROOT = '<restricted-operator-directory>'
uv run --locked python -m fraudlens.csv_pipeline.cli register-reference --reference-id <uuid> --preparation-id <uuid> --vocabulary-json <operator-directory/vocabulary.json> --approval-ref <owner-receipt>
# Add --prediction-run-id <uuid> only for a completed approved score source.
```

The command returns safe version/digest/sample receipts and rejects an existing
reference ID. On the Data page, prepare a source, then enter the approved UUID in
**Population drift and operations**. The panel polls queued/running work, shows
unavailable metrics with reasons, and clears old results when the source changes.
It displays frozen bins, counts, rates, policy/versions, queue/retry/failure totals,
durations and recent quality trends. It cannot register or mutate releases.

```powershell
uv run --locked python -m fraudlens.csv_pipeline.cli performance --prediction-run-id <uuid>
```

Until the existing B2 dataset/provenance/exclusion and separate execution receipt
are resolved, `performance` returns `performance_unavailable`, null metrics and
exit 2 **before opening files or initializing a database**. Optional
`--authorization-json`/`--labels-json` paths cannot bypass this gate and are not
opened or echoed. This is the implemented unavailable mode, not a completed
authorized delayed-label executor. Its eventual execution must reuse the frozen
restricted evaluation boundary; monitoring never fits or promotes anything.

Fixture drift is not accuracy or predictive degradation. Actual score monitoring
still requires approved model artifacts. No browser or peer reproduction is
implied by successful CLI/API/jsdom checks.
