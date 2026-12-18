# PR #13 fixture CI failure repair — 2026-12-18

## Evidence reviewed

The two user-attached Actions logs are identical. In the `Test existing backend
regressions (fixtures only)` step, pytest finished with 1,939 passed, 36 skipped,
and 4 setup errors. All four errors are parameterizations of
`test_new_attempt_and_saved_report` in
`backend/tests/integration/test_local_contribution_flow.py`. Setup tries to load
`data/eval/ibm-day-lightgbm-unweighted-freeze-001/artifacts`, which is an ignored
local input absent from the fixture-only runner. Existing sidecar checks occur
inside the test body, after pytest resolves the `model_inputs` fixture.

## Change

The module fixture now checks whether both the ignored model artifact directory
and feature snapshot directory exist before constructing `ModelScorer` and
`FeatureStore`. If either is absent, the optional integration case reports a
clear skip. If both exist, the loaders still validate them normally; malformed
or untrusted artifacts are not skipped.

## Verification

- Focused local command:
  `uv run --locked python -m pytest backend/tests/integration/test_local_contribution_flow.py -q -ra -p no:cacheprovider --basetemp .cache/pytest-pr13 --import-mode=importlib -o "pythonpath=backend/src backend/tests/csv_pipeline backend/tests/unit backend/tests/integration backend/tests/proposals"`
- Result: **6 skipped**, because this workstation lacks the ignored verified
  bridge/sidecar. Local frozen model and feature directories exist, so the exact
  GitHub absent-model fixture branch was not exercised on this machine.
- `git diff --check`: passed.
- Initial local test attempts: blocked by machine UV-cache and pytest-temp
  permissions; the successful command used `.cache/uv-pr13` and
  `.cache/pytest-pr13` under the workspace.
- No full backend suite, commit, push, or post-fix hosted Actions run occurred.

## Limitations and next action

The historical hosted failures remain failures. After review and publication of
this patch, inspect a fresh PR Actions run to confirm the absent-model branch is
skipped as intended and that remaining steps pass.

The contributor later attached two additional logs. They are identical to each
other and reproduce the same 1,939 passed, 36 skipped, 4 errors summary and the
same missing artifact root errors. These logs were generated before this patch
was committed and do not demonstrate its behavior. The fixture guard and
handoff/evidence changes were committed and pushed as
`fix(ci): skip optional model flow without frozen inputs`; a new Actions run is
still needed to verify the published fix.
