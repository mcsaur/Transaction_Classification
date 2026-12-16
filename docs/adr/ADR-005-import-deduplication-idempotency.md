# ADR-005: Import deduplication and idempotency

- **Status:** Superseded by [ADR-017](ADR-017-stable-transaction-numbers.md), 2026-12-16
- **Baseline:** v0.5
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M2
- **Open decisions:** OD-06, OD-07 ([register](../Open_Decisions.md))

## Context

Repeated and overlapping statements must not duplicate transactions or discard legitimate identical purchases.

## Alternatives considered

Unique date/amount/description: loses real repeated purchases. File checksum alone: misses overlapping files. Manual-only review: burdens users; monthly overlapping statements would need a decision on every repeated row.

## Decision

Use account-scoped committed file identity, reliable institution transaction IDs when available, and nonunique fingerprints built from lightly cleaned original text, never from the bank's cleaned name or category, which can change between downloads. Skip rows the bank marks as pending, because their text, amount and date can change when they post. Warn when the file matches another account better than the chosen one. For each fingerprint, compare how many active transactions the account has with how many rows the file has, propose the overlap as already imported, and let the user confirm the whole proposal once. Rows with the same date and amount but different text need an individual decision. Nothing is merged without confirmation. Preserve source row lineage and reconcile dispositions. 

A committed import can be reversed after a preview, which releases the file claim so that the file can be imported again. Rejected or skipped rows can be retried in a follow-up batch without reversal.

`Idempotency-Key` support is deferred to the public automation API (FR-028); in P0 the file claim, revision preconditions and unique run items prevent repeated effects. When introduced: keys scoped to actor/workspace/operation with request fingerprint; same request replays result, different request conflicts. Retain completed keys seven days; never expire in-flight keys. Durable import constraints survive replay expiration.

## Rationale and consequences

More lineage storage and preview UI; fingerprints are not proof of equality. Canonical amount representation and source-ID trust policy must be defined per profile.

## Implementation and verification gate

Concurrent commits, exact replay, count matching including a statement that ends partway through a day, reversal with confirmed/exported/shared transactions, retry of rejected rows, overlap, identical legitimate purchases, crash/retry and currency totals; prove all rows have explicit dispositions.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Database Design](../Transaction_Classification_Database_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Added count-based overlap proposals, import reversal and row retry; deferred idempotency keys. Requested by the owner.
- 2026-12-15 (v0.5): Added pending rows, stable fingerprint text and the wrong-account warning after checking real Simplii and USAA files.
- 2026-12-16 (v0.8): Superseded. MMEX skips duplicates by number; the count of identical rows lives on as the counter in the number.
