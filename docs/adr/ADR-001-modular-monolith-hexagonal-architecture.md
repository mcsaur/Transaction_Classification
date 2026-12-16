# ADR-001: Modular monolith and Hexagonal Architecture

- **Status:** Proposed working decision — owner approval pending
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

Use one repository and deployable application image. In P0 the worker runs inside the application process; a separate worker entry point can follow (ADR-003). Organize domain and application modules by business capability; infrastructure implements ports for persistence, format parsing, exports, inference and jobs. Domain must not import FastAPI, SQLAlchemy or Ollama. Use explicit application services and transaction boundaries; do not introduce network calls between modules.

## Rationale and consequences

Shared release cadence and database simplify operations; module coupling must be monitored. Split only with measured scaling or ownership needs.

## Implementation and verification gate

M0: enforce import boundaries and run domain tests without database/network. M1: demonstrate API and worker share application services; verify composition root wires adapters.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [System Architecture](../Transaction_Classification_System_Architecture.md)
- [Technology and Standards](../Transaction_Classification_Technology_and_Standards.md)
- [Development Roadmap](../Transaction_Classification_Development_Roadmap.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
