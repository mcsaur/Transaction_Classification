# ADR-011: Deployment architecture and optional SQLite support

- **Status:** Superseded by [ADR-016](ADR-016-sqlite-settings-file.md), 2026-12-16
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M0/M7
- **Open decisions:** OD-14, OD-22 ([register](../Open_Decisions.md))

## Context

Users need a low-cost local installation; optional hosting must not compromise privacy.

## Alternatives considered

Native installers: easier for some users but platform maintenance. SQLite-only: conflicts with PostgreSQL queue and constraints. Kubernetes: disproportionate overhead.

## Decision

Use Docker Compose with one application service that includes the worker, PostgreSQL persistent volume and optional Ollama/observability profiles. Serve UI same-origin; bind loopback by default, do not publish database port by default. Follow Twelve-Factor configuration and separate migrations/admin commands. SQLite and native packaging deferred until demand; public hosting requires separate security/legal review and owner approval.

## Rationale and consequences

Docker requirements may deter nontechnical users; document Windows-friendly setup, upgrade, backup and recovery. Verify Docker licensing eligibility and dependency compatibility. No public hosted data in P0.

## Implementation and verification gate

Fresh install and offline workflow, restart persistence, upgrade/restore, port exposure checks and optional services disabled; document actual platform support.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [System Architecture](../Transaction_Classification_System_Architecture.md)
- [Technology and Standards](../Transaction_Classification_Technology_and_Standards.md)
- [Development Roadmap](../Transaction_Classification_Development_Roadmap.md)
- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-16 (v0.8): Superseded. A normal installation replaces Docker Compose.
