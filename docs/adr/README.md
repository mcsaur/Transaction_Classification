# Decision records

Each record says what was decided, what else was considered and what it costs. A record is not rewritten when the decision changes; a new one replaces it. Superseded records keep their old text and show how the design developed.

| Record | Status |
|---|---|
| [ADR-001: One program with a separate core](ADR-001-modular-monolith-hexagonal-architecture.md) | Accepted |
| [ADR-002: PostgreSQL](ADR-002-postgresql-as-primary-database.md) | Superseded by ADR-016 |
| [ADR-003: Background jobs](ADR-003-postgresql-backed-durable-background-jobs.md) | Superseded by ADR-015 |
| [ADR-004: Login and workspaces](ADR-004-authentication-workspace-isolation.md) | Superseded by ADR-018 |
| [ADR-005: Import and duplicates](ADR-005-import-deduplication-idempotency.md) | Superseded by ADR-017 |
| [ADR-006: Order of rules, "always" choices and suggestions](ADR-006-classification-precedence-acceptance-policies.md) | Accepted |
| [ADR-007: REST and OpenAPI](ADR-007-rest-openapi-contract-governance.md) | Accepted |
| [ADR-008: Retention and recovery](ADR-008-financial-data-retention-storage-recovery.md) | Superseded by ADR-015 and ADR-016 |
| [ADR-009: License and shared files](ADR-009-community-pack-licensing-trust.md) | License accepted; sharing proposed for P1 |
| [ADR-010: AI experiments](ADR-010-ai-model-selection-evaluation.md) | Proposed; P2 |
| [ADR-011: Docker deployment](ADR-011-deployment-architecture-optional-sqlite-support.md) | Superseded by ADR-016 |
| [ADR-012: Categories and standards](ADR-012-multi-dimensional-classification-industry-standards.md) | Proposed; M3 |
| [ADR-013: Outside code lists](ADR-013-reference-data-licensing-taxonomy-mappings.md) | Proposed; approved only for the list of known brands (M6-04) |
| [ADR-014: CSV first, more formats later](ADR-014-extensible-file-format-adapters-csv-first-implementation.md) | Scope accepted; details in M2 |
| [ADR-015: Clean the data, do not store it](ADR-015-clean-do-not-store.md) | Accepted |
| [ADR-016: One SQLite file for settings, no Docker](ADR-016-sqlite-settings-file.md) | Accepted |
| [ADR-017: Stable transaction numbers](ADR-017-stable-transaction-numbers.md) | Accepted in principle; checks passed |
| [ADR-018: Local access without a login](ADR-018-local-access-without-login.md) | Accepted |
| [ADR-019: Not tied to one budget program](ADR-019-any-budget-program.md) | Accepted |
| [ADR-020: Ready for several users later](ADR-020-ready-for-several-users-later.md) | Accepted; hosting is open (OD-39) |

The owner accepts records. Contributors propose changes in a pull request.
