# ADR-016: One SQLite file for settings, installed without Docker

- **Status:** Accepted by the owner, 2026-12-16
- **Date:** 2026-12-16
- **Supersedes:** ADR-002, ADR-008 (with ADR-015), ADR-011
- **Open decisions:** OD-02, OD-14, closed

## Context

After ADR-015 only settings remain: perhaps a few hundred payees, texts, choices and rules, changed by one person about once a month. Docker Desktop and PostgreSQL would run on an ordinary computer, but they would be the largest part of the installation.

## Alternatives considered

- **PostgreSQL in Docker.** Strong and well known. But it needs Docker Desktop, starts slowly and solves problems that no longer exist.
- **JSON or YAML files.** Easy to read, but no checks between payees, categories and rules, and no safe change of several files at once.
- **SQLite.** Part of Python, one file, real constraints and transactions.

## Decision

Use one SQLite file in the user's application data folder, with SQLAlchemy 2 and Alembic. Strict tables and foreign keys on. Copy the file before every upgrade. Export and import settings as readable JSON. Install the program directly, first with `uv tool install`; evaluate a Windows `.exe` in M7.

## Consequences

Good: nothing else to install or run, backup is copying one file, tests use the real database.

Accepted: no similar-text search inside the database; that happens in memory (P1). If shared use over a network is ever wanted, the storage has to be decided again.

**What about vector search for AI later (asked 2026-12-16)?** A vector database is not a reason to keep PostgreSQL. The program knows hundreds of payee texts, not millions. In a quick test, comparing one text with 10,000 others in memory took less than a millisecond and 15 MB. Vectors of transactions would also be stored financial data, which ADR-015 excludes. If an AI experiment ever needs more, only the settings storage adapter or the experiment changes, not the core.

A project should use the technology it needs. Choosing the smaller one and writing down why is part of what this project wants to show.

## Verification

DB-01 to DB-07 in Settings Storage; installation on a clean Windows computer in M7.
