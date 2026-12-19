# ADR-007: REST and OpenAPI contract governance

- **Status:** Accepted by the owner, 2026-12-16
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

Use REST over HTTP under /api/v1, OpenAPI 3.1, RFC 9110 and RFC 9457 problem details; Pydantic validation and JSON Schema. Commit generated contract and generate TypeScript types. Use cursor pagination, typed PATCH, ETag/If-Match for revision-sensitive updates. The API is internal to the program; scripts get a command line later (FR-028).

## Rationale and consequences

Contract changes require coordinated tests. Proposed limits: 50 rows per page, at most 200; 20 MiB per file; 50,000 rows per session.

## Implementation and verification gate

Generate OpenAPI; compare checked-in artifact, compile client, validate status/error media types, stale revisions (412), missing preconditions and access control.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [API Specification](../Transaction_Classification_API_Specification.md)
- [Technology and Standards](../Transaction_Classification_Technology_and_Standards.md)
- [Testing Strategy](../Transaction_Classification_Testing_Strategy.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-15 (v0.4): Idempotency keys deferred to the public automation API; see ADR-005.
- 2026-12-16 (v0.8): Accepted. Paths without workspaces, no background jobs and no idempotency keys; see the API Specification.
- 2026-12-19: Spectral and oasdiff are dropped, decided by the owner. They help when others use an API, but here the page always ships with the same version. A test compares the contract with the code, and the page does not compile if it uses something else.
