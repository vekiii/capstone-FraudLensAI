# Cases: model findings, related alerts and RAG explanation

The Cases page (`/cases`, also the published model cases at `/model-cases`) now
separates what the scoring model produced from what reviewed reference sources say.
Everything reuses existing APIs; no backend, contract or schema changed.

## What a case shows

| Section | Source | Calls |
|---|---|---|
| Transaction and risk assessment (existing) | `GET /api/cases/{id}` | existing |
| **Model findings** `MODEL-GENERATED` | The same case detail: score, scorer, and the model/rule explanation items | none extra |
| **Related alerts** (collapsed) | Other listed alerts via `GET /api/cases/{id}` | only when opened |
| **RAG Explanation** `RAG-SUPPORTED` (collapsed) | `GET /api/knowledge/documents` then `/api/knowledge/search` | only when opened |
| AI investigation (existing) | Explicit, separate action; unchanged | unchanged |

### Model findings
- Scope is stated: *individual transaction*, with the recorded amount and score.
- **Flagging reasons** are the scorer's own explanation items, ordered by absolute
  contribution (top 5), with observed value, direction and rule condition when the
  scorer recorded one. Fixture cases show the fixture's explanation sentence.
- If the scorer says the explanation is unavailable (`reason_code`), the page says so
  and lists no reasons. Nothing is inferred.

### Related alerts
A case is a single transaction until related alerts are found. Opening the section
checks up to 25 other *listed* alerts and reports those that share a sender or receiver
account (including reversed roles). It then says either "this transaction plus N related
alerts" or that the case remains a single transaction, together with the scope
("N of M other listed alerts"). This is not a full account history.

### RAG Explanation
Opening the section runs a read-only keyword search over the reviewed corpus. **No AI
provider is called and no spend occurs.**

- The search terms are built only from the case's own fields (score kind, the top
  explanation feature names, payment format, history coverage) and are shown on screen.
- Each hit shows the key statements (exact sentences from the passage that match the
  terms, matches in `<mark>`), the full passage on demand, and its source: title,
  version, origin kind (`official`, `simulated`, `dataset_guide`), jurisdiction, section,
  reviewer and passage id. `https://` sources get an *Open original source* link
  (`rel="noopener noreferrer"`); `local:` sources are labelled as local reviewed sources.
- If nothing matches, or the knowledge store is unavailable, the page says so rather
  than producing an explanation. The model findings stay visible either way.

### How the two are distinguished
- Separate blocks with different left borders and `MODEL-GENERATED` / `RAG-SUPPORTED`
  badges (text, not colour alone).
- RAG text states that passages are general guidance, are not model output, and do not
  establish facts about the transaction. Retrieval is keyword-based, relevance is not
  validated, and ranks are not probabilities.

## Running it locally
The RAG section needs the knowledge store and the investigation feature flag:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'backend/src'
$env:INVESTIGATION_ENABLED = 'true'; $env:INVESTIGATION_PROVIDER = 'test'
.venv/Scripts/python.exe -m fraudlens.investigation.cli prepare-knowledge --manifest data/knowledge/fraudlens-aml-knowledge-v1/manifest.json --store data/processed/investigations.sqlite
```

Start the API with `INVESTIGATION_ENABLED=true` (and `CSV_PIPELINE_ENABLED=true` for the
Data pages). Without the store the RAG section shows its "not available" message.

## Limits
- Passages describe general guidance and dataset limitations; the corpus is small and
  partly simulated, so many cases will return the same general passages.
- "Group of related transactions" means other listed alerts sharing an account, bounded
  to 25 lookups; there is no server-side grouping or account-history API behind it.
- No model, retrieval-quality or accessibility evaluation has been performed; browser and
  screen-reader review remain pending.

## Code
- [caseInsight.ts](../web/src/cases/caseInsight.ts): pure helpers (reasons, query,
  highlighting, shared accounts).
- [CaseInsights.tsx](../web/src/cases/CaseInsights.tsx): `ModelFindings`,
  `RelatedAlerts`, `RagExplanation`.
- [Cases.tsx](../web/src/pages/Cases.tsx): wires them in; `CasesPage` accepts an
  optional `knowledge` client for tests.
- Tests: [cases-insights.test.tsx](../web/tests/cases-insights.test.tsx).
