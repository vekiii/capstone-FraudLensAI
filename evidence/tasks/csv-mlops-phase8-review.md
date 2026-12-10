# Feature 008 Phase 8 review — 2026-12-10

Request: [original prompt](../../prompts/development/2026-12-10-csv-mlops-phase8-review.md).
Reviewed T051–T056 against current spec/plan/contracts and M6 source/receipts.
Root AGENTS, current handoff, constitution and product context reread. Feature
008 explicitly selected; prerequisites passed; checklist 13/13; no hooks.
Clean starting commit: `78768e6b21e0a4a599c57904827bd68d45ef6090`.

## Assessment and changes

| Task | Assessment |
|---|---|
| T051 | Backend/web fixture CI and gated manual model lane existed. **Gap fixed:** the plan's container CI was absent. Added a dependent isolated image-build/recovery/browser job, local image/revision/lock receipts, browser harness typecheck and unconditional project cleanup. Hosted execution is unrun. |
| T052 | Existing pinned multi-stage non-root build, matching allowlists and static-serving checks verified; no runtime/Dockerfile change needed. Local build passed using existing cached locked layers. |
| T053 | Existing bounds/persistence/health verified. **Gap fixed:** the live harness was hardcoded and stopped containers only on success. Added isolated project/port/image/output selection and finally cleanup, with negative scope tests. |
| T054 | Existing real Chrome/CDP fixture harness and prior passing receipt confirmed; reran successfully against this review's independent project. No browser dependency added. Empty lineage remains appropriate for blocked scoring; actual scores/populated lineage remain unverified. |
| T055 | Existing manual runbook and actual compatible-image rollback/backup/history receipts inspected; no missing implementation found. Prior exercise evidence retained; not rerun because this review changes no application/schema code. |
| T056 | Local setup/container/recovery/browser evidence exists and was supplemented here. **Still partial:** no real second contributor supplied their own reproduction or human review. Agent execution cannot complete SC-006. |

The required T028 module selected by T051 also contained latent software defects:
it expected two warm-up rows/one scoreable instead of the actual one/two; then
read `.features` from dictionary rows. Extracted its artifact-free input/vector
preflight so normal fixture CI catches those errors before original artifacts
are available, and fixed both assertions. File-read instrumentation permits only
the reviewed `clean.csv` during that preflight. The actual native-score test still
requires the independent original model/manifest and exact pins, matrix equality,
finite scores and absolute score tolerance <=1e-12.

Removed the test's extra old-API comparison that forged a canonical IBM identity
for a CSV fixture. Direct per-row native prediction versus CSV batch prediction
still supplies the native-score comparison. Existing IBM/CSV namespace inference
regressions passed; no operational namespace guard or scoring implementation was
weakened. T028 remains open for actual original-artifact verification.

## RED, GREEN and local exercise

- Cleanup/scope regression: **5 intended failures**. Injecting a configuration
  failure left the last command at `config --format json`, proving no cleanup;
  missing scope validation failed explicitly. GREEN: five passed after the
  configurable harness and finally cleanup. Initial test drafts hit the missing
  CLI signature; the recorded behavioral RED used the existing entry point.
- Artifact-free required-lane preflight: **1 failure/5 passes** on wrong warm-up
  IDs; after correcting that, **1 failure/5 passes** on dictionary `.features`.
  Both resolved; the preflight does not read any artifact or invoke a native model.
- Final focused regression: **75 passed**, 5.22s, across delivery harness,
  packaging, audit, container health and inference. Ruff and diff checks passed.
  Post-stage tracked-file privacy/generated-output audit passed for 1211 files.
  An earlier command named nonexistent `test_health.py` and ran no tests; the
  corrected command includes the real `test_container_health.py`.
- Explicit required actual-model command: **1 failed**, expected unresolved
  original bundle prerequisite. This is a blocked capability result, never a
  successful model verification or acceptance RED. Model pin remains
  `3b4e4019312d60610dd0094c6697897a061611a60e7777ed7be35e133af9451c`,
  manifest pin `c766e90159a70eff2d1f29d5ff425029af20ff123f1fad08e45f9fc416076d45`.
- Local pinned image build: passed. Inspected selected image:
  `sha256:fa04cc6ee69dce2ae02932abf1d04bb6c7df7d64d7f1ae38e0934cffb33a6310`.
  Build label was explicitly `78768e6` (base revision), not a final-commit source
  attestation. The receipt separately records the full checkout commit and dirty
  state. Application/schema/lock inputs are unchanged from that base; only
  infrastructure/test/docs files changed in this review.
- New isolated `csv-verify-phase8` project on loopback18082: exact mixed/clean
  counts, worker-down queued upload, same-key idempotency, worker return and
  container recreation preserving both reports passed. Both containers used the
  inspected image, UID10001 and read-only roots; memory limits512MiB/1GiB. See
  [container receipt](csv-mlops-phase8-container.json).
- Real Chrome158.0.8127.108: all six fixture stages passed, zero uncaught errors.
  See [browser receipt](csv-mlops-phase8-browser.json). Containers are stopped and
  their new temporary volume retained. Existing user/test projects were not used.

Commands (existing `.cache/t056-venv` is the locked clean environment from the
preceding M6 implementation; no new package/dependency was installed):

```powershell
.cache/t056-venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_delivery_harness.py backend/tests/csv_pipeline/test_packaging.py backend/tests/csv_pipeline/test_delivery_audit.py backend/tests/csv_pipeline/test_container_health.py backend/tests/csv_pipeline/test_inference.py -q -o cache_dir=.cache/phase8-pytest-cache --basetemp=.cache/phase8-final-tests
.cache/t056-venv/Scripts/python.exe -m pytest backend/tests/csv_pipeline/test_actual_model.py -q --maxfail=1 -o cache_dir=.cache/phase8-required-cache --basetemp=.cache/phase8-required
.cache/t056-venv/Scripts/python.exe -m ruff check infra/csv-pipeline/verify_compose.py backend/tests/csv_pipeline/test_delivery_harness.py backend/tests/csv_pipeline/test_actual_model.py
docker --config .cache/docker build --label org.opencontainers.image.revision=78768e6 -f infra/csv-pipeline/Dockerfile -t fraudlens-csv-pipeline:phase8-review .
.cache/t056-venv/Scripts/python.exe infra/csv-pipeline/verify_compose.py --project csv-verify-phase8 --port 18082 --image sha256:fa04cc6ee69dce2ae02932abf1d04bb6c7df7d64d7f1ae38e0934cffb33a6310 --output .cache/phase8-container.json
node evals/csv_pipeline/browser.ts --base http://127.0.0.1:18082 --browser 'C:\Program Files\Google\Chrome\Application\chrome.exe' --output .cache/phase8-browser.json
```

Started/stopped only that project explicitly around the browser run. As in M6,
the host emitted its certificate-store warning during the Python HTTP drill;
all local checks completed. No remote registry publish, workflow dispatch,
deployment, user-volume migration or deletion occurred.

## Remaining limits and next step

Both application lockfiles and package declarations are unchanged. The preceding
M6 full backend **1779 passed/2 existing skips** and web **353 passed** remain
baseline results; this review ran the 75 relevant checks rather than claiming a
fresh full-suite run. New GitHub YAML/job execution and Linux Chrome availability
have not been verified on a hosted runner; commands were exercised locally with
the installed browser. The job checks for Chrome/Chromium and fails if absent.

No original detector, real labels, actual calibration or effectiveness evaluation
was loaded/run. Actual release readiness stays false; T021/T028 and calibration
gates stay open. T056/SC-006 require the real human receipt described in the
[M6 reproduction instructions](csv-mlops-m6-reproduction.md). Obtain and append
that contributor's own scoped output before marking Phase 8 entirely complete.
