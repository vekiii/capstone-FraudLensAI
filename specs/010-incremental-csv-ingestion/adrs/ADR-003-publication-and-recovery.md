# ADR-003: Publish quality and collection state in separate transactions

**Status:** proposed. **Date:** 2026-12-19.

## Context

Feature 008 already commits file quality results and dataset publication. Collection reconciliation must not change the historical quality contract, but its registry, outcomes and checkpoint must agree atomically.

## Decision proposed

Keep the existing quality transaction. After quality success, atomically commit incremental dispositions, first-seen registry inserts, source occurrence status and contiguous checkpoint in a second SQLite transaction. Submit the next ordinary quality job after commit using deterministic existing idempotency. Recovery reuses the successful dataset or resubmits the same job.

## Alternatives and consequences

Combining transactions would require redesigning the existing worker publication boundary. An outbox or separate queue adds infrastructure. Two transactions retain a recoverable intermediate state and are not global exactly-once; verification must cover crashes before/after reconciliation and lost acknowledgements. Review whether this temporary quality-success/collection-pending state is acceptable.
