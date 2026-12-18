# Validation quickstart and planning snapshot

The instructions below originated during planning on 2026-12-07; no application checks ran during that planning step. As of 2026-12-10, the CSV CLI/routes/tests/container files exist and scoped local fixture checks have run. Use [the delivery runbook](../../docs/csv-mlops-delivery.md) and [final review](../../evidence/tasks/csv-mlops-final-review.md) for executed commands and limits. Operator calibration/performance execution, actual model and human gates remain open in tasks.md. Run from repository root on `feature/csv-mlops-pipeline` with supported Python3.14/Node24/uv and Docker only for M6.

## Feature selection and planning inspection

```powershell
$env:SPECIFY_FEATURE_DIRECTORY = 'specs/008-csv-mlops-pipeline'
$env:SPECIFY_FEATURE_NO_PERSIST = '1'
powershell -NoProfile -ExecutionPolicy Bypass -File .specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks
```

## M1: model-independent upload and quality

After the future M1 tasks create the runtime:

```powershell
uv sync --locked --group dev
npm.cmd --prefix web ci
$env:CSV_PIPELINE_ENABLED = 'true'
uv run --locked uvicorn fraudlens.main:app --app-dir backend/src --host 127.0.0.1 --port 8000
```

Separate worker terminal with same configuration:

```powershell
$env:CSV_PIPELINE_ENABLED = 'true'
uv run --locked python -m fraudlens.csv_pipeline.cli worker
```

Start existing React dev server: `npm.cmd --prefix web run dev`. Open `/data`, upload reviewed `data/fixtures/csv_pipeline/mixed-quality.csv`, poll, inspect reasons, reload. Verify exact expected fixture ledger, idempotent retry, changed-key-content conflict and disabled/missing-worker states. Invalid row values and account details must not appear in error text. Model files are unnecessary. Demonstrate header-only, invalid header, broken quoting, size cap, queue cap and saved quality after restart. Record workstation and 10k-record quality timing <=30s, not an invented benchmark.

## M2/M3: preparation, actual inference and lineage

Use clean fixture spanning >24h with explicit continuous coverage bounds. Verify UTC ordering, inclusive t-24h edge, excluded equal-time peers, first-24h warm-up, rejection/coverage scoring blocks. Feature count/order and bank/currency separation must match independent expected vectors.

For actual scoring, resolve B1/B3/B4 first. Obtain original model and manifest, hash bytes in PowerShell before registration and compare both exact pins in inspection.md; install the committed ML group only during implementation: `uv sync --locked --group dev --group ml --python 3.14.10`. Future operator CLI registers the verified bundle and explicitly activates a raw-only CSV release. It does not change existing APP_MODE/model snapshots. Score eligible rows and compare frozen preprocessor matrices exactly and native scores within absolute1e-12; missing/corrupt models return unavailable. Open prediction lineage, reproduce semantic digest, deliberately change a temporary input/config and verify mismatch without altering originals.

Planned focused command: `uv run --locked --group ml pytest backend/tests/csv_pipeline -q`. A required actual-artifact lane must fail if approved artifacts are missing. Keep standard fixture tests and the explicitly selected actual-artifact test module separate; standard CI cannot claim the latter passed.

## M4: calibration and evaluation

Implementation commands and exact restricted-file shapes are now documented in
[the operator guide](../../docs/csv-mlops-restricted-execution.md), including
`freeze-execution` before the existing calibrate/evaluate commands. The planning
description below retains the actual-data readiness boundary.

Resolve B2 before opening labels or running actual calibration. Freeze protocol per contracts, use new disjoint fit/eval targets and record exclusions from base fitting/selection/old evaluation. Run `freeze-calibration`, `calibrate`, then separately authorized `evaluate` using planned CLI. Check detector before/after hashes, no evaluation fit calls, a>0, convergence, aggregate comparison and reliability counts. Never re-run consumed T230 or reuse validation. Rejected candidate stays recorded; accepted candidate needs explicit release activation. Browser receives aggregates only. No actual eligible datasets currently established.

## M5: monitoring

Explicitly register immutable version-matched baseline. Compare >=1000-row identical and shifted controlled batches, expect distance0 vs threshold warning. Missing baseline/small batches/mismatched versions produce defined reasons. Stop worker, inspect queue/operational status, restart and verify retry without duplicate outputs. Missing labels must display performance unavailable; separate authorized delayed-label evaluation never fits or promotes a model.

## M6: checks, containers and peer reproduction

Planned standard checks: `uv run --locked --group dev --group ml pytest backend/tests --ignore=backend/tests/csv_pipeline/test_actual_model.py`, `uv run --locked ruff check backend`, `npm.cmd --prefix web run test -- --run`, `npm.cmd --prefix web run build`, `git diff --check`. The explicitly excluded actual-model module runs in the separate required release lane: `uv run --locked --group dev --group ml pytest backend/tests/csv_pipeline/test_actual_model.py -q`. Standard success does not establish real-model release readiness. Record actual scoped failures/skips separately from success.

Future commands: `docker compose -f infra/csv-pipeline/compose.yaml build`, then `docker compose -f infra/csv-pipeline/compose.yaml up -d`. Repeat browser upload/quality and persistence/restart with loopback publishing and model mounts absent; dedicated artifact lane adds original model read-only. Do not execute volume deletion/reset as part of reproduction. A second contributor follows these instructions and records their own output and scope. Local CD activates a verified image/digest only on explicit operator request, checks compatible schema/backups and retains prior image/release for rollback; no automatic remote publish/deploy.
