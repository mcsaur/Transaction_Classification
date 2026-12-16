# Open decisions and validation register — v0.3

Status: proposed baseline, not blanket approval. The owner confirmed CSV input/output for the first version and future extensibility. The other choices below are proposed working designs or validation gates. ADRs must record alternatives, rationale and approval. Resolve items before the indicated milestone or capability; do not block P0 on P2 research.

| ID | Decision / validation | Current working position | Gate / ADR |
|---|---|---|---|
| OD-01 | Architecture | Modular monolith, ports/adapters | M0 / 001 |
| OD-02 | Database and compatible tool versions | PostgreSQL 17, Python 3.13, pinned dependencies; verify installation | M0 / 002 |
| OD-03 | Job lease, fencing, retry and cancellation contracts | PostgreSQL durable jobs, at-least-once execution, canonical `canceled` | M1 / 003 |
| OD-04 | Bootstrap, credentials, session tables, login/CSRF and reauthentication | Argon2id, opaque server-side sessions, local owner; proposed 30-min idle, 12-h absolute, 15-character password minimum | M1 / 004 |
| OD-05 | Workspace roles and RLS | Scope all private records from P0; household roles/RLS details before shared deployment | M1 and M9 / 004 |
| OD-06 | Deduplication and idempotency | Reliable source IDs, file hashes, nonunique fingerprints; seven-day completed replay retention, never expire in-flight keys | M2 / 005 |
| OD-07 | Money precision and currency validation | Decimal, NUMERIC(20,8), JSON decimal strings; finalize excess scale/minor-unit rejection vs rounding | M2 / 002,005 |
| OD-08 | Classification state, lock, undo and feedback | Confirmed decisions protected; unlock removes learning eligibility; finalize state derivation and API revisions | M4–M5 / 006 |
| OD-09 | Rule precedence and execution bounds | Account scope then priority, ties with conflicts review, bounded regex and three-valued logic | M4 / 006 |
| OD-10 | API contracts | REST/OpenAPI 3.1, RFC 9457, ETags, typed PATCH; validate schemas, generated clients, exact endpoints | M1 / 007 |
| OD-11 | Retention and purge | Temporary files after commit/cancel; failed uploads/exports seven days; logs 30 days; proposed backups 30 days; finalize purge ledger, encryption, session invalidation on restore | M2/M7 / 008 |
| OD-12 | Open-source license and community governance | Apache-2.0 proposed; declarative packs, provenance and separate data license; review redistribution and model terms | M0 license; M9 packs / 009 |
| OD-13 | Evaluation and learned acceptance | 95% proposed precision, report coverage and sample size; learned auto-accept disabled until validated; experiment with 60/20/20 split where sufficient, similarity 0.85, historical support 5, retrieval 5–10, LLM timeout 30s | M8–M11 / 010 |
| OD-14 | Packaging and hosting | Docker Compose, loopback, Windows-friendly; SQLite and hosting deferred, separate security/legal gate for hosting | M0/M7 / 011 |
| OD-15 | External code evidence | Reported, catalog-validated, unambiguous codes only for positive reported-code predicates; raw/unvalidated predicates deferred; no catalog required for core workflow | M3–M4 / 012,013 |
| OD-16 | External reference datasets | MCC and BTC release selection, COICOP/Plaid crosswalks, NAICS/ISIC versions and redistribution rights unresolved; no unapproved bundles | Before dataset distribution / 013 |
| OD-17 | File formats and profile schemas | CSV only in P0 confirmed; define format registry, DTO, CSV dialect/options, mapping and serialization contracts; additional formats evaluated later | M0–M2 / 014 |
| OD-18 | MMEX interoperability | Synthetic target-version spike; verify dates, signs, payees, hierarchy, currencies; if incompatible, obtain explicit scope exception before release | M0/M6 / 014 |
| OD-19 | Testing and performance | 80% backend coverage and 10k rows/60s proposed targets; define reference hardware, fixture oracle, regression variance and accessibility checks | M0/M7 / testing strategy |
| OD-20 | Limits and defaults | 20 MiB upload, 50k rows, 200 bulk/page maximum proposed; benchmark and document configuration | M2/M7 / 007,014 |
| OD-21 | Starter category template | Editable local categories; no unlicensed external taxonomy required; verify stable IDs and mappings | M3 / 012 |
| OD-22 | Project naming, distribution and release numbers | Select name, license and packaging before public release; no hosted user data in P0 | M0/M7 / 009,011 |

## Hard gates versus experimental targets

Never waive monetary reconciliation, tenant isolation, protected classification integrity or privacy controls to hit a coverage/performance target. No public personal financial data. No unsupported interoperability claims. External code validation and licensing are separate from budget-category correctness. Experimental thresholds may change after evaluation; report actual results and document approved exceptions. MMEX compatibility is targeted but unverified. No migrations, API contracts, security tests or benchmarks have yet been executed.
