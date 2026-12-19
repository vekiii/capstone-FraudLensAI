# ADR-004: Sequence checkpoints and shadow generations

**Status:** proposed. **Date:** 2026-12-19.

## Context

Source files are bounded units, late events must not be dropped, and rebuild failure must not damage the current accepted collection state.

## Decision proposed

Store the contiguous committed source sequence on each generation and advance it only in the same transaction as that occurrence's ledger writes. Treat event time as data, not checkpoint order. Append and rebuild mutations serialize per collection. Rebuild into a new inactive generation, verify deterministic counts/digest, then atomically swap the active generation pointer.

## Alternatives and consequences

Event-time watermarks can exclude late arrivals and do not map cleanly to whole-file recovery. A separate checkpoint table duplicates generation state. In-place rebuild risks destroying the active result. Shadow generations are easy to reason about but retain old data and cost storage. Team must review retention/capacity and whether concurrent reads during rebuild use the active generation.
