# Retrieval evaluation v2: BM25, dense and hybrid — 2026-12-04

Branch `feature/rag-corpus-v2`. Nothing committed. Instruction 8 in the
[prompt record](../../prompts/development/2026-12-03-rag-corpus-v2.md). Set and rules:
[evals/retrieval-v2](../../evals/retrieval-v2/README.md). Full output:
[results JSON](../../evals/retrieval-v2/results/2026-12-04-qwen3-vs-granite-r2.json).
Machine: laptop CPU, torch 2.15.0+cpu (now from the PyTorch CPU index), 10 threads.

## What was built

- `evals/retrieval-v2`: 99 queries (87 answerable, 12 negative), 50 development and
  49 held-out, stratified by category. Questions are in `inputs/`, labels in
  `reference/`, and both SHA-256 values are frozen in `protocol.json`. Every label
  matched at least one passage of corpus `corpus_c6318733…` before freezing.
- `retrieval_benchmark_v2.py`: runs the app's own functions (`bm25_ranked`,
  `dense_ranked`, `candidates`, `adequate`). For this, `retrieval_hybrid.py` was split
  into candidates, adequacy selection and result, without behavior change: hybrid 24,
  v2 integration 2 and real-model 6 tests passed.
- Tests: `test_retrieval_benchmark_v2.py`, 11 passed. They cover the relevance rule,
  Hit@k and MRR, the sweep, rejection of changed set files, and that `inputs/`
  carries no labels.
- `pyproject.toml`: torch is a direct dependency of the `embeddings` group, taken from
  the PyTorch CPU index; the lock has no CUDA packages.

## Time on CPU

Before the run, a 48-passage sample was timed. Qwen3 took 88.1 s (about 26.5 minutes
extrapolated to 868 passages); its index already existed in the app store. Granite
took 24.5 s (about 7.4 minutes). The full run took 518.5 s, of which the Granite
index took 410 s. Query embedding: Qwen3 median 399 ms, Granite 63 ms. BM25 took
about 110 ms per query, and dense search over the matrix 1.5 ms.

## Ranking (no thresholds), answerable queries

| Method | Dev Hit@5 | Dev MRR | Held-out Hit@5 | Held-out MRR | All Hit@1 | All Hit@5 | All Hit@10 | All MRR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 baseline | 0.773 | 0.611 | 0.605 | 0.470 | 0.414 | 0.690 | 0.770 | 0.541 |
| BM25 english_coverage_v5 | 0.636 | 0.561 | 0.605 | 0.471 | 0.437 | 0.621 | 0.678 | 0.517 |
| Dense Qwen3 | 0.909 | 0.842 | 0.744 | 0.693 | 0.713 | 0.828 | 0.897 | 0.769 |
| Dense Granite R2 | 0.955 | 0.847 | 0.791 | 0.692 | 0.690 | 0.874 | 0.897 | 0.770 |
| Hybrid Qwen3 (production) | 0.886 | 0.811 | 0.767 | 0.628 | 0.632 | 0.828 | 0.908 | 0.721 |
| Hybrid Granite R2 | 0.955 | 0.863 | 0.814 | 0.686 | 0.701 | 0.885 | 0.919 | 0.775 |

Hit@5 by category (all splits): keyword: dense and hybrid 1.00, BM25 0.83–0.92.
Question: dense and hybrid 0.94–0.97, BM25 0.82–0.85. Paraphrase: hybrid Granite 0.69,
dense Granite 0.66, Qwen3 0.55, BM25 0.14–0.38.

With 87 answerable queries, one query is 1.1 percentage points, and differences under
about 10 points are within noise. Held-out is lower than development for every
method.

## End to end (each configuration's thresholds, K=5)

| Configuration | Answerable with a relevant hit | Answerable with no_match | Negatives rejected |
| --- | --- | --- | --- |
| Qwen3 production thresholds | 0.759 (66/87) | 5 | 7/12 |
| Granite with Qwen3 thresholds (not calibrated) | 0.885 (77/87) | 0 | 1/12 |

## Thresholds (development only: 44 answerable, 6 negatives)

Top similarity of negatives: Qwen3 0.33–0.65, Granite 0.68–0.89. Lowest top
similarity of an answerable query: Qwen3 0.51, Granite 0.74. Granite's scores do not
separate unanswerable queries.

Pareto points for Qwen3. The lexical threshold never helped; the best points use the
dense threshold alone, with the known-term guard:

| Dense ≥ | Hit@5 | Negatives rejected |
| --- | --- | --- |
| 0.65 | 0.636 | 6/6 |
| 0.55 | 0.841 | 5/6 |
| 0.50 | 0.886 | 4/6 |
| current: BM25 ≥ 5 or dense ≥ 0.60 | 0.795 | 4/6 |

Pareto points for Granite: dense ≥ 0.85 gives 0.795 and 4/6; ≥ 0.75 gives 0.932 and
3/6.

## Development-only checks of the hybrid itself

| Lexical side | RRF k | Qwen3 Hit@5 / MRR | Granite Hit@5 / MRR |
| --- | --- | --- | --- |
| english_coverage_v5 (current) | 60 | 0.886 / 0.811 | 0.955 / 0.863 |
| english_coverage_v5 | 20 | 0.909 / 0.816 | 0.955 / 0.854 |
| baseline | 60 | 0.795 / 0.760 | 0.818 / 0.785 |

The current lexical variant stays; k makes little difference.

## K

Provider bytes per passage: median 2,155 B, max 3,043 B. Going from K=5 to K=10 adds
3–8 points of Hit (all splits) for about 11 KB more per search, and the `SearchResult`
contract allows at most 5 hits. Going to K=3 loses about 5 points.

## Limits

- Claude wrote the queries and the labels. They are AI-authored and not reviewed by
  a person, and the same author set the thresholds on separate probe queries.
- Labels were completed by searching key terms, so a correct but unlisted passage
  counts as a miss. Scores are lower bounds.
- Only 6 negatives per split, so rejection rates move in steps of 17 points.
- Both configurations' held-out numbers were computed in the same run as development.
  Threshold choices should use development only; then run held-out once for the
  chosen configuration.
- No live provider call; report quality is not measured here.
