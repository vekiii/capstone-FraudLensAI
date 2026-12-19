# ADR-002: Separate request, source, occurrence, and event identity

**Status:** proposed; semantic choices require review. **Date:** 2026-12-19.

## Context

Retries, repeated files and repeated transaction identities are different conditions. A single hash cannot represent all of them without collapsing legitimate records or losing provenance.

## Decision proposed

Bind run idempotency to collection plus idempotency key and complete request digest. Use SHA-256 of exact bytes for blob/source-byte identity; producer source identity for changed-source detection; `(run_id, ordinal)` for manifest occurrence; `(collection, generation, event_id)` for event identity; and a versioned canonical normalized-record fingerprint for content comparison. Conflict never updates first-seen registry data.

## Alternatives and consequences

Content-only event dedupe would collapse distinct events; mutable upsert would rewrite accepted history; filename identity is unstable; byte hash alone cannot distinguish producer claims or manifest occurrences. The proposed split preserves semantics but requires stable synthetic event/source IDs and a precisely specified canonical Decimal/optional-field encoding. Team must confirm namespace scope, canonicalization examples and conflict handling before implementation.
