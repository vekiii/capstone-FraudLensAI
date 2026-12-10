# Evidence: Cases RAG explanation (2026-12-10)

Commands run and observed results. One contributor, one Windows machine; not a second-person reproduction.

| Check | Command | Result |
|---|---|---|
| New + existing Cases tests | `npm run test --prefix web -- --run --maxWorkers=2 tests/cases-insights.test.tsx tests/cases-page.test.tsx tests/model-case-bridge.test.tsx` | 17 passed |
| Full web suite | `npm run test --prefix web -- --run --maxWorkers=2` | 372 passed, 26 files |
| Typecheck / build | `npm run typecheck --prefix web`, `npm run build --prefix web` | passed |
| Knowledge store | `python -m fraudlens.investigation.cli prepare-knowledge ...` (ignored `data/processed/`) | corpus published, 6 documents |
| Live API via Vite proxy | `GET /api/knowledge/documents`, `GET /api/knowledge/search?q=score explanation synthetic simulated fixture&corpus=...`, `GET /api/cases/CASE-001` | search `matched`, 4 hits with sources; case detail returned |

Notes
- Running the full suite with default worker count caused jsdom worker start timeouts on this
  machine (environmental); `--maxWorkers=2` passes.
- Browser verification was attempted but Chrome remote debugging was unavailable, so no
  screenshot or visual/assistive-technology review exists. Pending human review.
- Dataset-mode (`contract_version: 2`) rendering is covered by jsdom tests with the shared
  fixture only; no live dataset run was performed.
- No model, retrieval-quality or fairness evaluation was performed. Synthetic fixture and
  simulated corpus checks are not model evaluation.
