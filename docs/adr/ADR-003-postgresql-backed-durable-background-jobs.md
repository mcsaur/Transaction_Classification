# ADR-003: PostgreSQL-backed durable background jobs

- **Status:** Superseded by [ADR-015](ADR-015-clean-do-not-store.md), 2026-12-16
- **Baseline:** v0.4
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M1
- **Open decisions:** OD-03 ([register](../Open_Decisions.md))

## Context

Imports, classification and exports must survive interruptions without duplicating financial effects.

## Alternatives considered

In-process tasks: lost on process failure. Redis/BullMQ or dedicated queue: extra service. Kafka: excessive complexity for initial workload. Leased multi-worker queue from the start: solves a problem that one local user with one worker does not have.

## Decision

**P0:** one worker inside the application process reads a PostgreSQL job table, guarded by an advisory lock so that only one can run. Import commit and reversal are single transactions; classification commits each decision with its run item. Jobs left running by a crash are marked failed at startup and can be rerun safely.

**Before any second worker or process:** use durable jobs and attempts in PostgreSQL. Claim with short transactions and row locks (e.g. SKIP LOCKED), renewable leases and fencing tokens. Process outside claim transaction; persist effects and checkpoint atomically, verifying ownership. Use bounded retries for transient errors and cooperative cancellation; canonical state is canceled. Execution is at least once, not exactly once.

## Rationale and consequences

Polling and queue traffic share database capacity. Committed effects remain after cancellation; report partial progress. P0 gives up parallel workers and automatic retry in exchange for much less code. The API contract (202, job status, polling, `canceled`) stays the same, so adding leases later does not change clients.

## Implementation and verification gate

P0: crash before/after commit, rerun after interruption, cancellation, a second worker refused by the advisory lock, and a user correction made while classification runs; prove no duplicated canonical effects. With leases: two workers racing, expired lease and stale worker, retry exhaustion.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [System Architecture](../Transaction_Classification_System_Architecture.md)
- [Database Design](../Transaction_Classification_Database_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): P0 simplified to one in-application worker at the owner's request; leases and fencing deferred until a second worker is needed.
- 2026-12-16 (v0.8): Superseded. Work happens directly in memory; there are no background jobs.
