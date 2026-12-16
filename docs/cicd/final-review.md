# Independent CI/CD review

**Recommendation: NO GO for merging this branch as a complete CI/CD implementation.** The branch ref contains only the initial backend/frontend CI slice. Most subsequent CI/CD work exists only in the shared working tree, so it would not be included by merging the current branch tip. Even as a working-tree review, there is no hosted execution evidence, security scans are not required by the publisher, core action references are mutable, and the container and release paths still need hosted verification.

## Scope and evidence boundary

The checked-out branch is `ci-cd-implementation` (the requested name `ci-cd-implmentation` is misspelled and does not exist locally). Its tip is `c5ccf35446e4106ab50841a255729b852c0b2ae9`; the base `feature/csv-mlops-pipeline` is `7df8323e6960c38f9f69771d4162ce6175f19a4f`. The branch is one commit ahead of the base. This review compares the branch ref and also inspects the uncommitted workspace because it contains later CI/CD implementation work.

No GitHub Actions run records were available and the GitHub CLI is unavailable. Therefore **no behavior is claimed as verified on GitHub-hosted runners**. Local results below refer to this workspace and its available tools only.

## Implemented functionality

The branch commit adds backend and frontend validation to `backend-ci.yml`, and a current-state audit plus evidence/prompt records. In the current working tree, that workflow has expanded into the shared quality, fixture-container, staging, and conditional GHCR publication pipeline. A separate `devsecops.yml` scans secrets and locked Python/npm dependencies. A manual `staging-release.yml` exercises digest-based release and rollback in a disposable environment. `csv-pipeline.yml` has been reduced to source hygiene in the working tree. The existing protected model-validation/release workflow and model activation mechanism are unchanged from the base.

### Architecture and execution order in the working tree

`Backend CI` runs on pushes, pull requests, and manual dispatch. Backend regression, synthetic data quality, and frontend validation jobs are independent and can run in parallel. Fixture container verification waits for all three. Disposable staging verification waits for container verification. The publication job also requires the quality gates, container verification, and staging verification, and is guarded to manual dispatch from `main` or a semantic version tag with `publish=true`; it does not publish from a pull request. Publication has `packages: write`; ordinary jobs use read-only contents permission.

`CSV pipeline source hygiene` audits repository fixture-source/lock hygiene on its configured pushes and pull requests. It does not retrain or validate the protected model. `DevSecOps` runs secret history scanning, `pip-audit` against locked Python dependencies, and `npm audit` against the frontend lockfile on push, pull request, schedule, and manual dispatch. These jobs are independent of publication, however: their failures do **not** block `publish-container` unless administrators make the results required or the workflow dependency is changed.

`Disposable staging release` is manual and main-only. Its default path uses two supplied versioned GHCR digests, deliberately fails candidate health, and attempts a rollback in a disposable Compose project. Normal staging is separately opted in. Compatibility is checked using image version, migration-set and model-boundary fingerprints. It does not deploy persistently and does not modify model activation. `infra/csv-pipeline/test_release.py` tests compatibility guards, but the workflow does not run these unit tests.

## Changed files and purpose

The branch ref (the content that a merge of the branch tip would include) changes:

- `.github/workflows/backend-ci.yml` — backend and frontend validation, caching/concurrency, and the current expanded dependent jobs at the branch snapshot.
- `.github/workflows/csv-pipeline.yml` — CSV pipeline workflow changes at the branch snapshot; it still overlaps some backend checks there.
- `docs/cicd/00-current-state.md` — initial CI/CD audit.
- `evidence/tasks/backend-ci-2026-12-16.md`, `evidence/tasks/frontend-ci-2026-12-16.md`, `evidence/tasks/ci-efficiency-2026-12-16.md` — implementation evidence.
- `prompts/development/2026-12-16-backend-ci.md`, `prompts/development/2026-12-16-frontend-ci.md`, `prompts/development/2026-12-16-ci-efficiency.md` — original implementation prompts.
- `next_work.md` — project handoff.

Additional CI/CD work inspected in the uncommitted workspace, **not present in the branch commit**, includes:

- `.github/workflows/backend-ci.yml`, `.github/workflows/csv-pipeline.yml` — further workflow modifications beyond the committed snapshot.
- `.github/workflows/devsecops.yml`, `.github/workflows/staging-release.yml` — security scans and manual disposable release/rollback exercise.
- `.gitignore` — excludes generated/local outputs.
- `docs/cicd/01-devsecops.md` through `docs/cicd/04-release-and-rollback.md` — security, publication, staging, and release documentation.
- `infra/csv-pipeline/README.md`, `compose.staging.yaml`, `staging.env.example`, `staging_smoke.py` — disposable staging setup and usage.
- `infra/csv-pipeline/release.py`, `release_metadata.py`, `test_release.py` — compatibility guard and rollback helpers/tests.
- `evidence/tasks/container-verification-2026-12-16.md`, `data-pipeline-quality-gate-2026-12-16.md`, `devsecops-2026-12-16.md`, `disposable-staging-2026-12-16.md`, `ghcr-publication-2026-12-16.md`, `release-rollback-2026-12-16.md` — task evidence.
- `prompts/development/2026-12-16-container-verification.md`, `2026-12-16-data-pipeline-quality-gate.md`, `2026-12-16-devsecops.md`, `2026-12-16-disposable-staging.md`, `2026-12-16-ghcr-publication.md`, `2026-12-16-release-rollback.md` — original prompts.
- `next_work.md` — uncommitted handoff updates.

No application source, model artifact, dependency manifest/lockfile, existing Dockerfile, or model activation workflow differs from the base. The application and model behavior changes requested for this review are absent.

## Checks and actual results

| Area | Result | Verification class |
|---|---|---|
| Backend tests | **1,480 passed, 2 skipped**, 6 LightGBM deprecation warnings (166.26 s) when run with the workflow's `PYTHONPATH`. An initial local invocation without that environment failed one subprocess import (`ModuleNotFoundError: fraudlens`); the workflow-equivalent rerun passed. | Verified locally |
| Synthetic CSV/data quality | Audit passed (1,277 files); Ruff passed for configured CSV scope; **427 tests passed** (model-specific test excluded). | Verified locally |
| Frontend | **376 tests / 27 files passed**; TypeScript check, production build, and strict CSV browser harness typecheck passed. Build reports a >500 kB chunk warning and an ineffective dynamic-import warning. | Verified locally |
| Release helper | **5 tests passed**; Ruff and Python compilation passed. | Verified locally; not invoked by workflow |
| Locked Python export | `uv export --locked --all-groups --no-emit-project` resolved 56 packages and hashes. | Verified locally |
| Compose configuration | Fixture and staging `docker compose config --quiet` passed. Restricted model Compose validation could not be evaluated without `CSV_PIPELINE_MODEL_ROOT`. | Verified locally (configuration only) |
| Workflow shell blocks | Extracted 18 multiline shell blocks passed `bash -n`. | Verified locally (not full workflow/action semantics) |
| Whitespace | `git diff --check` passed, with line-ending warnings. | Verified locally |
| npm vulnerability audit | **Could not complete**: npm registry advisory endpoint was unreachable/denied. This is not a clean vulnerability result. | Blocked locally |
| Python vulnerability audit | **Could not complete**: package index access to install/run `pip-audit` was denied. This is not a clean vulnerability result. | Blocked locally |
| Secret scan, actionlint, Trivy | Tools are not installed locally. | Not locally verified |
| Container build/run, health checks, Trivy image scan, staging HTTP smoke, cleanup, two-image rollback | Docker CLI exists, but Docker Engine named pipe is unavailable. No image was published. | Implemented but not verified |
| GitHub-hosted execution | No run records or evidence available. | Not verified on hosted runners |

There is no configured frontend lint script, and Ruff is scoped to the existing CSV pipeline area rather than all backend files. `npm run build` invokes typechecking again, duplicating that check. These are coverage/efficiency gaps, not hidden test failures.

## Risks and limitations

1. **Branch completeness:** most requested pipeline stages are uncommitted. The branch tip alone does not contain the working-tree implementation. Review and stage the intended files, then inspect the resulting exact diff before treating it as a candidate merge.
2. **Security scans are fail-open relative to publication:** `publish-container` does not depend on the DevSecOps workflow. Make secret and vulnerability scan results required by branch protection or make trusted publication explicitly require successful scans.
3. **Mutable action references:** core backend/CSV workflow actions still use version tags such as `@v4`/`@v5`. New security/release actions are mostly SHA-pinned, but the workflow set is not uniformly pinned. Pin actions to reviewed full commit SHAs and update intentionally.
4. **Concurrency cancellation:** backend CI concurrency can cancel another run for the same ref, including a manually requested publication; separate publication concurrency from routine CI and include event identity where needed.
5. **Registry governance:** the workflow does not enforce private package visibility, tag immutability, protected version tags, or reviewer approval. Verify package visibility and configure repository rules/environments before publication. No image was actually published.
6. **Release semantics:** the prior successful version is supplied by the operator rather than discovered from durable deployment state. The exercise is disposable, and no persistent state is overwritten. Two compatible, labeled semantic-version images and hosted runner access are prerequisites. Recovery if fingerprint checks fail remains manual as documented.
7. **Validation limits:** YAML/action semantic validation via actionlint, secret scanning, npm/pip vulnerability results, Trivy, Docker runtime behavior, and GitHub-hosted conditions remain unverified. The local Compose check validates syntax/configuration only.
8. **Check selection:** the committed branch snapshot still duplicates backend/frontend/container checks with the CSV workflow for overlapping triggers. The working-tree refactor reduces that overlap; merging only the commit leaves the duplication.

## Required checks and branch protection

Configure a `main` branch ruleset to require pull requests, current approvals, resolved conversations, and required checks from the exact workflow/job names after the first successful hosted run. Candidate checks from the current working tree are:

- `Backend CI / Backend regression tests`
- `Backend CI / Synthetic data pipeline quality gate`
- `Backend CI / Frontend tests, type check, and build`
- `Backend CI / Build, scan, and verify fixture containers`
- `Backend CI / Verify disposable synthetic staging deployment`
- `CSV pipeline source hygiene / fixture-source-hygiene`
- `DevSecOps / Scan repository history for secrets`
- `DevSecOps / Audit locked Python dependencies`
- `DevSecOps / Audit npm lockfile`

Confirm the actual check labels shown in GitHub before saving the ruleset; names may include workflow/job context. Require these for PRs, not the manual publication, release, or restricted model-release workflow. Protect `main` and `v*` publication paths, configure any required environment reviewers, and confirm GHCR visibility/access manually. These controls are repository settings and are not proven by workflow YAML.

## Pull request review checklist

- Ensure all intended CI/CD files are committed on the branch and the diff against `feature/csv-mlops-pipeline` is the reviewed diff.
- Confirm no restricted dataset, model artifact, credential, or private runtime configuration enters image context, artifacts, logs, or test inputs.
- Confirm all ordinary PR jobs use `pull_request`, read-only permissions, no secrets, and no `pull_request_target` execution of untrusted code.
- Pin all actions to reviewed immutable SHAs; verify cache keys include lockfiles and cache contents are not executable trust boundaries.
- Confirm data, backend, frontend, and security failures block merge; confirm publisher cannot execute from PRs and requires all approved verification gates.
- Confirm GHCR package is private, tags/rules are protected, and the pushed digest is the digest that passed verification.
- Review actual hosted logs for test reports, redaction, failure logs, container health, cleanup, and expected cancellation/timeout behavior.
- Run the default forced-failure rollback drill with two compatible immutable images; verify the recorded digest/version and recovery instructions.
- Check branch protection status checks against actual GitHub labels and verify a deliberately failing required check blocks merge.
- Recheck existing model workflow guards and confirm no model activation or restricted artifact path changed.
