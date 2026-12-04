# Held-out run and threshold for no false no_match — 2026-12-04

Branch `feature/rag-corpus-v2`, on top of `5e687e2`. Nothing committed. Instruction 9
in the [prompt record](../../prompts/development/2026-12-03-rag-corpus-v2.md): Qwen3
with threshold 0.55, run held-out, no misses where search finds nothing, more
negatives allowed.

## Changes

- `retrieval_hybrid.py`: `adequacy.lexical_minimum` may be `null`, so BM25 alone never
  makes a passage adequate. RED: a dense-only configuration was rejected as invalid.
  GREEN: hybrid and benchmark tests, 36 passed.
- `retrieval_benchmark_v2.py`: `--set` selects the evaluation folder.
- `evals/retrieval-v3`: v2 plus 36 negatives (18 off-topic, 18 AML-adjacent), so 135
  queries with 87 answerable and 48 negative. Frozen in `protocol.json`; each
  negative topic was checked absent from the corpus by key-term search.
- `data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json`: Qwen3, similarity
  ≥ 0.50 with the known-term guard, `lexical_minimum: null`.
- The v2 integration test sets a threshold for the test embedder (0.2), since
  thresholds are model-specific.

## Runs (laptop CPU, no index rebuild)

| Run | Time | Answerable with `no_match` (dev / held-out) | Negatives rejected (dev / held-out) | End-to-end Hit@5 (dev / held-out) |
| --- | --- | --- | --- | --- |
| Qwen3, similarity ≥ 0.55 | 141.6 s | 1/44 / 1/43 | 21/24 / 22/24 | 0.841 / 0.698 |
| Qwen3, similarity ≥ 0.50 (production) | 128.5 s | 0/44 / 0/43 | 17/24 / 19/24 | 0.886 / 0.767 |

- **0.55 misses.** Development: R2-073 "onboarding a client over video without
  meeting them in person" (0.545). Held-out: R2-054 "minister steals state funds and
  hides them abroad" (0.514). Both are paraphrases.
- **Choosing 0.50.** On the development split, 0.50 is the highest threshold on the
  0.05 grid with zero false `no_match`; 0.55 loses one query, 0.60 loses seven. The
  lowest answerable top similarity is 0.545. Off-topic negatives score 0.19–0.50,
  AML-adjacent ones 0.38–0.65.
- **Negatives that still match at 0.50.** Development: FATF grey list, UK NCA, BaFin,
  EU sixth directive, income tax deadline, UK Bribery Act training, AUSTRAC.
  Held-out: Croatia, crypto travel rule, MAS Singapore, ATM limit, GDPR erasure. All
  24 off-topic negatives were rejected.
- **Ranking problem.** Of 43 held-out answerable queries, 33 had a relevant passage
  in the 5 results; the other 10 got results without one. This is a ranking problem,
  not a threshold problem.
- **Not a clean confirmation.** The 0.50 held-out numbers came after the 0.55
  held-out run had been seen. A clean confirmation needs new, unseen queries.

`prepare-knowledge` saved the new configuration in the app store in 2.3 s:
retrieval `526be026980042ccf368b56faf8a8cf2d20ef4747004cafe032fc0297ed488d5`, index
`6201e6d1…` reused (0.0 s). Only a corpus or model change rebuilds the index.
