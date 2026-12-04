# Hybrid retrieval with a local embedding model

Date: 2026-12-04. Requested by: Vedran (RAG owner with Milan Gavrić).
Scope: corpus v2 retrieval, embedding index, provider input budget.

## Decision

1. Corpus v2 search is hybrid. BM25 and dense-embedding candidates are fused by
   reciprocal rank (k = 60), and the top K = 5 passages are returned. Corpus v1 and
   its frozen evaluations keep plain BM25.
2. The embedding model is **Qwen/Qwen3-Embedding-0.6B**, pinned at revision
   `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`. It runs locally through
   sentence-transformers on CPU in float32, with 1,024 dimensions.
3. Vectors are stored in the investigation SQLite store, next to the corpus, and
   searched exactly by cosine similarity. No separate vector database.
4. The provider input cap rises from 48,000 B to 100,000 B.

## Why this model

The requirements were: free, no API key, usable for production, good on English
financial and regulatory text, and runs on a CPU.

| Candidate | License, access | Size | Note |
| --- | --- | --- | --- |
| Qwen3-Embedding-0.6B | Apache-2.0, open | 1.2 GB | Strong among models under 1B parameters; multilingual, so Serbian sources can join the same index later |
| IBM granite-embedding-english-r2 | Apache-2.0, open | 0.3 GB | English only; about 4 times faster; the first alternative to compare |
| BAAI/bge-base-en-v1.5 | MIT, open | 0.4 GB | Older, widely used baseline |
| google/embeddinggemma-300m | Gemma license, gated | 1.2 GB | Excluded: needs accepting terms and a Hub token |

FinMTEB (EMNLP 2025) shows that finance-tuned models beat general ones, but its best
model, Fin-E5, is a 7B-parameter fine-tune of e5-mistral, too large for CPU use. Small
finance-tuned models are trained on investor and 10-K text, not AML guidance, so they
are not clearly better here. The choice should be confirmed, or changed to Granite,
on the v2 evaluation set. The model is a setting in `retrieval.json`, and changing it
builds a new index.

## Why no vector database

The "embedding database" is the pair of immutable tables `embedding_indexes` and
`passage_embeddings`: one float32 vector per passage, versioned by corpus and model
settings, like the rest of the knowledge store. With 868 vectors of 1,024 dimensions
(3.5 MB), exact search is one matrix product and takes well under a millisecond.
Vector databases (Qdrant, Chroma, pgvector, FAISS) add approximate nearest-neighbour
indexes, which pay off from roughly hundreds of thousands of vectors, and a service
to run. `KnowledgeStore.embedding_index` is the boundary to replace if the corpus
grows that large.

## Adequacy thresholds

Updated 2026-12-04 after the evaluation ([v2 results](../../evidence/tasks/rag-retrieval-eval-v2-2026-12-04.md),
[held-out](../../evidence/tasks/rag-retrieval-heldout-v3-2026-12-04.md)).

Rule set by the team: an answerable query must never get `no_match`. A passage is
returned if its cosine similarity is at least **0.50** and a query word occurs in the
corpus; BM25 alone never makes a passage adequate (`lexical_minimum: null`). On the
development split, 0.50 is the highest threshold with no false `no_match`; the lowest
top similarity of an answerable query there is 0.545. The first threshold tried,
0.55, missed one held-out paraphrase (similarity 0.514).

On `evals/retrieval-v3` (87 answerable, 48 negative queries), every answerable query
got results, and 36 of 48 negatives returned `no_match`: all 24 off-topic queries
and 12 of 24 AML-adjacent ones. The remaining false matches are mostly reporting
rules of other countries (UK, Germany, Singapore, Croatia, Australia), which return US
SAR guidance. The report model must still judge whether returned passages apply.

The original thresholds (BM25 ≥ 5.0, or similarity ≥ 0.60 with a known query word)
came from probe queries. On the development split they lost three answerable queries
and rejected 4 of 6 negatives.

## Provider input budget

A K=5 search over v2 returns 9,506–12,461 B to the model (median 10,849 B, 20 probe
queries), against about 0.6 KB with v1. The largest observed v1 live request was
47,915 B. 100,000 B covers that base plus four K=5 searches of up to 13,000 B; the
report prompt normally asks for one search. The cap is
`MAX_PROVIDER_INPUT_BYTES` in `settings.py`, used by the settings bound and the
provider checks. The frozen v6–v8 semantic path and frozen evaluation runs keep
48,000 B.

## Costs

- New `embeddings` dependency group: sentence-transformers 6.3 with torch 2.15 (CPU).
  The API process needs it when the active retrieval configuration is hybrid;
  without it, knowledge search returns `knowledge_unavailable`.
- Building the index for v2 took 1,368 s (about 23 minutes) on this machine's
  CPU, once per corpus and model. A query embedding takes about 350 ms; the model
  uses about 3 GB of RAM in the API process and loads on the first search.
- On Windows the lock installs the CPU-only torch build (no CUDA packages). The lock
  also lists CUDA packages (`cuda-toolkit`, `nvidia-*`) with Linux markers. This was
  not tried on Linux; if they install there and no GPU is used, switch torch to the
  PyTorch CPU index.
