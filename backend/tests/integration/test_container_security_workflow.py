"""Regression checks for the fixture image vulnerability gate and evidence."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS = ROOT / ".github" / "workflows"
BACKEND_CI = WORKFLOWS / "backend-ci.yml"
DOCKERFILE = ROOT / "infra" / "csv-pipeline" / "Dockerfile"
ACTION_REF = re.compile(r"^\s*-?\s*uses:\s+([^\s]+)", re.MULTILINE)
SHA = re.compile(r"^[0-9a-f]{40}$")


def test_every_external_workflow_action_is_pinned_to_a_full_commit_sha() -> None:
    for workflow in WORKFLOWS.glob("*.yml"):
        for reference in ACTION_REF.findall(workflow.read_text(encoding="utf-8")):
            if reference.startswith("./") or reference.startswith("docker://"):
                continue
            repository, separator, revision = reference.partition("@")
            assert separator, f"Action {repository} in {workflow.name} has no immutable pin"
            assert SHA.fullmatch(revision), (
                f"Action {repository} in {workflow.name} must use a full 40-character SHA"
            )


def test_trivy_gate_blocks_high_and_critical_findings_without_suppressions() -> None:
    workflow = BACKEND_CI.read_text(encoding="utf-8")
    assert "--scanners vuln" in workflow
    assert "--severity HIGH,CRITICAL" in workflow
    assert "--exit-code 1" in workflow
    assert "--ignore-unfixed" not in workflow
    assert "--exit-code 0" not in workflow
    assert "continue-on-error:" not in workflow


def test_trivy_sbom_and_vulnerability_report_are_retained_after_scan_failure() -> None:
    workflow = BACKEND_CI.read_text(encoding="utf-8")
    scan = workflow.index("Scan image for high and critical vulnerabilities with Trivy")
    upload = workflow.index("Upload Trivy SBOM and vulnerability report", scan)
    upload_block = workflow[upload : workflow.find("\n      - name:", upload + 1)]
    assert "--format cyclonedx" in workflow
    assert "--scanners vuln --format cyclonedx" in workflow
    assert "--format json" in workflow
    assert "--output /reports/" in workflow
    assert "scan_status=$?" in workflow
    assert 'exit "$scan_status"' in workflow
    assert "Trivy HIGH/CRITICAL summary" in workflow
    assert "if: always()" in upload_block
    assert "fraudlens-image.cdx.json" in workflow
    assert "vulnerability-report.json" in workflow
    assert "trivy-reports/" in upload_block
    assert "if-no-files-found: warn" in upload_block


def test_final_runtime_removes_package_installers_after_pinned_security_upgrade() -> None:
    dockerfile = DOCKERFILE.read_text(encoding="utf-8")
    assert "setuptools==78.1.1" in dockerfile
    assert "--require-hashes --no-deps --only-binary=:all: --upgrade" in dockerfile
    assert "pip==26.3.1 --hash=sha256:5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb" in dockerfile
    assert "sha256:c3a9c4211ff4c309edb8b8c4f1cbfa7ae324c4ba9f91ff254e3d305b9fd54561" in dockerfile
    assert "python -m pip uninstall -y setuptools" in dockerfile
    assert "/usr/local/lib/python3.14/site-packages/pip*" in dockerfile
    assert "/usr/local/lib/python3.14/ensurepip" in dockerfile
    assert "find_spec('pip') is None" in dockerfile
    assert "find_spec('setuptools') is None" in dockerfile
