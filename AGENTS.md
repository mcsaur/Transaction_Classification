# AGENTS.md — Financial Transaction Classification Engine

Instructions for human and AI contributors. **Design baseline:** v0.7. **Code status:** none yet; start at M0.

Build a local-first, explainable transaction classifier that feeds existing budgeting tools. It reads raw bank CSV files and writes clean QIF or CSV files, so that nothing needs editing after import into Money Manager Ex (MMEX). It is not a budgeting application. It is a personal tool first, then an open-source project and a portfolio piece; do not add technology for show. Financial correctness, privacy and everyday usefulness come before feature count.

## Before changing anything

1. Read the milestone and issue in the [Roadmap](docs/Transaction_Classification_Development_Roadmap.md), then only the documents that issue touches.
2. Check [Open Decisions](docs/Open_Decisions.md) and the linked ADRs. ADRs marked Proposed are not approved; ask the owner instead of assuming.
3. Inspect the existing code, tests and working tree. Preserve unrelated changes. Do not assume planned files or commands exist.

| Topic | Document |
|---|---|
| Scope and FR/NFR IDs | [Requirements](docs/Transaction_Classification_Requirements.md) |
| Milestones and issues | [Roadmap](docs/Transaction_Classification_Development_Roadmap.md) |
| Bank file layouts | [Import Profiles](docs/Transaction_Classification_Import_Profiles.md) |
| MMEX output and history | [MMEX Integration](docs/Transaction_Classification_MMEX_Integration.md) |
| Classification behavior | [Engine Design](docs/Transaction_Classification_Engine_Design.md) |
| Tables and constraints | [Database Design](docs/Transaction_Classification_Database_Design.md) |
| HTTP contracts | [API Specification](docs/Transaction_Classification_API_Specification.md) |
| Modules and workflows | [System Architecture](docs/Transaction_Classification_System_Architecture.md) |
| Toolchain and conventions | [Technology and Standards](docs/Transaction_Classification_Technology_and_Standards.md) |
| Security and privacy | [Security Design](docs/Transaction_Classification_Security_and_Privacy_Design.md) |
| Tests and release evidence | [Testing Strategy](docs/Transaction_Classification_Testing_Strategy.md) |
| External codes (P1) | [Taxonomy Design](docs/Transaction_Classification_Standards_and_Taxonomy_Design.md) |
| Decisions and history | [ADRs](docs/adr/README.md), [Changelog](docs/CHANGELOG.md), [index](docs/README.md) |

If documents conflict, stop on that point, name the conflict, propose a fix and get the owner's approval. Then update every affected document together. FR and NFR numbers never change meaning.

## Scope

- Build the thin path first (M0–M5): import, payees and categories, review with remembered corrections, export to Money Manager Ex. Then contextual rules (M6) and release hardening (M7).
- Do not start later milestones without a task that asks for them. P0 has no AI, MCC/BTC codes, job leases, separate worker process, `Idempotency-Key`, household sharing, Redis, Kafka, Kubernetes, paid API or public hosting.
- Everything must work offline after installation.

## Rules that are never traded away

**Privacy**
- Never read, copy, commit, log or send real bank statements, transactions, credentials or private model data, including to AI coding tools. Use synthetic fixtures only.
- Keep financial data out of logs, errors, screenshots and Git history. No telemetry.
- Bind to loopback by default. No default credentials. Scope every private query to an authorized workspace on the server.
- Treat uploads, CSV cells, packs and model output as untrusted. No `eval`, no executable rules or profiles, bounded regex, parameterized SQL.
- Never run destructive commands against a real workspace without explicit permission.

**Money**
- Use `Decimal`, PostgreSQL `NUMERIC` and decimal strings in JSON (`currency_code` beside every amount). Never use floats, silent rounding, implicit conversion or totals across currencies.
- Money out is negative, money in is positive. The sign alone does not decide the transaction type; follow Engine Design §4.1.
- Never drop or merge rows silently. Identical purchases can both be real. Overlap is proposed by count and confirmed by the user.
- Skip rows the bank marks as pending; their text and amount can change.
- Never export one transfer as both a linked transfer and an ordinary row.
- Every import can be reversed. Every row keeps its source.

**Classification**
- Order: locked user decision, account rule, workspace rule, remembered payee default, history (P1), merchant hint, mapped bank category, optional AI (P2), otherwise review.
- Only explicit `auto_accept` rules and remembered payee defaults accept automatically in P0. Nothing is remembered unless the user chooses it.
- An unresolved transfer never becomes an expense automatically. A refund returns to its original category, never to income. Payments between friends are asked about each time.
- Background work never overwrites a user's correction; check the revision and lock when saving.
- Show a plain reason for every decision. Do not present a rule match or similarity score as a probability.

## Architecture in brief

Modular monolith: `domain/`, `application/`, `adapters/`, `api/`, `bootstrap/` under `backend/src/transaction_classifier/`. Domain and application code must not import FastAPI, SQLAlchemy or inference libraries. Keep handlers thin, put transaction boundaries in application services and use separate API models. File formats, bank profiles and export targets are separate things.

Stack: Python 3.14, uv, FastAPI, Pydantic v2, SQLAlchemy 2, psycopg 3, Alembic, PostgreSQL 17; React, strict TypeScript, Vite, TanStack Query, React Hook Form. Add a dependency only after checking need, maintenance, license and security.

## Working method

1. State the issue, requirement IDs, assumptions and a short plan for nontrivial work.
2. Make the smallest complete change, with tests for success, failure, boundaries and, where relevant, authorization and concurrency. Use real PostgreSQL for persistence tests.
3. Run the repository's own checks. Once configured: from `backend/`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run pytest`; from `frontend/`, the lint, typecheck, test and build scripts. Regenerate the OpenAPI snapshot and client types when the API changes.
4. Review the diff for secrets, real data, scope creep and stale documentation.

Use short-lived branches, pull requests and Conventional Commits. Do not push, publish, tag, deploy or rewrite history unless the owner asks.

## Done means

Acceptance criteria met, relevant tests actually passing, migrations and API types consistent, documents current. A stub or untested code is not done, and a check that could not run is reported as not run. At handoff, report what changed, commands and results, open failures, decisions needing approval and the next task. Never claim a benchmark, integration or audit that did not happen.
