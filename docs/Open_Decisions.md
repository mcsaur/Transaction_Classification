# Open decisions and validation register — v0.7.1

Status: proposed baseline, not blanket approval. The owner confirmed CSV input, and CSV and QIF output, for the first version, and future extensibility. On 2026-12-15 the owner also asked for the v0.4 scope changes: a thinner first release, remembered corrections, reversible imports, one-step overlap confirmation and export tracking. The other choices below are proposed working designs or validation gates. ADRs must record alternatives, rationale and approval. Resolve items before the indicated milestone or capability; do not block P0 on P2 research.

| ID | Decision / validation | Current working position | Gate / ADR |
|---|---|---|---|
| OD-01 | Architecture | Modular monolith, ports/adapters | M0 / 001 |
| OD-02 | Database and compatible tool versions | PostgreSQL 17, Python 3.14, pinned dependencies; verify installation and that every dependency supports 3.14 | M0 / 002 |
| OD-03 | Job execution | P0: one in-application worker and a PostgreSQL job table, one transaction per unit of work, interrupted jobs marked failed and safe to rerun, canonical `canceled`. Leases, fencing and attempts before any second worker | M1 / 003 |
| OD-04 | Bootstrap, credentials, session tables, login/CSRF and reauthentication | Argon2id, opaque server-side sessions, local owner; proposed 30-min idle, 12-h absolute, 15-character password minimum | M1 / 004 |
| OD-05 | Workspace roles and RLS | Scope all private records from P0; household roles/RLS details before shared deployment | M1 and M9 / 004 |
| OD-06 | Deduplication, reversal and idempotency | Reliable source IDs, file hashes, count-based overlap proposals confirmed in one step, reversible imports. `Idempotency-Key` support deferred to the public automation API; then seven-day completed replay retention | M2 / 005 |
| OD-07 | Money precision and currency validation | Decimal, NUMERIC(20,8), JSON decimal strings; finalize excess scale/minor-unit rejection vs rounding | M2 / 002,005 |
| OD-08 | Classification state, lock, undo and feedback | Confirmed decisions protected; unlock removes learning eligibility; finalize state derivation and API revisions | M4 / 006 |
| OD-09 | Rule precedence and execution bounds | Account scope then priority, ties with conflicts review, rules above remembered payee defaults, bounded regex and three-valued logic | M6 / 006 |
| OD-10 | API contracts | REST/OpenAPI 3.1, RFC 9457, ETags, typed PATCH; validate schemas, generated clients, exact endpoints | M1 / 007 |
| OD-11 | Retention and purge | Temporary files after commit/cancel; failed uploads/exports seven days; logs 30 days; proposed backups 30 days; finalize purge ledger, encryption, session invalidation on restore | M2/M7 / 008 |
| OD-12 | Open-source license and community governance | **License decided by owner, 2026-12-16:** Apache-2.0. Still open for community packs: provenance, separate data license, redistribution and model terms | License closed; M9 packs / 009 |
| OD-13 | Evaluation and learned acceptance | 95% proposed precision, report coverage and sample size; learned auto-accept disabled until validated; experiment with 60/20/20 split where sufficient, similarity 0.85, historical support 5, retrieval 5–10, LLM timeout 30s | M8–M11 / 010 |
| OD-14 | Packaging and hosting | Docker Compose, loopback, Windows-friendly; SQLite and hosting deferred, separate security/legal gate for hosting | M0/M7 / 011 |
| OD-15 | External code evidence | Reported, catalog-validated, unambiguous codes only for positive reported-code predicates; raw/unvalidated predicates deferred; the whole capability moved to P1 because no code list ships with P0 | M9 / 012,013 |
| OD-16 | External reference datasets | MCC and BTC release selection, COICOP/Plaid crosswalks, NAICS/ISIC versions and redistribution rights unresolved; no unapproved bundles | Before dataset distribution / 013 |
| OD-17 | File formats and profile schemas | CSV only in P0 confirmed; define format registry, DTO, CSV dialect/options, mapping and serialization contracts; QFX/OFX is the preferred second format if a real Simplii file proves to carry usable transaction IDs | M0–M2 / 014 |
| OD-18 | MMEX interoperability | Importer behavior read from the 1.9.5 source: CSV import never creates transfers, has no duplicate check and creates unknown categories silently. QIF import creates linked transfers and can skip duplicates by number. A real test import is still required for both. See [MMEX Integration](Transaction_Classification_MMEX_Integration.md) | M0/M5 / 014 |
| OD-19 | Testing and performance | 80% backend coverage and 10k rows/60s proposed targets; define reference hardware, fixture oracle, regression variance and accessibility checks | M0/M7 / testing strategy |
| OD-20 | Limits and defaults | 20 MiB upload, 50k rows, 200 bulk/page maximum proposed; benchmark and document configuration | M2/M7 / 007,014 |
| OD-21 | Starter category template | Editable local categories; no unlicensed external taxonomy required; verify stable IDs and mappings | M3 / 012 |
| OD-22 | Project naming, distribution and release numbers | Select name, license and packaging before public release; no hosted user data in P0 | M0/M7 / 009,011 |
| OD-23 | Transaction type identification | Order of user choice, remembered default, profile patterns, labelled fallback; fallback is set per bank profile. Owner decision for Simplii: money out is expense, money in is income. Patterns for refunds, fees, card payments, cash and e-transfers come first. Tested by count against real files; confirm USAA money in stays unknown | M2 / 006 |
| OD-24 | Remembered payee defaults | Scope is payee, direction and optional account; auto-accept without locking; confirm wording and the text that identifies the payee | M4 / 006 |
| OD-25 | Cash deposits and withdrawals | **Decided by owner, 2026-12-15:** cash moved between own accounts is a transfer, never income or spending. Rules in [Import Profiles](Transaction_Classification_Import_Profiles.md) §6 | Closed / 006 |
| OD-26 | Pending rows | Skipped until posted (FR-036) | M2 / 005 |
| OD-27 | QIF output for MMEX | **Decided by owner, 2026-12-15:** QIF and CSV are both first-version outputs. Includes pairing of same-currency transfers between own accounts. See [MMEX Integration](Transaction_Classification_MMEX_Integration.md) §4 and §5 | Closed / 014 |
| OD-28 | Money between friends | **Decided by owner, 2026-12-16:** ask each time; repayments return to the purchase category, the rest is `Transfer:Friends`. See [Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6.3 | Closed / 006 |
| OD-29 | Category list | Owner wants a sensible list rather than merged defaults, and will update Money Manager Ex to match. Proposed list: [Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6. Owner is reviewing the list | M3 / 006, 012 |
| OD-30 | Category for refunds | **Decided by owner, 2026-12-16:** the category of the original purchase, so that the budget is right; never income | Closed / 006 |

## What to settle before coding

Design is still being finalized. Of the open items above, only these matter before the first code. The rest have a later milestone and can wait.

| Item | What is needed | Recommendation |
|---|---|---|
| Test import into MMEX (OD-18) | Owner imports an invented QIF and CSV file into a copy of the database | Do this first. It is the only open item that could change the design |
| Docker and PostgreSQL (OD-01, 02, 03, 14) | Owner accepts running Docker Desktop on the computer | Approve. One application and one database, both started with one command |
| Login (OD-04) | Owner accepts a password, sign-out after 30 idle minutes, and first setup by command | Approve. The data is financial, even on a private computer |
| Import rules (OD-06, 07, 17) | Owner accepts count-based overlap proposals, reversible imports and no rounding | Approve. An amount with more decimals than its currency allows is reported as a row error |
| API style (OD-10) | Owner accepts REST with a generated description | Approve |

Useful early, but not blocking: the category list (OD-29, needed at M3), whether USAA money in stays `unknown` (OD-23, M2), and whether the banks offer QFX downloads with stable transaction IDs (OD-17). The working name can stay until the first public release (OD-22).

## Hard gates versus experimental targets

Never waive monetary reconciliation, tenant isolation, protected classification integrity or privacy controls to hit a coverage/performance target. No public personal financial data. No unsupported interoperability claims. External code validation and licensing are separate from budget-category correctness. Experimental thresholds may change after evaluation; report actual results and document approved exceptions. MMEX compatibility is targeted but unverified. No migrations, API contracts, security tests or benchmarks have yet been executed.
