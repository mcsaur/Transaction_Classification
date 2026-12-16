# ADR-001: Modular monolith and Hexagonal Architecture

- **Status:** Accepted by the owner, 2026-12-16
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M0
- **Open decisions:** OD-01 ([register](../Open_Decisions.md))

## Context

A local-first application needs independent classification logic and extensible integrations without distributed operational overhead.

## Alternatives considered

Layered monolith without explicit ports: simpler initially but couples business logic to infrastructure. Microservices: independent deployments but unnecessary networking and distributed consistency costs.

## Decision

Use one repository and one program. Organize domain and application modules by business capability; infrastructure implements ports for settings storage, file reading, file writing and later classification steps. Domain must not import FastAPI, SQLAlchemy or Ollama. Use explicit application services and transaction boundaries; do not introduce network calls between modules.

## Rationale and consequences

One program simplifies installation and tests; module coupling must be monitored. Split only with measured scaling or ownership needs.

## Implementation and verification gate

M1: a test enforces the import boundaries; core tests run without files, database or network.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [System Architecture](../Transaction_Classification_System_Architecture.md)
- [Technology and Standards](../Transaction_Classification_Technology_and_Standards.md)
- [Development Roadmap](../Transaction_Classification_Development_Roadmap.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-16 (v0.8): Accepted. Container image and worker no longer apply; the core, application and adapter split stays (System Architecture §3).
