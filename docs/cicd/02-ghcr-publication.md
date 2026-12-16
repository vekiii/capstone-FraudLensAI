# Controlled GHCR image publication

The existing `Backend CI` workflow builds the fixture application image once in
`container-verification`, then scans and exercises it with synthetic data. A
manual run can optionally hand that exact image archive to the separate
`publish-container` job. The publisher checks the loaded image ID against the
ID emitted by the verification job before it logs in to GHCR or pushes anything.

## Authorization and tags

Ordinary pushes and pull requests run the quality and container gates but never
upload an image for publication. To request publication, manually run **Backend
CI** with `publish=true` and select either `main` or a release tag matching
`vMAJOR.MINOR.PATCH` (for example `v1.2.3`). All required gates, including the
disposable staging smoke test, run in that workflow. The publisher also checks
the event, input and selected ref;
PR events and other branches/tags cannot reach it. A manual run with
`publish=false` runs checks only.

Each published image gets a full Git commit SHA tag. A semantic release-tag run
also gets its `vMAJOR.MINOR.PATCH` tag. Both tags point to the same verified
manifest. The publisher records `ghcr.io/OWNER/REPOSITORY@sha256:…` in the
Actions step summary. Use that digest for a repeatable pull/deployment; tags are
convenient names and can be moved, while a digest identifies immutable image
content.

The tar artifact is produced only after Trivy, Compose readiness, synthetic CSV
verification and the browser smoke journey pass. It is scoped to that workflow
run and retained for one day. The publisher job does not check out or execute
repository code. Only that job grants `packages: write`; the other jobs retain
read-only repository access. GHCR authentication uses the automatically
generated `GITHUB_TOKEN` through Docker's password-stdin login, so no long-lived
registry credential is stored in repository secrets.

The Dockerfile-specific context allowlist excludes model artifacts, restricted
datasets, credentials, local environment files and private configuration. The
existing fixture Dockerfile is built without the model Compose overlay. The
`org.opencontainers.image.source` label links the package to this repository.
Images also carry a semantic version label for release-tag builds plus
fingerprints of the CSV migration set and model artifact verification contract.
The manual disposable release workflow requires those labels to match between
the requested and previous images before it attempts deployment or rollback;
branch images labelled `unreleased` cannot be selected as a semantic release.
GHCR makes a newly published package private by default; before the first
publication, confirm the package does not already exist with broader visibility
and confirm the repository/organization package policy. If the package is
created, verify **Package settings → Visibility** remains private.

## Pull and inspect

After the authorized first publication, authenticate with a GitHub token that
has `read:packages` access (and access to this private package):

```sh
echo "$GHCR_READ_TOKEN" | docker login ghcr.io --username YOUR_GITHUB_USERNAME --password-stdin
docker pull ghcr.io/OWNER/REPOSITORY:FULL_COMMIT_SHA
docker image inspect ghcr.io/OWNER/REPOSITORY:FULL_COMMIT_SHA
docker image inspect ghcr.io/OWNER/REPOSITORY@sha256:RECORDED_DIGEST
```

The registry stores versioned container images and lets authorized users fetch
them without rebuilding source. A container is a running instance of an image;
image layers are reusable filesystem/build-result snapshots. Publication puts
the already verified image into the registry. It does not start that image on a
server, change application traffic, or deploy to AWS. Later deployment stages
should pull the recorded digest so test, staging and production use identical
bytes (build once, deploy many).

## Manual review

Do not enable `publish=true` until the workflow has passed on GitHub and the
package's private visibility and access list have been reviewed. The local
workstation currently has no running Docker Engine, so it cannot verify the
image build or registry push. This implementation does not publish, deploy,
alter application logic or access restricted model artifacts.
