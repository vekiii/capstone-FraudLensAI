# RAG corpus v2 and removal of the reviewer role

Date: 2026-12-03. Decided by: the team, relayed by Vedran.
Scope: knowledge corpus, `Document` contract, runtime corpus selection.

## Decision

1. The team removed the reviewer role. Corpus documents no longer need a named
   human reviewer before they become searchable.
2. The app uses `fraudlens-aml-knowledge-v2`: 31 documents (the six v1 documents and
   25 sources converted from FinCEN, FFIEC, eCFR, NBS and IBM AML-Data), cut by
   chunker v2 into 868 passages.

## What changed

- `Document.reviewed_by` and `Document.reviewed_at` in
  `specs/003-ai-investigation/contracts/schemas.json` accept `null`. They are either
  both set or both null. The six v1 documents keep Milan Gavrić's historical review;
  converted documents have null. The web client accepts null and shows the
  reviewer only when there is one.
- Manifest v1 is unchanged. `stage()` still requires a reviewer for every v1
  document, and the v1 corpus identity
  `corpus_2fa1aa3379fadf2749300897ef79b9239c2ced2da311b370a8974d709b0bfaf3` is the
  same, so the frozen Feature 003 and Feature 006 evaluations still reproduce
  against v1.
- Manifest v2 has no review block and no status; every valid v2 manifest can be
  published. The other checks remain: provenance, `content_sha256`, included
  sections, path boundaries, and the rule that licensed text is only in the
  ignored `documents/local/`.
- The app picks the most recently published corpus in its investigation store.
  `prepare-knowledge` with the v2 manifest makes v2 the active corpus.

## Consequences

- Converted text enters search without anyone comparing it with the source.
  Conversion errors are fixed in `scripts/convert_knowledge_sources.py`, and each
  document says in `applicability_notes` that it was converted automatically and
  not reviewed.
- Each machine must rebuild the three licensed documents locally (fetch, then
  convert) before it can prepare v2; `content_sha256` confirms the rebuild matches.
- Provider input: a v2 search returns about 8.7 KB of passages and provenance
  (median of eight test queries), against about 0.6 KB with v1. The last live v1
  report used 47,915 B of the 48,000 B cap, so live reports on dataset cases will
  probably exceed the cap until passages, hits or the cap change. The test provider
  on the fixture case stays within the cap.
- The optional semantic search (v6–v8 profiles, off by default) sends every
  passage to the model and accepts at most 20; it fails on v2. Embedding search
  will replace it.
- Earlier evidence and evaluation records that describe reviewed-only corpora stay
  as historical records of v1.
