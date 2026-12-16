# Architecture Decision Records — v0.6

These records explain the design baseline, not a blanket approval or implementation certification. CSV input with CSV and QIF output is owner-confirmed, and the owner requested the v0.4 and v0.5 changes noted in each record's history; other working choices remain proposed. Review at the indicated milestone. Accepted records should be superseded by new ADRs rather than silently rewritten.

| Record | Gate | Status |
|---|---|---|
| [ADR-001: Modular monolith and Hexagonal Architecture](ADR-001-modular-monolith-hexagonal-architecture.md) | M0 | Proposed |
| [ADR-002: PostgreSQL as primary database](ADR-002-postgresql-as-primary-database.md) | M0; monetary policy M2 | Proposed |
| [ADR-003: PostgreSQL-backed durable background jobs](ADR-003-postgresql-backed-durable-background-jobs.md) | M1 | Proposed |
| [ADR-004: Authentication and workspace isolation](ADR-004-authentication-workspace-isolation.md) | M1; shared access M9 | Proposed |
| [ADR-005: Import deduplication and idempotency](ADR-005-import-deduplication-idempotency.md) | M2 | Proposed |
| [ADR-006: Classification precedence and acceptance policies](ADR-006-classification-precedence-acceptance-policies.md) | M4; rule precedence M6 | Proposed |
| [ADR-007: REST and OpenAPI contract governance](ADR-007-rest-openapi-contract-governance.md) | M1 | Proposed |
| [ADR-008: Financial data retention, storage and recovery](ADR-008-financial-data-retention-storage-recovery.md) | M2/M7 | Proposed |
| [ADR-009: Community pack licensing and trust](ADR-009-community-pack-licensing-trust.md) | M0 license; M9 packs | License accepted; packs proposed |
| [ADR-010: AI model selection and evaluation](ADR-010-ai-model-selection-evaluation.md) | M8–M11 | Proposed |
| [ADR-011: Deployment architecture and optional SQLite support](ADR-011-deployment-architecture-optional-sqlite-support.md) | M0/M7 | Proposed |
| [ADR-012: Multi-dimensional classification and industry standards](ADR-012-multi-dimensional-classification-industry-standards.md) | M3 categories; M9 external codes | Proposed |
| [ADR-013: Reference data licensing and taxonomy mappings](ADR-013-reference-data-licensing-taxonomy-mappings.md) | M9, before any dataset is distributed | Proposed |
| [ADR-014: Extensible file format adapters and CSV-first implementation](ADR-014-extensible-file-format-adapters-csv-first-implementation.md) | M0–M2; M5 export | Scope accepted; details proposed |

## Workflow

Owner reviews the decision and trade-offs, records approval/date and resolves linked open items at the gate. Update affected requirements, contracts, tests and the open decisions register together. Keep unresolved validation distinct from architecture approval. OD-19 remains governed by Testing Strategy; OD-22 is shared by ADR-009/011. No tests or external licensing verification were performed for this package.
