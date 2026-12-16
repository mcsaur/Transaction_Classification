# Financial Transaction Classification Engine
## Technology stack and engineering standards

**Draft v0.5 | 2026-12-15 | Proposed for approval**

Companion to [Software Requirements v0.5](Transaction_Classification_Requirements.md). The requirements document defines what the product does; this document defines how it should be built, tested, released and maintained. No implementation or standards certification is implied.

> **v0.5 baseline:** CSV is the only transaction input/output format required for P0; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

### 1. Engineering principles

- Local-first, privacy-first, offline-capable and free to operate for the core workflow.
- Prefer deterministic classification before machine learning or generative AI.
- Favor a modular monolith, explicit boundaries, simple deployment and measurable outcomes over unnecessary distributed systems.
- Design for contributions, portability, reproducibility, accessibility and eventual multi-user operation.
- MUST denotes a proposed mandatory project rule; SHOULD denotes a default with documented exceptions; MAY denotes optional work. P0/P1/P2 follow the requirements document. New technology choices below are proposals, not previously approved decisions.

### 2. Technology stack

| Area | Proposed technology | Phase | Rationale |
|---|---|---|---|
| Backend language | Python 3.14 | P0 | Mature data and ML ecosystem; still receives regular bug fixes, while 3.13 is security-only since October 2026 |
| Dependency management | uv, pyproject.toml, uv.lock | P0 | Reproducible environments and installs |
| HTTP API | FastAPI, Pydantic v2, Uvicorn | P0 | Validation and generated OpenAPI |
| Settings | pydantic-settings | P0 | Typed deployment configuration |
| Frontend | React, TypeScript strict mode, Vite | P0 | Typed, portable web interface |
| Frontend dependencies | npm and package-lock.json; Node.js supported LTS | P0 | Straightforward contributor setup |
| UI data and forms | TanStack Query, React Hook Form; native accessible controls where practical | P0 | Server-state management and review forms |
| Relational database | PostgreSQL 17 | P0 | Transactions, constraints, workspace isolation, extensibility |
| Persistence | SQLAlchemy 2.x, psycopg 3, Alembic | P0 | Explicit transactions, migrations and parameterized queries |
| CSV ingestion | Python csv, Decimal, configurable adapters | P0 | Exact financial data handling; avoid unnecessary dataframe dependency |
| Rules engine | Typed declarative predicates, Pydantic, JSON Schema | P0 | Auditable, portable rules; no executable user code |
| Jobs | PostgreSQL-backed job records; one worker inside the application process | P0 | Durable processing without another broker |
| Fuzzy matching | PostgreSQL pg_trgm | P1 | Lexical merchant resolution |
| Traditional ML | scikit-learn | P2 | Establish inexpensive supervised baseline |
| Vector retrieval | pgvector | P2 | Compare semantic search with lexical methods without separate database |
| Local inference | Ollama, optional small instruct and embedding models | P2 | No required cloud API or GPU |
| CLI | Typer | P2 (minimal admin commands P0) | Reuse application services |
| Python quality | Ruff, mypy, pytest, pytest-cov, HTTPX | P0 | Formatting, static checking, tests |
| UI quality | ESLint, Prettier, Vitest, Testing Library, Playwright | P0 | Unit and end-to-end regression tests |
| API contracts | OpenAPI 3.1.x, Spectral, openapi-typescript, oasdiff | P0 | Lint, typed client, detect breaking changes |
| Deployment | Docker, Docker Compose v2, OCI images | P0 | Consistent Windows/ Linux/macOS setup |
| CI/CD | GitHub Actions, Dependabot, Trivy, pip-audit, Gitleaks | P0 | Automated checks and software supply-chain protection |
| Releases | Conventional Commits, semantic-release or compatible Python release tooling | P0 | Automated versioning and changelog |
| Observability | Python logging (JSON); OpenTelemetry SDK and optional local collector | P0 logs / P1 telemetry | Privacy-safe diagnostics and performance measurement |
| Documentation | Markdown, Mermaid, ADRs, GitHub | P0 | Contributor-friendly documentation |
| Code license | Apache-2.0 proposed | P0 | Permissive distribution with patent grant; data/model licenses separate |

Version choices are conservative starting baselines, not claims of latest releases. Before scaffolding, verify compatibility and support windows, pin exact resolved dependencies and container digests, and record them in an ADR. Upgrade routinely. Do not require Ollama, pgvector, Kubernetes, Kafka, Redis, cloud services or a paid license for the MVP. SQLite and public hosting are deferred decisions.

### 3. Architecture and boundaries

Use a modular monolith with ports-and-adapters principles, not a heavy enterprise framework. Domain and application modules MUST NOT import FastAPI, SQLAlchemy or Ollama implementations. Keep abstractions focused on actual substitution points: import adapters, export adapters, repositories, classifier stages and inference providers. Use dependency injection at composition boundaries. API endpoints remain thin; application services own transaction boundaries and business workflows. Do not share ORM objects as external API contracts.

```mermaid
flowchart LR
 UI[React UI] --> API[FastAPI HTTP adapter]
 CLI[CLI] --> APP[Application services]
 API --> APP
 APP --> DOM[Domain: transactions / payees / rules]
 APP --> PORTS[Storage and provider ports]
 PORTS --> DB[(PostgreSQL)]
 PORTS --> IO[Import/export adapters]
 PORTS --> AI[Optional local ML / Ollama]
 WORKER[In-application worker] --> APP
```

Modules: accounts/workspaces, imports, transactions, merchants, categories, rules, classification, review, exports, community packs, optional ML. Keep one database with explicit module ownership; use database constraints where appropriate. Add a workspace ID from day one even in single-user mode. No separate services until a measured scaling, security or deployment requirement warrants them.

### 4. Twelve-Factor App methodology

Apply the [Twelve-Factor App](https://12factor.net/) methodology pragmatically to a local-first product. It is architectural guidance, not a certification or a mandate for cloud deployment.

| Factor | Project implementation |
|---|---|
| I. Codebase | One Git repository, multiple deployments; no environment-specific forks. |
| II. Dependencies | Declare and lock Python and Node dependencies; build reproducibly. |
| III. Config | Deployment configuration through environment variables or mounted secrets; user rules and categories belong in the database, not environment variables. |
| IV. Backing services | Configure PostgreSQL and optional inference endpoints externally; replace providers via adapters. |
| V. Build, release, run | Build immutable images in CI; release with versioned config; execute without installing dependencies at startup. |
| VI. Processes | Stateless API/worker processes; durable data and jobs in PostgreSQL or explicitly managed storage. No required in-memory session state. |
| VII. Port binding | Serve HTTP directly through configured port; loopback-only host publishing by default. |
| VIII. Concurrency | One application process with one worker in P0; separate and scale them only when needed (ADR-003); bound worker concurrency and database connections. |
| IX. Disposability | Graceful shutdown, bounded timeouts, resumable jobs, safe retries and recovery of abandoned work. |
| X. Dev/prod parity | Use PostgreSQL and the same application images/config schema across environments; use synthetic data in development and CI. |
| XI. Logs | Emit structured events to stdout/stderr; local rotation/retention; no mandatory external log collector. |
| XII. Admin processes | Run migrations, pack updates, backups and maintenance as explicit one-off commands using the release environment. |

Local persistent volumes and offline operation are intentional. No financial payloads in logs or remote telemetry. Optional AI remains a backing service, not a startup dependency.

### 5. API standards and design rules

**Decision:** REST-style resource-oriented HTTP API with JSON; OpenAPI 3.1.x as the machine-readable contract, RFC 9110 HTTP semantics, RFC 9457 Problem Details for errors. REST is an architectural style; OpenAPI describes the interface. They complement one another. Do not introduce GraphQL, gRPC or JSON:API envelopes in the MVP; evaluate them only against a concrete need.

OpenAPI 3.2 is available, but FastAPI documents generation of 3.1.0. Adopt 3.1.x for compatibility and validate the actual generated version; do not relabel a schema to pretend support. API work is needed for the MVP UI; FR-028's public automation API and CLI remain later deliverables.

#### 5.1 Contract governance

- API base path `/api/v1`; operational endpoints `/health/live` and `/health/ready` outside it. Version the product separately using SemVer. Do not bump URL version for compatible changes.
- Design endpoint behavior and request/response models before implementing; generate OpenAPI from typed FastAPI routes, commit the generated snapshot and verify it in CI. Generate TypeScript types from that snapshot. Provide Swagger UI and ReDoc locally; restrict exposure when hosted.
- Stable operation IDs, tags, documented auth, examples, nullable/required fields, status codes and errors. Validate requests and serialize responses through dedicated schemas; forbid unknown fields on mutation requests where safe. Clients tolerate new response fields.
- Use JSON `snake_case` consistently with Python and DB conventions; TypeScript boundary types generated from the contract. Resource paths use lowercase plural nouns and kebab-case where needed. Opaque UUID identifiers, never expose internal account numbers.
- Additive optional fields are preferred. Announce removals and incompatible changes; publish migration guidance and an ADR. Run schema lint, generated-client checks and breaking-change detection on pull requests.

#### 5.2 Example resources (proposed, not a complete API specification)

| Method and path | Behavior |
|---|---|
| POST /api/v1/workspaces/{workspace_id}/import-batches | Upload multipart file and import profile; create preview batch (201) |
| GET /api/v1/workspaces/{workspace_id}/import-batches/{id} | Preview/status and validation summary |
| POST /api/v1/workspaces/{workspace_id}/import-batches/{id}/commit | Commit validated rows once; 202 when queued |
| GET /api/v1/workspaces/{workspace_id}/transactions | Filtered, paginated transactions |
| GET /api/v1/workspaces/{workspace_id}/transactions/{id} | Transaction details and classification provenance |
| POST /api/v1/workspaces/{workspace_id}/classification-runs | Start classification or dry run; 202 |
| GET /api/v1/workspaces/{workspace_id}/classification-runs/{id} | Progress and result summary |
| POST /api/v1/workspaces/{workspace_id}/transactions/{id}/reviews | Record confirmation/correction as an auditable event; 201 |
| GET, POST /api/v1/workspaces/{workspace_id}/payees | List or create payees |
| GET, POST /api/v1/workspaces/{workspace_id}/categories | List or create categories |
| GET, POST /api/v1/workspaces/{workspace_id}/rules | List or create rules |
| PATCH /api/v1/workspaces/{workspace_id}/rules/{id} | Update validated rule with concurrency protection |
| POST /api/v1/workspaces/{workspace_id}/export-batches | Create an export; 201 or 202 as documented |
| GET /api/v1/workspaces/{workspace_id}/export-batches/{id}/file | Authorized export download |

Use GET for read-only operations, POST to create resources or invoke workflow commands, PUT for complete replacement if supported, PATCH for documented partial updates and DELETE for explicit removal. For PATCH specify JSON Merge Patch (RFC 7396) where adopted, or a distinct typed patch contract with clearly defined null semantics. Return 201 with Location for new resources, 202 with job status location for accepted work, 204 for successful no-content responses. Errors: 400 malformed request, 401 missing/invalid authentication, 403 forbidden (or 404 to conceal cross-workspace resources), 404 absent, 409 conflict, 412 stale precondition, 413 oversized upload, 422 semantic validation, 429 throttling and 500 unexpected error. No stack traces or raw financial data in responses.

#### 5.3 Problem Details (RFC 9457)

Use `application/problem+json` for API errors, including FastAPI validation failures. Stable machine-readable problem type/code and optional field errors; HTTP status must match the body. Example (synthetic):

```json
{
  "type": "about:blank",
  "title": "Unprocessable Content",
  "status": 422,
  "detail": "The import profile is invalid.",
  "code": "INVALID_IMPORT_PROFILE",
  "errors": [{"field": "currency", "code": "unsupported_currency"}],
  "request_id": "example-request-id"
}
```

Use documented URI identifiers for custom problem types where appropriate. Never include the rejected raw statement row in error telemetry. Validation error details must be safe for the authenticated owner; logs contain codes, not values.

#### 5.4 Collection, concurrency and job conventions

- Use opaque cursor pagination for transaction lists, with stable ordering (transaction_date, id), default limit 50, maximum 200; return `{ "items": [], "next_cursor": null }`. Cursor includes/binds filters and workspace; validate server-side. Whitelist filters and sort fields. Other small collections may use the same convention.
- Use ETag/If-Match on mutable rules and review operations to prevent lost updates; define response 412 on a stale revision and 428 when a required precondition is absent.
- Deferred to the public automation API (FR-028): for import commit, classification and export creation, support a documented application-level `Idempotency-Key` convention scoped to workspace, operation and caller. Same key + same payload returns the original result; different payload returns 409. Persist keys transactionally, document retention (seven days after completion; never expire in-flight keys); import deduplication is separate and durable.
- Job states: queued, running, succeeded, failed, canceled. Record progress, safe error codes and timestamps. An interrupted job must not silently lose work: mark it failed and allow a safe rerun. Add attempts, leases and bounded retries before a second worker exists. Polling is sufficient initially; no mandatory WebSockets.
- Never retry non-idempotent mutations blindly. Apply bounded upload size, request size, job concurrency and pagination limits. Use `Cache-Control: no-store` for sensitive responses.

### 6. Financial data and interoperability standards

**Format contracts:** use Python standard-library `csv` for P0. Keep versioned dialect/parser options separate from institution and target mappings. Register reviewed parser/writer implementations by format key and version; profiles are declarative and cannot load code. Preserve source locators, raw fields, adapter/profile versions and checksums. Validate limits, content and mapping; reject unsupported formats. Future XML/ZIP-based parsers require format-specific threat review. Use real PostgreSQL integration tests, synthetic public fixtures and CSV reimport/reconciliation tests.


| Standard or convention | Application |
|---|---|
| ISO 4217 | Currency codes, currency-specific precision; CAD/USD initially |
| ISO 8601 / RFC 3339 | Date-only bank posting dates `YYYY-MM-DD`; UTC timestamps with offset for events |
| RFC 8259 | UTF-8 JSON interchange |
| RFC 9562 | UUID identifiers (UUIDv4 initial default) |
| RFC 4180 | Baseline CSV dialect; explicit adapter overrides for actual bank exports |
| JSON Schema Draft 2020-12 | Validate versioned rule, merchant and import packs |
| Unicode NFKC | Normalize derived matching text only; retain original source unchanged |

Money MUST use Python Decimal, PostgreSQL NUMERIC (proposed 20,8 with explicit bounds and validation), and decimal strings in JSON. Never use binary floating point for monetary arithmetic. Validate supported currency minor units where applicable; reject excess precision rather than silently rounding. FX rates, if added, have separate precision and provenance. Preserve source amount and direction; canonical convention: expenses negative, income positive; `expense_amount` is positive magnitude for an expense. Never infer currency from a symbol alone. Account currency and adapter mapping are explicit. A CAD threshold does not match USD. Store transaction date separately from import and audit timestamps; preserve source date/time where available.

```json
{"id":"dcf8a6e7-dde3-4e5e-aad0-ffea3d0e90e2","transaction_date":"2026-12-01","amount":"-8.75","currency_code":"CAD","transaction_type":"expense"}
```

Raw rows, mapping version, source checksum and import lineage are retained subject to deletion/retention policy. Deduplication must distinguish repeated files from legitimately identical purchases. Use database constraints, explicit transactions and reviewable overlap candidates. Preserve manual classification locks and rule/model version history. Use safe CSV export modes against spreadsheet formula injection; machine import profiles must document any escaping and information loss. Verify Money Manager Ex round-trip before advertising compatibility.

#### 6.1 Classification and reference data standards

| Scheme | Engineering adoption |
|---|---|
| ISO 18245:2023 MCC | P1 optional reported four-digit string and merchant enrichment |
| ISO 20022 external BTC | P0 informs internal types only; P1 optional domain/family/subfamily tuple; not full messaging conformance |
| Internal budget taxonomy | P0 original, editable, stable keys and IDs |
| UN COICOP 2018 | P1 consumption-purpose crosswalk; not cash-flow classification |
| Plaid PFC v2 | P1 optional vendor interoperability, subject to rights |
| NAICS / ISIC | P2 optional industry evidence; explicit jurisdiction and edition |

Use pinned releases, source metadata, checksums and rights approval before bundling data. Preserve unknown and deprecated codes; never equate syntax validation with catalog membership or transaction truth. No dataset dependency in P0. Keep public reference data separate from workspace evidence; never log private assertions. Directional mappings use exact/source_broader/source_narrower/related/conditional semantics; export profiles require explicit destination. No ISO certification is claimed.

See [Classification Standards and Taxonomy Design v0.5](Transaction_Classification_Standards_and_Taxonomy_Design.md) for scheme semantics, provenance, release handling and adoption priorities.

### 7. Database and data engineering practices

- Normalize authoritative records; avoid premature warehouse architecture. Explicit foreign keys, workspace-scoped uniqueness and indexes, check constraints and transaction boundaries. Include workspace in cross-record foreign keys where practical to prevent cross-tenant references.
- Alembic migrations committed with code, tested from empty and previous supported releases. Avoid destructive automatic migrations at application startup. Document backup before risky upgrades and restore/forward-fix strategy.
- Use SQLAlchemy bound parameters, no interpolated SQL. Analyze representative query plans before optimization; index workspace/date, aliases and foreign keys as needed. Consider PostgreSQL row-level security as defense in depth in P1, with explicit application authorization regardless.
- Import pipeline: stage, validate, normalize, deduplicate, classify, review, export. Record counts and reconcile accepted/rejected rows and totals per currency. No silent drops or implicit conversion. Maintain immutable ordinary audit events with explicit authorized deletion support.
- Public merchant facts and private history are separate datasets. Version packs, validate schemas, track provenance/licensing, preview changes and support rollback. Never accept executable code in rule packs. Bound regex complexity and input size; prefer a safe regex subset/engine. No dynamic eval.

### 8. Security, privacy and accessibility

Use OWASP ASVS 5.0 as the verification checklist (target applicable Level 2 controls before hosted/multi-user release), OWASP API Security Top 10 and OWASP Top 10 as threat-awareness guides. No claim of certification. Map applicable controls to tests and document exclusions. Use WCAG 2.2 AA as the accessibility target, starting with keyboard-based transaction review, focus visibility, labels, error summaries, contrast and screen-reader announcements.

- P0 local mode binds host ports to loopback; do not publish database or model ports by default. Loopback is not authentication: validate Host and Origin, restrict CORS, protect state-changing endpoints against CSRF/drive-by browser requests; use authenticated server-side local sessions with Argon2id and interactive owner bootstrap. Threat model local mode before release.
- P1 multi-user mode requires server-side authorization on every financial resource and job, workspace membership and owner/member policies. Use a vetted authentication library; prefer same-origin secure HttpOnly cookies for browser sessions, CSRF tokens, session rotation and expiry. P0 uses local accounts and Argon2id; evaluate OIDC for P1 or hosted use. Do not implement custom cryptography. OAuth/OIDC for external identity only if needed.
- Hosted mode requires HTTPS, rate limiting, secure headers, least privilege, secret rotation, encrypted storage/backups, retention/deletion controls and a threat-model review. No public hosting until controls are verified. Legal/privacy obligations depend on jurisdiction and deployment; not resolved by this document.
- Validate file type, size, encoding and paths; isolate temporary files and clean up. Prevent formula injection, XSS, SQL injection, malicious regex and unsafe outbound requests. Do not fetch merchant URLs supplied by imports automatically.
- No outbound financial data, cloud inference, analytics or telemetry by default. Use allowlisted local model endpoints; prompt content stays local. Treat merchant descriptions as untrusted data, not instructions. Model output cannot execute tools or mutate categories/rules without approval.
- Never commit real statements, prompts, account identifiers, database dumps, secrets or private evaluation files. Use synthetic fixtures and secret scanning. Backups may contain sensitive data; test restore and document deletion limitations of backups.

### 9. Coding and repository standards

Follow PEP 8, PEP 257 and modern Python typing; Ruff formats/lints; mypy checks typed boundaries (strict for new domain/application code). TypeScript strict mode, ESLint and Prettier; avoid `any` except documented adapter boundaries. SQL snake_case; singular/plural choice consistent (plural table names proposed). Keep functions focused; use composition over inheritance; prefer meaningful names and domain types; no abstraction solely for a future hypothetical feature. Adopt EditorConfig, UTF-8, LF and automated formatting. Use UTC in runtime and explicit locale formatting in UI.

Proposed monorepo:

```text
backend/
  pyproject.toml
  uv.lock
  src/transaction_classifier/
    domain/
    application/
    adapters/
    api/
    bootstrap/
  migrations/
  tests/
frontend/
  package.json
  package-lock.json
  src/
  tests/
contracts/
  openapi.json
  schemas/
packs/
  merchants/
  import-profiles/
  rules/
fixtures/synthetic/
docs/
  requirements.md
  technology-and-standards.md
  adr/
  api/
.github/workflows/
compose.yaml
.env.example
README.md
LICENSE
CONTRIBUTING.md
SECURITY.md
CHANGELOG.md
```

Document module ownership, contributor setup, API contracts and decisions. Use short ADRs (context, decision, alternatives, consequences, status). Keep actual credentials out of `.env.example`. AI-assisted contributions follow the same review/testing rules as manually written code; never send private data to external coding assistants. Add an AGENTS.md with links to this document and rules once repository exists; avoid duplicating policy.

### 10. Testing and AI evaluation

| Test layer | Required coverage |
|---|---|
| Unit | Parsing, decimals, currency guards, rule precedence, manual locks, normalization and classification abstention |
| Property-based (Hypothesis, proposed) | Amount conservation, repeated and overlapping imports, safe normalization and rule boundaries |
| Integration | Real PostgreSQL via Compose/Testcontainers, migrations, job retry, authorization, deduplication and import/export |
| Contract | OpenAPI schema lint, request/response validation, generated client drift and breaking changes |
| UI | Review corrections, keyboard flows, invalid uploads, filtering and export |
| Security | Cross-workspace IDs, CSRF, malicious files, formula injection, regex abuse, secret leaks and privacy-safe logs |
| End-to-end | Synthetic bank CSV through classification, correction and export; offline with AI disabled |
| Performance | 10,000 typical rows within proposed 60 seconds on documented hardware; measure rather than claim |

Use deterministic fixtures and a test database; do not mock the database for persistence integration tests. Proposed initial coverage gate: 80% line coverage on backend overall, with critical monetary, authorization and rule branches explicitly tested; coverage is not a substitute for correctness. Add accessibility checks (axe-core) plus manual keyboard and screen-reader testing. Use small deterministic model stubs in normal CI; real-model evaluation is optional and separately reproducible.

AI governance: version datasets, model artifacts, embeddings, prompts and policy thresholds. Start with rules and confirmed history; compare TF-IDF/logistic regression, pg_trgm, embeddings and small LLM against shared held-out test sets (time split and unseen-merchant split). Avoid label leakage, train only on confirmed classifications, record latency and resource usage, report precision/coverage and review rate. Proposed auto-accept precision target 95% with denominator and coverage reported; self-reported LLM confidence is not calibrated evidence. Restrict candidate categories, schema-validate output, allow abstention, fail safely to human review. Track model/data licenses, no forced external inference. Optional models should be selected by benchmark, not parameter count alone.

Reference-data tests (P1): absent datasets, leading zeroes, unknown releases, invalid BTC combinations, reported/inferred separation, stable identifiers, cross-workspace isolation, taxonomy update/rollback and license manifest checks. Include MCC/BTC evidence ablation in P2 benchmarks.

### 11. CI/CD and supply chain

Use GitHub Flow (short-lived branches, pull requests into main); protected main with checks. For a solo maintainer, self-review is permitted initially; require independent review for security-sensitive changes when contributors are available. Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`; breaking changes declared). SemVer 2.0.0 for releases, pre-1.0 until a stable contract is declared. Automate release notes and tags from commits once release workflow is verified.

Pull request checks: formatting, lint, typecheck, unit tests, PostgreSQL integration, migration smoke, API schema/client drift and compatibility, frontend build, selected end-to-end tests, dependency/secret/container scans. Build images once and promote by digest. Use least-privilege workflow tokens, pin third-party actions to full commit SHAs, never expose secrets to untrusted fork workflows. Publish versioned OCI images to GHCR after checks; produce SPDX or CycloneDX SBOM and provenance attestations as public release maturity allows. Block unresolved exploitable high/critical vulnerabilities or record owner-approved time-bounded exceptions; run scheduled dependency scans. Use synthetic data only. No automated deployment of real financial data.

### 12. Operational standards

Docker Compose services: application (API plus built UI or separate frontend during development), PostgreSQL, and optional AI/observability profiles. Bind application to 127.0.0.1 by default; named persistent volume for database; non-root application containers, minimal images, health checks and graceful stop. Use `.env.example` for nonsecret settings, mounted secrets where feasible. Document backup/restore, upgrades, reset and offline operation. Database-backed jobs survive restarts; liveness checks process health; readiness checks essential database connectivity/migration state, not optional AI. Avoid orchestration complexity until measured need.

Structured log fields: timestamp, severity, service version, event code, request/job correlation ID and duration. No raw transaction details, prompts, tokens, account identifiers or financial amounts in operational logs. OpenTelemetry traces and metrics are local/opt-in, with redaction and no sensitive labels; audit records are separately access-controlled. Measure import throughput, error counts, classification method coverage and review rates. No external collector required.

### 13. Adoption plan and definition of done

| Milestone | Standards to enforce |
|---|---|
| P0 foundation | Repository, ADRs, locked stack, Compose, typed code, API contract, money/date conventions, migrations, CI, local security and synthetic tests |
| P0 usable release | Import/review/export acceptance scenarios, restore test, offline mode, accessibility baseline, Money Manager Ex verification, privacy checks |
| P1 public usability | Fuzzy matching, history, adapter packs, tenant isolation, authentication ADR, ASVS mapping, OpenTelemetry optional profile |
| P2 experimentation | ML/AI evaluation, pgvector, model provenance, public automation API/CLI, hosting only after readiness review |

A change is done when linked to a requirement or issue, tested, documented, formatted, contract-compatible (or explicitly migrated), privacy-safe and reproducible. Security and financial correctness take precedence over delivery speed. Exceptions require an ADR or issue with owner, rationale and review date.

### 14. Outstanding decisions and validation

- Approve stack and conservative runtime baselines; compatibility matrix and exact dependency versions not yet tested.
- Confirm license and contributor/data license policy before public contributions.
- Choose local session mechanism, authentication strategy for P1, and job execution details through ADRs.
- Verify API generator/linter/client compatibility; design endpoint schemas in a separate contract artifact.
- Validate Money Manager Ex imports; additional integration formats remain unverified.
- Confirm coverage/performance targets on reference hardware and select models using actual benchmarks.
- No implementation, legal review, WCAG conformance audit, or ASVS assessment has been performed.

### 15. Standards and primary references

- Twelve-Factor App: https://12factor.net/
- OpenAPI 3.1: https://spec.openapis.org/oas/v3.1.2.html ; OpenAPI 3.2: https://spec.openapis.org/oas/v3.2 ; FastAPI generation: https://fastapi.tiangolo.com/reference/fastapi/
- HTTP semantics: https://www.rfc-editor.org/rfc/rfc9110 ; Problem Details: https://www.rfc-editor.org/rfc/rfc9457
- JSON: https://www.rfc-editor.org/rfc/rfc8259 ; Merge Patch: https://www.rfc-editor.org/rfc/rfc7396 ; UUIDs: https://www.rfc-editor.org/rfc/rfc9562 ; timestamps: https://www.rfc-editor.org/rfc/rfc3339 ; CSV: https://www.rfc-editor.org/rfc/rfc4180
- JSON Schema: https://json-schema.org/draft/2020-12/ ; ISO currency codes: https://www.iso.org/iso-4217-currency-codes.html
- OWASP ASVS: https://owasp.org/projects/ASVS/ ; API Security: https://owasp.org/API-Security/ ; Top Ten: https://owasp.org/www-project-top-ten/
- WCAG: https://www.w3.org/TR/WCAG22/
- PEP 8: https://peps.python.org/pep-0008/ ; PEP 257: https://peps.python.org/pep-0257/
- SemVer: https://semver.org/ ; Conventional Commits: https://www.conventionalcommits.org/
- OpenTelemetry: https://opentelemetry.io/docs/ ; OCI: https://opencontainers.org/ ; SPDX: https://spdx.dev/ ; CycloneDX: https://cyclonedx.org/

Key API, Twelve-Factor, JSON Schema, ASVS, accessibility and SemVer references were checked during drafting. Remaining links are reference pointers; the proposed tooling has not been installed or tested together.
