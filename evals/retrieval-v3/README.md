# Retrieval evaluation set v3 (corpus fraudlens-aml-knowledge-v2)

`retrieval-v2` plus 36 negative queries, frozen on 2026-12-04. The 99 v2 queries and
labels are unchanged and keep their ids (`R2-*`). The new negatives are `R3-*`. With
48 negatives against 87 answerable queries, rejection rates move in steps of about 4
points per split instead of 17.

| | Development | Held-out |
| --- | --- | --- |
| keyword | 12 | 12 |
| question | 17 | 17 |
| paraphrase | 15 | 14 |
| negative, off-topic | 12 | 12 |
| negative, AML-adjacent, not in the corpus | 12 | 12 |

AML-adjacent negatives ask about other countries' rules (BaFin, MAS, AUSTRAC, the UK
NCA, EU directives), banking topics outside AML (PINs, ATM limits, Basel III, IFRS 9,
PCI DSS) and consumer finance. Each topic was checked to be absent from the corpus by
searching its key terms.

Layout, relevance rule and command are the same as
[retrieval-v2](../retrieval-v2/README.md); add `--set evals/retrieval-v3`.

## Results

- `results/2026-12-04-qwen3-dense055-heldout.json`: Qwen3, similarity ≥ 0.55. This was
  the configuration chosen on v2 development; one answerable held-out query got
  `no_match`.
- `results/2026-12-04-qwen3-dense050.json`: the production configuration, similarity
  ≥ 0.50, chosen on v3 development (the highest threshold with no false `no_match`).
  The held-out split had already been seen in the 0.55 run, so this held-out result
  is not a clean confirmation.

## Limits

Same as v2: AI-authored, not reviewed by a person, labels are lower bounds. A clean
held-out confirmation of 0.50 needs new queries that nobody has scored yet.
