# ADR-003: PostgreSQL-backed durable background jobs

- **Status:** Proposed working decision — owner approval pending
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M1
- **Open decisions:** OD-03 ([register](../Open_Decisions.md))

## Context

Imports, classification and exports must survive interruptions without duplicating financial effects.

## Alternatives considered

In-process tasks: lost on process failure. Redis/BullMQ or dedicated queue: extra service. Kafka: excessive complexity for initial workload.

## Decision

Use durable jobs and attempts in PostgreSQL. Claim with short transactions and row locks (e.g. SKIP LOCKED), renewable leases and fencing tokens. Process outside claim transaction; persist effects and checkpoint atomically, verifying ownership. Use bounded retries for transient errors and cooperative cancellation; canonical state is canceled. Execution is at least once, not exactly once.

## Rationale and consequences

Polling and queue traffic share database capacity. Committed effects remain after cancellation; report partial progress. Lease durations, retry delays and recovery details need implementation validation.

## Implementation and verification gate

Test two workers racing, crash before/after commit, expired lease and stale worker, retry exhaustion, cancellation and safe progress; prove no duplicated canonical effects.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [System Architecture](../Transaction_Classification_System_Architecture.md)
- [Database Design](../Transaction_Classification_Database_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
