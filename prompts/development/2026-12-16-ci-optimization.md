# Original request: CI efficiency optimization

Date: 2026-12-16

Review current backend and frontend CI workflows. Add controlled improvements
for uv/npm dependency caching, superseded-run cancellation, timeouts, workflow
test-report artifacts, and clear job/step names. Explain cache keys and
invalidation, artifacts versus caches, concurrency groups, timeouts, sequential
and parallel execution, matrix strategies, and measuring run time before/after.
Do not modify application code or test behavior, add deployment functionality,
or commit, push, or merge. Run local validation and identify what needs a
GitHub-hosted execution.
