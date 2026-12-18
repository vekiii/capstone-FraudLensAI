# Coverage API v1

Prefix `/api/coverage/v1`. All routes use local host guard. Feature requires enabled
CSV metadata storage; disabled => 404 `pipeline_disabled`. Errors use existing
CSV envelope `{error:{code,message,retryable}}` with fixed safe messages.
Unknown/repeated query keys => 422. No arbitrary SQL sort expressions.

- GET `/uploads`: `q` (max 180), `category`, `uploader`, `document_type`, `entity`,
  `source`, `status`, `uploaded_from`, `uploaded_to`, `period_start`, `period_end`,
  `sort` (`uploaded_at`, `filename`, `status`), `direction` (`asc`, `desc`),
  `offset` >=0, `limit` 1..100. Date/period intervals half-open; matching association
  must contain requested interval. Returns `{contract_version:1,items,total,offset,limit}`.
- GET `/uploads/{document_id}`: safe document metadata, associations and audit;
  absent => 404. No document bytes or raw error messages.
- GET `/overview`: same filters except paging; returns counts and success dates,
  plus coverage summary. Unknown unavailable RAG source explicitly flagged.
- GET `/periods`: `entity`, `period_start`, `period_end`, `frequency` and
  pagination, optional `gaps_only=true|false`. Returns dimension statuses, expected/missing/unknown requirements, documents,
  current execution records and completion percentages. Empty expectations =>
  `expectations_configured:false`, coverage percentage null.
- GET `/expectations`: bounded configured expectation list.
- POST `/expectations`: closed validated object with entity, start/end, frequency,
  label, required_sources, operations. Expands aligned monthly/quarterly/yearly
  periods, max 120. Exact replay returns existing rows; conflicting calendar row =>409.
- POST `/associations`: document_id, entity, source, period_start/end; verify existing
  document, same guard as other writes. Immutable, identical replay idempotent.
- GET `/uploads.csv`, `/periods.csv`: same applicable filters, max 10,000 history
  rows / 120 periods; over-limit => 422, never silently truncate. Formula-neutralized
  text, stable headers, UTF-8 CSV, attachment with fixed filename.

Mutations require exact allowed loopback Origin, `X-FraudLens-Client: csv-ui-v1`,
JSON media type, max 32 KiB body and no query. No identity field accepted.
CSV upload keeps original API, adds optional percent-encoded `X-Upload-Filename`;
validated/sanitized basename stored atomically with first job. Identity stays unknown.

Security is the current single local workspace, not multi-tenant authentication.
No route accepts tenant IDs or impersonation headers as scope or actor evidence.

Overview `metrics_scope=known_records` explicitly scopes counts when RAG is
unavailable; RAG totals are null. `rag_failed_publications` counts rejected batch
attempts separately from `rag_documents`/`total_documents`/`failed_documents`.
History includes those attempts, explicitly labeled and typed as JSON manifests.
Responses also include last processing/index timestamps, nullable when unrecorded.
