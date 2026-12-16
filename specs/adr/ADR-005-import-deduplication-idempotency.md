# ADR-005: Import deduplication and idempotency

- **Status:** Proposed working decision — owner approval pending
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M2
- **Open decisions:** OD-06, OD-07 ([register](../Open_Decisions.md))

## Context

Repeated and overlapping statements must not duplicate transactions or discard legitimate identical purchases.

## Alternatives considered

Unique date/amount/description: loses real repeated purchases. File checksum alone: misses overlapping files. Manual-only review: burdens users.

## Decision

Use account-scoped committed file identity, reliable institution transaction IDs when available, and nonunique fingerprints for candidate matching. Ambiguous matches require review; preserve source row lineage and reconcile dispositions. API idempotency keys scoped to actor/workspace/operation with request fingerprint; same request replays result, different request conflicts. Retain completed keys seven days; never expire in-flight keys. Durable import constraints survive replay expiration.

## Rationale and consequences

More lineage storage and preview UI; fingerprints are not proof of equality. Canonical amount representation and source-ID trust policy must be defined per profile.

## Implementation and verification gate

Concurrent commits, exact replay, overlap, identical legitimate purchases, changed payload under same key, crash/retry and currency totals; prove all rows have explicit dispositions.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Database Design](../Transaction_Classification_Database_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
