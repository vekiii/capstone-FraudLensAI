# Development prompt: DevSecOps implementation

Requested: inspect existing security and dependency setup; add a small workflow for secret scanning, Python/frontend dependency vulnerability scanning, and GitHub Actions hardening. Use safe pull-request behavior, least privilege, immutable action pins, no automatic dependency upgrades, no overlapping tools, and no restricted artifact exposure. Document the findings and checks, validate with actionlint when available, and stop without committing or pushing.

Scope implemented: added `.github/workflows/devsecops.yml` and `docs/cicd/01-devsecops.md`. No application source, dependency manifest/lockfile, infrastructure, or protected model-validation workflow changed. Existing uncommitted changes were preserved.
