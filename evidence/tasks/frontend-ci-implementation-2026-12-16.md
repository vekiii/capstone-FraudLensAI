# Frontend CI implementation - 2026-12-16

Request: [original prompt](../../prompts/development/2026-12-16-frontend-ci.md).

## Change

Added a `frontend` job to `.github/workflows/backend-ci.yml`, alongside `backend`
with no `needs` dependency. GitHub can schedule these separate jobs concurrently
on separate hosted runners. Frontend uses Node 24.21.0, npm's lockfile cache,
`npm ci`, and the existing `test`, `typecheck`, and `build` scripts. The strict
TypeScript check for `evals/csv_pipeline/browser.ts` was moved into this job too.

Moved the frontend Node setup and test/typecheck/build steps out of
`.github/workflows/csv-pipeline.yml` to prevent duplicate frontend validation.
The CSV workflow still runs its backend/pipeline checks and isolated container
browser journey; the latter retains its own Node setup. The protected manual
original-model workflow is unchanged.

`npm run` lists `test`, `typecheck`, and `build`; there is no frontend lint or
format script and no lint/format tool configuration. No dependency or UI change
was made.

## Local verification

Environment: Node **24.21.0**, npm **11.19.0**; existing `web/node_modules` was
used. A clean `npm ci` was not run locally; CI is configured to run it.

```powershell
npm.cmd --prefix web run test -- --run
npm.cmd --prefix web run typecheck
npm.cmd --prefix web run build
node web/node_modules/typescript/bin/tsc --noEmit --strict --allowImportingTsExtensions --target ES2022 --module ESNext --moduleResolution Bundler --types node --typeRoots web/node_modules/@types --skipLibCheck evals/csv_pipeline/browser.ts
```

Results:

- Frontend tests: **376 passed across 27 files**, exit 0 (14.59s).
- Typecheck: passed, exit 0.
- Production build: passed, exit 0; the build script also runs typecheck. Existing
  warnings remain for a chunk over 500 kB and a dynamic import that is also
  statically imported.
- Strict CSV browser-harness TypeScript check: passed, exit 0.
- No lint command exists to run. Hosted Actions execution was not observed; no
  commit or push was made.
