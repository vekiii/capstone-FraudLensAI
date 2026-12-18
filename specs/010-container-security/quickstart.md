# Container Security Verification

From the repository root on a Docker-enabled Linux/WSL environment:

1. Validate `infra/csv-pipeline/compose.yaml` and `compose.staging.yaml` with `docker compose ... config --quiet`.
2. Build the fixture image with the Dockerfile and record its immutable image ID.
3. Export each fixture image and run the pinned Trivy image with current DB, unchanged `--scanners vuln --severity HIGH,CRITICAL --exit-code 1 --timeout 10m` policy. Generate CycloneDX SBOM and JSON report as separate outputs, and retain the exit code.
4. Run `python infra/csv-pipeline/verify_compose.py` with a unique project, image ID, and loopback port; run the browser journey and staging synthetic smoke test where prerequisites are installed.
5. Run locked backend/data tests, npm lockfile install, frontend tests, typecheck, browser harness typecheck, and production build.
6. Verify that CI uploads both report files even when the Trivy policy step fails.

Do not report a scan pass without the actual image ID, scanner/database version, findings, and exit code. If Docker Engine or current vulnerability database access is unavailable, mark image verification unrun and retain NO-GO.
