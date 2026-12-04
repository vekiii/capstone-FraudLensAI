# Retrieval evaluation set v2 (corpus fraudlens-aml-knowledge-v2)

99 English search queries for measuring BM25, dense and hybrid retrieval over corpus
v2. Frozen on 2026-12-04: `protocol.json` holds the SHA-256 of the questions and the
labels, and the benchmark refuses to run if either file changed.

| | Development | Held-out |
| --- | --- | --- |
| keyword (short term query) | 12 | 12 |
| question (natural question) | 17 | 17 |
| paraphrase (investigator wording, few shared terms) | 15 | 14 |
| negative, off-topic | 3 | 3 |
| negative, AML topic not in the corpus | 3 | 3 |

- `inputs/questions.json`: id, split, category and query only.
- `reference/labels.json`: the expected answers. Only the benchmark reads them, never
  runtime retrieval.
- `configurations/granite-r2-hybrid.json`: the comparison model. The production
  configuration is `data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json`.
- `results/`: benchmark output, one file per run.

## Relevance

A label lists targets. A passage is relevant if it is in the target document, in the
target section when one is given, and contains the target phrase when one is given
(case-insensitive, whitespace-normalized). Phrases select the right passage inside
long sections, such as a single red flag in FFIEC Appendix F. Labels use documents and
sections rather than passage IDs, so they survive chunker changes. Negative queries
have no targets; the expected result is `no_match`.

## Run

```powershell
Copy-Item data/processed/investigations.sqlite data/processed/eval-retrieval-v2.sqlite
$env:PYTHONPATH = 'backend/src'
uv run --locked --group embeddings python -m fraudlens.investigation.retrieval_benchmark_v2 --store data/processed/eval-retrieval-v2.sqlite --config data/knowledge/fraudlens-aml-knowledge-v2/retrieval.json --config evals/retrieval-v2/configurations/granite-r2-hybrid.json --output evals/retrieval-v2/results/<name>.json --build-missing-indexes
```

Use a copy of the app store, so comparison indexes do not enter it. On a laptop CPU,
the Granite index takes about 7 minutes the first time. The Qwen3 index already
exists in a prepared app store. Query embeddings take about 0.5 s (Qwen3) and 0.08 s
(Granite).

Reported per split and category: Hit@1/3/5/10 and MRR@10 over the methods' rankings
(BM25 baseline, BM25 english_coverage_v5, dense, hybrid). Also reported: the
end-to-end result with each configuration's thresholds and K=5, threshold sweeps on
the development split, latency, and provider bytes per passage.

## Rules

Tune thresholds, K and model on the development split. Report the held-out split for
the configuration you choose, and do not tune on it. To change questions or labels,
create a v3 set.

## Limits

- Claude wrote the questions and labels, and also set the current thresholds on
  separate probe queries. No person has reviewed the set. It is not independent of
  the system's author.
- Alternative relevant sections were found by searching the corpus for key terms. A
  correct passage that no label lists counts as a miss, so scores are lower bounds.
- One corpus, English only. 87 answerable queries give a margin of about ±10
  percentage points on a per-split rate, so small differences are not meaningful.
