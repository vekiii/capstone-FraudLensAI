# Data model

Existing jobs/datasets/source_blobs/preparation_runs/prediction_runs are authoritative.

- `coverage_upload_metadata`: job FK primary key; nullable safe original filename,
  user ID, actor kind (`unknown`, `human`, `system`); server receipt time from jobs.
  Filename max 180; user max 80; no path/control characters.
- `coverage_associations`: stable document ID (`csv:<job UUID>` or
  `rag:<corpus version>:<doc ID>`), entity (1..80), source (1..80), start/end UTC
  instants with start < end. Unique document/entity/source/interval; server link time.
  All associations retained; a new version does not remove old associations.
- `coverage_expectations`: UUID primary key, entity, label (1..120), frequency
  (`monthly`, `quarterly`, `yearly`), aligned half-open start/end UTC intervals,
  nonempty unique required `(source, category)` pairs (`csv`, `rag`, `other`),
  required operations subset of `prediction`. Max 120 periods per request/view.
- `coverage_audit_events`: immutable event ID, document ID, event type, timestamp,
  previous/new status, actor ID/kind, safe reason. CSV status changes recorded by
  triggers; association/config events reference explicit period information.
- Knowledge store `coverage_publications`: additive corpus receipt and system actor;
  existing publications are not backfilled. Chunk counts from passages, version
  from corpus, original name/size/upload actor absent unless previously recorded.
  `coverage_document_receipts` records new publication filenames/sizes;
  `coverage_ingestion_failures` records safe rejected manifest batch attempts with
  their own identity/time. These are separately counted from document versions.

Coverage statuses: `complete`, `partial`, `missing`, `pending`, `failed`,
`not_applicable`, `unknown`. Execution also includes `stale` as a reason attached
to `partial`. Unknown is never coerced into zero coverage. Percentage denominator
contains only configured applicable periods; complete periods / all such periods.

History result fields include ID, filename/type/category, uploaded_by/actor_kind,
uploaded_at, entity/period associations, size, processing status/completion,
record/accepted/rejected/duplicate/chunk counts, safe error, version, stage states,
retrieval availability, and references to CSV job/dataset. Null means unknown.
Last CSV processing time uses the job's actual latest update after an attempt;
RAG last indexing/completion times remain unknown. Period screening counts join
existing feature/prediction records within the half-open expected interval, allowing
warm-up history outside that interval while preserving in-period exclusions.
