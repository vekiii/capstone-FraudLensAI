# Implementation Plan: Data Coverage & Upload History

**Branch**: `feature/document-provenance-overview` | **Date**: 2026-12-10
**Spec**: [spec.md](spec.md)

## Summary

Add a metadata-only dashboard over existing CSV and RAG records, with explicit
expectations and a centralized deterministic coverage service. Reuse uploads,
workers, predictions and knowledge publication. Preserve historical unknowns.

## Technical Context

Python 3.14, existing FastAPI/Pydantic/SQLite; React 18, TypeScript, Vite 8.
Existing pytest/Vitest/Ruff/tsc/build. Local Windows/Linux educational application.
No new dependency. Metadata pages limited to 100 rows; exports cap 10,000; expected
calendar at most 120 periods; RAG corpus already bounded to 200 passages.
Bulk SQL queries and indexes prevent per-row queries. No raw-source scans.

## Constitution Check

I: User explicitly requests this metadata page within existing AML workflows; no
excluded technique. II: spec/design/tasks precede code. III: intended RED fixtures
before critical service work. IV/V: deterministic calculations, unknown facts stay
unknown. VI: no analyst decision automation. VII: no labels/model/evaluation reads.
VIII: versioned API, replaceable store boundaries. IX: original request/evidence/
handoff and accurate test receipts. X: reuse stores and pipelines, no new platform.
Pre-design and post-design: PASS; human review remains pending.

## Project Structure

- `backend/src/fraudlens/coverage/{models,service,api}.py`: contracts, bulk projections,
  period calculation, safe API and exports.
- `backend/migrations/csv_pipeline/V007__coverage.sql`: metadata/expectation/
  association/audit tables and status triggers; no destructive/backfill assumptions.
- `csv_pipeline/repository.py` and `api.py`: atomically preserve initial filename
  metadata with jobs. `investigation/knowledge.py`: additive publication receipt.
- `main.py`: coverage router registration; preserve existing exception envelopes.
- `web/src/coverage/{api,contracts}.ts`, `pages/Coverage.tsx`, `styles/site.css`:
  filters, six views, summary, matrix, accessible details, config and exports.
- `backend/tests/coverage/`, `web/tests/coverage.test.tsx`: critical and UI tests.
- Feature docs, original prompt, `evidence/tasks/data-coverage-history.md`, handoff.

## Architecture and migration strategy

Add only metadata storage to CSV database. Knowledge read is separate, read-only,
metadata-only bulk query; disabled/missing store explicitly reported. SQL temporary
projection supports filtering/sorting/paging consistently, without N+1 queries.
All routes enforce existing local guard; writes also enforce CSV origin/client
controls. Identity headers are never trusted. No tenant system exists to extend.

Coverage service considers exact entity/source/category associations, interval
containment and latest linked versions. Prediction counts and preparation coverage
must establish full period execution; readiness and execution remain distinct.
Quarter/year grouping combines all configured subperiods conservatively. New
relevant associations or data revisions invalidate earlier execution. No generic
manual completed flag or invented screening pipeline.

## Implementation sequence

Eight requested phases in tasks.md, with US1 history, US2 coverage, US3 dashboard.
Tests precede affected behavior. Run scoped regressions then frontend tests/build;
update docs/evidence and converge against all FR/SC/stories. No commit or push.

## Complexity Tracking

No constitution exception. Additive projection/expectation tables are needed because
existing stores lack filename provenance and expected-period semantics.
