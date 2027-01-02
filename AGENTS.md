# AGENTS.md — Transaction Classification

Instructions for human and AI contributors. **Design baseline:** v0.9. **Code status:** M0 to M5 are done, except the replay with real files in M4-04; M6 (rules) has begun with M6-01 ([Roadmap](docs/Transaction_Classification_Development_Roadmap.md) §14).

Build a program for one person's own computer that reads raw bank CSV files and writes a clean file for a budget program, so that nothing needs editing after the import. Money Manager Ex (MMEX) is the first supported program, not the only one. It cleans and forgets: transactions are never stored. It is a personal tool first, then an open-source project and a portfolio piece; do not add technology for show.

## Before changing anything

1. Read the issue in the [Roadmap](docs/Transaction_Classification_Development_Roadmap.md), then only the documents it touches ([index](docs/README.md)).
2. Check [Open Decisions](docs/Open_Decisions.md) and the [decision records](docs/adr/README.md). Proposed is not approved; ask the owner instead of assuming. Ignore superseded records.
3. Look at the existing code, tests and working tree. Keep unrelated changes. Do not assume that planned files or commands exist.

If documents conflict, stop on that point, name the conflict, propose a fix and get the owner's approval. Then update every affected document together. FR, NFR, OD, ADR and test numbers never change meaning.

## Scope

- Build M0–M5 first: open files, payees and categories, review with remembered choices, export. Then rules (M6) and release (M7).
- Do not start later milestones without a task that asks for them.
- Not wanted: stored transactions, login, several users or workspaces, Docker, a database server, background jobs, telemetry, cloud services, AI in P0. Hosting needs a decision first (OD-39).
- **Every setting belongs to a user** (ADR-020). Today there is one local user without a name. Every settings table except `users` has `user_id` in its key and in its links, and code reads and writes settings only for a given user.
- **No budget program and no bank may be named in `core`, `application` or `adapters`.** Their differences belong in target profiles and bank layouts under `packs/`. If a profile cannot express something, extend the profile schema for everyone.
- **Lists of words, names or brands are data in `packs/`, not code.** They are checked when they are loaded. Only fixed keys that saved settings use, such as the merchant types, stay in the code. A script that makes such a file by hand can keep its own lists.
- Everything must work offline after installation.

## Rules that are never traded away

**Privacy**
- Never read, copy, commit, log or send real bank statements, transactions, credentials or private model data, including to AI coding tools. Use invented data only.
- Never write transactions, bank rows, decisions or exports to disk, to temporary files or to logs. Settings are the only thing that is saved.
- Listen on `127.0.0.1` only. Keep the start key, cookie, Host, Origin and change-header checks.
- Treat files, shared profiles and model output as untrusted. No `eval`, no code in rules or profiles, safe text patterns, bound SQL parameters.

**Money**
- `Decimal` in Python, decimal text in JSON and SQLite, `currency_code` beside every amount. No floating point, rounding, conversion or totals across currencies.
- Money out is negative, money in is positive. The sign alone does not decide the type (Engine Design §4.1).
- Never drop or merge rows silently. Identical purchases can both be real.
- Skip rows that the bank marks as pending.
- Never write one transfer twice.

**Transaction numbers**
- Follow Export Design §3 exactly, including its test values. Never change the recipe, the original text or the reference key of an account without an approved decision: budget programs would add everything again.

**Classification**
- Order: the user's choice, rule for the account, general rule, "always" choice, possible categories, mapped bank category, otherwise review.
- Only automatic rules and "always" choices make a row ready. Nothing is remembered unless the user chooses it.
- A transfer never becomes spending automatically. A refund returns to its original category, never to income. Payments between friends are asked about each time.
- Nothing automatic changes a row that the user confirmed.
- Show a plain reason for every result. Do not show a match as a probability.

## Engineering

- Stack: Python 3.14, uv, FastAPI, Pydantic v2, SQLite, SQLAlchemy 2, Alembic; React, strict TypeScript, Vite, Tailwind CSS 4, shadcn/ui on Base UI, TanStack Query, React Hook Form. Add a dependency only after checking need, maintenance, license and security, and only in a version that is at least seven days old.
- `core` imports no FastAPI, SQLAlchemy, Pydantic or file handling. Interfaces only where a second implementation is expected.
- REST with OpenAPI 3.1, RFC 9457 errors, `If-Match` for changes. Commit the contract and the generated types.
- Colors come only from `frontend/src/theme.css`. Run `uv run scripts/check.py` before reporting; everything must pass.
- Conventional Commits, small pull requests, documents updated in the same change.

## Tests

- Add the named tests of the issue, including failures and limits. Core tests run without files, database or network.
- The marker test (Testing Strategy §6) must pass for every change that touches files, logs, errors or storage.
- Never weaken, skip or delete a test to get a green result. Say plainly what was not run.
- Support for a budget program and version is claimed only after a recorded import.

## Git

- Work on a branch. Do not push, publish, tag, deploy or rewrite history unless the owner asks.
- Before every commit, look at the diff for real data, secrets and unrelated files.

## When finished

Report what changed, which tests ran with their results, what is not done, and which decisions the owner still has to make.
