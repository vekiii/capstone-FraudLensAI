# GHCR publication request

Extend the verified fixture Docker build to controlled GitHub Container
Registry publication. Publish only from an authorized manual run, only after
the existing quality and container verification jobs pass, tag by full commit
SHA and semantic release version, and record the immutable digest. Ensure the
publisher receives only the minimum token permissions and cannot run for
untrusted pull requests. Preserve private package visibility and exclude
restricted artifacts and configuration. Do not publish or deploy during this
implementation. Explain registry, tags/digests, authentication, build-once /
deploy-many, publication versus deployment, and local image inspection.
