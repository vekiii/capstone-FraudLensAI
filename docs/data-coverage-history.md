# Data Coverage & Upload History

Open **Data coverage** in the navigation, or `/coverage`. The page reads actual
CSV processing and RAG publication metadata. It does not run screening or an LLM.

## Setup

Use the existing [CSV delivery guide](csv-mlops-delivery.md) to run API, worker and
web app with `CSV_PIPELINE_ENABLED=true`. Restart the API after updating: the
existing scoped migration runner applies additive `V007__coverage.sql` to the
configured pipeline database. No historical attribution is backfilled.

RAG metadata uses the configured investigation store when
`INVESTIGATION_ENABLED=true`. A disabled/missing/invalid knowledge store is shown
as unavailable; CSV history remains usable. The existing reviewed-manifest CLI
still owns RAG publication. There is no new document-upload or indexing pipeline.
New publications record receipt timestamps, original source basenames and sizes;
new rejected publications record safe **batch attempt** receipts. Older missing
metadata remains unknown. Corpus versions and earlier upload events are retained.

## What the page shows

- **Overview**: counts over all matching records, category/processing totals,
  separately counted rejected RAG publication attempts, coverage and latest known
  successful upload/screening timestamps. Known document counts include retained
  versions and exclude rejected RAG batch attempts. An unavailable RAG source is
  not treated as an empty corpus.
- **Upload History**: server search/filter/sort/pagination, original name where
  recorded, category, uploader, UTC receipt, explicit entity/period associations,
  processing, row counts, safe errors and Inspect action.
- **CSV Imports**: existing quality jobs, accepted/rejected/duplicate rows and
  detailed validation reasons. Accepted quality processing is distinct from feature
  preparation and model screening.
- **RAG Documents**: published document versions, extraction/chunking state, chunk
  counts, lexical retrieval readiness and rejected publication attempts. The active
  corpus needs a usable retrieval configuration and passages. Earlier versions
  remain in history and are not advertised as currently retrievable. Existing
  semantic search selects passages via a provider; no embedding index is invented.
- **Screening Coverage**: explicit requirements with separate availability,
  processing, RAG and screening states. Select a period/status for evidence.
- **Missing Data**: server-filtered gaps, including unknown/pending/failed/stale
  requirements. Filtering happens before pagination.

Use global entity/reporting filters and optional upload filters. Upload dates use
UTC, and upper bounds are excluded. Period filters require associations to contain
the requested interval. Coverage summaries use entity/reporting filters; document
search/category/uploader/status affect document totals. All exports use the same
applicable filters. History export is capped at 10,000 rows and fails explicitly
above that cap. Text that could be interpreted as a spreadsheet formula is escaped.

## Configure expected data

In Overview or Screening Coverage, open **Configure reporting expectations**:

1. Name the entity and calendar, select monthly/quarterly/yearly frequency.
2. Choose aligned first start and final end dates, such as January 1 to April 1.
3. Enter required category/source pairs, such as `csv:transactions, rag:procedures`.
4. Choose whether existing CSV model screening is required.

No expected calendar is installed by default: absence is **Unknown**, not Missing.
Definitions are immutable; exact replay is idempotent. Overlapping/conflicting
definitions fail instead of silently changing requirements. The workspace allows
up to 120 configured periods and 30 required source/category pairs per period.

Inspect an existing document and use **Associate with an entity and period** to
link evidence explicitly. Match source names to configured requirements. A link
must cover the entire expected interval. The newest associated version supersedes
earlier evidence for that source/period; old links and executions remain visible.
Re-associating existing older data does not change its original receipt time.

Quarter/year views combine configured constituent periods conservatively. They do
not invent missing months outside the configured calendar. A quarterly/yearly base
requirement remains whole in a monthly view.

## Completion rules

Complete requires all applicable requirements. Statuses are Complete, Partial,
Missing, Pending, Failed, Not applicable and Unknown. Colors always have labels.
Missing means an explicitly required input or operation is absent. Unknown means
the evidence cannot establish availability/readiness. Non-required stages are
not applicable. Coverage percentage is complete configured periods / configured
periods; an empty/unmatched calendar has no percentage.
If any configured period has unknown evidence, the percentage also remains unknown.

Only existing CSV prediction executions count as period screening. They must
reference the current associated dataset, cover the expected interval, and score
all eligible period rows. Warm-up rows **inside** the period prevent completion;
earlier warm-up rows do not. Rejected/duplicate input and discontinuous preparation
prevent a full claim. Counts are joined from persisted feature/prediction records;
the dashboard does not open source files or invoke a model. New relevant data makes
old successful runs stale; old executions remain inspectable. Case investigations
do not establish whole-period screening.
An identical CSV reupload keeps a separate receipt but does not invalidate existing
readiness/screening for the same content, schema and cleaning version.

## Attribution and limitations

The current application is one local educational workspace with loopback/origin
guards. It has no login, verified browser principal or tenant model. Browser upload
actors therefore remain **Unknown**. Offline publication is a **System import**;
its human initiator is unknown. A reviewer or configured analyst is not an uploader.
Entity labels are organizational metadata, not access-control tenants.

Historical RAG retrieval/review dates are not upload dates. Last indexing time and
RAG processing completion times stay unknown because the original pipeline does
not persist those events separately. Rejected publication attempts identify the
manifest batch; they do not invent which individual document failed. No unreviewed
text, account values, credentials, paths or raw processing exceptions are exposed.

No document replacement/deletion UI is added. Existing immutable history is
preserved. Actual original-model execution and provider operations keep their
existing prerequisites; fixture checks are not model evaluation. Human desktop,
mobile and assistive-technology review remains pending.

See [feature design](../specs/009-data-coverage-history/plan.md),
[API contract](../specs/009-data-coverage-history/contracts/api-v1.md) and
[verification receipt](../evidence/tasks/data-coverage-history.md).
