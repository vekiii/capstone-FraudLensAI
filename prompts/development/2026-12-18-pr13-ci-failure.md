# PR #13 CI failure repair request — 2026-12-18

## Original request

The contributor reported that PR #13 no longer has merge conflicts, but its two
latest CSV Pipeline MVP Actions runs failed. They attached both run logs and asked
for help with the Actions mistakes. Both logs contain the same pytest command and
the same four errors loading the ignored frozen LightGBM artifact directory in
`backend/tests/integration/test_local_contribution_flow.py`.

## Scope

Diagnose and repair the fixture-only CI failure without weakening validation of
present model artifacts, then run a focused local check where available.

## Outcome

Added a missing-input prerequisite skip for the optional ignored model and
feature-store inputs used by the test module fixture. A local focused run passed
with all six tests skipped for the workstation's absent ignored bridge/sidecar.
The GitHub-only absent-model path was not reproduced locally. No commit, push,
full test suite, or fresh Actions run was performed.
