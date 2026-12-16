# Financial Transaction Classification Engine — Development Roadmap

**Draft v0.3 | 2026-12-15 | Status: proposed implementation plan; CSV-first scope confirmed by project owner**

> **v0.3 baseline:** CSV is the only transaction input/output format required for P0; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and baseline

Turn the nine companion v0.3 design documents into implementable milestones, GitHub-ready work items, dependencies, acceptance gates and release objectives. Deliver working vertical slices rather than building every layer or advanced AI component in advance. The first customer is the project owner; the first public distribution is a self-hosted tool with synthetic demonstration data, not a hosted financial service.

The Requirements document's FR-001–032 and NFR-01–12 remain the baseline. Security Design, Testing Strategy, Taxonomy Design and Engine Design define applicable acceptance conditions. P0 is the first usable local release, P1 subsequent usability and learning, P2 optional advanced experiments. Milestone and issue IDs below are planning identifiers, not existing GitHub issues. No implementation status is implied.

## 2. Explicit scope decision: multiple formats, CSV first

The owner has requested support for multiple import and export file formats over the life of the project, with **CSV input and CSV output only for the first version**. This is consistent with FR-001, FR-002, FR-015 and the architecture's existing import/export ports. It clarifies that additional file formats are not required for P0; additional application profiles can still use CSV. No new format is promised for P1 or P2 until validated and prioritized.

| Capability | First version | Later candidates (not committed) |
|---|---|---|
| Bank statement import | CSV: generic and Simplii-style profiles | OFX, QFX, QIF, XLSX, JSON, ISO 20022 camt statement XML |
| Classified transaction export | Generic CSV and validated MMEX CSV profile | OFX/QIF where representable; XLSX, JSON; other target profiles |
| Budgeting integrations | File-based Money Manager Ex, subject to round-trip | Actual Budget, Firefly III; APIs separately evaluated |
| Profile and pack definitions | Versioned JSON/YAML configuration, not a transaction file format | More declarative profiles; no runtime execution of untrusted code |

CSV is a file representation, not a bank or application integration. A single CSV parser can support multiple bank profiles; a single CSV writer can support multiple export profiles. Conversely, a new format may serve many applications. Support input and output capabilities independently; never imply that supporting OFX import means OFX export is available. No PDF statements, OCR, live bank credentials or direct bank connections in P0. The candidate formats and ordering are proposals, not verified target capabilities. Do not select libraries for later formats now.

### 2.1 Adapter design to implement during P0

Use the existing Ports and Adapters boundary. Separate format parsing/serialization, profile mapping, canonical validation, and business logic. Format-specific code must not classify transactions or write directly to the canonical transaction store. A mapping can be versioned without changing a parser implementation. In P0, use Python's standard CSV library behind a typed adapter; avoid manually splitting on commas. Handle optional headers, delimiters, quotes, encodings, embedded newlines, BOM, date formats, decimal conventions and signed versus debit/credit amounts as profile settings. Unknown/ambiguous formats or mappings require explicit user choice rather than a guessed import.

```mermaid
flowchart LR
    A[Input artifact] --> B[Format adapter registry]
    B --> C[CSV parser P0]
    B -. later .-> D[Other format adapters]
    C --> E[Versioned import profile]
    D --> E
    E --> F[Canonical validation and import service]
    F --> G[(Transactions and lineage)]
    G --> H[Classification and review]
    H --> I[Immutable export snapshot]
    I --> J[Export profile and mapping]
    J --> K[CSV writer P0]
    J -. later .-> L[Other format writers]
```

Proposed interface sketch (not a finalized Python API):

```python
class ImportFormatAdapter(Protocol):
    def parse(self, source: BinaryIO, options: ParseOptions) -> Iterator[SourceRecord]: ...

class ExportFormatAdapter(Protocol):
    def render(self, snapshot: ExportSnapshot, profile: ExportProfile,
               destination: BinaryIO) -> ExportReport: ...
```

`SourceRecord` includes a stable source locator (CSV record ordinal and optionally physical line), raw values and parsing diagnostics. Future adapters can use a structured source locator instead of pretending every input has CSV rows. The application mapping layer produces a canonical candidate with Decimal amount, explicit currency, date, original description, optional source ID and external-code evidence. The importer owns transaction boundaries, reconciliation, deduplication, and row disposition. The exporter receives a consistent authorized snapshot and returns counts, per-currency totals, exclusions, warnings and artifact metadata. It must not modify source transactions. Keep initial contracts small; add capabilities only as needed by a second real adapter.

Registry entries declare an identifier, adapter version, supported direction, profile schema version, extensions/media types and optional capabilities (e.g. multi-account input, external IDs, category paths, multiple currencies). File extension and MIME type are hints, not trust decisions. Only installed, reviewed adapters can execute. Store adapter/profile version and artifact checksum in import/export lineage. Reject unsupported format/version combinations with a useful error. Never silently drop unsupported fields. A profile may be target-specific while the renderer stays generic.

### 2.2 CSV-first acceptance gate

- Import generic signed-amount CSV and synthetic Simplii-style separate debit/credit CSV, including headerless input, quoted fields and non-ASCII payees.
- Export a documented generic CSV schema; provide an MMEX-specific CSV profile only after verifying the actual target version. Export mode distinguishes spreadsheet-safe text from tested machine-import compatibility; warn users of formula-like text when machine mode preserves it.
- Preserve exact dates, signs, currency, source lineage and transaction counts across supported workflows. Reconcile selected/exported/excluded totals per currency; no silent loss or currency coercion.
- Test exported generic CSV reimport into a fresh test workspace with a documented mapping; do not claim it is a lossless database backup. Classification history, rules and other internal metadata need separate backup mechanisms.
- Contract tests use a synthetic test adapter to show the core can work without CSV-specific assumptions; no need to ship a second real format in P0.
- Unsupported formats fail clearly, without partially committed records or execution of embedded content.

## 3. Delivery strategy and release boundaries

| Milestone | Deliverable | Priority | Depends on |
|---|---|---|---|
| M0 | Repository, ADRs, feasibility spikes, CI skeleton | P0 | None |
| M1 | Authenticated application and database foundation | P0 | M0 |
| M2 | CSV import, preview, commit and transaction list | P0 | M1 |
| M3 | Payees, categories, starter taxonomy and reference evidence | P0 | M2 |
| M4 | Rules, classification runs and dry run | P0 | M3 |
| M5 | Review, correction, undo and audit | P0 | M4 |
| M6 | CSV export and MMEX validation | P0 | M5 (feasibility starts M0) |
| M7 | Recovery, security, usability and first local release | P0 | M1–M6 |
| M8 | Historical learning, fuzzy matching and recommendations | P1 | M7 |
| M9 | Community packs, crosswalks, additional formats/targets and households | P1 | M7; history-dependent items M8 |
| M10 | Supervised ML baseline and evaluation | P2 | M8, labeled data readiness |
| M11 | Vector retrieval and local LLM experiments | P2 | M10 baseline |
| M12 | Public distribution polish and optional ecosystem expansion | P1/P2 | M7 for distribution; feature-specific dependencies |

```mermaid
flowchart TD
    M0 --> M1 --> M2 --> M3 --> M4 --> M5 --> M6 --> M7
    M7 --> M8 --> M10 --> M11
    M7 --> M9
    M8 -. history-dependent work .-> M9
    M7 --> M12
    M9 -. optional improvements .-> M12
    M11 -. only if justified .-> M12
```

M7 is the first usable release, not a promise to ship AI. M12 is not a prerequisite for publishing the source or releasing the self-hosted MVP. Security, tests and documentation are incremental requirements in every milestone, not work deferred until M7. M0–M2 should produce a demonstrable end-to-end import slice early; use minimal UI and avoid speculative abstractions. Milestones are dependency-based, not calendar commitments; estimate after the first spikes and actual implementation velocity.

## 4. GitHub-ready implementation backlog

Each issue below is a proposed deliverable. Split oversized items during refinement. All P0 issues inherit the definition of done in section 7; acceptance examples are minimums, not replacements for the companion test catalog.

### M0 — Repository, feasibility and engineering baseline

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M0-01 | Initialize monorepo, README, docs, proposed Apache-2.0 license review, CONTRIBUTING, SECURITY, AGENTS | Design docs linked; no personal statements, secrets or private fixtures in Git history |
| M0-02 | Resolve blocking ADRs: architecture, database, jobs, authentication, adapter boundary | Decisions record alternatives and tradeoffs; unresolved nonblocking decisions labeled |
| M0-03 | Pin compatible Python/uv, Node/npm and PostgreSQL versions; Compose and sample config | Clean setup on Windows/Docker; lockfiles checked in; no mandatory AI |
| M0-04 | GitHub Actions baseline: lint, types, tests, secret/dependency checks | PR on clean clone runs actual checks; test failures block merge |
| M0-05 | Synthetic CSV fixtures and target integration spike (FR-001/002/015) | Test current installed MMEX version with synthetic CSV; record date/sign/category/account constraints and manual instructions |
| M0-06 | Define canonical DTO and import/export format capability contract | Format/profile distinction documented; fixture tests; no future format library required |

Exit: a reproducible development setup, initial ADR decisions, synthetic inputs and a documented MMEX feasibility result. If MMEX fails, preserve generic CSV as working output and explicitly revise FR-015/release scope before claiming the full MVP.

### M1 — Application foundation

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M1-01 | FastAPI, Pydantic, SQLAlchemy, Alembic and real PostgreSQL integration harness | Migrate empty DB, health/readiness, transactional test |
| M1-02 | Users, workspaces, memberships, institutions, accounts and currencies (FR-005) | Workspace-scoped constraints; CAD/USD; cross-workspace rejection |
| M1-03 | Local account bootstrap, Argon2id, server-side sessions, CSRF and authorization | SEC scenarios for unauthenticated, expired and unauthorized access; no default password |
| M1-04 | React/TypeScript/Vite shell, authenticated layout and account management | Accessible sign-in and account CRUD; generated API types |
| M1-05 | Standard API error, request correlation, OpenAPI snapshot and contract checks | RFC 9457 shape, no raw bank data in logs, CI detects schema drift |
| M1-06 | Durable job foundation and protected artifact storage | Transactional claim/retry, lease fencing, cancellation and workspace authorization tests |

Exit: authenticated local shell, two synthetic accounts and recoverable job execution. Resolve security design's session contract and database credential/session/purge additions in migrations and OpenAPI before implementation.

### M2 — Import and canonical transactions

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M2-01 | CSV parser and profile schema/versioning (FR-001/002) | Generic and Simplii-style fixtures; optional headers; supported encoding, dates and amount conventions |
| M2-02 | Import upload, preview, row diagnostics, mapping UI (FR-001/003) | Visible malformed rows, explicit disposition, bounded upload/row limits |
| M2-03 | Canonical transactions and lineage (FR-003/005/006) | Decimal values, currency, direction, original descriptions; no silent coercion |
| M2-04 | Deduplication and idempotent commit (FR-004) | Same file/account not duplicated; identical legitimate purchases preserved; overlapping candidates reviewed |
| M2-05 | Import job recovery and transaction list | Progress, safe retry, cancellation; filters and pagination; interrupted commit test |
| M2-06 | Optional reported MCC/BTC/proprietary code ingestion (FR-029) | Raw evidence and source preserved; absent/invalid/unknown code warnings; no external data required |

Exit: import two accounts offline, inspect valid and rejected rows, commit, view normalized records and reconcile amounts. No automatic categorization required yet. Use FIN-01–10, applicable TAX and SEC tests from Testing Strategy.

### M3 — Merchant and category management

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M3-01 | Description normalization and exact alias resolution (FR-007/008) | Original text preserved; Mobil aliases resolve; ambiguous matches require review |
| M3-02 | Payees, merchant types, possible categories and management UI | Multiple categories per merchant; non-merchant payees supported |
| M3-03 | Hierarchical categories and original starter template (FR-009/030) | Stable IDs, rename safety, cycle prevention, category kind checks |
| M3-04 | Minimal versioned taxonomy registry, code assertions, source provenance (FR-029/030) | Reported vs inferred distinguished; no unlicensed third-party catalog bundled |
| M3-05 | User-editable alias/category hints and evidence display | All changes scoped, validated and auditable; no forced MCC-to-budget mapping |

Exit: known synthetic payees identified, categories editable, external codes available as evidence. No full COICOP/Plaid dataset or fuzzy matching required.

### M4 — Deterministic classification

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M4-01 | Typed JSON rule schema, validation, operators and immutable versions (FR-010/011) | True/false/unknown logic; bounded regex; no arbitrary code |
| M4-02 | Scope/priority ordering and conflict handling (FR-012) | Account rule before workspace; equal-rank conflict goes to review |
| M4-03 | Classification pipeline and policy (FR-006/012/014) | Transfer candidates handled separately; merchant hints not proof; confirmed locks preserved |
| M4-04 | Classification job, decision evidence and dry-run API | Replay safe; dry run leaves effective decisions untouched; versioned context |
| M4-05 | Rule editor, preview UI and small gas-station scenario | CAD <15 suggestion; exactly 15, USD, refund and transfer do not match |

Exit: P0 deterministic pipeline works without history, AI or internet; CE-01–16 applicable tests pass. Resolve raw/validated reported code predicate semantics in ADR-012 before enabling predicates.

### M5 — Review and feedback

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M5-01 | Review queue, filtering, explanations and category selection (FR-013) | Keyboard accessible; shows original and normalized details, uncertainty and provenance |
| M5-02 | Confirm/correct/mark unknown, bulk review (FR-013/014) | Valid category scope; per-item outcomes; bounded batch size |
| M5-03 | Append-only history, current pointer, undo and unlock | Compensating event; effective confirmed state consistent; learning eligibility explicit |
| M5-04 | Optimistic concurrency and stale job fencing | ETag/If-Match, stale writes rejected, manual decisions protected |

Exit: a mistaken Mobil suggestion can be corrected, rerun and preserved; history explains the decision. Resolve unlock/undo state semantics jointly in DB/API/engine contracts before coding.

### M6 — CSV export and application interoperability

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M6-01 | CSV serializer, export registry and versioned profiles (FR-015) | Golden CSV fixtures, quoting/encoding, safe spreadsheet mode |
| M6-02 | Export selection, category mapping and unresolved policy | Explicit error/exclude/include, snapshot consistency, counts and per-currency totals |
| M6-03 | Export job, authorized download and artifact expiration | Safe filenames, no-store, seven-day proposed TTL, no mutation of transactions |
| M6-04 | MMEX CSV profile and integration procedure | Actual synthetic import into disposable target database; compare dates, signs, payees, category paths and account/currency |
| M6-05 | Generic CSV reimport and adapter conformance tests | Fresh workspace reconciliation, documented metadata limitations, unsupported formats rejected |

Exit: reviewed transactions can be exported offline in CSV. MMEX support is declared only when tested against a documented version. No OFX, QIF, XLSX, JSON transaction output in this release.

### M7 — Local release readiness

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M7-01 | Backup, restore, workspace purge and artifact retention (NFR-04) | Restore into fresh instance; verify deletion of source and derived data; explain backup expiration |
| M7-02 | Security and privacy verification (NFR-01–03) | Applicable P0 SEC cases, dependency/container scans, offline run, no sensitive logs |
| M7-03 | Full CI release gates and regression suite (NFR-06) | Real PostgreSQL, migration, API contract, E2E and accessibility evidence |
| M7-04 | Performance benchmark (NFR-07) | Document hardware and 10k import + non-AI classification result against proposed 60-second target |
| M7-05 | Windows-friendly Compose quick-start, release images and upgrade instructions (NFR-05/08) | Clean install from published instructions using synthetic data; SBOM and release notes |
| M7-06 | Personal pilot and feedback | Use local private data only after security gates; record issues without publishing transactions |

Exit: all P0 requirements and applicable release gates pass, or scope exceptions are approved and recorded before release. The proposed 80% backend coverage is supplementary to critical-path tests. A failed financial integrity or authorization test blocks release. No public hosted service.

### M8 — Adaptive classification and learning (P1)

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M8-01 | Confirmed-only history aggregates (FR-016) | Corrections, undo and deletion update eligibility; currency-separated amount bands |
| M8-02 | pg_trgm fuzzy alias search (FR-017) | Benchmark against exact match; ambiguous payees not merged automatically |
| M8-03 | Recurring, refund and transfer candidate detection (FR-018) | Paired transfers not counted as expenses; ambiguous pairs reviewed |
| M8-04 | Alias/rule recommendations (FR-019) | User approval and dry run; no automatic persistent changes |
| M8-05 | Missing/overlapping categories and conflict recommendations (FR-020) | Evidence and dismissal; no taxonomy creation without approval |
| M8-06 | E0–E3 evaluation | Held-out chronological data and unseen merchant slice; report precision, coverage and review burden |

Exit: demonstrate measurable value from learning without weakening confirmed locks or privacy. Keep learned auto-acceptance disabled until validated.

### M9 — Community knowledge, formats and shared use (P1)

Treat these as independent epics; select according to user demand, not as a single giant release.

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M9-01 | Declarative import profiles, merchant/category/rule packs (FR-023) | Schema validation, preview, version activation/rollback and provenance; no executable downloads |
| M9-02 | Payee code assertions and reference crosswalks (FR-031) | COICOP/Plaid only with appropriate rights; directional mapping and ambiguity checks |
| M9-03 | Actual Budget/Firefly III integration spikes (FR-021) | Validate actual interface/version; prioritize reusable CSV profiles when sufficient |
| M9-04 | Second transaction file format pilot | Select by demand and test fixtures; implement only one direction first if appropriate; pass common contract tests |
| M9-05 | Historical categorized transaction import (FR-021) | User labels distinguish imported from confirmed data; explicit category mapping |
| M9-06 | Household membership and permissions (FR-022) | Cross-tenant tests, role management, secure export and deletion; evaluate RLS defense-in-depth |
| M9-07 | Regional formatting, accessibility and privacy-safe observability (NFR-09–11) | Unicode/local formats, documented controls and no sensitive telemetry |

Exit per epic: documented compatibility and independent release gates. A second format should demonstrate the extensibility of the P0 contract without forcing a redesign of classification logic.

### M10 — Traditional ML evaluation (P2)

- M10-01: Prepare reproducible confirmed-label dataset, versioned splits and leakage checks; group overlapping/duplicate records and respect temporal ordering.
- M10-02: Implement TF-IDF character n-gram, categorical and amount features with scikit-learn logistic regression; record preprocessing/model versions.
- M10-03: Evaluate E5 against E0–E4 on identical eligible held-out data; report per-category metrics, coverage, confidence calibration where supported and resource use.
- M10-04: Implement optional provider and abstention only if evidence supports it; no automatic acceptance until threshold validation. Support deletion/invalidation of private models.

Exit: publish reproducible synthetic benchmark methodology and appropriately privacy-safe aggregate results, even if the ML baseline is not adopted.

### M11 — Vector search and local LLM experiments (P2)

- M11-01: Evaluate embedding model licenses, CPU/memory needs and versioned generation; keep private embeddings workspace-scoped and delete with sources.
- M11-02: Introduce pgvector only if needed; compare lexical and semantic retrieval on the same corpus, with structured account/currency/type and confirmed-label filters.
- M11-03: Implement optional Ollama provider with bounded context, schema-constrained output, candidate ID validation, abstention, timeout and untrusted-text defenses. No tool execution or external inference by default.
- M11-04: Evaluate E6/E7 against prior baselines with documented model digests, settings and hardware. Measure added correct coverage, error patterns, latency, memory and review cost.
- M11-05: Choose enabled/disabled defaults from evidence; keep deterministic workflow available offline with no model installed.

Exit: optional experimental feature or documented decision not to ship it. Proposed 95% auto-accept precision is a target, not achieved performance; report sample sizes and uncertainty, and never tune thresholds on the held-out test set.

### M12 — Distribution polish and ecosystem expansion

- M12-01 (P1): Improve installer/quick-start, contributor templates, example profiles, support matrix, docs, issue triage and release automation; can begin after M7.
- M12-02 (P2, FR-027): User-entered transaction splits with exact Decimal conservation and atomicity; no item-level inference from bank statements alone.
- M12-03 (P2, FR-032): Optional NAICS/ISIC enrichment and AI-assisted crosswalk suggestions, subject to license and evaluation.
- M12-04 (P2, FR-028): Document public automation API and CLI with scoped authentication, stable contracts and compatibility policy. Internal UI API already exists in P0.
- M12-05 (P2, NFR-12): Hosted deployment feasibility, security/privacy/legal review, cost model and independent security review before real user data. Hosting is not an assumed release commitment.

## 5. Requirements-to-milestone coverage

| Baseline | Primary milestones |
|---|---|
| FR-001–004 | M0, M2 |
| FR-005 | M1, M2 |
| FR-006 | M2, M4 |
| FR-007–009 | M3 |
| FR-010–012 | M4 |
| FR-013–014 | M4, M5 |
| FR-015 | M0, M6 |
| FR-016–020 | M8 |
| FR-021–023 | M9 |
| FR-024–026 | M10, M11 |
| FR-027–028 | M12 |
| FR-029–030 | M2, M3 |
| FR-031 | M9 |
| FR-032 | M12 |
| NFR-01–03, 05–06, 08 | M0–M7, continuous |
| NFR-04, 07 | M7, designed and tested earlier |
| NFR-09–11 | M9; applicable P0 security controls earlier |
| NFR-12 | M12 hosted gate |

Use the Testing Strategy's FIN, DB, CE, TAX and SEC scenario IDs and individual requirement IDs on tickets; this grouping is a planning aid, not execution evidence. No new requirement ID is assigned for format extensibility in this draft. If a standalone requirement is desired, revise the baseline and traceability matrix together.

## 6. Technologies introduced when needed

| Milestone | Introduce/use |
|---|---|
| M0 | GitHub Flow, Conventional Commits, uv/npm lockfiles, Docker Compose, Ruff, mypy, pytest, ESLint/Prettier, GitHub Actions, Gitleaks |
| M1 | FastAPI, Pydantic, SQLAlchemy, psycopg, Alembic, PostgreSQL, React/TypeScript/Vite, OpenAPI tooling, HTTPX, Testcontainers, Vitest |
| M2–M5 | Standard CSV library, Decimal, Hypothesis, domain rule evaluator, PostgreSQL job queue, Testing Library/Playwright, typed API client |
| M6–M7 | Export adapters, round-trip fixtures, Spectral/oasdiff, axe-core, Trivy, SBOM, backup/restore, GHCR/release automation |
| M8 | pg_trgm and SQL statistics |
| M9 | Versioned pack and mapping validation; selected second-format library after spike; privacy-safe OpenTelemetry improvements |
| M10 | scikit-learn and evaluation tooling |
| M11 | pgvector, pluggable embeddings, Ollama and model evaluation |
| M12 | Typer/public automation, optional hosted hardening tools if approved |

Apply the Technology and Standards baseline throughout: Twelve-Factor adapted to local-first operation, REST/OpenAPI 3.1, RFC 9457 errors, workspace isolation, ISO currency/date conventions, OWASP controls, SemVer and ADRs. Validate dependency versions in M0. No Kafka, Kubernetes, Redis, dedicated vector service or paid AI API is needed for the MVP.

## 7. Issue workflow and definition of done

Use GitHub milestones for M0–M7 initially; create later milestone issues only when refining the next release. Proposed labels: `priority:P0`, `priority:P1`, `priority:P2`, `area:import`, `area:export`, `area:classification`, `area:security`, `area:reference-data`, `area:ui`, `type:feature`, `type:bug`, `type:spike`, `type:docs`. Keep work in Ready → In progress → Review → Done; use Blocked only with a recorded dependency. Limit solo development to one main active feature plus small fixes. Break a task into vertical increments if it cannot be reviewed independently.

Issue template:

```markdown
## Outcome
What user-visible behavior or engineering capability changes?
## References
Requirement IDs, design sections, ADRs, test IDs
## Scope / non-goals
## Dependencies
## Acceptance criteria
- [ ] Observable success case
- [ ] Failure and boundary cases
- [ ] Privacy and workspace isolation where applicable
## Evidence
Test commands/results, synthetic fixture, screenshots or benchmark report
```

Definition of done: implementation and migration (if needed) reviewed; linked acceptance criteria tested; relevant unit/property/integration/E2E tests pass; API contract and generated client updated if changed; errors are actionable and privacy-safe; no personal data or secrets in code/logs/fixtures; documentation and ADRs updated; backward compatibility or migration path recorded; CI green. A stub, mock, diagram or generated implementation without verification does not count as completed. Apply the same criteria to AI-assisted contributions.

## 8. Release and evaluation gates

| Release checkpoint | Minimum evidence |
|---|---|
| Developer preview after M2 | Clean setup, authenticated synthetic CSV import, reconciliation and deduplication |
| Internal deterministic preview after M5 | Review, correction, lock, dry run, rule conflict and job recovery tests |
| First local release after M7 | All approved P0 gates, generic CSV, verified MMEX profile or explicitly approved scope exception, offline workflow, restore, release docs |
| P1 capability releases | Target-specific conformance, tenant tests where relevant, approved reference licenses, measured learning quality |
| P2 experimental releases | Reproducible benchmarks, privacy and deletion, optional providers, clear limitations |
| Hosted release | Separate approval and Security Design hosted readiness gate |

Record release evidence under docs/testing and release notes: commit, version, fixture seed, environment, test counts and failures, known limitations, benchmark results and unresolved exceptions. A candidate version naming scheme is 0.1.x for first local preview, then incremental minor releases under SemVer before 1.0; decide exact release numbering before tagging. Design document v0.3 is independent of software release numbering.

## 9. Risks, dependencies and scope controls

| Risk | Mitigation / decision gate |
|---|---|
| Too much design before implementation | Finish blocking ADRs and AGENTS.md; start M0/M1; document details in feature PRs |
| Generic format framework becomes overengineered | Use small contracts, one real CSV adapter per direction, synthetic contract stub; validate with actual second format later |
| MMEX CSV cannot preserve fields or hierarchy | Test early; document limitations and mappings; never claim unverified compatibility |
| Incorrect duplicate merging | Candidate review; separate durable import dedup and request idempotency; preserve identical real purchases |
| Personal data leaks to public repo or AI | Synthetic fixtures only, local processing, secret scanning, private data outside repository |
| Unlicensed taxonomy/reference data | Provenance and rights checks; no full datasets required for offline MVP |
| Small dataset or biased labels | Confirmed-only labels; leakage-safe evaluation; report uncertainty; defer learned auto-acceptance |
| Security complexity in multi-user hosting | Local authenticated workspace first; shared access/hosting separate gates |
| CPU/memory constraints | Lightweight conventional methods first, optional models; record benchmark hardware |
| Solo developer capacity | Short independently usable increments; prioritize personal value over optional experiments |

## 10. Documentation alignment and ADR backlog

All ten companion documents now form the v0.3 baseline. CSV-first and separate format/profile contracts are integrated into requirements, standards, architecture, database, API, taxonomy, engine, security and testing. M0-06 verifies the adapter contract against this baseline and records residual discrepancies rather than repeating the v0.2 update. See [Open Decisions](Open_Decisions.md) for implementation blockers and [CHANGELOG](CHANGELOG.md) for revisions.

Before M1/M2, resolve ADR-001–008 as applicable (architecture, DB, durable jobs, workspace/auth, dedup, rule precedence, API governance and retention). ADR-012/013 cover multi-dimensional classification and reference governance. ADR-009 community trust, ADR-010 model selection and ADR-011 packaging/SQLite can remain staged except for decisions necessary to ship P0. Propose **ADR-014: format adapter registry and CSV-first scope** to document rejected alternatives (hardcoded bank readers; mandatory universal file converter; runtime executable plugins) and the decision to keep profiles separate from format handlers. ADR numbering is proposed until repository records are created.

Known cross-document decisions to resolve: seven-day completed idempotency retention and `canceled` state are aligned; settle authentication/bootstrap endpoints, session tables and purge bookkeeping; align rule predicates for raw vs validated codes; finalize Decimal scale rejection/rounding policy and unlock/undo semantics; confirm MMEX compatibility and licenses. These are design tasks, not tested or approved outcomes.

## 11. Immediate next actions

1. Create a compact initial ADR set and AGENTS.md referencing the baseline documents and required tests. Do not spend time finalizing deferred AI architecture before the MVP.
2. Initialize Git repository and synthetic fixture policy. Never copy personal statements into Git, demo images, CI or prompts to external providers.
3. Run MMEX CSV feasibility spike and select initial generic CSV schema/profile contract.
4. Scaffold local Compose, backend/frontend and CI; implement the first authenticated account/import vertical slice.
5. Review milestone priorities using the working product and actual user feedback; refine later formats only after the CSV workflow is useful.

## 12. Status and assumptions

CSV transaction input/output for first version and future multiple-format support are owner-confirmed. Specific candidate formats, milestone ordering, issue granularity, proposed ADR-014, libraries and release numbering are design recommendations. No GitHub issues, repository, application code, migration, external integration test, security audit, benchmark or real-model evaluation has been created or executed by this document. Companion designs are reconciled in v0.3; all release claims require actual implementation evidence.
