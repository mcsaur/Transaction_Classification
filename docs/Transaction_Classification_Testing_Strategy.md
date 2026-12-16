# Financial Transaction Classification Engine — Testing Strategy

**Draft v0.6 | 2026-12-15 | Status: Proposed, not executed**

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and scope

This document defines verification for the local-first, open-source transaction enrichment engine. It complements the eight v0.6 requirements, technology, architecture, database, API, taxonomy, engine and security documents. P0 means first usable local release; P1 means subsequent learning, community and household capabilities; P2 means optional advanced AI and hosted capabilities. Tests for deferred features are required when those features ship, not prerequisites for the P0 vertical slice.

The primary quality objectives are financial correctness, privacy, reproducibility, explainable classification and a useful import-to-export workflow without AI. A wrong amount, cross-workspace disclosure, silent row loss or overwritten user correction is a correctness defect, not an acceptable classification trade-off. This strategy specifies proposed tests and gates; it does not establish measured performance or standards compliance.

## 2. Test architecture and tools

| Layer | Tools from technology baseline | Responsibility |
|---|---|---|
| Domain unit | pytest, pytest-cov | Money, dates, normalization, rule evaluation, decision policy |
| Property-based | Hypothesis | Boundary values and invariants over generated inputs |
| Persistence integration | pytest, real PostgreSQL 17 via Compose or Testcontainers | Constraints, transactions, migrations, isolation, concurrent jobs |
| API integration | HTTPX, pytest | Authentication, authorization, HTTP behavior and workflows |
| Contract | OpenAPI 3.1, Spectral, oasdiff, openapi-typescript | Schema conformance, compatibility, generated client drift |
| Frontend unit/component | Vitest, Testing Library | Forms, review state, validation and errors |
| Browser end-to-end | Playwright | Complete user workflows and accessibility |
| Accessibility | axe-core plus manual checks | WCAG 2.2 AA target |
| Security | Gitleaks, pip-audit, npm audit, Trivy; ASVS checklist | Secrets, dependencies, containers, control verification |
| Performance | Python benchmark harness and privacy-safe timing | Throughput, latency, memory, recovery |
| Model evaluation (P2) | scikit-learn, pgvector, optional Ollama | Held-out comparisons and resource use |

Use injected clocks, deterministic IDs where appropriate, isolated temporary directories and fake inference adapters for ordinary unit tests. Use actual PostgreSQL for persistence tests rather than SQLite or repository mocks. Use an isolated disposable database per integration worker, migrate from empty, and reset or recreate state between cases. Tests must never connect to a user's production database or inference service by default. Use explicit synchronization barriers for concurrent tests; avoid sleeps as the sole assertion of race behavior. Run tests independently and in randomized order periodically. A retry must not hide flaky failures.

## 3. Test data and privacy

Public fixtures are entirely synthetic and version-controlled. Do not copy, redact superficially, or derive recognizable rows from real bank statements. Use fabricated merchant/location identifiers and account numbers, fictional names, deterministic seeded generation and documented expected outcomes. Public demo files may include well-known merchant names in invented transactions, but must not reproduce an individual's spending history.

| Fixture family | Contents |
|---|---|
| `simplii_style` | Date, description, funds out/in; spaces around header names and values, 15-character names, exchange-rate text; malformed rows, duplicates, Unicode and quoted fields |
| `usaa_style` | Signed USD amounts, original and cleaned descriptions, bank categories, fixed-width card text, pending rows; a second file two weeks later in which those rows have posted with different text and one amount changed |
| `usaa_second_account` | Same layout, matching transfers with opposite signs; also used for the wrong-account warning |
| `unfamiliar_layout` | Different column names and order, for the mapping wizard |
| `overlapping_statements` | Reliable source IDs, identical legitimate purchases, a statement ending partway through a day, same date and amount with different text, same file in different accounts |
| `monthly_sequence` | Three consecutive overlapping statements with repeated payees, card payments and salary, for remembered defaults and repeat exports |
| `wrong_profile` | A file that parses with swapped signs or dates, for reversal and reimport |
| `external_codes` (P1) | Missing MCC/BTC, valid synthetic reference release, malformed codes, leading zeros, unknown/deprecated codes |
| `rule_cases` | Gas station amounts, refunds, transfers, missing evidence, same-rank conflicts |
| `workspace_pairs` | Two owners, a member and unrelated workspace records with deliberately similar descriptions |
| `malicious_inputs` | Harmless test strings for path traversal, XSS, spreadsheet formulas, regex abuse and prompt injection |
| `export_expected` | Expected CSV rows, category mappings, dates and per-currency totals |
| `benchmark_10k` | Seeded 10,000-row mixed merchant/account workload |

Store expected outcomes separately from raw fixture files; a parser under test must not generate its own oracle. Include a fixture manifest with schema version, seed, generator version, purpose and license. Create small hand-calculated golden cases before larger generated tests. Include both source and canonical expected values and row dispositions. Review golden-file updates rather than accepting snapshots automatically.

Private confirmed histories may be used only in an opt-in local evaluation environment. Exclude files, models, embeddings, prompts and outputs from Git and CI. Publishing aggregate results requires explicit privacy review, including small groups that could identify individuals. Synthetic evaluation demonstrates behavior, not real-world accuracy.

## 4. Financial integrity and import validation (P0)

Format adapter contract suite: test headered/headerless CSV, quoted delimiters/newlines, Unicode, ordered raw fields, parser/profile version pinning, source locators, rejected format/options, bounds and reconciliation. Use a synthetic non-CSV test adapter to demonstrate core independence; do not ship a second production input format. QIF is output only. Export generic CSV and reimport into a fresh workspace; compare supported fields, counts and per-currency totals, explicitly document any loss and safe-mode escaping. MMEX target-version round-trip is a separate gate. Future formats add security and conformance fixtures before release.


| Test ID | Scenario | Required result |
|---|---|---|
| FIN-01 | Separate debit/credit and signed amount profiles | Canonical signs correct; expenses negative, income positive; original values preserved |
| FIN-02 | Decimal inputs at limits, excess scale, NaN, infinity | Explicit rejection where invalid; no implicit rounding or float arithmetic |
| FIN-03 | CAD and USD in separate accounts | Currency preserved; no implicit FX; totals grouped by currency |
| FIN-04 | Missing currency, ambiguous dates, decimal separators | Explicit mapping or visible validation error; never guess silently |
| FIN-05 | Malformed rows, blank lines, BOM, quoting and encoding | Each data row has visible disposition; no silent loss |
| FIN-06 | Same file/account repeated or committed concurrently | One committed import and no repeated canonical effects |
| FIN-07 | Identical legitimate purchases, overlapping statements | Count matching proposes the right rows, one confirmation accepts them, identical purchases survive; reliable source IDs scoped correctly; a profile or normalization change does not break matching |
| FIN-08 | Same file in different accounts | No incorrect cross-account deduplication |
| FIN-09 | Interrupted commit and retry | Atomic or documented resumable behavior; source lineage consistent |
| FIN-10 | Transfer candidate, card payment, refund and fee | Financial activity kept separate from budget category; ambiguous transfers not expenses |
| FIN-11 | Export subset, edit after snapshot | Export reflects frozen selection/revisions and mappings; canonical records unchanged |
| FIN-12 | Unmapped category or unsupported currency | Explicit warning/error; no silent coercion or exclusion |
| FIN-13 | Reverse a committed batch, then import the same file again | Earlier transactions excluded everywhere; new batch commits; acknowledgement required for confirmed or exported transactions |
| FIN-14 | Retry rejected rows of a committed file | Only those rows are created; totals reconcile across both batches |
| FIN-15 | Export twice to one target, change a transaction, void an export | Second export has only new transactions; change is reported; voiding makes transactions eligible again |
| FIN-16 | Type identification across account types | Order of Engine Design §4.1 followed; method recorded; card payment never an expense; fallback marked as assumed |
| FIN-17 | Pending rows, then the later file with posted versions | No transaction from pending rows; each posted version created once; counts reconcile |
| FIN-18 | Bank changes its cleaned name or category between overlapping files | Rows still recognized as already imported |
| FIN-19 | File uploaded to the wrong account | Warning with both match counts; no commit without acknowledgement |
| FIN-20 | Simplii and USAA profiles, and an unfamiliar or changed header | Expected types and methods per Import Profiles; unfamiliar header opens the wizard and never imports silently |
| FIN-21 | Cash withdrawn in USD at several ATMs with rebates, partly deposited in CAD days later | All rows are transfer candidates with payee Cash; none counts as income or spending; currencies stay separate; two remembered defaults cover the next statement |
| FIN-22 | Match a synthetic MMEX export to bank rows, including equal rows and rows missing on either side | Correct matches by count; unmatched rows listed; the first export contains none of the matched transactions |
| FIN-23 | MMEX file content | One file per account, exact columns and order, signs, quoting, category paths spelled as in MMEX; no uncategorized row unless chosen |
| FIN-24 | Transfers between two accounts: same day, equal amounts twice, other side missing, three days apart, different currencies | Same-day pairs by count; the rest waits or is proposed; nothing paired across currencies; no amount counted twice |
| FIN-25 | QIF file with two accounts, a linked transfer, a category containing a slash and bank text containing line breaks | Valid entries, exact account names, one line per field, unique numbers, totals reconcile; in MMEX a second import adds nothing |
| FIN-26 | History contains a row imported while pending and a row typed by hand; the next bank file has both, one with a changed amount | Both recognized and shown to the user; neither exported again |
| FIN-27 | Same friend sends three payments: a repayment, help, and help returned | All three go to review, also when earlier ones had the same category; the repayment lowers the purchase category; the others change neither income nor spending |
| FIN-28 | Refund from a known store and from a general store | The first suggests the original category, the second stays in review; neither becomes income |

Reconciliation oracle: partition parsed data rows into new accepted, linked existing, rejected and unresolved dispositions (plus explicitly documented ignored non-data lines). For committed accepted rows reconcile mapped amounts to canonical links; do not double-count a canonical transaction linked by multiple imports. Reconcile unique newly created transactions separately, grouped by account and currency, with Decimal sums. Report counts, signs, dates, currency and mapping differences. Do not sum unlike currencies. A failed import must not leave a misleading committed status. Test the declared NUMERIC(20,8) bounds and currency precision validation before database insertion. Exact supported minor-unit and source precision rules still require an ADR.

Property tests generate amounts near boundaries, valid/invalid CSV quoting, repeated files, normalization strings and equivalent predicate trees. Check conservation of amount and currency, stable normalization for the same version, no hidden row loss, idempotent committed effects and independence of account scope. For P2 transaction splits require sum of splits exactly equal to original signed amount, compatible currency, and atomic rollback on mismatch.

## 5. Classification engine and taxonomy tests

Use existing CE-01–22 and TAX-01–13 acceptance IDs from their companion designs as canonical scenarios; do not redefine their semantics. Implement parametrized tests referencing those IDs in metadata or test names. The following matrix specifies additional concrete test coverage.

| Input (synthetic) | Expected under sample rule |
|---|---|
| Mobil gas station expense, CAD -8.75 | Suggest Food:Snacks; do not auto-accept |
| CAD -14.99 | Suggest snacks |
| CAD -15.00 or -15.01 | No match for small-purchase rule |
| USD -8.75 | No match for CAD rule |
| Refund +8.75, transfer or unknown type | No match for expense-only rule |
| Missing merchant type or currency | Unknown predicate; no match |
| P1: validated reported MCC 5542 | Evidence of automated fuel dispenser; not proof of category |
| P1: inferred MCC 5541 with reported-code predicate | No match on inferred evidence |
| P1: reported MCC without a catalog | Preserve raw/unverified evidence; validated predicate does not match |
| Two amount rules for one drugstore: CAD -49.99, -50.00 and -50.01 | Snacks, beauty, beauty; exactly one rule matches each amount |
| Equal scope/priority, differing categories or modes | Conflict, review required |
| Account-specific versus workspace rule | Account-specific wins under proposed precedence |
| Confirmed and locked category | Preserve regardless of new rule or model |
| Mobil default Automobile:Gas, CAD -60.00, sample rule active | Auto-accept Automobile:Gas with method payee_default |
| Mobil default Automobile:Gas, CAD -8.75, sample rule active | Suggest snacks; the rule outranks the default |

Use explicit fixture rules for each expected result; merchant knowledge alone cannot establish what was purchased. Test true/false/unknown truth tables for nested AND/OR, missing fields, typed comparisons and bounds on regex/predicate complexity. Check invalid rule versions, archived categories, foreign workspace IDs, deterministic ordering, duplicate equivalent outcomes and conflicting outcomes. Ensure suggestion rules terminate the pipeline without escalation to learned auto-acceptance. P0 automatic acceptance is limited to eligible explicit auto_accept rules and remembered payee defaults; merchant hints stay suggestions.

Test exact aliases and collisions, meaningful digits and Unicode, bank prefix removal and raw preservation. P1 add fuzzy ranking with ambiguous runner-up, sparse historical buckets, correction/undo removing old labels, currency/account context and recommendation approval. P2 add candidate filtering, optional providers and abstention.

Taxonomy tests for external codes are P1. They preserve MCC strings including leading zeros and complete BTC tuples; distinguish syntax, catalog validity and provenance. Use tiny fictional reference releases for most tests, not copied unlicensed datasets. Cover optional missing/malformed external evidence, offline operation, code version pinning, code deprecation, reference rollback, reported/inferred separation, category rename and template validity. P1 crosswalks must be directional and allow one-to-many ambiguity; require explicit export mapping rather than inventing splits. License manifests and checksums are distribution gates. Raw-code predicates remain deferred pending ADR.

## 6. Database, migrations and durable job processing

Run these tests against the chosen PostgreSQL baseline with the actual SQLAlchemy repositories and Alembic migrations. Use separate runtime and migration roles. Verify primary/foreign keys, uniqueness, workspace-scoped composite references, category cycle prevention, amount constraints, decision pointer consistency and status transitions. Test that the actual runtime role cannot read or write unauthorized records through application paths; P1 RLS tests additionally verify non-owner roles and transaction-local context with pooled connection reuse.

| ID | Fault or concurrency case | Expected invariant |
|---|---|---|
| DB-01 | Fresh migration and seed | Valid schema and starter template, no default secret |
| DB-02 | Upgrade previous supported release | Counts, amounts, category references and history preserved |
| DB-03 | Simultaneous import commit | No duplicate canonical effects |
| DB-04 | Second worker starts (P0); two workers claim one job (once leases exist) | Second worker refused; later, a single valid lease holder per attempt |
| DB-05 | Restart during a job (P0); lease expiry and stale worker (once leases exist) | Job marked failed and safe to rerun; later, fencing prevents stale commit |
| DB-06 | Crash before/after item transaction commit | Retry yields at most one effect for run item |
| DB-07 | Review during classifier execution | Revision/lock check preserves user correction |
| DB-08 | Cancel mid-run | Completed items preserved; unfinished work stops at boundaries |
| DB-09 | Dry run | Effective category, revision, rules and aliases unchanged |
| DB-10 | Undo or unlock | Compensating event, restored effective state; learning eligibility correct |
| DB-11 | Invalid cross-workspace reference | Rejected, no side effects |
| DB-12 | Export snapshot during edit | File remains consistent with snapshot |
| DB-13 | Review with "always for this payee" fails partway | Review, alias and default are all saved or none are |
| DB-14 | Reversal while a user reviews one of its transactions | One wins cleanly; no half-reversed batch |

Use deterministic fault injection around commit, job claim and artifact finalization. Check job attempt counts, retry bounds, status, progress and error reporting; distinguish stale, skipped, canceled and failed. No model call should hold database locks. Test actual process termination and restart in addition to unit-level exceptions. Upgrade tests begin once a previous supported release exists; destructive changes require backup/restore or tested forward-fix strategy, not assumed downgrades.

## 7. API contracts and integration

Generate the OpenAPI 3.1 contract from FastAPI routes, commit the reviewed snapshot and generate TypeScript types. CI runs Spectral, compares generated artifacts and checks compatibility with the supported baseline using oasdiff. Until a baseline exists, document the initial contract rather than claim compatibility. Validate response schemas, examples, status codes, content types and headers, including RFC 9457 errors. Check nullable versus omitted fields, strict input validation, UUIDs, dates, decimal strings, and workspace-scoped resource paths.

| Scenario | Verification |
|---|---|
| Invalid body or mapping | Structured problem details, safe field-level errors |
| Asynchronous import/classify/export | 202 and authorized job Location; progress and terminal state |
| Repeated import commit with the same revision | One commit; the repeat is rejected or returns the existing batch |
| Duplicate idempotency key, same or changed request (with FR-028) | Original result, or 409 Conflict |
| Stale If-Match | 412, no overwrite; missing precondition behavior per finalized contract |
| Pagination with tied sort keys | Stable order, no duplicate/skipped rows on unchanged dataset |
| Cursor tampering or cross-workspace cursor | Rejection without leaking records |
| Foreign nested IDs or bulk operations | Denial, no existence disclosure or side effects |
| Unauthorized artifact download | Rejected, including expired/deleted files |
| Generic transaction PATCH attempts category/lock mutation | Rejected; reviews use designated endpoint |
| Optional evidence fields (P1) | Raw values preserved, no generic mutation of assertions |

Test CSRF, Origin/Host, session expiry/revocation and error sanitization. Use API v0.6 acceptance table as a companion checklist. Exact bootstrap/login routes, review-state derivation and error status choices not finalized in companion docs must be resolved before executable contracts are frozen.

## 8. UI and end-to-end acceptance

Use React component tests for import mappings, form validation, rule builder, category tree, review controls, error messages and job polling. Playwright tests operate through the browser against real API and PostgreSQL with AI disabled. Avoid relying on brittle CSS selectors; prefer accessible roles and labels. Include a Windows Docker Compose quick-start smoke test on documented hardware before public release, not only Linux CI.

```mermaid
flowchart LR
  A[Bootstrap owner] --> B[Create CAD and USD accounts]
  B --> C[Upload synthetic CSV and preview]
  C --> D[Resolve rows and duplicate candidates]
  D --> E[Commit and classify]
  E --> F[Review and correct]
  F --> G[Import next statement: remembered payees applied, lock preserved]
  G --> H[Export frozen selection]
  H --> I[Reconcile target import]
```

P0 browser journeys: first-run setup; invalid and valid import; repeat import; custom category and rule; dry-run conflict; correction and undo; always for this payee; overlapping statement confirmed in one step; reverse and reimport; second export contains only new transactions; interrupted job recovery; filtered review queue; export mapping warning; logout and denied access. Verify keyboard-only navigation, focus management, accessible names, status announcements, error summaries, contrast and zoom/reflow. Automated axe-core checks complement manual keyboard and screen-reader tests; they do not prove WCAG conformance. P1 add household permissions, locale formatting and pack previews.

Money Manager Ex integration is an explicit acceptance gate (FR-015). Record target version, OS, import profile and instructions. Start with transfers and card payments, because CSV import may not support transfers. Import the generated synthetic export into a disposable Money Manager Ex database and compare transaction counts, dates, signed amounts, payees, category paths and account/currency mapping. Document fields the target cannot preserve and test machine-import mode separately from spreadsheet-safe CSV. Do not claim compatibility until an actual round-trip passes. P1 apply the same adapter contract to Actual Budget and Firefly III after their interfaces are validated.

## 9. Security, privacy, backup and recovery

Use Security and Privacy Design SEC-01–20 as authoritative security scenarios; phase them according to the feature and deployment. Maintain an applicable ASVS 5.0 control matrix with control identifier, rationale, test or manual evidence, status and owner. Target applicable Level 2 controls before hosted/multi-user release; do not claim certification. Use the existing STRIDE threat model to select abuse cases. Tests use isolated local instances and fabricated secrets.

| Area | Verification |
|---|---|
| Authentication | No default password, bootstrap once, Argon2id config, generic login failures, throttling, session expiry and revocation |
| Browser boundary | CSRF/Origin/Host checks, safe cookie flags appropriate to loopback versus HTTPS, XSS-safe text rendering |
| Authorization | Cross-tenant reads/writes, nested and bulk IDs, jobs, artifacts, membership revocation before commit |
| File safety | Size/row limits, traversal, malformed CSV, formula injection, bounded regex, atomic artifact publishing |
| Network privacy | Deny external egress during core E2E; inspect listening ports, verify no model or telemetry dependency |
| Logging | Inject synthetic canary values into transaction, token and model fields; assert absent from logs, traces, errors and CI artifacts |
| Supply chain | Secret scan, locked dependency audit, container scan, SBOM, pinned action revisions, untrusted PR permissions |
| Deletion | Stop active jobs; purge scoped source rows, history, artifacts and derived data; verify other workspaces unaffected |
| Restore | Isolated restore, checksum and count/amount reconciliation, FK checks, invalidate sessions and apply purge policy before service |
| Hosted gate (P2) | HTTPS, quotas, tenant isolation, encrypted backups, operator readiness and independent security review |

Test backup with coordinated DB/file snapshot; include missing artifact, corrupted archive, wrong key and insufficient disk. Never overwrite live data during tests. Verify expired exports/uploads become inaccessible while active dependencies are protected. Backups may retain deleted records until expiry; test documented expiry/purge behavior, not guaranteed physical erasure. Record actual RPO/RTO from drills; optional daily backup implies a proposed 24-hour RPO only if successful. Test local encrypted backup workflow once encryption tooling is chosen. Avoid exporting private diagnostics or running public penetration tests against user installations.

## 10. Performance and resilience

Baseline target NFR-07: import and non-AI classification of 10,000 typical rows within 60 seconds on documented reference hardware. This is a proposed target, not a result. Define measurement from beginning of import processing to completed canonical commit plus classification completion, excluding human preview/review time; report those stages separately as well. Record CPU, RAM, OS, disk, PostgreSQL settings, container versions, fixture seed, commit, worker count, warm/cold cache and model disabled status. Proposed procedure: one warmup and five measured runs for each workload, report median, range and peak RSS; use larger sample counts for latency percentiles. Do not enforce timing in noisy shared PR runners until variance is characterized.

| Workload | Measurements |
|---|---|
| 100 / 1,000 / 10,000 rows | Parse, validation, dedup, commit and classification throughput |
| Near configured 20 MiB / 50,000 row limits | Bounded resource use, clear errors for exceeded limits |
| Reimport and overlapping statements | Query count, index use, duplicate candidate overhead |
| Review/filter/list at growing history | p50/p95 API latency, pagination correctness |
| Concurrent API and worker | Lock contention, responsiveness, retry behavior |
| Worker kill / DB restart / disk full | Recovery time, durable effects, safe error reporting |
| P1 fuzzy / P2 AI stages | Incremental latency, memory and coverage |

Profile SQL using query plans and synthetic data; detect N+1 queries, unbounded scans and excessive memory. Measure before introducing indexes, parallelism or extra infrastructure. Record regressions against same environment, with proposed alert threshold 20% median degradation subject to baseline variance. A failure of the 60-second target requires investigation and explicit decision before release, not fabricated results. Security and financial integrity cannot be traded for throughput.

## 11. AI and statistical evaluation (P1/P2)

Follow Engine Design section 16. Compare E0 majority/exact-payee baseline, E1 deterministic rules, E2 merchant/MCC/BTC evidence, E3 history/fuzzy identity, E4 reference mappings, E5 TF-IDF/logistic regression, E6 vector retrieval and E7 local LLM. Run ablations for MCC/BTC, lexical versus vector retrieval and LLM with versus without retrieved examples. Test each method independently and in the ordered pipeline; keep earlier accepted decisions fixed when measuring later stages. Record unresolved-subset and full-population results.

### Dataset protocol

1. Freeze data snapshot, canonical merchant groups and confirmed category IDs. Exclude superseded/unconfirmed labels; count ambiguous/unknown records explicitly.
2. Use chronological train/validation/test partitions and separate unseen-merchant group partitions. Proposed starting split 60/20/20 only if sample sizes allow; report actual sizes. Keep duplicate groups together and prevent future labels or aliases entering historical features.
3. Fit preprocessing, vocabulary, history and models only on training data; use validation for thresholds, model choices and calibration. Freeze rules, reference releases, prompts, allowed categories and policy before final test. Do not tune on final test or manually curate answers from it.
4. Evaluate paired methods on identical examples. Record class support, currencies, merchant novelty and amount bands. Use grouped or paired bootstrap intervals when sample sizes allow; otherwise report uncertainty and counts without overstating results.
5. Keep a separate local private evaluation manifest; publish only approved aggregate metrics or synthetic results clearly labeled as such.

### Metrics and acceptance

| Metric | Definition |
|---|---|
| Category accuracy | Correct predictions / all labeled transactions, abstentions unresolved |
| Prediction precision | Correct predictions / non-abstaining predictions |
| Auto-accept precision | Correct automatic decisions / evaluated automatic decisions |
| Auto-accept coverage | Automatic decisions / eligible evaluated transactions |
| Review rate | Sent to review / eligible evaluated transactions |
| Correction rate | Corrected predictions / reviewed predictions with confirmed outcome |
| Macro F1 | Mean F1 across specified labeled categories; report support |
| Payee resolution | Exact identity precision, coverage and top-K recall |
| Retrieval | Recall@K for defined relevant examples |
| Resource usage | Wall time, latency, throughput, peak RAM, optional measured cost |

For zero denominators report N/A rather than 100%. Report numerator and denominator; a system that abstains on everything is not useful. Proposed auto-accept precision target is 95% alongside coverage and sample size. Learned automatic acceptance stays disabled until evaluated and explicitly enabled; no self-reported LLM confidence qualifies. High-cost errors (especially transfer-to-expense, wrong automatic category) are reported separately. Zero lock violations, amount mutations and tenant leaks remain hard invariants. Set minimum practical incremental gain and resource budget after baseline measurement; there is no obligation to ship an AI stage if it adds little value.

Test optional inference disabled, timeout, unavailable model, malformed JSON, unknown category ID, archived category, abstention and injection-like data; validate Pydantic output, no tools or network access by default, no automatic rule/category modification. Normal CI uses deterministic provider stubs; separately run local real-model evaluations with pinned model digest, runtime, quantization, prompt version, decoding settings, seed if supported and hardware. Record nondeterminism rather than assuming identical outputs. Vector retrieval must filter workspace, model/version, compatible transaction context and confirmed labels; compare exact retrieval to any later ANN index, test deletion/invalidation and measure recall. Test recommendation approval and rejected suggestions leaving state unchanged.

## 12. Requirements traceability matrix

Each implementation issue/PR links a requirement ID, test scenario IDs and evidence. Existing CE, TAX and SEC IDs remain unchanged. The following is a coverage plan, not proof of execution; expand to individual test paths and ASVS control mappings when code exists.

| Requirement IDs | Phase | Planned evidence |
|---|---|---|
| FR-001–005 | P0 | FIN-01–09, DB-03, import API/UI and reconciliation |
| FR-006–008 | P0 | FIN-10, CE-01/02/04, exact alias tests |
| FR-009–012 | P0 | CE-03/05–07/10/15, TAX-05/07/08, hierarchy and rule tests |
| FR-013–014 | P0 | CE-11–15, DB-07/09/10, review UI and API |
| FR-015 | P0 | FIN-11/12/23–25, DB-12, SEC-10/19, actual MMEX round-trip |
| FR-016–017 | P1 | CE-17/18, E3 historical/fuzzy evaluation |
| FR-018 | P1 | Recurring/refund/transfer candidate matching; ambiguous cases require confirmation |
| FR-019–020 | P1 | CE-19, TAX-12, recommendation approval and dismiss tests |
| FR-021 | P1 | Adapter contracts and actual target import, historical-label provenance |
| FR-022 | P1 | SEC-05–07/17, DB-11, role and cross-tenant matrix |
| FR-023 | P1 | SEC-13, pack preview/activation/rollback and schema tests |
| FR-024–026 | P2 | CE-20–22, SEC-15, E5–E7 benchmark |
| FR-027 | P2 | Decimal split conservation and atomicity |
| FR-028 | P2 | CLI/API automation contract; SEC-20 hosted gate if applicable |
| FR-029 | P1 | TAX-02–04, CE-08/09, reference license manifest |
| FR-030 | P0 | TAX-01/05–08 |
| FR-031 | P1 | TAX-09–12, explicit crosswalk/export mapping |
| FR-033 | P0 | CE-23, DB-13, review UI and API |
| FR-034–035 | P0 | FIN-13–15, DB-14, import history and export UI |
| FR-038 | P0 | FIN-22/26, CE-26/27 |
| FR-036–037 | P0 | FIN-17/18/20, CE-24/25, preview and review UI |
| FR-032 | P2 | Version/jurisdiction tests, approved mapping recommendation, TAX-13 |
| NFR-01–03 | P0 | SEC-01–04/08–10/14/16, offline E2E and privacy |
| NFR-04–06 | P0 | SEC-17–19, restore/deletion, Compose smoke, CI and DB tests |
| NFR-07–08 | P0 | 10k benchmark, accessibility and manual review flows |
| NFR-09–11 | P1 | Tenant tests, privacy-safe telemetry and Unicode/regional fixtures |
| NFR-12 | P2 | SEC-20 and hosted readiness review |

The eleven MVP acceptance scenarios in Requirements section 11 map to FIN-01–26, the P0 CE and TAX scenarios, SEC local scenarios, quick-start, offline E2E and MMEX compatibility. P0 security controls required by Security Design apply even where their broader NFR is P1.

## 13. Repository organization and developer workflow

Proposed test layout within existing modular monolith repository:

```text
backend/tests/
  unit/                 # pure domain and application services
  property/             # Hypothesis invariants
  integration/          # PostgreSQL, jobs, migrations
  api/                  # HTTP and auth contract tests
  security/             # abuse and isolation scenarios
frontend/tests/         # Vitest and Testing Library
frontend/e2e/           # Playwright
fixtures/synthetic/     # seed, raw inputs, golden expectations
benchmarks/             # performance and optional evaluation runners
contracts/              # OpenAPI snapshot and schemas
docs/testing/           # evidence matrix, manual procedures, benchmark reports
```

Proposed pytest markers `integration`, `security`, `slow`, `performance`, `ai` allow deliberate selection. Example commands after scaffolding: `uv run pytest -m 'not integration and not slow and not performance and not ai'`; `uv run pytest -m integration`; `npm ci` and project-defined frontend test/build scripts; `npx playwright test` against disposable Compose environment. Exact commands/scripts are not yet implemented. Unit test every changed rule/adapter behavior; integration test persistence and auth changes; add a failing regression case for defects before fixing where practical. AI-generated changes receive identical review and test requirements. Keep tests readable and focused on observable behavior rather than implementation details.

## 14. CI/CD gates and release evidence

| Trigger | Required checks |
|---|---|
| Local development | Ruff, mypy, pytest focused tests; ESLint/Prettier, Vitest for UI |
| Pull request | Formatting, lint, typecheck, unit/property tests, real PostgreSQL integration/migration smoke, OpenAPI lint/drift/compatibility, generated types, frontend build, selected Playwright, dependency/secret/container scans |
| Main / scheduled | Full E2E/security regression, dependency scan, longer resilience and performance runs on suitable runner |
| Release candidate | Full applicable tests, backup restore, offline quick-start, actual MMEX round-trip (or explicitly approved scope exception), accessibility checks, SBOM, image scan, documented performance and known issues |
| P1 release | Complete household permission/isolation matrix, learning correctness, pack trust/rollback, applicable ASVS evidence |
| P2 AI release | Reproducible held-out benchmark, safe fallback/privacy tests, model/data license review |
| Hosted deployment | Separate security/privacy readiness gate; no real data before controls verified |

Proposed backend line coverage floor 80% overall from Technology Standards. Require explicit branch scenarios for money, authorization, rule precedence and interrupted jobs even if aggregate coverage passes. Track frontend coverage initially without inventing an approved threshold. Coverage is not evidence of correctness. Block failing financial/security invariants and unresolved exploitable high/critical vulnerabilities; other exceptions need documented owner, rationale, mitigation and expiry consistent with engineering standards. Never waive isolation or financial correctness merely to ship. Pin actions to reviewed SHAs, least privilege, no secrets in fork builds, synthetic-only artifacts. Build once and promote verified image digests; publish SBOM and provenance according to maturity.

Evidence per run: commit, test IDs, environment/dependency versions, fixture hash, command, pass/fail/skip counts, duration, coverage and sanitized failure details. Maintain a release checklist with links to CI, manual checks, benchmark reports, compatibility versions and exceptions. Skipped tests need explicit phase/condition and reason. Flaky tests tracked with owner; quarantine only noncritical tests with expiry and replacement coverage. A failed test is not converted to an expected success without design review.

## 15. MVP definition of done and implementation sequence

A usable P0 release requires every applicable P0 requirement and scenario to pass, no unresolved correctness/privacy blockers, verified local installation and restoration, offline import-review-export, verified Money Manager Ex compatibility or an explicitly approved release-scope exception, and measured performance with any target gap explicitly reviewed. Document limitations and how to report issues securely. No AI, external taxonomy dataset, community pack service or multi-user hosting required. First use synthetic records end-to-end, then privately test real records only after local security and backup controls are ready.

Suggested sequence: (1) scaffold CI and synthetic fixture/oracle; (2) money/parser unit tests and migrations; (3) authenticated workspace import and dedup integration; (4) type identification, remembered defaults, UI review and export round-trip; (5) rule and interrupted-job tests; (6) privacy, recovery, accessibility and performance gates; (7) P1 learning and community features; (8) P2 benchmark experiments. Each vertical slice includes its own tests rather than deferring quality to the end.

## 16. Open decisions and next deliverable

Proposed choices requiring validation: fixture generator and licensing, exact minor-unit policy, test runner concurrency and database reset mechanism, API bootstrap/session and review-state contracts, rule bounds, backup encryption tooling, reference benchmark hardware, performance regression threshold, dataset split proportions, model acceptance gains and frontend coverage target. Review all pending ADRs before freezing contracts. Companion designs are reconciled in v0.6; test execution may reveal inconsistencies requiring updates. No application, tests, migrations, benchmarks, security audit or compatibility verification have been executed. Tool/runtime compatibility remains to be validated.

Next: begin M0 in the [Roadmap](Transaction_Classification_Development_Roadmap.md). See [Open Decisions](Open_Decisions.md) for remaining contract and implementation gates.
