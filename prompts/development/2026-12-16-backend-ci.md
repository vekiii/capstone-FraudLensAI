# Original request: backend CI implementation

Date: 2026-12-16

Based on the completed CI/CD audit, implement or improve the backend Continuous
Integration workflow.

The workflow should run on relevant pushes and pull requests, check out the
repository, set up the existing supported Python environment, install
dependencies using the existing locked dependency system, run the existing
backend tests, run existing linting and formatting checks where configured, and
fail when a required check fails. Reuse existing workflows and test commands
wherever possible. Preserve the protected model-validation workflow. Do not
introduce new frameworks, change application logic, or refactor unrelated code.
Keep the YAML simple and readable.

After implementation, list every modified file, explain each workflow section,
provide local reproduction commands, run checks locally and report actual
results, and explain how to observe the workflow on GitHub. Stop after backend
CI; do not commit, push, or merge.
