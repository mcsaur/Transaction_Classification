# ADR-018: Local access without a login

- **Status:** Accepted by the owner: no login, 2026-12-16; the technical protection below, 2026-12-17
- **Date:** 2026-12-16
- **Supersedes:** ADR-004
- **Open decisions:** OD-04, OD-05, OD-32, closed
- **Changed by:** [ADR-020](ADR-020-ready-for-several-users-later.md), 2026-12-18. There is still no login, but the settings belong to one local user without a name

## Context

The earlier login protected a stored archive. There is none now (ADR-015). Still, the program answers requests on the computer while it runs, and every website the user visits can try to reach local addresses.

## Alternatives considered

- **Password login.** Protects little when nothing is stored, and is one more thing to remember once a month.
- **No protection, because it is local.** Other websites and other users of the computer could reach the open session.
- **A desktop window instead of a browser page.** Avoids part of the problem but adds a large framework. Can be reconsidered later.
- **One-time start key.** Chosen; the user does not notice it.

## Decision

Listen on `127.0.0.1` only. The program opens the browser with a random key that works once and is exchanged for a strict session cookie. Check Host and Origin on every request, and require a special header for changes. No passwords, accounts, roles or workspaces.

## Consequences

Good: no login, and other websites cannot use the session.

Accepted: whoever uses the same computer account can use the program and read the settings file. The page must be opened by the program, not from a bookmark.

## Verification

SEC-01 to SEC-03.
