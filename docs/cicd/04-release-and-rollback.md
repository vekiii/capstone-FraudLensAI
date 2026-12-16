# Disposable release and rollback exercise

`.github/workflows/staging-release.yml` is manually dispatched from `main`.
It accepts a `vMAJOR.MINOR.PATCH` release version and a full GHCR SHA-256
manifest digest, plus the version and digest of the previously successful
release. Both images are pulled by digest from the private package. The default
run performs a rollback drill only; `deploy_release` must be selected to also
try the requested version in a second disposable Compose project.

The first run step always validates both version strings, both full digests,
and that the candidate and previous digests differ. It checks OCI version
labels and compares two compatibility fingerprints before starting either
image. The database fingerprint covers the complete ordered set of CSV
pipeline migration filenames and contents. The model contract fingerprint
covers the model adapter, artifact verification code and registry boundary.
Both fingerprints must exist and match exactly. This is intentionally
conservative: a different migration or model contract does not prove backward
compatibility, so the run stops before deployment and requires human review.
Exact fingerprints establish compatibility for this fixture-only exercise;
they are not a general proof that arbitrary persistent production data or
externally mounted model files can be reopened by an older application.

The `release_metadata.py` helper calculates those fingerprints. The fixture
image build records them as OCI labels alongside its source revision and
version. A release tag build has a `vMAJOR.MINOR.PATCH` version label; images
built from ordinary branches are labelled `unreleased` and cannot pass release
version validation.

The workflow first deploys the requested digest with a temporary Compose
override that deliberately makes the app health check fail. The release helper
records the previous successful version, confirms the candidate fails health,
restores the previous digest in the same disposable project, waits for both
services to become healthy, and reports the rollback result. This tests two
real image digests supplied to the workflow. A second project is used for an
optional normal release attempt, with a synthetic CSV smoke test after health
checks. The test runner removes its project and volume even after failure.
There is no external database, persistent volume, model artifact mount, public
port, or deployment target in this workflow.

Each run uploads a non-sensitive JSON record and writes a job summary with the
requested digest, prior successful version, and outcome (`deployed`,
`rolled_back`, or a safe preflight/rollback failure). For the next manual run,
use the version and digest from the latest successful `deployed` record as the
previous release inputs. GitHub Actions artifacts provide an operator-visible
record, not an automatically queried release database; the operator chooses
the prior known-good release.

## Release and rollback concepts

- **Release management** ties a human-approved version to a tested image,
  records what was active before, and makes the outcome reviewable.
- **Immutable deployment** uses `ghcr.io/owner/repository@sha256:...`. A tag
  such as `v1.2.3` is a convenient name that can be moved; the digest identifies
  exact image content.
- **Rollback** reselects the previous known-good image after a failed health
  or smoke check. This workflow does that only in its one-run synthetic
  environment. The optional deployment step is also disposable.
- **Backward compatibility** means the older app can safely read the schema
  and model contract left by the newer app. Here, exact fingerprints are a
  fail-closed proxy. A persistent service would additionally need reviewed
  expand/contract migrations, artifact inventory and digest checks, backup
  verification, and a tested recovery plan.

## Manual recovery when preflight or rollback fails

If fingerprints are missing or different, no version is started. Review the
release records, image labels, migration SQL, and model/artifact contract across
both source revisions. Do not override the compatibility check merely to
continue. Build and validate a compatible release or use a separately reviewed
forward-fix plan.

If the disposable rollback health check fails, inspect the workflow's Compose
logs and JSON record. The runner will remove its synthetic volume after the
attempt; rerun the drill with two known compatible image digests after fixing
the cause. This workflow cannot recover persistent user data because it never
connects to it.

A future persistent deployment must pause automated rollback whenever schema
or model compatibility is unknown. An operator should stop writes, preserve the
current database and blob store, verify backups, compare applied migrations
and every active model/calibration artifact digest with both image contracts,
then choose a tested restore or forward-fix procedure. Do not point an older
binary at changed persistent state until that review passes. This application
release exercise does not call or alter the protected ML model activation and
rollback mechanism.

## Running and reviewing the workflow

The package must already contain both images, published by the existing
verified-image workflow from semantic release tags. The GHCR package must grant
the repository's `GITHUB_TOKEN` read access. From GitHub, open **Actions →
Disposable staging release and rollback → Run workflow**, select `main`, enter
the new version/digest and the previous successful version/digest, and leave
`deploy_release` false for the rollback drill. The job must show a deliberately
unhealthy candidate followed by a healthy prior version. The optional release
attempt runs in a fresh project only when `deploy_release` is true.

No digest has been published or deployed as part of this implementation. The
GitHub-hosted Compose run is required to verify actual image pulling, health
failure, rollback, artifact upload and runner cleanup; the local Docker Engine
is unavailable in the current environment.
