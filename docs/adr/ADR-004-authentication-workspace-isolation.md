# ADR-004: Authentication and workspace isolation

- **Status:** Superseded by [ADR-018](ADR-018-local-access-without-login.md), 2026-12-16
- **Baseline:** v0.3
- **Date:** 2026-12-15
- **Decision owner:** Project owner
- **Gate:** M1; shared access M9
- **Open decisions:** OD-04, OD-05 ([register](../Open_Decisions.md))

## Context

Local financial data is sensitive even without public hosting. Future households require strict isolation.

## Alternatives considered

Unauthenticated localhost: vulnerable to local/browser threats. External identity provider: unnecessary dependency for offline MVP.

## Decision

Require authenticated local owner, interactive bootstrap, Argon2id password hashing, opaque server-side sessions stored in PostgreSQL, HttpOnly cookies and CSRF protection. Enforce workspace membership and operation permissions at API/service boundaries and scoped database constraints. Bind loopback by default; require HTTPS for non-loopback. Proposed session idle 30 minutes, absolute 12 hours, password minimum 15 characters. No public signup.

## Rationale and consequences

Authentication adds setup friction. Shared roles, export permissions and RLS design must be resolved before shared access. Secure cookie handling on local HTTP, bootstrap/reset, session rotation and reauthentication require explicit implementation decisions.

## Implementation and verification gate

Test unauthenticated access, cross-workspace IDs, CSRF, session expiry/revocation, password reset, worker/export scope and authorization bypass attempts. Gate shared deployment on isolation review.

Evidence is pending. Record test results and owner approval before marking the applicable gate complete.

## Related design documents

- [Security and Privacy Design](../Transaction_Classification_Security_and_Privacy_Design.md)
- [API Specification](../Transaction_Classification_API_Specification.md)
- [Database Design](../Transaction_Classification_Database_Design.md)

## Decision history

- 2026-12-15: Initial record derived from v0.3 baseline; no implementation validation claimed.
- 2026-12-16 (v0.8): Superseded. One user on one computer, no login and no workspaces.
