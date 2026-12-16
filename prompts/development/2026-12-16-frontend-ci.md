# Original request: frontend CI implementation

Date: 2026-12-16

Inspect the existing frontend configuration and extend the current CI workflow
with frontend validation. Implement or improve a frontend job using the supported
Node.js version, the existing dependency lockfile, frontend tests, TypeScript
type checking, existing lint checks, and the frontend build. Allow backend and
frontend jobs to run independently in parallel. Use existing npm scripts, avoid
unnecessary dependencies and UI changes, and do not duplicate an existing
frontend workflow.

Explain how independent jobs execute and why these jobs can run in parallel,
explain `npm install` versus `npm ci`, distinguish testing/typechecking/building,
explain every new or modified YAML section, and run the checks locally. Stop
after frontend CI; do not commit, push, or merge.
