# Implementation Plan: CSV and Frozen-Model MLOps Pipeline

**Branch**: `feature/csv-mlops-pipeline` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)
**Baseline**: local main `156e25b524f035522c228d64ce824065c3890939`
**Input**: `/specs/008-csv-mlops-pipeline/spec.md`

## Execution status (2026-12-10)

This plan preserves its 2026-12-07 design and planning-time statements. The
operational fixture slices now exist, with local runtime/container/browser
receipts. The sections labeled proposed/future and the constitution table below
are planning snapshots. Current completion and remaining operator execution,
actual-model/calibration and human gates are tracked in tasks.md, next_work.md
and the final review; design intent alone is not an execution receipt.

## Summary

Extend the existing Data page with CSV upload, durable row quality reports, preparation, verified frozen-model batch inference and stored lineage. Add local model/calibrator versioning, strictly independent score calibration/evaluation and batch monitoring. Start with a complete upload-to-quality journey requiring no model. Use local SQLite/files and one worker; exclude Kafka, Spark, Kubernetes and distributed services.

Main inspection occurred before design: [inspection.md](inspection.md). Research, tradeoffs and primary documentation: [research.md](research.md). Runtime/readiness blockers: [blockers.md](blockers.md). Full lifecycle: [architecture.md](architecture.md).

## Technical Context

**Language/Version**: Python 3.14; actual model runtime exactly 3.14.10 per existing loader. TypeScript and React18 on Node24.

**Primary Dependencies**: Existing FastAPI/Pydantic/Uvicorn; standard csv, sqlite3, Decimal, hashlib and JSON; existing LightGBM4.7.0/sklearn1.9.1 and locked numeric dependencies; existing React/Vite/Vitest. No new serving/data platform dependency. Dependency/image pins must be resolved and locked during implementation, not guessed in this plan.

**Storage**: Dedicated local SQLite at `data/processed/csv-mlops/pipeline.sqlite`; immutable local raw/canonical/features/predictions/manifests. Existing investigation SQLite and research snapshots unchanged.

**Testing**: pytest/httpx/jsonschema, Vitest and existing browser tooling; test-first business behavior including contracts, negative cases, leakage, temporal edges and fault/retry. Separate real-artifact parity lane. No tests executed by planning.

**Target Platform**: Windows PowerShell native development and local Linux containers; loopback single operator, one worker. Filesystem atomic rename on one local volume; no network filesystem assumptions.

**Project Type**: Existing web application with additive API/worker package and operator CLI.

**Performance Goals**: Quality report for10k records <=30s after upload on recorded reference workstation; individual stage deadline120s; peak total worker memory <=1GiB including model; record actual machine and measured values.

**Constraints**: Upload10MiB/100k records/64KiB fields; one leased active worker run, pending/running jobs <=10; >=512MiB free-space preflight; transactional publication; no detector training or holdout reuse. Exact scalar/entity constraints in [data-model.md](data-model.md).

**Scale/Scope**: Six demonstrable slices; no new screen necessary (extend Data page). Actual raw scoring blocked on B1/B3/B4; calibration on B2. Missing bytes do not block upload/quality/feature preparation.

## Constitution Check

Pre-research and post-design checks against constitution1.0.0:

| Principle | Design alignment / gate |
|---|---|
| I Team-controlled scope | Current request authorizes planning for this local CSV workflow only. Record benefit: completes user-facing ingestion/scoring journey. Estimated work below; no out-of-course distributed infrastructure selected. No claim of a new team-wide implementation approval |
| II Specification first | spec -> plan/design -> tasks -> read-only analyze; implementation explicitly excluded |
| III Test first | Ordered RED/GREEN tasks for critical behavior and meaningful negative/regression checks; failed artifact positives stay open |
| IV Deterministic behavior | Parsing/validation/features/calibration arithmetic/permissions in code; no LLM calls |
| V Verifiable claims | Immutable lineage; no probability-quality claim without eligible independent evidence |
| VI Human decisions | No account actions or new RAG handoff; score review policy unchanged |
| VII Independent evaluation | Operational schema excludes labels; restricted evaluation only; new disjoint fit/eval data; consumed test/reused validation excluded |
| VIII Replaceable contracts | Stable HTTP/event/feature/vector interfaces and explicit fixture vs actual-model states |
| IX Reproducibility | Source/code/config/lock/environment hashes, receipts, sanitized evidence and original prompt; generated/private data ignored |
| X Minimum complexity | Existing web/API, embedded SQLite/local files, one worker; no service cluster |

Design passes planning governance; execution readiness is conditional per blockers. No constitution amendment or exception is proposed. B1/B2 cannot be bypassed for a completion claim.

## Project Structure

### Documentation (this feature)

`spec.md`, `plan.md`, `inspection.md`, `research.md`, `architecture.md`, `data-model.md`, `blockers.md`, `quickstart.md`, `tasks.md`, `checklists/requirements.md`, and `contracts/{api-v1,csv-and-quality-v1,calibration-and-monitoring-v1}.md` under `specs/008-csv-mlops-pipeline/`.

### Source Code (proposed, not created)

- `backend/src/fraudlens/csv_pipeline/`: contracts, settings, repository, blobs, ingestion, quality, preparation, inference, registry, calibration, evaluation, monitoring, api, worker, cli.
- `backend/src/fraudlens/scoring/vector_predictor.py`: shared authenticated numeric predictor extracted with regression, while existing `model_scorer.py` preserves IBM identity checks.
- `backend/migrations/csv_pipeline/`: separate versioned SQLite schema, applied only in future implementation.
- `backend/tests/csv_pipeline/`: fixture, unit, HTTP, SQLite, temporal, isolation, crash/retry and real-artifact verification checks.
- `web/src/csv-pipeline/` API/closed decoders/UI; integrate `web/src/pages/Data.tsx`; `web/tests/csv-pipeline*.test.tsx`.
- `data/fixtures/csv_pipeline/`: small reviewed label-free synthetic CSVs; evaluation test labels private/injected in tests, never served as operational inputs.
- `infra/csv-pipeline/{Dockerfile,compose.yaml,.dockerignore}`; `.github/workflows/csv-pipeline.yml`; `.github/workflows/csv-pipeline-model-release.yml`; optional `.github/workflows/csv-pipeline-local-delivery.yml` is not needed: manual runbook suffices.
- `prompts/development/` and `evidence/tasks/` preserve original requests, actual commands/results and limitations. Persistent blobs/private artifacts remain under existing ignored roots.

**Structure Decision**: Extend actual `web/` application; legacy `frontend/` is not a second implementation target. Add no code from the independent platform branch.

## Implementation phases and milestones

| Milestone | Vertical slice and demonstration | Readiness/dependencies | Planning estimate |
|---|---|---|---|
| M1 / US1 | Browser CSV -> durable quality report -> reload/retry; no model required | Small setup/contracts and dedicated storage | 2-4 contributor days |
| M2 / US2 | Browser preparation -> coverage/features -> raw predictions or precise model-unavailable | M1; feature math independent of model; actual scoring requires B1/B3/B4 | 2-4 days plus artifact wait |
| M3 / US3 | Prediction -> full lineage -> replay comparison; local verified release/rollback UI receipts | M2 prediction contracts; registry essentials introduced in M2 | 1-2 days |
| M4 / US4 | Restricted calibration/evaluation CLI -> aggregate comparison UI -> explicit activation | M2/M3; B2 required for actual data; code can use isolated tests | 2-3 days plus dataset handoff |
| M5 / US5 | Browser drift/quality/operations and optional approved delayed-label aggregate report | M1 for quality; M2 for features/scores, M3 versioning; independent of M4 for raw-only monitoring | 1-2 days |
| M6 / US6 | Locked CI/container build, local startup, fault and peer reproduction; gated real-model release lane | M1 starts standard CI early; full release follows built capabilities | 1-2 days |

Total indicative 9-17 contributor days, excluding unavailable-input waits and human review. These are planning estimates, not commitments or measured duration. No work is claimed implemented by document generation. M1 is the first acceptance target; full end-to-end model/calibration completion must wait for actual prerequisites.

## Verification and delivery policy

Before each slice: read current handoff and selected artifacts; record actual RED cause, GREEN, refactor/regression results and human review in its evidence file; update handoff. Standard CI runs locked bounded synthetic/contract/regression checks with no private model or labels and reports capability coverage. Dedicated manual model-release workflow on an operator-provisioned trusted local runner mounts approved artifacts, never on untrusted PR code; missing inputs fail required verification, never silently skip into full-release success. Calibration lane requires its own frozen protocol/authorization and must never run on every push. No provider calls or frozen T230 reruns.

Container CI builds/tests the bounded data journey, records commit/lock/image digest and publishes a workflow artifact if requested at implementation time; no automatic external deployment. CD is a documented operator-triggered local activation/rollback of that verified image with persistent volumes and database compatibility checks. Remote registry publish/deployment requires a separate explicit user request.

## Complexity Tracking

No unresolved constitution violations. Optional tools evaluated and deferred are documented in research.md. The dedicated SQLite DB isolates application state with less operational cost than a new shared database server.