# Internal contract proposal: incremental ingestion v1

**Status:** team-approved and implemented as a local candidate contract; acceptance/review gates remain open.  
**Audience:** local operator CLI and internal repository/worker boundary.  
**Not a public HTTP contract:** this contract does not modify Feature 008 upload, job, quality, dataset, preparation, prediction, or replay APIs.

## Contract rules

- JSON is UTF-8, closed-schema, deterministic for digest calculation, and rejects unknown fields.
- The application computes hashes from actual bytes and canonical serialization; callers cannot assert a source hash as proof.
- Paths may be accepted only by a local CLI adapter. They are resolved locally, never persisted as absolute paths, and never returned in reports/errors.
- Every operation includes a contract version and policy versions. Version/policy changes are incompatible for run resume.
- UUIDs are canonical strings. SHA-256 values are lowercase 64-character hex strings. Timestamps are explicit UTC RFC 3339 strings.
- The team approved source/event identity and conflict rules recorded in [approval-decision.md](../approval-decision.md). Feature 008 canonical serialization remains authoritative.

## Manifest request: `incremental-source-manifest-v1`

### Fields

| Field | Type | Required | Rule |
|---|---|---:|---|
| `contract_version` | string | yes | Exactly `incremental-source-manifest-v1`. |
| `collection_id` | UUID string | yes | Existing collection to append/rebuild/replay. |
| `idempotency_key` | string | yes | 1–128 printable ASCII characters; scoped to collection. |
| `mode` | enum | yes | `append`, `rebuild`, or `verify_replay`. |
| `generation` | positive integer or null | no | Omit it. Append targets active generation; rebuild/replay create an isolated generation. |
| `schema_version` | string | yes | Existing `csv-transactions-v1`. |
| `normalization_version` | string | yes | Existing Feature 008 cleaning/normalization identifier. |
| `dedupe_policy_version` | string | yes | Exactly `event-id-canonical-v1` for v1. |
| `sources` | array | yes | Ordered, non-empty, bounded by team-approved manifest maximum. |
| `replay_of_run_id` | UUID string or null | no | Verification replay linkage only; must not mutate active state. |

Each `sources[]` object is closed and contains exactly:

| Field | Type | Required | Rule |
|---|---|---:|---|
| `source_identity` | string | yes | Stable producer export identity, 1–128 printable characters after trimming policy is decided. Not a filename. |
| `source` | object | yes | Exactly one supported local reference form: `{ "path": "relative-path-under-operator-root" }` or `{ "blob_sha256": "<digest>" }`. Local path is CLI-only; blob must already exist and verify. |
| `display_name` | string or null | no | Sanitized display-only label; not used as identity and not returned if it reveals local path. |

The CLI computes `source_sha256` from bytes and freezes the ordered manifest digest with canonical JSON. The digest binds `mode`, source order/identity/hash, collection, schema, normalization, dedupe policy and relevant replay/generation parameters. Changing any bound value under an existing idempotency key returns `IDEMPOTENCY_CONFLICT`.

### Example request

```json
{
  "contract_version": "incremental-source-manifest-v1",
  "collection_id": "a4e3b91e-cb4d-4fc0-bbaf-85854a90a500",
  "idempotency_key": "ledger-december-append-01",
  "mode": "append",
  "generation": null,
  "schema_version": "csv-transactions-v1",
  "normalization_version": "csv-cleaning-v1",
  "dedupe_policy_version": "event-id-canonical-v1",
  "sources": [
    {
      "source_identity": "synthetic-export-2026-12-01",
      "source": { "path": "fixtures/synthetic/batch-001.csv" },
      "display_name": "batch-001.csv"
    },
    {
      "source_identity": "synthetic-export-2026-12-02",
      "source": { "path": "fixtures/synthetic/batch-002.csv" },
      "display_name": "batch-002.csv"
    }
  ],
  "replay_of_run_id": null
}
```

Use `csv-cleaning-v1` as the normalization version. The request does not contain source hashes, event data, absolute output paths, row content, labels or a checkpoint cursor. The application computes and records those values internally. One manifest is bounded to 100 sources and 100 MiB aggregate bytes; each source retains Feature 008's 10 MiB bound.

## Run response/report: `incremental-run-report-v1`

### Required fields

| Field | Type | Meaning |
|---|---|---|
| `contract_version` | string | Exactly `incremental-run-report-v1`. |
| `run_id` | UUID | Stable logical run identity. |
| `collection_id` | UUID | Namespace of event identity. |
| `generation` | positive integer | Target generation. |
| `mode` | enum | `append`, `rebuild`, or `verify_replay`. |
| `status` | enum | `queued`, `running`, `failed_retryable`, `blocked`, `succeeded`, `succeeded_with_conflicts`, `failed_terminal`, or `cancelled` (reserved; v1 does not cancel admitted runs). |
| `manifest_sha256` | digest | Frozen ordered manifest/request identity. |
| `policy_versions` | object | Schema, normalization and dedupe policy version IDs. |
| `checkpoint` | object | `last_committed_sequence`, `total_occurrences`, `last_source_sha256` nullable. Sequence is a contiguous occurrence prefix. |
| `quality_totals` | object | Aggregated file-level counts with explicit scope; never relabelled as collection dedupe counts. |
| `incremental_totals` | object | Counts for `new`, `duplicate_prior`, `conflict_prior`, `duplicate_source`, `duplicate_within_file`, and `quality_rejected`. |
| `generation_digest` | digest or null | Deterministic business outcome digest; excludes UUIDs and wall-clock values. Null until complete. |
| `created_at_utc`, `updated_at_utc` | UTC timestamps | Operational timestamps, excluded from semantic digest. |
| `sources` | array | Ordered occurrence summaries: ordinal, generation sequence, source digest, source identity (safe or hashed per review), job/dataset IDs where available, status, safe reason code. No local path or row values. |

### Count semantics

- `quality_totals` sum existing per-file quality reports. Repeated files may appear as an additional per-file report if they were independently processed; this does not change the source event ledger.
- `incremental_totals` describe generation reconciliation and are derived from persisted `incremental_record_outcomes` plus source occurrence outcomes.
- `duplicate_source` is an occurrence-level count; it is not a row-level disposition. Do not sum it into record counts.
- All totals must declare whether they are run deltas or generation totals. V1 report contains run delta; generation total can be derived by query.
- A run with conflicts does not silently claim a clean success. The exact final status and exit code are an unresolved decision.

## Safe error codes (initial proposal)

`INVALID_MANIFEST`, `SOURCE_UNAVAILABLE`, `SOURCE_DIGEST_MISMATCH`, `SOURCE_ID_CONFLICT`, `IDEMPOTENCY_CONFLICT`, `COLLECTION_BUSY`, `POLICY_MISMATCH`, `QUALITY_JOB_FAILED`, `RECONCILIATION_FAILED`, `CHECKPOINT_MISMATCH`, `EVENT_ID_CONFLICT`, `REBUILD_VERIFICATION_FAILED`, `BLOB_INTEGRITY_FAILURE`, `STORAGE_UNAVAILABLE`.

Codes contain no path, account value, event payload or raw parser exception. Existing per-file quality reason codes are returned only through their unchanged current report.

## Idempotency and identity mapping

| Concern | Key/value | Meaning |
|---|---|---|
| Logical run retry | `(collection_id,idempotency_key)` + frozen request/manifest digest | Same digest resolves/resumes same run; different digest conflicts. |
| Source bytes | SHA-256 of exact bytes | Blob identity and exact source-repeat comparison; not event identity. |
| Producer source | `(collection_id,generation,source_identity)` + source digest | Same identity/same digest is repeat; changed digest is conflict. |
| Manifest occurrence | `(run_id,ordinal)` | Particular source appearance/order in one run; occurrences remain auditable. |
| Event identity | `(collection_id,generation,event_id)` | Domain identity for cross-file dedupe. |
| Event content | canonical normalized record fingerprint | Same event ID/equal fingerprint is duplicate; changed fingerprint is conflict. |
| Quality job retry | Existing Feature 008 job idempotency and attempts | Per-file worker execution behavior, not run-level idempotency. |

## Compatibility tests required for contract approval

1. Unknown request/report fields and unknown enum/version values are rejected.
2. Local paths never appear in persisted report JSON, errors, API responses or observability logs.
3. Same idempotency key with changed ordered source, hash, policy, mode or schema conflicts.
4. Existing Feature 008 upload and quality contract snapshots remain unchanged.
5. Report count scopes and invariants reconcile to source and record outcome rows; `duplicate_source` is not added to row totals.

Resolved policy decisions are recorded in [approval-decision.md](../approval-decision.md). Reports omit local paths, raw data and wall-clock fields not present in the current report model.
