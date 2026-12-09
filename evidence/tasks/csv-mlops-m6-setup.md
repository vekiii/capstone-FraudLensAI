# T051–T053 delivery setup evidence — 2026-12-10

Request: [original prompt](../../prompts/development/2026-12-10-csv-mlops-t051-t053.md).
Implementation guidance: speckit-implement, selected feature 008, no new plan.
Root AGENTS/current handoff and relevant spec/design/contracts were read. The
requirements checklist passed 13/13; no extension hooks were configured.
Prerequisite script initially hit execution policy; process-only
`powershell -NoProfile -ExecutionPolicy Bypass -File ... -Json -RequireTasks -IncludeTasks`
with `SPECIFY_FEATURE_DIRECTORY=specs/008-csv-mlops-pipeline` and
`SPECIFY_FEATURE_NO_PERSIST=1` succeeded. No persistent machine policy changed.
Branch base was `8ed09cd`, initially clean; platform branch/user work preserved.

## T051 — Fixture CI and separately gated model lane

Extended standard CI to pin Python 3.14.10 / Node 24.21.0 / uv 0.13.8, execute
scoped/full backend and web regression/typecheck/build, operational label-boundary
checks, lock/output hygiene and a safe private/generated-file audit. The exact
actual-model module exclusion is explicit in every standard pytest invocation;
an always-run message identifies actual model, effectiveness and browser/peer
coverage as unverified. No original-artifact substitution or skip fallback.

The manual workflow has a main/repository guard, protected environment and
dedicated trusted self-hosted Linux runner. A read-only externally provisioned
original bundle is linked into its expected ignored location; missing files fail
before the explicitly selected required T028 module. No PR trigger, label access,
calibration, promotion, remote image publishing or deployment. GitHub Actions was
not dispatched; runner/environment setup and actual-model parity remain external
unverified prerequisites, described in the infrastructure README.

Audit RED: 17 explicit missing-audit failures, normal collection. GREEN: 17 passed.
The actual tracked-file audit passed (1183 tracked files at that checkpoint),
without exposing private contents. It checks generated/private path classes and
private-key material; functional label-isolation tests supply the CSV boundary
checks rather than treating every source occurrence of the word label as a leak.

Full-suite diagnostics found an existing duplicate `test_evaluation.py` basename.
Importlib mode resolves that, with explicit legacy helper directories. A subsequent
Windows attempt using the pytest executable lacked the repository module root
for three spawned worker test targets; `python -m pytest` fixes those. The separate
synthetic resource-guard subprocess also needs an absolute PYTHONPATH inherited
from the CI job. No acceptance test was removed or weakened to fix invocation.

## T052 — Non-root build and opt-in static serving

Verified official image manifests through the authenticated Docker registry API;
sandbox socket access initially failed, escalation succeeded. Digests were then
pulled and runtime versions observed: Python 3.14.10 and Node v24.21.0. Dockerfile
frontend digest was resolved by BuildKit and pinned too; exact pins are recorded
in [infrastructure README](../../infra/csv-pipeline/README.md).

Multi-stage build uses locked npm/uv inputs, reuses existing runtime groups and
copies only reviewed source, schemas, public assets and existing synthetic
case/simulation fixtures. Runtime is UID/GID10001. The allowlist is mirrored in
Dockerfile.dockerignore because the build context is the repository root; private
raw/processed/evaluation data, actual models/labels, secrets, caches, Git and local
dependencies are excluded. No detector fit or artifact loading during build.

Static delivery is explicitly enabled by CSV_PIPELINE_WEB_ROOT, and runs only
after an ordinary routing 404. It preserves API errors, method negotiation,
missing asset 404s and dot/traversal privacy; existing dev startup remains
unchanged when unset. Packaging RED: 7 missing-serving/startup-validation failures,
8 existing safe behaviors passed. GREEN: all 15 integration cases passed.

The first real image startup exposed jsonschema misclassified as dev-only and
missing import-time contract schema files. Moved the existing jsonschema[format]
requirement to runtime and admitted only the six required contract JSON files.
`uv lock --offline` failed because metadata was not cached; authorized `uv lock`
succeeded, retaining all 56 package versions/distribution hashes (root dependency
metadata plus tool-generated lock revision changed). No new package was added.
Existing reviewed synthetic simulation fixtures were included explicitly so its
existing API still works; they are separate from CSV/model calibration labels.

Final local image (working tree including these tasks, not a remotely published
or commit-attested release):
`sha256:640f105de3998d4f83ff3e32d3a801ebb340b0206d968b448d4bef76f7427523`.
Runtime inspection: UID10001, Python3.14.10, LightGBM4.7.0; no root .env, Git,
backend tests, local node_modules or raw/evaluation data present. The build uses
libgomp1=12.2.0-14+deb12u1 (observed then pinned). One diagnostic used python in
the Node-only base and correctly failed; corrected node --version succeeded.

## T053 — Bounded Compose and durable live HTTP check

Default services are app plus the same-image worker, loopback-only publish, one
shared named local volume, independent SQLite/blob sibling roots, no artifact or
label mounts. UID10001, read-only roots, dropped capabilities/no-new-privileges,
one CPU/128 PIDs each; app512MiB, worker1GiB, bounded /tmp and log rotation.
App health probes the API and operations; worker has an atomic heartbeat whose
150s freshness covers the bounded120s stage. Freshness is operational only,
never proof of model readiness. Heartbeat RED: 10 missing-probe failures; GREEN:
10 passed, including expiry/future/invalid/oversize/unknown-field cases.

Optional compose.model.yaml was parsed and inspected only: it retains the state
volume and adds a read-only model bind per service. No model directory was
actually mounted/read, and it cannot alter APP_MODE or register/activate anything.

Docker Desktop was initially stopped. Starting its installed executable hidden
and escalating engine access made Linux/amd64 Engine28.3.2 / Compose2.39.1 usable;
no Docker credentials were read (`--config .cache/docker`). A first app instance
restarted on the missing runtime dependency; corrected build became healthy.
Only isolated project csv-t051-t053 on 127.0.0.1:18080 was started/stopped/recreated.

Live [verification harness](../../infra/csv-pipeline/verify_compose.py) passed:

| Check | Observed result |
|---|---|
| Built UI/API | /data HTML200, cases200, simulation scenarios200, unknown API JSON404 |
| Mixed fixture | 4 source; 1 accepted, 2 rejected, 1 duplicate |
| Worker stopped | clean upload remained queued; repeated same key returned same job |
| Worker restart | clean job succeeded; 3 accepted, no rejections/duplicates |
| Container recreation | both reports exactly preserved on the same named state volume |
| Runtime | both healthy; identical image; non-root, read-only root |
| Limits | app536870912 bytes; worker1073741824 bytes |
| Model | model_ready=false; active CSV release null; no labels/models accessed |

Safe ignored receipt: `.cache/t053-verification-3bec8f17fec149e593637f1e5d60ea98.json`.
Project containers were stopped at the end; named volume
`csv-t051-t053_pipeline-state` retained. No volume deletion, user server stop,
merge/reset, remote push, external deployment or later task execution occurred.
This is live HTTP/container evidence, not a browser or second contributor check.

## Commands and final verification

```powershell
$env:UV_CACHE_DIR='.cache/uv'
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t051-green backend/tests/csv_pipeline/test_delivery_audit.py -q
uv run --locked python infra/csv-pipeline/audit.py
uv run --locked pytest -p no:cacheprovider --basetemp=.cache/pytest-t053-green backend/tests/csv_pipeline/test_container_health.py backend/tests/csv_pipeline/test_packaging.py backend/tests/csv_pipeline/test_delivery_audit.py -q
# 42 passed.
npm.cmd --prefix web test -- --run --reporter=dot
npm.cmd --prefix web run build
# 350 web tests passed; TypeScript/Vite build passed (existing nonfatal warnings).
$env:CSV_PIPELINE_PORT='18080'
$env:CSV_PIPELINE_IMAGE='fraudlens-csv-pipeline:t051-t053'
docker --config .cache/docker compose --project-name csv-t051-t053 -f infra/csv-pipeline/compose.yaml config --format json
docker --config .cache/docker compose --project-name csv-t051-t053 -f infra/csv-pipeline/compose.yaml build --progress plain
docker --config .cache/docker compose --project-name csv-t051-t053 -f infra/csv-pipeline/compose.yaml up -d --wait --wait-timeout 60
uv run --locked python infra/csv-pipeline/verify_compose.py
# All live checks above passed; harness ends with project-scoped stop.
uv run --locked ruff check backend/src/fraudlens/csv_pipeline backend/src/fraudlens/main.py backend/tests/csv_pipeline infra/csv-pipeline
# Passed.
```

Final full backend command (matching CI's module launch/helper paths and an
absolute inherited source path for subprocesses):

```powershell
$env:PYTHONPATH=Join-Path (Get-Location) 'backend/src'
uv run --locked --all-groups python -m pytest -p no:cacheprovider --basetemp=.cache/pytest-t051-full-supported backend/tests --import-mode=importlib -o 'pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration' --ignore=backend/tests/csv_pipeline/test_actual_model.py -q --tb=short
# 1779 passed, 2 skipped, 6 existing LightGBM deprecation warnings (376.34s).
uv run --locked python -m pytest -p no:cacheprovider --basetemp=.cache/pytest-t051-labels backend/tests/csv_pipeline -q -k 'labels or leakage or isolation' --ignore=backend/tests/csv_pipeline/test_actual_model.py
# 21 passed / 352 deselected (15.14s).
uv run --locked python -m pytest -p no:cacheprovider --basetemp=.cache/pytest-t051-skips backend/tests/unit/test_artifacts.py backend/tests/integration/test_results_api.py -q -rs
# 27 passed / 2 skipped: Windows symlink creation unavailable; local frozen
# original model/manifest/authorized aggregate reports unavailable.
```

The earlier entrypoint run had 1775 passes / 4 subprocess failures / 2 skips;
module launch resolved the 3 worker-target imports, and inherited PYTHONPATH
resolved the remaining existing synthetic resource-guard subprocess import.
The final run removed no tests. Existing unit tests fit tiny invented diagnostic
models as software checks; no original detector, real label partition, frozen
holdout or authorized calibration/evaluation was loaded or rerun. The 2 existing
skips are **unverified**, not passes; the explicitly excluded T028 module remains
a distinct required failure-on-absence lane. CI prints skip reasons with -ra.

Actual applied Docker limits were inspected: both NanoCpus=1000000000,
PidsLimit=128, ReadonlyRootfs=true, CapDrop=[ALL]. A clean runtime import with
network disabled and a read-only root succeeded without pytest/ruff installed;
root .env and evaluation inputs were absent. Final Compose policy also prohibits
implicit application-image pulls; build locally before startup. No verification
volume was deleted.

Measured input-file SHA-256 (working-tree bytes used by this build):

- pyproject.toml: `771299201c21cc1b8d04df5233d6a9e128d957e1a8622757fb34e0699e8c6cb8`
- uv.lock: `d3673491e9c1b0e5080f121486f8379b95426215ce7a52a1e4127c6768a928e1`
- web/package-lock.json: `f385bd7caffd10d7d188d262d34191d2e3eb811dfaf63e957bac20e90bf0540a`

T051–T053 implementation/local checks are complete. GitHub-hosted CI itself,
the trusted release runner/environment and actual-model parity were not run or
provisioned here. T054–T056 were not started; no browser or peer claim follows.
Original-model CI/T028 and B2/calibration/authorized-performance executor,
T049/T050 browser work, T054–T056 browser/CD/peer work remain open and separate.
