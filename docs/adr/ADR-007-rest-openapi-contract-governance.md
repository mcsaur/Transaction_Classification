# ADR-007: REST and OpenAPI contract governance

- **Status:** Proposed working decision — owner approval pending
- **Baseline:** v0.4
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M1
- **Open decisions:** OD-10, OD-20 ([register](../Open_Decisions.md))

## Context

UI and future integrations need stable, testable contracts and consistent concurrency/error behavior.

## Alternatives considered

GraphQL: flexible queries but unnecessary schema/runtime complexity. gRPC: useful internal RPC but less suitable for browser-first MVP. Ad hoc JSON endpoints: weak consistency.

## Decision

Use REST over HTTP with /api/v1/workspaces/{workspace_id} for private resources, OpenAPI 3.1, RFC 9110 and RFC 9457 problem details; Pydantic validation and JSON Schema. Commit generated contract, lint with Spectral, check breaking changes with oasdiff and generate TypeScript types. Use cursor pagination, typed PATCH, ETag/If-Match for revision-sensitive updates, 202 + job Location and polling for long jobs. Internal API first; supported public automation deferred, and `Idempotency-Key` support with it.

## Rationale and consequences

Contract changes require coordinated tests. Proposed page default 50/max 200, bulk 200, upload 20 MiB/50k rows need measurement. Exact session endpoints and schema still pending.

## Implementation and verification gate

Generate and lint OpenAPI; compare checked-in artifact, compile client, validate status/error media types, stale revisions (412), missing preconditions and tenant isolation.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [API Specification](../Transaction_Classification_API_Specification.md)
- [Technology and Standards](../Transaction_Classification_Technology_and_Standards.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Idempotency keys deferred to the public automation API; see ADR-005.
