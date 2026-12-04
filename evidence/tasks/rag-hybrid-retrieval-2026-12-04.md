# Hybrid retrieval over corpus v2 — 2026-12-04

Branch `feature/rag-corpus-v2`, on top of `1068009`. Nothing committed.
Instruction 7 in the [prompt record](../../prompts/development/2026-12-03-rag-corpus-v2.md);
design and reasons in the [decision](../../docs/decisions/rag-hybrid-retrieval.md).
Machine: Windows 10, CPU only (torch 2.15.0+cpu, 10 threads), Python 3.14.3.

## What was built

| Unit | Files |
| --- | --- |
| Embedding model, index build, query embedding | `backend/src/fraudlens/investigation/embeddings.py` |
| Vector tables and exact-search matrix | `knowledge.py` (`embedding_indexes`, `passage_embeddings`, immutable) |
| Hybrid search (BM25 + dense, RRF, adequacy) | `retrieval_hybrid.py`; `retrieval.py` routes `algorithm: hybrid` and shares `bm25_ranked` |
| Index built by `prepare-knowledge` | `cli.py` |
| Configuration | `data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json` |
| Provider input cap 100,000 B | `settings.py` (`MAX_PROVIDER_INPUT_BYTES`), `provider.py` |
| Dependency | `embeddings` group: sentence-transformers 6.3.0 (torch 2.15.0, transformers 5.26.0) |

Model: `Qwen/Qwen3-Embedding-0.6B` at `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`
(Apache-2.0, not gated, 1,192 MB of safetensors per the Hugging Face API).
Loading in the default bfloat16 failed the normalization check (bf16 precision), so
the configuration pins `dtype: float32`.

## Tests

- RED: `test_investigation_hybrid.py` failed at collection (no `embeddings` module),
  then on the missing CLI index step and the v2 configuration.
- GREEN: hybrid unit tests 24 passed, with a deterministic concept embedder in
  `conftest.py` (no download). The v2 integration test now goes through hybrid
  search in the tools, workflow and API: 2 passed.
- Opt-in real model, `FRAUDLENS_REAL_EMBEDDINGS=1`
  (`test_investigation_real_embeddings.py`, five-passage corpus): 6 passed. Ranking
  is asserted, adequacy thresholds are not (they depend on corpus and passage length;
  on 5 short passages the correct passage scored 0.543 against 0.337).
- The cap change updated tests that encoded 48,000 B: settings bound, repair ceiling
  cases (kept the original 5,000 B margin above the cap), the capstone oversized-input
  test (context now sized from the cap) and the v8 freeze test (v8 ran with 48,000 B,
  now passed explicitly).
- Full backend, `PYTHONUTF8=1 .venv/Scripts/python.exe -m pytest backend/tests`:
  1,473 passed, 22 failed, 39 skipped, 4 errors. The failures and errors are the
  pre-existing artifact and bridge ones in `test_artifacts`, `test_resource_guard` and
  `test_local_contribution_flow`. Ruff passed. Web code is unchanged.

## Real index and runtime

- `prepare-knowledge` with the v2 manifest and retrieval configuration on
  `data/processed/investigations.sqlite`: `Embedding index:
  6201e6d1b3b3c96b2919ee7781b0be66f81209be1ed6f6c89e4271d516e88e4f (1353.5 s)`,
  retrieval `318b3947c85ed447e4735bc7effcc490700a29c34cb3f17ac99f2bcb5467a8b0`,
  corpus `corpus_c6318733…` (unchanged). 868 × 1,024 float32 vectors. An earlier
  build in a scratch store took 1,368.5 s and produced the same index version.
- Query embedding: about 350 ms. Through uvicorn: first search 7,223 ms (model
  load), then 589–739 ms.
- Fixture investigation `CASE-001` with the test provider on a copy of the store:
  `ready_for_review` in 8.5 s, 4 provider requests, 3 tool calls; the search cited
  `sim-missing`, `sim-review`, two FFIEC Appendix F sections and the FFIEC SAR overview.

## Threshold calibration (probe queries, not an evaluation)

On v2, the top similarity for 20 AML queries was 0.584–0.825 and for real off-topic
sentences 0.288–0.421. Nonsense strings scored high: "nomatchxyz" 0.591, "qwerty
asdf zxcv" 0.653. BM25 (`english_coverage_v5`) gave 0 for all eight unrelated queries
and 8.46–23.65 for the English AML queries. A first rule (BM25 ≥ 5 or similarity
≥ 0.70) missed "a caregiver is draining a senior client's savings". The final rule is
BM25 ≥ 5.0, or similarity ≥ 0.60 plus at least one query word present in the corpus.
Under it, 21 of 22 AML probes matched with a plausible first passage and 8 of 8
unrelated probes returned `no_match`. The miss was the Serbian query "kako prijaviti
sumnjivu transakciju", since there are no Serbian sources yet.

## Provider bytes

Search tool results as the model receives them (`provider_evidence`), 20 AML probe
queries, K=5: min 9,506 B, median 10,849 B, max 12,461 B. The cap is 100,000 B: the
largest observed v1 request (47,915 B) plus four searches of up to 13,000 B. No live
provider request was made, so the cap is not verified against a real report.

## Limits and pending

- No v2 evaluation set yet; thresholds, model choice and K are unmeasured.
- Building the index takes about 23 minutes on CPU after every corpus or model change.
- BM25 tokenizes all passages on every search (as in v1); this adds part of the
  ~0.6 s per search and could be cached per corpus.
- The report provider is still OpenAI; without a paid key, live reports need another
  provider.
