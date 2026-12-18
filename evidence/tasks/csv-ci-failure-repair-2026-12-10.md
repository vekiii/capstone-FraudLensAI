# CSV pipeline CI failure repair - 2026-12-10

Branch at start: `feature/csv-mlops-pipeline`, clean, HEAD `cd8d909`.
[Request](../../prompts/development/2026-12-10-csv-ci-failure-repair.md).
Read current root handoff, AGENTS, Feature 008 delivery artifacts/FR-015 and
constitution. Existing application behavior and model/release gates are preserved.

## Actual hosted diagnosis

Read the specified runs through GitHub's API using existing credential-manager
authentication. Credentials were never printed or written into evidence. Job logs
were retained only under ignored `.cache/ci-diagnosis/`. Public web access could
not read these pages and `gh` is not installed. The authenticated log redirect
required dropping the Authorization header before accessing signed log storage.

| Run | Commit | Actual failed step | Diagnosis |
|---|---|---|---|
| [48521555756](https://github.com/vekiii/capstone-FraudLensAI/actions/runs/48521555756) | ed7659b | Test frontend | Six assertions expected retired summary/heading/status text from the prior Data UI. Later commits already corrected these. |
| [48554691101](https://github.com/vekiii/capstone-FraudLensAI/actions/runs/48554691101) | d1c1837 | Test existing backend regressions | Four coverage test modules raised `ModuleNotFoundError: No module named 'conftest'` with pytest importlib mode. |
| [48572006349](https://github.com/vekiii/capstone-FraudLensAI/actions/runs/48572006349) | 4ba1d52 | Test existing backend regressions | Same four `conftest` collection errors. |
| [48573862496](https://github.com/vekiii/capstone-FraudLensAI/actions/runs/48573862496) | 7f5b0d0 | Test existing backend regressions | Same four `conftest` collection errors. |
| [48576572719](https://github.com/vekiii/capstone-FraudLensAI/actions/runs/48576572719) | cd8d909 | Verify the real browser fixture journey | Backend/frontend prerequisite and container recovery job stages passed; Chrome timed out on the removed sentence `1 accepted, 2 rejected, 1 duplicates from 4 source rows.` |

Earlier container jobs were skipped because prerequisite validation failed. On #9,
the recorded container receipt passed recovery, idempotency, report persistence,
non-root/read-only and healthy-service checks. Its source/image scope remains #9;
it is not a new container run of this local patch. Its browser receipt had zero
completed stages. The old warm-up sentence was also no longer present in current UI.

## Changes

- Move reusable coverage constants/builders to explicit namespaced `helpers.py`;
  keep only pytest's `client` fixture in `conftest.py`. No application change.
- Remove coverage-directory PYTHONPATH workaround from the workflow and matching
  delivery guide. Other existing legacy test paths remain unchanged.
- Browser journey reads all four labeled count cards and compares exact numeric
  values; reload checks actual result absence. Preparation verifies three table
  rows and exact `Warm-up`, `Scoreable`, `Scoreable` states.
- Reusable standalone DOM predicate has three frontend tests for correct,
  incorrect/missing, out-of-region/stale values and serialization into CDP.
- Strict harness typecheck allows explicit `.ts` module imports with no emit;
  this matches native Node 24 execution and existing web TypeScript configuration.
- No checks skipped, deadlines increased, model expectations relaxed, new
  dependencies/locks, product UI/API/schema changes or workflow permission changes.

## RED and verification

Before changing imports, importlib collection without `backend/tests/coverage` on
PYTHONPATH reproduced the **four intended collection errors**, with 20 tests
collected. Afterward, the identical collection command found **56 tests**, no error.

Commands use existing Python **3.14.10**, Node **24.21.0** and installed locked
dependencies. No dependency installation or resolution was necessary.

- Full backend fixture regression: **1884 passed, 2 skipped, 1 failed**. The local
  invocation omitted the workflow's job-level `PYTHONPATH`; its supervised child
  process consequently could not import `fraudlens`. Rerunning that single check
  with `PYTHONPATH=backend/src` passed (**1 passed**). No product/test change was
  needed for this local invocation error. These are separate runs, not one fully
  green full-suite run. Existing skips require authorized frozen-model aggregates
  and Windows symlink support respectively; existing LightGBM deprecation warnings
  remain.
- Coverage tests under normal pytest imports: **56 passed**. Importlib collection
  also passed as described above.
- Full frontend: **375 passed (27 files)**, including three new browser-contract tests.
- Production build/typecheck: passed; existing large Three.js chunk and existing
  Cases/investigation static/dynamic import warnings remain.
- Strict harness TypeScript: passed with `--allowImportingTsExtensions`; the first
  invocation without this new required flag correctly failed TS5097 and was fixed.
- Ruff (pipeline source/main/pipeline and coverage tests): passed.
- Tracked privacy/generated-output audit: passed (1256 tracked files before patch
  publication). Diff whitespace check: passed after removing a moved-helper EOF blank.

Real browser: installed **Chrome/158.0.8127.108**, fresh temporary profile, isolated
loopback app/worker on port 18093, new synthetic-only SQLite/blob state, packaged
production frontend. All **six stages passed**, zero uncaught exceptions. Current
receipt: `.cache/ci-diagnosis/browser-1796916217214050700/receipt.json`. No original
model, labels, provider calls or existing app/database were used. Isolated app and
worker were terminated after the journey. Synthetic state/profile retained in cache.

The first sandboxed local browser attempt disconnected with `CDP closed` before
any stage. Retrying the same isolated journey with elevated process access passed;
the failure was retained and not represented as browser success. This is separate
from the hosted stale-sentence timeout. Docker engine was unavailable locally, so
no fresh Docker/image/recovery claim is made for the patch.

## Remaining publication scope

At validation handoff no push or remote workflow dispatch had been performed.
The user subsequently authorized committing and pushing this reviewed patch.
Historical failed runs retain their
original immutable code/results; rerunning those old commits does not test these
fixes. Publish a new commit and observe its standard fixture/container/browser
workflow before claiming hosted GREEN. Protected original-model verification,
calibration, peer and human gates remain unchanged and are not authorized here.
