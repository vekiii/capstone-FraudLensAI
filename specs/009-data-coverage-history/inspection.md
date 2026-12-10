# Repository discovery - 2026-12-10

- React/router/TypeScript/Vite frontend: `web/src/AppRoutes.tsx`,
  `components/SiteFrame.tsx`, `pages/Data.tsx`, `csv-pipeline/*`, `styles/site.css`.
  Reuse actual React architecture rather than older vanilla foundation description.
- FastAPI factory `backend/src/fraudlens/main.py`; opt-in CSV router/settings.
- CSV SQLite `csv_pipeline/repository.py`, migrations through V006: source blobs,
  jobs, datasets, quality row outcomes, preparations and prediction runs. Job times
  are server receipts; filenames and upload actors were never recorded.
- RAG `investigation/knowledge.py`, `store.py`, `retrieval.py`: atomic reviewed
  manifest publication, immutable corpora/documents/passages/configurations.
  No HTTP document upload. Retrieval/review dates are not upload timestamps.
- `investigation/api.py:local_guard` provides loopback scope, not authentication.
  CSV exact loopback origin/client guards exist. No login or tenant domain exists.
- CSV preparation declares UTC coverage; prediction references preparation and
  publishes counts/digests. Warm-up/excluded rows prevent full coverage inference.
  Investigation attempts and reviews concern cases, not whole reporting periods.
- No expected calendar, entity/source association or reporting requirements exist.
  Introduce explicit expectations and associations; never infer expected gaps.
- No source data, evaluation labels, original model or credentials inspected.

The planning research agent could not access tools; parent performed this discovery.
