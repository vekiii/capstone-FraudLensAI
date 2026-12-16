# Development prompt: container verification CI

Requested: inspect existing Dockerfiles, Compose configuration, and container verification; ensure a CI container job follows application quality gates, builds existing image(s), validates Compose, waits for health, performs a synthetic smoke test, scans with Trivy or equivalent, captures useful failure logs, and cleans up. Preserve non-root runtime, model integrity and restricted artifact handling. Use fixture containers only; do not weaken protected model validation or publish/deploy. Run local Docker checks and stop without commit/push/merge.

Scope: move the existing fixture container/browser journey under Backend CI after its backend, data pipeline, and frontend jobs; add Trivy image scanning and run-specific teardown. No Dockerfile, Compose, application logic, model artifacts, or dependencies changed.
