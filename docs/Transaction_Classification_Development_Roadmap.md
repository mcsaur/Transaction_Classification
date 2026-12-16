# Financial Transaction Classification Engine — Development Roadmap

**Draft v0.6 | 2026-12-15 | Status: proposed implementation plan; CSV input, CSV and QIF output, and v0.4 scope changes requested by project owner**

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and baseline

Turn the companion v0.6 design documents into implementable milestones, GitHub-ready work items, dependencies, acceptance gates and release objectives. Deliver working vertical slices rather than building every layer or advanced AI component in advance. The first customer is the project owner; the first public distribution is a self-hosted tool with synthetic demonstration data, not a hosted financial service.

The Requirements document's FR-001–038 and NFR-01–12 remain the baseline. Security Design, Testing Strategy, Taxonomy Design and Engine Design define applicable acceptance conditions. P0 is the first usable local release, P1 subsequent usability and learning, P2 optional advanced experiments. Milestone and issue IDs below are planning identifiers, not existing GitHub issues. No implementation status is implied.

## 2. Explicit scope decision: multiple formats, CSV first

The owner has requested support for multiple import and export file formats over the life of the project, with **CSV input, and CSV and QIF output, for the first version**. This is consistent with FR-001, FR-002, FR-015 and the architecture's existing import/export ports. It clarifies that additional file formats are not required for P0; additional application profiles can still use CSV. No new format is promised for P1 or P2 until validated and prioritized.

| Capability | First version | Later candidates (not committed) |
|---|---|---|
| Bank statement import | CSV: Simplii and USAA profiles, plus a mapping wizard for other layouts | QFX/OFX first, because it normally carries a transaction ID per entry; then QIF, XLSX, JSON, ISO 20022 camt statement XML |
| Classified transaction export | Generic CSV, MMEX CSV and MMEX QIF with linked transfers | XLSX, JSON; other target profiles |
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
    J --> Q[QIF writer P0]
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

### 2.2 First-version format acceptance gate

- Import synthetic USAA-style signed-amount CSV, synthetic Simplii-style separate debit/credit CSV and an unfamiliar layout through the wizard, including headerless input, quoted fields and non-ASCII payees.
- Export a documented generic CSV schema; provide an MMEX-specific CSV profile only after verifying the actual target version. Export mode distinguishes spreadsheet-safe text from tested machine-import compatibility; warn users of formula-like text when machine mode preserves it.
- Preserve exact dates, signs, currency, source lineage and transaction counts across supported workflows. Reconcile selected/exported/excluded totals per currency; no silent loss or currency coercion.
- Export QIF for MMEX with linked transfers; importing the same file twice adds nothing.
- Test exported generic CSV reimport into a fresh test workspace with a documented mapping; do not claim it is a lossless database backup. Classification history, rules and other internal metadata need separate backup mechanisms.
- Contract tests use a synthetic test adapter to show the core can work without CSV-specific assumptions; no need to ship a second real format in P0.
- Unsupported formats fail clearly, without partially committed records or execution of embedded content.

## 3. Delivery strategy and release boundaries

**Thin path first.** M0–M5 build the shortest route to a tool the owner can use every month: import a statement, recognize payees, review with remembered corrections, export to Money Manager Ex. Contextual rules and release hardening follow. P0 is still M0–M7.

| Milestone | Deliverable | Priority | Depends on |
|---|---|---|---|
| M0 | Facts checked, repository, toolchain, CI skeleton | P0 | None |
| M1 | Authenticated application and database foundation | P0 | M0 |
| M2 | CSV import: preview, overlap, commit, reverse | P0 | M1 |
| M3 | Payees and categories | P0 | M2 |
| M4 | Review and remembered corrections | P0 | M3 |
| M5 | CSV export to MMEX, **first useful version** | P0 | M4 (feasibility starts M0) |
| M6 | Contextual rules | P0 | M5 |
| M7 | Recovery, security, usability and first local release | P0 | M1–M6 |
| M8 | Historical learning, fuzzy matching and recommendations | P1 | M7 |
| M9 | Second file format, MCC/BTC evidence, community packs, targets and households | P1 | M7; history-dependent items M8 |
| M10 | Supervised ML baseline and evaluation | P2 | M8, labeled data readiness |
| M11 | Vector retrieval and local LLM experiments | P2 | M10 baseline |
| M12 | Public distribution polish and optional ecosystem expansion | P1/P2 | M7 for distribution; feature-specific dependencies |

```mermaid
flowchart TD
    M0 --> M1 --> M2 --> M3 --> M4 --> M5
    M5 --> U([First useful version]) --> M6 --> M7
    M7 --> M8 --> M10 --> M11
    M7 --> M9
    M8 -. history-dependent work .-> M9
    M7 --> M12
    M9 -. optional improvements .-> M12
    M11 -. only if justified .-> M12
```

M7 is the first release for other people, not a promise to ship AI. M12 is not a prerequisite for publishing the source or releasing the self-hosted MVP. Security, tests and documentation are part of every milestone, not work deferred until M7. Milestones are dependency-based, not calendar commitments; estimate after M0 and actual velocity. After M5, use the tool for a month or two and let that experience reorder M6 and later work.

### 3.1 What stays in from day one, and what waits

| Keep from the start, because it is hard to add later | Wait until there is a need |
|---|---|
| Exact decimal amounts, explicit currency | MCC/BTC codes and the taxonomy registry (M9) |
| Raw source rows and lineage | Job leases, fencing and a separate worker process (before a second worker) |
| Locked user corrections and decision history | `Idempotency-Key` support (public automation API, M12) |
| `workspace_id` on every private table | Household sharing and roles (M9) |
| Revision checks on edits | Fuzzy matching, history and AI (M8 and later) |

## 4. GitHub-ready implementation backlog

Each issue below is a proposed deliverable. Split oversized items during refinement. All P0 issues inherit the definition of done in section 7; acceptance examples are minimums, not replacements for the companion test catalog.

### M0 — Check the facts and set up

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M0-01 | Repository on GitHub with README, docs, Apache-2.0 LICENSE, CONTRIBUTING, SECURITY, AGENTS, `.gitignore` for private data | Design docs linked; no personal statements, secrets or private fixtures in Git history |
| M0-02 | **Mostly done:** a replay of a real history supports the approach (MMEX Integration §8); layouts, type patterns and payee counts are in [Import Profiles](Transaction_Classification_Import_Profiles.md) §9. Remaining, optional: local statement profile over a full year: a small script the owner runs on about a year of real statements, stored outside the repository | Aggregate findings only: number of distinct payees, how many payees cover 80% of transactions, share of rows each type pattern recognizes, overlap between downloads. No rows, names or amounts are committed or shared with an AI tool |
| M0-03 | **Partly done:** importer behavior read from source ([MMEX Integration](Transaction_Classification_MMEX_Integration.md)). Remaining: MMEX import test with synthetic CSV on the installed version, in a copy of the database (FR-015) | Transfers and card payments tested first, then dates, signs, payees, category hierarchy, repeated import. Written decision on how transfers are exported |
| M0-04 | Check Simplii and USAA QFX downloads, if offered, locally by the owner | Whether each entry has a stable transaction ID; decides the priority of M9-01 |
| M0-05 | Pinned toolchain (Python 3.14, uv, Node LTS, PostgreSQL 17), Compose, sample config, CI with lint, types, tests and secret scan | Clean setup on Windows/Docker; dependencies confirmed on Python 3.14; failing checks block merge |
| M0-06 | Approve the decisions M1 and M2 need: ADR-001 to 005, 007, 011 (Docker Compose part) and 014 | Status and date recorded; everything else stays open |

Exit: reproducible setup, a page of aggregate findings about real statements, and a documented MMEX result. If MMEX fails, keep generic CSV as working output and explicitly revise FR-015 before claiming the full MVP. If the findings contradict the plan, change the plan before M1.

### M1 — Application foundation

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M1-01 | FastAPI, Pydantic, SQLAlchemy, Alembic and real PostgreSQL integration harness; Problem Details errors; OpenAPI snapshot check | Migrate empty DB, health/readiness, transactional test, no bank data in logs, CI detects schema drift |
| M1-02 | Workspace, owner, institutions, accounts and currencies (FR-005) | Workspace-scoped constraints; CAD/USD; cross-workspace rejection |
| M1-03 | Owner bootstrap command, Argon2id, server-side sessions, CSRF | Applicable SEC scenarios; no default password |
| M1-04 | React/TypeScript/Vite shell with sign-in and account management | Accessible; generated API types |
| M1-05 | Job table, one in-application worker, private artifact storage (ADR-003) | Restart during a job leaves it failed and safe to rerun; second worker refused |

Exit: authenticated local shell with two synthetic accounts.

### M2 — Import and canonical transactions

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M2-01 | CSV parser, canonical DTO and versioned profiles (FR-001/002) | Simplii, USAA and unfamiliar-layout fixtures (FIN-20); optional headers; encodings, dates and amount conventions |
| M2-02 | Mapping screen (Import Profiles §8), upload, preview, row diagnostics, skipped pending rows, wrong-account warning (FR-001/003/036) | FIN-17/19; visible malformed rows, explicit disposition, bounded limits |
| M2-03 | Commit with lineage, and transaction type by profile pattern and fallback (FR-003/005/006) | Decimal values, currency, original text; type method recorded; fallback labelled as assumed |
| M2-04 | Same-file protection and overlap proposal confirmed in one step (FR-004) | FIN-06/07/08: identical purchases survive; a three-month overlapping sequence needs one confirmation per file |
| M2-05 | Reverse an import and retry rejected rows (FR-034) | FIN-13/14 |
| M2-06 | Transaction list and import history | Filters, pagination, reconciliation by currency |

Exit: import two accounts offline, fix a wrong-profile import, and reconcile amounts.

### M3 — Payees and categories

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M3-01 | Description normalization, exact and prefix aliases (FR-007/008) | CE-24; original text preserved; one payee recognized from both banks; ambiguous matches require review |
| M3-02 | Payees, merchant types, possible categories and management UI | Multiple categories per merchant; non-merchant payees supported |
| M3-03 | Hierarchical categories and original starter template file (FR-009/030) | Stable IDs, rename safety, cycle prevention, category kind checks |

Exit: known synthetic payees are identified and categories are editable.

### M4 — Review and remembered corrections

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M4-01 | Review queue with filters, reasons, bank category suggestions and bulk confirm (FR-013/037) | CE-25; keyboard accessible; original and normalized details; per-item outcomes |
| M4-02 | Confirm, correct, mark unknown, undo and unlock with append-only history (FR-014) | Compensating events; stale edits rejected; locks preserved |
| M4-03 | "Always for this payee" and automatic classification after import (FR-033) | CE-23, DB-13: alias and default saved together; the next statement's matching transactions need no review |
| M4-04 | Learn from categorized MMEX history (FR-038) | CE-26/27, FIN-22/26: overlapping names merged first; categories, aliases and defaults proposed and approved in bulk; matched rows never exported; latest weeks held back to measure how many categories would have been right |

Exit: across the synthetic three-month sequence, the number of transactions needing review falls each month. Resolve unlock/undo semantics (OD-08) before coding.

### M5 — Export to MMEX (first useful version)

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M5-01 | CSV writer and versioned export profiles, category mapping, unresolved-row policy (FR-015) | Golden fixtures, quoting/encoding, safe spreadsheet mode, per-currency totals, frozen snapshot |
| M5-02 | Export state per target (FR-035) | FIN-15: the second export contains only new transactions; changed ones are reported; void works |
| M5-03 | MMEX CSV layout, one file per account, and written import procedure with preset settings | Synthetic import into a disposable MMEX database, including transfers handled as decided in M0-03 |
| M5-04 | Pair same-currency transfers between own accounts; hold back rows whose other side is missing (FR-018 in part) | FIN-24: same-day pairs by count, no pair across currencies, waiting list, no double counting after a mixed export |
| M5-05 | QIF writer for MMEX (FR-015) | FIN-25: two accounts in one file, one linked transfer, exact account names, second import adds nothing |

Exit: a month's statements go from download to MMEX offline. Before the owner uses real statements: SEC-01 to 04, SEC-08 and SEC-10 pass, and a database backup has been restored successfully. MMEX support is declared only for the tested version. CSV and QIF are the only export formats in this release.

### M6 — Contextual rules

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M6-01 | Typed JSON rule schema, operators, evaluation and immutable versions (FR-010/011) | True/false/unknown logic; bounded regex; no arbitrary code |
| M6-02 | Scope, priority, conflicts and precedence over remembered defaults (FR-012) | Account rule before workspace; equal-rank conflict goes to review; rule beats payee default |
| M6-03 | Rule editor with dry run, and the small gas-station scenario | CAD <15 suggestion; exactly 15, USD, refund and transfer do not match; two amount rules for one drugstore split cleanly at CAD 50; dry run changes nothing |

Exit: the P0 pipeline works without history, AI or internet; applicable P0 CE tests pass.

### M7 — Local release readiness

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M7-01 | Backup, restore, workspace purge and artifact retention (NFR-04) | Restore into fresh instance; verify deletion of source and derived data; explain backup expiration |
| M7-02 | Security and privacy verification (NFR-01–03) | Applicable P0 SEC cases, dependency/container scans, offline run, no sensitive logs |
| M7-03 | Full regression, E2E and accessibility checks (NFR-06/08), generic CSV reimport | Real PostgreSQL, migrations, API contract, keyboard and screen-reader checks |
| M7-04 | Performance benchmark (NFR-07) | Document hardware and 10k import + non-AI classification result against proposed 60-second target |
| M7-05 | Windows-friendly quick-start, release images, upgrade instructions (NFR-05) | Clean install from published instructions using synthetic data; SBOM and release notes |

Exit: all P0 requirements and applicable release gates pass, or scope exceptions are approved and recorded before release. The proposed 80% backend coverage is supplementary to critical-path tests. A failed financial integrity or authorization test blocks release. No public hosted service.

### M8 — Adaptive classification and learning (P1)

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M8-01 | Confirmed-only history aggregates (FR-016) | Corrections, undo and deletion update eligibility; currency-separated amount bands |
| M8-02 | pg_trgm fuzzy alias search (FR-017) | Benchmark against exact match; ambiguous payees not merged automatically |
| M8-03 | Recurring, refund and cross-currency transfer detection; the rest of FR-018 | Paired transfers not counted as expenses; ambiguous pairs reviewed; cash summary per currency and group linking |
| M8-04 | Alias and contextual rule recommendations from repeated corrections (FR-019) | User approval and dry run; no automatic persistent changes |
| M8-05 | Missing/overlapping categories and conflict recommendations (FR-020) | Evidence and dismissal; no taxonomy creation without approval |
| M8-06 | E0–E3 evaluation | Held-out chronological data and unseen merchant slice; report precision, coverage and review burden |

Exit: demonstrate measurable value from learning without weakening confirmed locks or privacy. Keep learned auto-acceptance disabled until validated.

### M9 — Community knowledge, formats and shared use (P1)

Treat these as independent epics; select according to user demand, not as a single giant release.

| Issue | Deliverable | Acceptance evidence |
|---|---|---|
| M9-01 | Second transaction file format, QFX/OFX preferred (FR-021) | Real transaction IDs replace count matching where present; import direction only at first; pass common contract tests |
| M9-02 | Declarative import profiles, merchant/category/rule packs (FR-023) | Schema validation, preview, version activation/rollback and provenance; no executable downloads |
| M9-03 | Optional MCC/BTC evidence, taxonomy registry and reported-code predicates (FR-029) | TAX-02–04, CE-08/09; codes extracted from stored raw rows; a legally usable code list exists, or the work waits |
| M9-04 | Payee code assertions and reference crosswalks (FR-031) | COICOP/Plaid only with appropriate rights; directional mapping and ambiguity checks |
| M9-05 | Actual Budget/Firefly III integration spikes (FR-021) | Validate actual interface/version; prioritize reusable CSV profiles when sufficient |
| M9-06 | Historical categorized import from sources other than MMEX (FR-021) | User labels distinguish imported from confirmed data; explicit category mapping |
| M9-07 | Household membership and permissions (FR-022) | Cross-tenant tests, role management, secure export and deletion; evaluate RLS defense-in-depth |
| M9-08 | Regional formatting, accessibility and privacy-safe observability (NFR-09–11) | Unicode/local formats, documented controls and no sensitive telemetry |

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
| FR-010–012 | M6 |
| FR-013–014 | M4 |
| FR-015 | M0, M5 |
| FR-016–020 | M8; same-currency own-account pairing (FR-018) M5 |
| FR-021–023 | M9 |
| FR-024–026 | M10, M11 |
| FR-027–028 | M12 |
| FR-029 | M9 |
| FR-030 | M3 |
| FR-031 | M9 |
| FR-032 | M12 |
| FR-033 | M4 |
| FR-034 | M2 |
| FR-035 | M5 |
| FR-036 | M2 |
| FR-037 | M3, M4 |
| FR-038 | M4 |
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
| M2–M6 | Standard CSV library, Decimal, Hypothesis, Testing Library/Playwright, typed API client, export adapters and round-trip fixtures, domain rule evaluator |
| M7 | Spectral/oasdiff, axe-core, Trivy, SBOM, backup/restore, GHCR/release automation |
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
| First useful version after M5 | Review, remembered corrections, reversal, repeat export, tested MMEX import, security and backup checks listed under M5; owner use only |
| Deterministic preview after M6 | Rule conflict, dry run and precedence tests |
| First local release after M7 | All approved P0 gates, generic CSV, verified MMEX CSV and QIF or explicitly approved scope exception, offline workflow, restore, release docs |
| P1 capability releases | Target-specific conformance, tenant tests where relevant, approved reference licenses, measured learning quality |
| P2 experimental releases | Reproducible benchmarks, privacy and deletion, optional providers, clear limitations |
| Hosted release | Separate approval and Security Design hosted readiness gate |

Record release evidence under docs/testing and release notes: commit, version, fixture seed, environment, test counts and failures, known limitations, benchmark results and unresolved exceptions. A candidate version naming scheme is 0.1.x for first local preview, then incremental minor releases under SemVer before 1.0; decide exact release numbering before tagging. Design document v0.6 is independent of software release numbering.

## 9. Risks, dependencies and scope controls

| Risk | Mitigation / decision gate |
|---|---|
| Too much design before implementation | Approve only the ADRs listed in M0-06; start M0/M1; document details in feature PRs |
| The plan does not match real statements | Local statement profile in M0-02, before any application code |
| Generic format framework becomes overengineered | Use small contracts, one real CSV adapter per direction, synthetic contract stub; validate with actual second format later |
| MMEX CSV cannot preserve fields or hierarchy | Test early; document limitations and mappings; never claim unverified compatibility |
| Incorrect duplicate merging | Count-based proposal confirmed by the user; preserve identical real purchases; imports can be reversed |
| Personal data leaks to public repo or AI | Synthetic fixtures only, local processing, secret scanning, private data outside repository |
| Unlicensed taxonomy/reference data | Provenance and rights checks; no full datasets required for offline MVP |
| Small dataset or biased labels | Confirmed-only labels; leakage-safe evaluation; report uncertainty; defer learned auto-acceptance |
| Security complexity in multi-user hosting | Local authenticated workspace first; shared access/hosting separate gates |
| CPU/memory constraints | Lightweight conventional methods first, optional models; record benchmark hardware |
| Solo developer capacity | Short independently usable increments; prioritize personal value over optional experiments |

## 10. Documentation alignment and ADR backlog

All ten companion documents form the v0.6 baseline. See [CHANGELOG](CHANGELOG.md) for what changed and [Open Decisions](Open_Decisions.md) for implementation blockers.

Approve ADR-001 to 005, 007, the Docker Compose part of ADR-011, and 014 in M0. ADR-006 is needed at M4 (remembered defaults, undo) and M6 (rule precedence), ADR-008 at M2 and M7, the rest of ADR-011 at M7, ADR-009 for packs in M9 (its license part is approved), ADR-010, 012 and 013 not before P1. Each ADR lists its gate.

Still to settle: session bootstrap and purge bookkeeping, Decimal scale rejection, unlock/undo semantics, MMEX compatibility and licenses of reference data. These are design tasks, not tested or approved outcomes.

## 11. Immediate next actions

1. Done: the repository is on GitHub, public, under Apache-2.0.
2. Run the local statement profile (M0-02) and the QFX check (M0-04) on your own computer.
3. Test MMEX import with synthetic CSV, transfers first (M0-03).
4. Review and approve the ADRs listed in M0-06.
5. Scaffold the toolchain and CI (M0-05), then start M1.

## 12. Status and assumptions

CSV input, and CSV and QIF output, for first version, future multiple-format support and the v0.4 scope changes are owner-requested. Specific candidate formats, issue granularity, libraries and release numbering are design recommendations. No GitHub issues, application code, migration, external integration test, security audit, benchmark or real-model evaluation has been created or executed by this document. Companion designs are reconciled in v0.6; all release claims require actual implementation evidence.
