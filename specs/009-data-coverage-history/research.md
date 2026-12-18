# Design decisions

1. Reuse CSV and knowledge stores. Add metadata, expectations and associations to
   the opt-in CSV database; do not duplicate files, jobs or RAG pipelines.
2. Project a SQL view of safe upload metadata. Import RAG metadata into a temporary
   per-request SQL table from the configured knowledge store using bulk reads;
   filtering, sorting, counts and pagination remain SQL operations. No source text.
3. No principal exists: record unknown actors for unauthenticated HTTP and system
   for offline corpus publication. Never trust an uploader header or configured
   analyst as authentication. Preserve nullable historical fields.
4. Use existing local_guard and CSV mutation origin/client guard. One local workspace;
   entity labels do not establish tenancy. Reject tenant/user query selectors.
5. Explicit period rows define required source/category pairs, frequency and
   prediction requirement. Associations bind existing upload versions to source,
   entity and interval. No automatic historic entity attribution.
6. Use prediction runs as execution evidence only when their preparation interval
   covers the expected period, source matches an associated current CSV version,
   counts reconcile and no rejected/duplicate/warm-up rows undermine completeness.
   New/updated associated data after prediction completion makes execution stale.
7. Lexical RAG needs passages and retrieval configuration; embeddings are not
   applicable. Do not promote lexical readiness to semantic readiness.
8. Metadata/audit are additive and durable; status triggers capture CSV transitions.
   Corpora are already immutable. New corpus publication records receipt timestamps
   in an additive table; historical publications keep unknown receipt times.
9. No new dependencies, infrastructure, models, provider calls or label access.
