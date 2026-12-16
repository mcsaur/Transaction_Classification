# ADR-002: PostgreSQL as primary database

- **Status:** Superseded by [ADR-016](ADR-016-sqlite-settings-file.md), 2026-12-16
- **Baseline:** v0.4
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M0; monetary policy M2
- **Open decisions:** OD-02, OD-07 ([register](../Open_Decisions.md))

## Context

Financial integrity, workspace-scoped relations, durable jobs and later text/vector search require transactional persistence.

## Alternatives considered

SQLite: simpler installation but different concurrency and extension capabilities. Separate document/vector stores: extra operations and consistency boundaries.

## Decision

Use PostgreSQL 17 as proposed baseline with Python 3.14, SQLAlchemy 2.x, psycopg 3 and Alembic. Use scoped foreign keys, transactions, UUIDs, NUMERIC(20,8), Python Decimal and decimal strings over JSON. Preserve currency explicitly; no implicit conversion. Use JSONB for bounded versioned configuration, not as a substitute for core relational integrity. Introduce pg_trgm in P1 and pgvector in P2.

## Rationale and consequences

Requires a database service and backups; migrations and integration tests must use actual PostgreSQL. Runtime and dependency versions are provisional. Reject or explicitly handle excessive precision before persistence; rounding/minor-unit policy remains open.

## Implementation and verification gate

M0: verify pinned dependency compatibility. M1: migration from empty database, workspace constraint tests and rollback/recovery plan. M2: exact amount round-trip, scale/overflow and currency tests.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Database Design](../Transaction_Classification_Database_Design.md)
- [Technology and Standards](../Transaction_Classification_Technology_and_Standards.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Python baseline changed from 3.13 to 3.14; 3.13 now receives security fixes only. Dependency support still to be verified in M0.
- 2026-12-16 (v0.8): Superseded, because transactions are no longer stored.
