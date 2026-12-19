# ADR-005: Keep existing public contracts and add a local internal manifest

**Status:** proposed. **Date:** 2026-12-19.

## Context

Feature 008's CSV upload, HTTP, per-file quality and scoring contracts have existing consumers and review gates. Incremental collection state is an operator workflow, not a new scoring interface.

## Decision proposed

Use a closed, versioned local manifest/report contract behind a CLI or internal module. Reuse the ordinary quality job and dataset path. Do not alter current HTTP endpoints, CSV schema, per-file quality counts or scoring behavior; do not add incremental scoring.

## Alternatives and consequences

Changing upload semantics would affect ordinary callers and historical behavior. A new public endpoint would add API migration and security requirements not justified by current usage. The local path limits exposure but needs path-safe input handling and a stable operator workflow. Team should verify CLI ownership and privacy output requirements before implementation.
