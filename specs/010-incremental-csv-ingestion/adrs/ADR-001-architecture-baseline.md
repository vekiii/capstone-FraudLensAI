# ADR-001: Select the implementation architecture baseline

**Status:** proposed; decision required from team. **Date:** 2026-12-19.

## Context

Feature 008 provides the local SQLite, immutable blob and single-worker CSV quality pipeline this design extends. A separate divergent Feature 007 worktree proposes PostgreSQL/MinIO and records bounded approvals while deferring general CSV row parsing/processing. Current checkout is a documentation branch based on `origin/main`, not either implementation branch.

## Decision proposed

Use Feature 008 as the base, after the team confirms its canonical branch and records explicit scope approval. Do not combine Feature 007 components or treat prior bounded approvals as approval for incremental CSV processing.

## Alternatives

- **Feature 007 platform:** aligns with its platform direction but requires re-specifying persistence, worker and transaction behavior; row processing is explicitly deferred in its recorded decisions.
- **Hybrid:** couples two storage/worker architectures and duplicates responsibilities with no current requirement.
- **Wait:** defer implementation until the team chooses the canonical platform.

## Consequences

The proposal can reuse existing tested local behavior and avoid new infrastructure. It is bounded by SQLite single-writer capacity and may need revision if Feature 007 becomes canonical. This ADR is not approval; the gate remains open.
