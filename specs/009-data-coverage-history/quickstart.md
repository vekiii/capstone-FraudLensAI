# Validation guide

Use the existing [CSV delivery setup](../../docs/csv-mlops-delivery.md). Enable
`CSV_PIPELINE_ENABLED=true` and start API, CSV worker and web app as documented.
Open `/coverage`. Historical filenames and upload actors can be unknown.

1. Upload synthetic CSV at `/data`; locate it by filename at `/coverage`.
2. Process it with existing worker; compare accepted/rejected/duplicate counts.
3. In Screening Coverage configure an explicit entity/month/source requirement.
4. Link an upload to that entity/source/period in its detail view.
5. Observe distinct availability, processing, indexing and screening columns.
   Pending/rejected/unscreened data must never mark the period complete.
6. Use existing preparation/prediction workflow for actual authorized model runs.
   Fixture tests exercise completion without invoking the original model.
7. Inspect RAG Documents: unavailable store is explicitly unavailable; historical
   retrieval/review timestamps are not presented as upload times.
8. Filter and export history/periods; use keyboard to navigate and dismiss details.

Verification commands: `.venv/Scripts/python.exe -m pytest backend/tests/coverage -q`,
`npm --prefix web test -- --run`, `npm --prefix web run build`,
`.venv/Scripts/python.exe -m ruff check backend/src/fraudlens/coverage backend/tests/coverage`.
Human desktop/mobile and assistive-technology review remain distinct from unit tests.
