# AGENTS.md — Financial Transaction Classification Engine

**Design baseline:** v0.3 · **Scope:** entire repository · **Status:** initial contributor instructions, 2026-12-15.

These instructions apply to human and AI-assisted contributions. Build a local-first, explainable, open-source transaction enrichment engine, not a replacement budgeting application. Keep financial correctness, privacy, usability and maintainability ahead of feature count.

## 1. Start here

Before changing code, inspect the repository, existing tests, working tree and the relevant documentation. Preserve unrelated user changes. Identify the requested milestone and issue, its requirements, acceptance criteria, dependencies and applicable ADRs. Do not assume that planned files, commands or services already exist.

| Document | Authority |
|---|---|
| [Documentation index](docs/README.md) | Reading order and document ownership |
| [Requirements](docs/Transaction_Classification_Requirements.md) | Product scope and FR/NFR identifiers |
| [Technology and Standards](docs/Transaction_Classification_Technology_and_Standards.md) | Engineering conventions and toolchain |
| [System Architecture](docs/Transaction_Classification_System_Architecture.md) | Module boundaries and workflows |
| [Database Design](docs/Transaction_Classification_Database_Design.md) | Persistence, constraints and migrations |
| [API Specification](docs/Transaction_Classification_API_Specification.md) | HTTP contracts |
| [Standards and Taxonomy Design](docs/Transaction_Classification_Standards_and_Taxonomy_Design.md) | Reference data, mappings and provenance |
| [Engine Design](docs/Transaction_Classification_Engine_Design.md) | Classification behavior |
| [Security and Privacy Design](docs/Transaction_Classification_Security_and_Privacy_Design.md) | Security and privacy controls |
| [Testing Strategy](docs/Transaction_Classification_Testing_Strategy.md) | Verification and release evidence |
| [Development Roadmap](docs/Transaction_Classification_Development_Roadmap.md) | Milestones and backlog |
| [ADR index](docs/adr/README.md) | Architectural rationale, alternatives and status |
| [Open Decisions](docs/Open_Decisions.md) | Unresolved choices, validation gates and owners |
| [Design changelog](docs/CHANGELOG.md) | Baseline changes |

This file summarizes the baseline; it does not supersede the governing documents or approve proposed ADRs. CSV-first scope and future format extensibility are owner-confirmed. Other working decisions and thresholds remain subject to their recorded approval and verification gates. If documents conflict, identify the exact conflict, propose a resolution and obtain owner approval before implementing conflicting behavior; update the affected documents, ADRs, contracts and tests together. Continue independent work where possible. Keep requirement IDs stable (FR-001–032, NFR-01–12).

## 2. Scope and delivery priorities

P0/M0–M7 delivers a usable authenticated local application: CSV import, preview, reconciliation, deduplication, accounts and currencies, payee resolution, categories, optional reported code evidence, deterministic classification, review, CSV export and recovery. Generic CSV output is required; Money Manager Ex (MMEX) is targeted and requires a synthetic target-version round-trip or an explicit owner-approved scope exception.

- P1: historical learning, fuzzy matching, community packs, additional formats and household capabilities according to the roadmap.
- P2: supervised ML, embeddings, vector search and optional local LLM experiments.
- Do not implement future milestones without a task authorizing them. Do not add Kafka, Redis, Kubernetes, microservices, a separate vector database, mandatory AI, paid APIs or public hosting to P0.
- Offline operation must work after installation, with AI disabled and external reference datasets absent. No real hosted user data before the separate security/legal readiness gate.

## 3. Architecture and technology

Follow ADR-001–003, ADR-007, ADR-011 and ADR-014. Use a modular monolith with pragmatic Ports and Adapters. Keep domain/application logic independent of FastAPI, SQLAlchemy and inference implementations. Compose dependencies at the boundary; use thin HTTP handlers, explicit application-service transaction boundaries and dedicated DTOs, not ORM objects as API responses. Keep abstractions limited to real substitution points.

Working stack (verify support and compatibility in M0; pin resolved versions): Python 3.13, uv, FastAPI/Pydantic v2, Uvicorn, pydantic-settings, PostgreSQL 17, SQLAlchemy 2.x, psycopg 3, Alembic; React/TypeScript strict mode, Vite, supported Node LTS, npm, TanStack Query and React Hook Form. Python standard-library `csv` and `Decimal` for ingestion. Later: pg_trgm, scikit-learn, pgvector, Ollama. Do not add dependencies solely for convenience without checking existing capabilities, maintenance, license and security implications.

Expected repository layout (create incrementally):

```text
AGENTS.md
backend/{pyproject.toml,uv.lock,src/transaction_classifier/,migrations/,tests/}
frontend/{package.json,package-lock.json,src/,tests/}
contracts/{openapi.json,schemas/}
packs/{merchants,import-profiles,rules}/
fixtures/synthetic/
docs/adr/
.github/workflows/
compose.yaml
.env.example
```

Backend package boundaries: `domain/`, `application/`, `adapters/`, `api/`, `bootstrap/`. Use module ownership and workspace-scoped data access. Keep SQL migrations explicit, reviewable and tested; do not rely on ORM auto-creation in production.

Apply Twelve-Factor guidance: one codebase, locked dependencies, environment-based deployment configuration and mounted secrets, configurable backing services, separate build/release/run, stateless processes, configurable port, bounded concurrency, graceful shutdown, dev/prod parity, structured stdout logs and explicit one-off admin commands. User categories/rules belong in persisted domain data, not environment variables.

## 4. Financial data integrity and file adapters

Follow ADR-005 and ADR-014. These are correctness constraints, not optional optimizations.

- Use `Decimal`, PostgreSQL `NUMERIC(20,8)` working design and decimal strings in JSON. Never use binary floating point for monetary arithmetic. Resolve OD-07 before implementing scale/rounding policies; never silently round or truncate. Expenses are negative, income positive, with explicit transaction type and currency. Preserve ISO 4217 currency and original amounts; no implicit conversion or cross-currency totals.
- Use ISO dates for transaction dates and UTC offset-aware timestamps for system events. Preserve original source values and lineage; do not silently discard malformed or duplicate-looking rows. Reconcile counts, row dispositions and amounts separately by currency.
- Keep file readers/writers separate from versioned institution import profiles and target application export profiles. Classification consumes canonical DTOs, never bank-specific CSV structures. Support configurable CSV dialect, encoding, headers, date and column mappings and signed or debit/credit amounts. Reject unsupported formats clearly. No per-bank duplicated parser or executable code in contributed profiles.
- Use account-scoped file identity and trustworthy source transaction IDs where available. A date/amount/description fingerprint is nonunique and only finds candidates; identical legitimate purchases must survive. Ambiguous matches require review. Preserve links from source rows to canonical transactions.
- Preview and validate before committing. Protect concurrent imports with transactional constraints. CSV export must reconcile with its selected records, preserve signs/currencies and provide safe spreadsheet handling without silently corrupting values. CSV is not a complete backup.

## 5. API and durable processing

Use REST, OpenAPI 3.1.x, RFC 9110 HTTP semantics, RFC 9457 Problem Details and JSON Schema 2020-12. Use `/api/v1`, workspace-scoped resource paths, opaque UUIDs, `snake_case` JSON, typed mutation schemas, stable operation IDs and documented status codes. Generate OpenAPI from routes, commit the snapshot and regenerate TypeScript types. Use Spectral and oasdiff when configured; no silent breaking changes.

Use cursor pagination with stable order and workspace/filter binding; whitelist fields. Proposed defaults: 50 rows, max 200, 20 MiB upload, 50,000 rows, 200 bulk operations (OD-20). Use ETag/If-Match for protected mutations; stale revision returns 412, missing required precondition 428. Use sanitized Problem Details and `Cache-Control: no-store` for sensitive responses.

Idempotency keys are scoped to actor, workspace and operation; same key/payload replays result, changed payload returns 409. Persist atomically; retain completed keys seven days and never expire in-flight keys. Durable import deduplication is separate.

Long-running work uses PostgreSQL-backed durable jobs, with states `queued`, `running`, `succeeded`, `failed`, `canceled`. Implement transactional claims, lease fencing, bounded retries, progress, cancellation and recovery as specified by ADR-003. At-least-once execution requires idempotent effects. Check workspace authorization and revision at commit; stale workers cannot overwrite user corrections. Polling is sufficient. Return 202 and job location for asynchronous operations as specified. Readiness checks essential DB/migration state, not optional AI.

## 6. Classification behavior and reference data

Follow ADR-006, ADR-012 and ADR-013. Payee identity, merchant type, external codes, financial activity and user budget category are independent dimensions. MCC (ISO 18245) and ISO 20022 bank transaction codes are evidence, not proof of purchase purpose. COICOP, Plaid, NAICS and ISIC mappings are future capabilities. Preserve raw codes, scheme/version, source and validation status; never present inferred codes as bank-reported. Positive reported-code predicates require unambiguous catalog-validated reported codes under the current working policy (OD-15). Missing catalogs must not prevent core classification.

Classification precedence:

1. Preserve protected user-confirmed decisions.
2. Apply account-specific explicit rules before workspace-wide rules, then descending numeric priority. Equal-rank divergent results go to review.
3. Use confirmed history when P1 is enabled, then merchant category hints.
4. Evaluate later ML, vector retrieval and LLM stages only when enabled and warranted.
5. Abstain and request review when evidence is inadequate.

Use typed, bounded declarative predicates with true/false/unknown logic; unknown does not satisfy positive conditions. Validate regex execution bounds. A P0 automatic acceptance requires an eligible explicit `auto_accept` rule; `suggest` rules and merchant hints remain suggestions. Respect transfer/refund safeguards, currency, category validity and manual locks. The CAD gas-station purchase below 15 dollars is a configurable suggestion example, not a universal truth or hardcoded global rule.

Record append-only decisions, evidence, explanation, rule/policy/model versions and revisions. Dry runs do not change effective classifications. Undo uses a compensating event; unlock and learning eligibility follow finalized OD-08 semantics. Only effective user-confirmed labels are eligible for learning. Recommendations for new categories, aliases and rules require approval.

External reference datasets and community packs require version, provenance, license, checksum and validated declarative schema. Do not bundle data without confirmed redistribution rights. Crosswalks are directional, may be conditional or non-equivalent, and must not silently replace effective budget categories.

## 7. Security and privacy (non-negotiable)

Follow the Security Design and ADR-004, ADR-008, ADR-009. Use local authentication with Argon2id and opaque server-side sessions, HttpOnly cookies and CSRF protection; finalize bootstrap/session details at M1. No default credentials. Scope every private query, mutation, job and artifact to an authorized workspace; validate object ownership on the server and use database constraints. Never rely on frontend filtering. Treat RLS and shared deployment details as gated future decisions.

- Bind to loopback by default; require HTTPS for non-loopback access. Keep database and internal services private. Do not disable authorization for convenience.
- Never read, copy, commit, upload or send real bank statements, transaction records, tokens, credentials, private embeddings or model prompts to external coding/AI services. Use synthetic fixtures and disposable databases. Do not include personal data in examples, screenshots, logs, Git history or telemetry.
- Treat uploads, file names, CSV cells, community data and model output as untrusted. Enforce size/row limits, safe artifact paths, parameterized SQL, text rendering, safe spreadsheet exports and bounded regex. Do not execute user-provided code.
- Keep financial data, secrets and sensitive identifiers out of operational logs and error responses. Log event codes, correlation IDs, duration and service version. Local opt-in observability only.
- Follow retention, purge and backup policies; deletion covers derived data, embeddings and artifacts. Do not claim immediate deletion from retained backups. Verify restoration and session invalidation before release. Never run destructive database commands against a real workspace without explicit permission.
- Apply OWASP ASVS 5.0 and API Security Top 10 controls as specified; WCAG 2.2 AA accessibility guidance. Do not claim compliance or certification without verification.

## 8. AI and ML development (later milestones)

Follow ADR-010. Prefer deterministic baselines and measure the incremental value of each stage (E0–E7). Use confirmed labels only, time-aware and unseen-merchant holdouts, versioned fixtures, models, prompts and evaluation policies. Avoid leakage. Report precision, coverage, abstention/review rate, sample size, latency and resource use. The 95% auto-accept precision target is proposed, not achieved; learned auto-accept is disabled until validated and approved. Similarity scores, historical frequencies and LLM self-reported confidence are not calibrated probabilities.

Use optional local inference through a provider port; minimize context and keep retrieval workspace-isolated. Treat retrieved text as data, not instructions. No model tools, commands, direct database access or automatic category/rule creation. Restrict outputs to valid candidate IDs or abstention, schema-validate, bound runtime and fail to review. Track model licenses. Never introduce an external inference provider or transmit financial data without explicit authorization and a separate privacy review.

## 9. Coding, testing and delivery workflow

Use PEP 8/257, Ruff, mypy (strict for new domain/application boundaries), meaningful names and focused functions. Use TypeScript strict mode, ESLint and Prettier; avoid `any` except documented boundaries. Use UTF-8, LF and consistent SQL naming. Add accessible labels, keyboard interactions and understandable error states. Prefer small reviewable changes over broad rewrites.

For every task:

1. Inspect current code/docs/tests and identify applicable milestone, requirement IDs, ADRs and open decisions. State assumptions and a small implementation plan for nontrivial changes.
2. Implement the smallest complete vertical change. Add or update tests for success, failure, boundaries, authorization and concurrency as applicable. Preserve unrelated files and existing behavior.
3. Run relevant checks using repository-defined commands; do not invent successful output. At M0 establish documented repeatable commands. Once configured, typical checks from `backend/` are `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run pytest`; from `frontend/`, `npm ci` and the actual lint/typecheck/test/build scripts in package.json. Use disposable PostgreSQL for integration/migrations and the configured Compose setup. Run contract generation/checks and relevant Playwright tests when available.
4. Review the diff for secrets, unsafe data handling, regressions, dependency changes and scope creep. Update contracts, migrations, traceability, documentation and ADRs where applicable. Report actual checks, failures, skipped checks and limitations.

Test strategy: pytest/pytest-cov, Hypothesis, real PostgreSQL via Compose/Testcontainers, HTTPX, OpenAPI contract tests, Vitest/Testing Library, Playwright, axe-core. Test exact money, reconciliation, duplicate candidates, idempotency, rule precedence, locks, stale jobs, cross-workspace isolation, malicious inputs, offline end-to-end flow and restore. Use deterministic synthetic data and model stubs in regular CI, real-model benchmarks separately. Proposed 80% backend coverage and 10k rows/60s are not substitutes for critical correctness or measured evidence.

Use GitHub Flow, short-lived branches, reviewed pull requests and Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`). SemVer for software, independent of design version. Do not push, publish, deploy, tag releases or rewrite history unless authorized. Use pinned dependencies, least-privilege CI tokens and pinned action SHAs; dependency/secret/container scans (Dependabot, pip-audit, npm audit, Gitleaks, Trivy). Use SPDX or CycloneDX SBOM at release. Do not bypass failing checks or suppress vulnerabilities without recorded owner-approved exceptions.

## 10. Definition of done and reporting

A task is complete only when linked acceptance criteria are satisfied, relevant tests actually pass, migrations and API/client contracts are consistent, privacy and financial integrity checks pass, documentation is current and CI passes where available. A stub, diagram or untested generated code is not a completed feature. A blocked check remains blocked, not passed.

At handoff report: milestone/issue and requirements addressed; changes and key files; commands executed and results; remaining failures or unrun checks; decisions/assumptions requiring approval; and the next actionable task. Keep ADR status accurate; never silently approve an outstanding choice or claim a benchmark, integration or security audit was executed when it was not.

## 11. Immediate work: M0

The baseline is design-only. Start with the roadmap's M0-01 through M0-06: repository and contributor docs, blocking ADR reviews, compatible pinned toolchain and Compose setup, CI quality gates, synthetic CSV/MMEX feasibility spike, and canonical DTO/format-profile contracts. Review the proposed Apache-2.0 license with the owner before publishing; third-party data/model licenses are separate. Resolve only decisions needed for the current gate, not every future AI detail. M0 exit requires a reproducible development setup and documented feasibility evidence. Then proceed to M1, not advanced AI.
