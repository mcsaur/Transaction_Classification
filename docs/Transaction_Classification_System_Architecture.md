# Financial Transaction Classification Engine — System Architecture

**Draft v0.6 | 2026-12-15 | Proposed for review**

Companion documents: `Transaction_Classification_Requirements.md` (v0.6) and `Transaction_Classification_Technology_and_Standards.md` (v0.6). This design elaborates those drafts; it does not establish implemented capabilities or supersede their requirements. New architectural decisions below are proposals.

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Architectural drivers

The product is an independent, privacy-first enrichment layer for financial transactions, not a budgeting system. Its first release must import bank CSVs, resolve merchants, apply configurable rules, permit review and export to Money Manager Ex (QIF or CSV) and generic CSV. Canadian and US accounts are first-class; amounts retain their original currency. Public contributors can add bank mappings, merchant packs and integrations without accessing private finances. Optional learning and AI must earn their place through measured accuracy improvements.

| Driver | Architectural response |
|---|---|
| Offline operation (NFR-01/02) | No external runtime dependency for core workflows; local database and optional local inference |
| Financial correctness (FR-003–006, 012–015) | Decimal arithmetic, durable lineage, explicit transaction types and manual locks |
| Extensibility (FR-021–026) | Typed adapter contracts, versioned declarative packs and classifier stages |
| Future multi-user (FR-022) | Workspace ownership and authorization boundaries from the first migration |
| Low operating cost (NFR-05) | One modular application, PostgreSQL, Docker Compose |
| Explainability (FR-013/014) | Append-only decision history with reproducible policy/version references |
| Usability (NFR-08) | Accessible review-first UI; no AI prerequisite |

## 2. System context

```mermaid
flowchart LR
 U[Local user / future household] --> S[Transaction Classification Engine]
 B[Bank and credit card CSV files] --> S
 S --> M[Money Manager Ex QIF or CSV / generic CSV]
 P[Reviewed public merchant and adapter packs] --> S
 S -. optional local inference .-> O[Ollama]
 S -. future adapters .-> F[Actual Budget / Firefly III]
```

Bank statements enter through deliberate file uploads, not bank credentials or direct bank connections. Pack updates are explicit and optional; no private transaction data flows back to the community. Export recipients are outside the application's trust boundary. Import compatibility with Money Manager Ex remains a release validation task.

## 3. Container architecture and deployment

```mermaid
flowchart TB
 Browser[Browser: React / TypeScript] -->|Same-origin HTTP| API[FastAPI application and static UI]
 CLI[Future CLI / maintenance commands] --> APP[Application services]
 API --> APP
 APP --> DB[(PostgreSQL)]
 W[Worker: runs inside the application process in P0] --> APP
 APP -. optional inference port .-> AI[Ollama]
 DB --> V[Persistent local volume]
```

Use a modular monolith with Ports and Adapters. In P0 one worker runs inside the application process; it can become a separate process later without changing the API (ADR-003). PostgreSQL is the system of record and proposed durable job queue. No Redis, Kafka, Kubernetes or separate vector store in P0. The React build is served from the same origin in release images; a Vite development server may proxy requests to the API.

| Service | P0 deployment | Responsibility |
|---|---|---|
| app | Required | HTTP API, UI assets, input validation, orchestration |
| postgres | Required | Financial records, configuration, jobs and audit history |
| worker | Not a separate service in P0; runs inside app | Parse, commit, reverse, classify and export jobs |
| ollama | Optional P2 profile | Local inference only; failure must not block core service |
| observability | Optional local profile | Redacted metrics/traces, no external collector required |

Publish only the app port to `127.0.0.1` by default; PostgreSQL and inference remain on private container networks unless explicitly configured. Run migrations as a one-off command before starting the release; readiness checks database connectivity and migration compatibility. Persist data in a named volume; document encrypted host storage, backup and restore. No automatic public hosting. Container versions and exact installation compatibility require verification.

## 4. Internal architecture

```mermaid
flowchart TD
 HTTP[HTTP adapter] --> AS[Application use cases]
 JOB[Job runner] --> AS
 CLI[CLI adapter] --> AS
 AS --> D[Domain types and policies]
 AS --> P[Repository / parser / exporter / inference ports]
 SQL[SQLAlchemy repositories] -. implements .-> P
 IO[File adapters] -. implements .-> P
 ML[Optional ML and AI adapters] -. implements .-> P
 SQL --> PG[(PostgreSQL)]
```

Domain and application layers must not import FastAPI, SQLAlchemy or Ollama implementations. Domain models are not API models or ORM entities. Application services enforce authorization, coordinate workflows and own units of work. The composition root wires implementations. Avoid generic frameworks or event buses unless a concrete need emerges.

### 4.1 Module ownership

| Module | Owns | Exposes to other modules |
|---|---|---|
| Workspaces/accounts | Workspace, membership, institution, account | Authorized workspace/account context |
| Imports | Profiles, batches, source rows, validation | Preview, commit, reverse and retry use cases |
| Transactions | Canonical records, duplicate candidates, transaction type | Transaction queries and controlled updates |
| Merchants | Payees, aliases, merchant types, remembered defaults, candidate resolution | Resolve payee, look up defaults and explain matches |
| Categories | Stable hierarchical category IDs and mappings | Validate/select active categories |
| Rules | Versioned predicates, priority and actions | Deterministic evaluation and preview |
| Classification | Pipeline, runs, decisions and policy | Propose and apply classification |
| Review | Confirmation, corrections, locks and feedback | Review and undo commands |
| Exports | Profiles, batch snapshots, per-target export state and output artifacts | Generate/download/void export |
| Reference data (P1) | Scheme/release registry, code assertions, provenance | Optional typed evidence, reference metadata and crosswalks. P0 has only the starter category file, owned by Categories |
| Community packs | Schema, provenance, versions, activation | Validated public reference data |
| Jobs | Durable execution status; leases and retries when a second worker is added | Submit/status/cancel |
| Learning (P1/P2) | History statistics, model metadata and optional vectors | Rank candidates, suggest rules/categories |

Cross-module writes go through explicit application services, not arbitrary repository calls from other modules. Use a shared database transaction when a workflow requires atomic updates across modules. Read models may join tables for review screens without duplicating domain rules.

## 5. Data architecture

The existing logical entity list is retained. Detailed columns, indexes, deletion behavior and physical DDL will be developed in the database design document.

```mermaid
erDiagram
 WORKSPACE ||--o{ ACCOUNT : owns
 WORKSPACE ||--o{ CATEGORY : defines
 WORKSPACE ||--o{ RULE : defines
 ACCOUNT ||--o{ IMPORT_BATCH : receives
 IMPORT_BATCH ||--o{ SOURCE_ROW : contains
 SOURCE_ROW ||--o| TRANSACTION : produces
 PAYEE ||--o{ PAYEE_ALIAS : has
 PAYEE o|--o{ TRANSACTION : identifies
 TRANSACTION ||--o{ CLASSIFICATION_DECISION : receives
 CATEGORY o|--o{ CLASSIFICATION_DECISION : suggested
 CLASSIFICATION_DECISION ||--o{ FEEDBACK : receives
 WORKSPACE ||--o{ EXPORT_BATCH : creates
```

The diagram is intentionally partial: export items, job records, pack versions, payee-category associations, memberships and duplicate links are omitted for readability. A repeated import row may link to an existing transaction instead of creating one; model that lineage explicitly in the physical schema rather than enforcing a one-to-one relationship across all imports.

### 5.1 Data zones

| Zone | Contents | Policy |
|---|---|---|
| Source | Raw row, parser/profile version, file hash | Preserve for traceability; removable via explicit deletion |
| Canonical | Signed decimal amount, currency, dates, original/normalized description, account, type | Stable identifiers; classification does not alter financial facts |
| Knowledge | Public merchant facts and private aliases, categories, rules | Scope and provenance explicit; private overrides isolated |
| Decisions | Candidate, selected category, rule/policy/model versions, evidence, review history | Append history; current decision is a projection or pointer |
| Derived | History statistics, embeddings, export files | Rebuildable where possible; same privacy scope as source |

Use PostgreSQL NUMERIC and Python Decimal, ISO 4217 currency codes, date-only posting dates and UTC event timestamps. JSON monetary values are decimal strings. Do not sum unlike currencies without an explicit conversion mechanism (outside MVP). Workspace-scoped foreign keys and uniqueness constraints should prevent cross-tenant references. Public packs are separately scoped and read-only after activation; private modifications overlay rather than mutate public facts.

Reference data (P1) is a module inside the modular monolith, not an external service. Global scheme metadata and permitted releases are read-only to ordinary users; private transaction assertions and later payee assertions are workspace-owned. Import preserves raw MCC/BTC/proprietary codes and source references, emits warnings for optional invalid evidence, and commits assertions atomically with source-row links. No reference download is required.

```mermaid
flowchart LR
 S[Source row] --> T[Canonical transaction]
 S --> A[Reported code assertions]
 R[Optional reference registry] --> A
 T --> C[Classification context]
 A --> C
 P[Payee and merchant hints] --> C
 C --> D[Budget decision]
 D --> X[Explicit export mapping]
```

See [Classification Standards and Taxonomy Design v0.6](Transaction_Classification_Standards_and_Taxonomy_Design.md) for scheme semantics, provenance, release handling and adoption priorities.

## 6. Import and normalization workflow (P0)

Separate format registry → CSV parser → versioned institution profile → canonical validation/import service. The parser emits raw records, structured source locators and diagnostics; the profile maps those into canonical fields. The import service owns reconciliation, deduplication, authorization and transaction boundaries. Only CSV is registered for P0. Private artifacts are not served from the web root.


```mermaid
sequenceDiagram
 actor User
 participant API
 participant DB
 participant Worker
 User->>API: Upload CSV and select profile/account
 API->>DB: Create batch and durable preview job
 API-->>User: Batch ID and status location
 Worker->>DB: Claim job; parse and validate rows
 Worker->>DB: Persist source rows and preview results
 User->>API: Review mapping, errors, duplicate candidates
 User->>API: Confirm commit
 API->>DB: Enqueue commit job
 Worker->>DB: Create canonical transactions and lineage, and enqueue classification run
 Worker->>DB: Classify new transactions
 User->>API: Retrieve committed transactions and results
```

1. Validate size, encoding, account and profile; hash the original bytes. Preserve row positions and parsing errors.
2. Parse CSV using a versioned profile ([Import Profiles](Transaction_Classification_Import_Profiles.md)); normalize debit/credit columns into signed amounts. Skip rows the bank marks as pending. Reject ambiguous amount mappings rather than guessing. Currency is explicit per account or row.
3. Preview row counts, validation failures and duplicate candidates; user chooses whether to commit valid rows while retaining rejected rows for correction.
4. Commit under transaction boundaries. Exact file reimport for the same account/workspace must not add transactions. A reliable source ID is preferred for overlapping files; otherwise compare counts of identical rows in the account and the file, propose which are already imported and confirm the proposal in one step. A fingerprint is never a unique constraint: identical legitimate transactions must remain possible.
5. Preserve raw description and extract a separate normalized description, merchant tokens and known useful identifiers. Resolve the payee, then identify type (expense/income/fee/refund/transfer candidate/unknown) in the order defined in Engine Design §4.1, before applying expense rules.
6. Classification starts automatically after commit. The user can turn this off for a batch.

Proposed batch lifecycle: `uploaded → previewing → preview_ready → committing → committed → reversed`, with failed/canceled states and explicit retry paths. A batch is committed once; uploading the same file again returns the existing batch. Reversing a batch releases the file so that it can be imported again, for example with a corrected profile (Database Design §5). The job lifecycle is separate from the business batch lifecycle.

## 7. Classification architecture

### 7.1 Separate entity resolution from category selection

Payee resolution answers **who received or sent the money**. Classification answers **what the transaction represents**. Resolve exact aliases first; fuzzy resolution (P1) can propose candidates, but must abstain on ambiguous names. Public merchant type is evidence, never a mandatory expense category. A canonical merchant can relate to many categories.

```mermaid
flowchart TD
 A[Canonical transaction] --> L{Manual lock?}
 L -->|Yes| K[Preserve confirmed decision]
 L -->|No| T[Type and merchant resolution]
 T --> R[Evaluate explicit applicable rules]
 R --> C{Conflict or uncertainty?}
 C -->|Conflict| Q[Review queue]
 C -->|Unambiguous rule| P[Acceptance policy]
 C -->|No matching rule| PD{Remembered payee default?}
 PD -->|Yes| P
 PD -->|No| H[Confirmed history / merchant hints]
 H --> M[Optional ML / vector / LLM]
 M --> P
 P -->|Accept| D[Persist decision]
 P -->|Suggest / abstain| Q
 Q --> F[User feedback and confirmed decision]
```

History and fuzzy matching are P1; ML, embeddings and LLM P2. At P0, no matching explicit rule leads to a remembered payee default, then a merchant hint, a mapped bank category or review. The optional stages are skipped when disabled; accepted earlier outcomes are not replaced by later stages. Unresolved transfer candidates must not automatically become expense classifications.

### 7.2 Stage contract (conceptual)

```python
class ClassifierStage(Protocol):
    def evaluate(self, context: ClassificationContext) -> StageResult: ...
```

Context includes workspace-scoped transaction, resolved merchant candidate, permitted categories, active rule versions, applicable payee defaults, optional reported code assertions (P1) with source, release and validation status, and optional confirmed historical evidence. Result includes outcome (`candidate`, `abstain`, `conflict`, `error`), category ID if any, method, version, evidence references, reason and optional score with score type. Stage implementations do not persist decisions, mutate rules, or invoke arbitrary tools. The orchestrator applies acceptance policy and persists provenance. Scores from different methods are not assumed comparable or calibrated.

### 7.3 Rules and precedence

Manual confirmation/lock > applicable explicit rule > remembered payee default > confirmed history > merchant hints > mapped bank category > learned candidates. Within explicit rules, evaluate scope and priority deterministically; equally ranked divergent actions require review. Proposed tie policy: same priority and same outcome may consolidate evidence; never break conflicting ties using creation time. User rules can override public hints. Rules are validated JSON predicate trees with bounded nesting and safe regex execution; no executable code.

Example: gas station, expense, CAD, absolute expense amount < 15.00 → suggest `groceries.snacks`. Exactly CAD 15 does not match. Unknown currency or transfer type does not match. A user can choose a different category or approve a future rule separately. The application cannot infer item-level purchases from a bank statement alone.

Reported codes are optional P1 evidence, not a mandatory stage or overriding authority. Code-dependent predicates abstain on missing/invalid required evidence; raw predicates remain pending approval. Preserve locks and transfer guardrails. Record used assertion IDs and release/mapping versions in decisions. P1 crosswalks are directional and never silently alter effective categories.

### 7.4 Review and learning

Review records the candidate and original evidence, then records confirm/correct/unknown as a new decision event with actor and revision. Use optimistic concurrency so stale screens cannot overwrite newer decisions. Undo appends a compensating event. Reclassification runs support dry-run and skip locked records; unlocking is explicit. Batch approval is scoped to selected rows and reports individual conflicts. A correction can also be remembered for the payee ("always for this payee"), which is stored as an editable default and applied from the next import on. Confirmed feedback feeds future history; predictions do not become training labels automatically.

## 8. Optional AI and knowledge architecture (P1/P2)

Start with exact aliases and deterministic rules. P1 adds pg_trgm lexical search, confirmed category counts by merchant/currency/amount band, recurring patterns and rule suggestions. P2 evaluates TF-IDF plus logistic regression, pgvector and local LLMs on the same held-out data before adoption. Use a provider port for embeddings/inference; no dedicated vector service. Store embedding provider/model version, dimensions and source revision; invalidate/rebuild on changes and delete with source data.

Retrieve workspace-filtered evidence before model inference, pass only allowed category IDs and minimal relevant context, treat imported text as untrusted data, validate structured output, enforce timeouts and limits. Unknown IDs, invalid output, unavailable model or low evidence fall back to review. No external inference or telemetry by default. AI suggestions for missing categories and rules require human approval; the model cannot write configuration directly.

Evaluate by chronological split and unseen-merchant split; report auto-accept precision with coverage, macro F1, review rate, correction rate, latency and resource cost. The proposed 95% auto-accept precision threshold is an evaluation target, not an achieved result. Avoid model confidence as a substitute for measured performance.

## 9. Job processing and recovery

**P0:** one worker inside the application process takes the oldest queued job from a PostgreSQL table. An advisory lock prevents a second worker. Jobs interrupted by a restart are marked failed and can be rerun safely.

**Before a second worker is added:** a PostgreSQL-backed queue using short claim transactions, row locks such as `FOR UPDATE SKIP LOCKED`, renewable leases and bounded attempts. Workers claim jobs, commit the claim, process outside the claim transaction, then persist outcomes. Durable unique operation keys and transactional checkpoints guard repeat effects. Expired leases allow retry; a fencing token or equivalent ownership check prevents stale workers from finalizing. This is at-least-once execution, not a claim of exactly-once delivery.

| Job | Retry safety |
|---|---|
| Preview | Replace or upsert preview rows by batch and row index |
| Commit import | Account-scoped import identity and atomic lineage/transaction writes |
| Reverse import | One transaction; repeating it on a reversed batch changes nothing |
| Classify | Run/transaction/version identity plus revision and manual-lock checks |
| Export | Fixed selection and decision revisions; publish only complete artifact |

Persist progress and safe error codes, plus attempts, lease owner and expiry once leases exist. Cancellation is cooperative; already committed changes are not silently rolled back. Retry transient errors only; validation errors require correction. Use bounded batches and database connection pools. A job failure must be visible to the user. No financial text in operational error messages.

## 10. API and frontend architecture

Follow REST, OpenAPI 3.1.x, RFC 9110 and RFC 9457 as specified in the standards document. All business endpoints under `/api/v1/workspaces/{workspace_id}`; health endpoints outside the API prefix. Use typed FastAPI schemas, generated TypeScript client types and a CI-checked OpenAPI snapshot. Use cursor pagination, `ETag`/`If-Match` for revisions and `202` plus status URL for queued work. The detailed API contract is a separate planned artifact.

| UI area | Primary workflow |
|---|---|
| Dashboard | Import status, unresolved count, classification method summary |
| Import wizard | Select account/profile, upload, map, preview, check account, confirm overlap, commit; reverse or retry from import history |
| Transactions/review | Filter, inspect evidence, confirm, correct just this one or always for this payee, batch approve |
| Merchant management | Aliases, merchant type, candidate categories, remembered defaults |
| Categories | Tree management, archive, stable ID mappings |
| Rules | Form-based predicates, priority, dry run, conflict inspection |
| Export | Start from transactions not yet exported, map categories, inspect unresolved and changed items, download, void |
| Settings | Local config, optional packs, later AI settings and diagnostics |

React/TypeScript with TanStack Query for server state and React Hook Form for forms. Server remains authoritative for rules, amounts, permissions and decisions. Accessible keyboard review flows, no color-only status, explicit currency labels and useful error messages. Poll job status initially. No persistent sensitive browser storage unless explicitly designed and reviewed.

## 11. Export architecture

Authorized immutable snapshot → versioned target profile → CSV or QIF writer → private artifact. Target profiles map fields/categories; writers serialize mapped records, without owning authorization or modifying source transactions. A future writer must not require changes to classifier logic. Record adapter version, profile version, checksum, counts and per-currency totals.


Exporter port accepts a reviewed transaction snapshot, target profile, mappings and explicit unresolved-row policy. Preserve amount and currency, source identifiers where supported, and trace export selection/revisions. Export generation must not modify transactions. Generic CSV includes safe spreadsheet output mode; finance application-specific modes must preserve target compatibility and document handling of formula-like text. Never silently coerce values or drop unresolved rows. New exports default to transactions not yet exported to that target. Warn when a target cannot represent a source field, currency or category hierarchy.

Proposed retention: generate short-lived downloadable artifacts stored in managed local storage or PostgreSQL for small files; retain export metadata separately. Exact storage and retention require an ADR. Restrict downloads to authorized workspace. Verify Money Manager Ex with synthetic import round-trip before declaring support. Actual Budget and Firefly III are P1 adapters after interface validation.

## 12. Security, privacy and trust boundaries

| Threat | Control |
|---|---|
| Malicious CSV or pack | Size/row limits, strict parser/schema, bounded regex, no code execution |
| Cross-workspace data leakage | Server-side authorization, workspace-filtered repositories, scoped FK constraints and negative tests |
| Local browser cross-site attacks | Loopback binding, host/origin validation, same-origin UI, CSRF protection for cookie sessions |
| Sensitive logs and prompts | Redaction by design, no raw amounts/descriptions/prompts in operational logs |
| Prompt injection | Untrusted input isolation, schema-constrained outputs, no model tool access |
| Export disclosure | Explicit selection, authorized downloads, artifact retention and safe file handling |
| Supply chain / malicious packs | Locked dependencies, scanning, review, provenance and licenses |
| Disk loss or theft | Document encrypted host storage, backup/restore and retention; no claim of default encryption at rest |

Local mode assumes a trusted OS user but is not exempt from browser security. P0 uses interactive local-owner bootstrap, Argon2id and server-side sessions; enforce workspace authorization at every boundary. P1 extends membership management; verify isolation before enabling shared use. Do not expose the local deployment publicly. Hosted operation requires a separate security readiness review, HTTPS, secure authentication, operational controls and privacy policy. Audit history is access-controlled and subject to explicit user deletion; append-only ordinary operations do not mean permanent retention.

## 13. Community extension architecture

Prefer declarative JSON/YAML mappings and packs over runtime executable plugins. Publish versioned schemas, example fixtures, compatibility metadata, provenance and licenses. A bank profile defines parsing and field mapping, a merchant pack defines reference facts, and a rule pack defines optional category hints/predicates. Importing a pack produces a validation/diff preview; activating a new version is explicit and reversible. Private rules and mappings are not uploaded. Executable Python adapters are reviewed code contributions with contract tests, not downloaded and executed automatically. Code license Apache-2.0 remains proposed; data/model licenses separate.

Reference pack installation requires a validated manifest, source-specific rights approval, checksum, immutable release and rollback support. P0 ships only original starter categories and scheme metadata; P1 adds lawful datasets and crosswalks. No private data may enter a public pack.

## 14. Reliability and observability

Apply Twelve-Factor guidance from the standards document: one repository, locked dependencies, external deploy configuration, backing services, immutable releases, stateless processes, port binding, independent concurrency, graceful shutdown, environment parity, stdout logs and one-off administrative commands. User preferences live in the database, not deployment environment variables.

Track request/job correlation IDs, duration, counts and method coverage without transaction content or high-cardinality financial identifiers. Health: liveness checks process, readiness checks essential DB/migrations; optional AI failure is degraded functionality only. Benchmark import and non-AI classification of 10,000 rows against proposed 60 seconds on documented hardware. Test backup restore and interrupted imports. No measured throughput or recovery guarantee yet.

## 15. Architecture verification and implementation sequence

| Slice | Deliverable | Verification |
|---|---|---|
| 0 | Repository, ADRs, Compose, database migrations, CI | Clean setup with synthetic data; no external AI |
| 1 | Workspace/account and CSV import/preview/commit | Signs, decimals, currency, errors, exact reimport, overlapping candidates |
| 2 | Payees, categories and transaction types | Alias resolution, hierarchy cycles, type order and fallback |
| 3 | Review and remembered corrections | Provenance, manual locks, stale updates, undo, defaults applied to the next import |
| 4 | Export | Generic CSV, MMEX round-trip, only new transactions selected |
| 5 | Contextual rules and release hardening | Conditional boundaries, conflicts, dry run, job interruption, restore, accessibility |
| 6 (P1) | History, fuzzy matching, packs, additional adapters and households | Tenant isolation, confirmed-only learning, version rollback |
| 7 (P2) | ML, embeddings, LLM and evaluation | Held-out benchmarks, malformed output, offline fallback |

### Requirements traceability

| Requirement IDs | Architecture sections |
|---|---|
| FR-001–006 | 5–6, 9 |
| FR-007–012 | 4, 7 |
| FR-013–015 | 7, 10–11 |
| FR-016–020 | 7–8 |
| FR-021–023 | 11–13 |
| FR-024–026 | 8 |
| FR-027 | 5; future split module with exact amount conservation |
| FR-028 | 3–4, 10, 12 |
| FR-033–037 | 4, 6–7, 10–11 |
| NFR-01–06 | 3, 6, 9, 12–15 |
| NFR-07–08 | 10, 14–15 |
| NFR-09–12 | 5, 12–14 |

## 16. Proposed ADR backlog and open decisions

| ADR | Proposed decision / question | Status |
|---|---|---|
| 001 | Modular monolith, Ports and Adapters | Proposed baseline |
| 002 | PostgreSQL only initially; pg_trgm P1, pgvector optional P2 | Proposed baseline |
| 003 | Database-backed jobs; one in-application worker in P0, leasing later | Simplified in v0.4; details pending |
| 004 | Workspace scope and local session/authentication | Workspace scope and local sessions baseline; implementation details open |
| 005 | Import identity, count-based overlap, reversal | Proposed; validate against synthetic bank fixtures |
| 006 | Rule precedence, manual locks and acceptance policy | Proposed; confirm priority/scope semantics |
| 007 | API contract generation and version compatibility | Proposed baseline; verify toolchain |
| 008 | Source file, export artifact and backup retention | Open |
| 009 | Community pack trust, licensing and versioning | Open |
| 010 | Model/provider selection and evaluation gates | Deferred to P2 |
| 011 | Packaging and optional SQLite support | Deferred; PostgreSQL baseline |

The v0.6 baseline uses a PostgreSQL job table with one in-application worker; ADR-003 describes what to add before a second worker. The MVP UI requires an internal HTTP API; public automation API/CLI remains P2. Physical database schema, exact API contracts, rule grammar, local session mechanism, retention defaults and integration compatibility are not yet finalized. No code, load test, security audit or deployment validation has been performed.

Add ADR-012 (multi-dimensional classification), ADR-013 (reference data licensing, release pinning and crosswalk semantics; coordinate with ADR-009), and ADR-014 (format adapter registry and CSV-first scope). Verify FR-029–032 (P1/P2) with offline imports, assertion isolation, missing evidence, version stability and explicit mapping tests.

## 17. Next design documents

Database Design and API Specification are now companion v0.6 drafts. Next: ADRs, AGENTS.md and M0 implementation; all ten design documents are now part of the v0.6 baseline.
