# ADR-008: Financial data retention, storage and recovery

- **Status:** Superseded by [ADR-015](ADR-015-clean-do-not-store.md) and [ADR-016](ADR-016-sqlite-settings-file.md), 2026-12-16
- **Baseline:** v0.4
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M2/M7
- **Open decisions:** OD-11 ([register](../Open_Decisions.md))

## Context

Private originals, derived data and backups must be recoverable without indefinite unnecessary exposure.

## Alternatives considered

Retain all uploads forever: privacy cost. Delete originals and lineage immediately: impairs auditing. Archive-only deletion: misleading.

## Decision

Use private artifact storage with server-generated identifiers. Delete successful/canceled upload bytes when no active dependency; retain source rows until explicit deletion. Failed/inactive uploads and exports seven days, operational logs/finished jobs 30 days, completed idempotency keys (once introduced) seven days; proposed backup rotation 30 days. Purge authorized workspace data and derived models/embeddings, stop running jobs, revoke access and verify deletion. Back up consistent DB and referenced artifacts; encrypt outside trusted volume, separate keys, invalidate sessions on restore and account for prior deletions.

## Rationale and consequences

Backups may retain deleted data until expiry; downloaded files and physical erasure cannot be guaranteed. Encryption tooling, purge ledger, restore workflow and retention defaults require validation.

## Implementation and verification gate

Test active-job retention, unauthorized downloads, purge retry, cross-tenant safety, backup restoration and reconciliation by currency, checksum verification and session invalidation.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)
- [Database Design](../Transaction_Classification_Database_Design.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Aligned with ADR-003 and ADR-005 changes.
- 2026-12-16 (v0.8): Superseded. No financial data is kept; the settings file is copied before upgrades.
