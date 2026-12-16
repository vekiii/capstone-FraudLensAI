# GHCR publication workflow implementation — 2026-12-16

## Scope

Extended `.github/workflows/backend-ci.yml` with a manual `publish` input and a
separate `publish-container` job. The existing container verification job now
emits the local Docker image ID, labels the image with its source repository,
and uploads the existing image tar only after all fixture verification succeeds
and only for an authorized manual publication request. The publisher downloads
that same run's archive, checks its image ID against the verification output,
then logs in to GHCR with a job-scoped `GITHUB_TOKEN` and pushes SHA and (for a
canonical `vMAJOR.MINOR.PATCH` ref) semantic version tags. It records registry
digests in the Actions run summary. Only the publisher has `packages: write`.
The later staging-verification job was added as an additional publication
prerequisite.

Added operator guidance in `docs/cicd/02-ghcr-publication.md`. The protected
model-validation workflow, app code, Dockerfile contents, restricted artifacts,
datasets and deployment infrastructure were not changed. No commit, push,
publication or deployment was performed.

## Validation

- `git diff --check`: passed (exit 0; Git reports its existing LF-to-CRLF
  working-copy conversion warning for the workflow).
- Bash parser check: passed for all 7 multiline `run` blocks in
  `backend-ci.yml` using Git Bash `bash -n`.
- Executed the workflow's exact ref/tag validation script with test environment
  values: `main` and `v1.2.3` were accepted; a feature branch and malformed
  `v1.2` tag were rejected. This did not run Docker or contact GHCR.
- actionlint and a local YAML parser are not installed, so workflow-specific
  YAML/action schema validation remains pending a GitHub Actions run or local
  actionlint installation.
- Docker build/verification and registry publication: not run. The Docker
  Engine named pipe is unavailable locally, and publication is explicitly
  reserved for a later authorized manual GitHub Actions run.
- Private visibility: implementation relies on GHCR's private default for a
  newly created package and documents a pre-publication access/visibility
  review. Existing package visibility cannot be changed safely without an
  authorized registry action.

## Human review

Review the workflow's selected ref and `publish` input before any manual run.
After the first approved run, confirm the GHCR package is private, the SHA and
release tags resolve to the recorded digest, and image contents remain limited
to the fixture application build inputs.
