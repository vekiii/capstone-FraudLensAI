# Disposable staging verification request

Extend the verified fixture container journey with a simple staging exercise
using Docker Compose and a disposable GitHub Actions runner or isolated local
environment. Use the existing verified image, separated runtime configuration,
environment variables, synthetic-only data, app and worker services, health
checks, a minimal end-to-end smoke check, failure logs and guaranteed cleanup.
Keep the service private and avoid paid infrastructure, AWS, Kubernetes,
Terraform, commit, push or merge. Explain development/staging/production,
build/runtime configuration, variables/secrets, health/smoke checks and how a
persistent deployment differs. Run locally if possible and distinguish this
one-run verification from a persistent staging deployment.
