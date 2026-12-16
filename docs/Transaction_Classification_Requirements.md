# Open-source Financial Transaction Classification Engine

**Software requirements document | Draft v0.7 | 2026-12-16**

Status: Proposed for review. Requirements describe intended behavior, not implemented capabilities. Working product name is descriptive and not final.

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and product vision

Build a privacy-first, adaptive transaction enrichment tool that converts inconsistent bank exports into clean, categorized transactions for use in existing personal finance applications. It should remember user corrections from the first release, explain its recommendations, and work without paid services or AI. Optional local AI and machine learning should improve difficult classifications only where measured evidence justifies them.

The initial use case is Canadian and US personal finances, but the core must not be tied to a bank, country, category taxonomy, AI provider, or budgeting application.

**Goals, in order:**

1. **Personal tool.** The owner uses it every month for their own budget. If it does not save time there, it has failed.
2. **Open source.** Other people can use it, add their bank and improve it.
3. **Portfolio.** It demonstrates the owner's skills to potential employers: requirements, data engineering, software architecture, testing, security and, later, applied AI.

When the goals conflict, the first one decides. In particular, do not add technology only because it looks good in a portfolio.

**In the owner's words:** read the raw files from different banks, and output a file that cleans up the data and adds what would otherwise be typed into Money Manager Ex by hand. After the clean file is imported, nothing should need editing there. [MMEX Integration](Transaction_Classification_MMEX_Integration.md) describes that file.

## 2. Audience and value proposition

- Individuals and households importing bank and credit card statements into budgeting tools or spreadsheets.
- Privacy-conscious users who prefer offline processing to linking bank accounts to third-party services.
- Open-source finance application users who want portable rules, category mappings, and a review workflow.
- Developers contributing bank adapters, merchant aliases, classification methods, and export integrations.

Existing tools already support parts of this workflow. The proposed differentiation is an independent, reusable classification layer across finance applications, with configurable contextual rules, user-specific learning, transparent decisions, and optional offline AI. Demand is plausible but not validated; adoption and accuracy should be measured with early users.

## 3. Scope and priorities

**P0:** MVP required for first usable release. **P1:** subsequent public release improvements. **P2:** experimental or future capability. All priorities are proposed.

### In scope

Import, validate, normalize, deduplicate, classify, review, learn, and export transactions; maintain user-defined categories and merchant knowledge; support local installation and a contribution-friendly architecture.

### Out of scope for MVP

Full budgeting, account balance management, bill payments, bank credential collection, live bank connections, tax advice, investment advice, receipt OCR, automatic cloud synchronization, and hosted public financial-data processing. No requirement to replace Money Manager Ex.

## 4. Functional requirements

| ID | Priority | Requirement / acceptance condition |
|---|---|---|
| FR-001 | P0 | Import CSV statements via a shared CSV format adapter and versioned institution profiles; ship Simplii and USAA profiles and a mapping screen for other layouts that saves reusable mapping files, similar to the CSV import window in Money Manager Ex ([Import Profiles](Transaction_Classification_Import_Profiles.md) §8). CSV is the only P0 transaction input format. Preview rows before committing. |
| FR-002 | P0 | Support date, description, separate debit/credit columns or signed amount, optional bank transaction ID, account identifier, and currency; configure date format, delimiter, encoding and decimal conventions. Also support optional bank status, cleaned payee name and bank category columns. Unmapped columns are kept in the raw source row. Mapping MCC, BTC and proprietary code columns is P1 (FR-029). |
| FR-003 | P0 | Store original source row and import lineage; validate fields, report row-level errors, and preserve rejected records for correction without silently discarding them. |
| FR-004 | P0 | Reimporting the same file must not create duplicates. For overlapping statements, use trusted source IDs where available; otherwise compare how many identical rows the account already has with how many the file contains, propose which rows are already imported, and let the user confirm the whole proposal in one step. Warn when a file matches another account better than the chosen one, because bank files may not name the account. Do not silently merge legitimate identical transactions. |
| FR-005 | P0 | Support multiple accounts, institutions and ISO currency codes (initially CAD/USD). Preserve original amounts as decimal values; do not convert amounts implicitly. |
| FR-006 | P0 | Identify transaction direction and type independently of category: expense, income, transfer candidate, refund, fee, unknown. Use the documented order: user choice, remembered payee default, profile patterns, then the profile's fallback for money out and money in, labelled as assumed (Engine Design §4.1). Recognized transfers and card payments must not be treated as spending. A refund returns to the category of the original purchase, never to income (Taxonomy Design §6.2). |
| FR-007 | P0 | Normalize descriptions using adapter-specific cleanup while retaining original text; resolve known aliases to canonical payees, matching either the whole text or its start, because some banks cut names short or append changing references. Preserve useful merchant/location identifiers separately where possible. |
| FR-008 | P0 | Manage payees, aliases, merchant types and many-to-many possible categories. Merchant type must remain independent of spending category. Payees need not be merchants. |
| FR-009 | P0 | Provide editable hierarchical income/expense categories, stable IDs, optional starter taxonomy, and import/export of category mappings. Renaming categories must not break historical references. Use expense/income/transfer/neutral kinds and an original starter template; external crosswalks are optional P1. |
| FR-010 | P0 | Provide configurable classification rules with priority, enabled state, scope, conditions, and actions. Conditions include payee, merchant type, raw text, transaction type, account, amount, currency and date. Reported-code predicates are P1 with FR-029. |
| FR-011 | P0 | Support exact, contains, regex, range and logical AND/OR predicates; validate rules and provide a dry-run preview with conflict reporting. No arbitrary executable rule code. |
| FR-012 | P0 | Apply rules deterministically; equally ranked conflicting outcomes require review. Explicit user-confirmed classifications cannot be silently overwritten. |
| FR-013 | P0 | Present an editable review queue with original/normalized description, amount, candidate category, reason, and method; support batch approval, correction and marking as unknown. Each correction offers "just this one" or "always for this payee" (FR-033). |
| FR-014 | P0 | Persist classification decisions, rule/model version, evidence and user feedback; allow undo and reclassification preview. |
| FR-015 | P0 | Export reviewed transactions as CSV, using a generic writer and configurable target profiles, and as QIF for Money Manager Ex, with transfers between own accounts linked and a unique number on every entry. Verify both with a real import before declaring support. Export selections, category mappings, unresolved-row handling and transfer handling must be explicit. |
| FR-016 | P1 | Use confirmed historical classifications to rank likely categories by payee, amount band, currency, account and transaction patterns. Do not train on unconfirmed AI predictions by default. |
| FR-017 | P1 | Implement fuzzy merchant matching using string similarity; ambiguous candidates require review rather than forced merging. |
| FR-018 | P1 | Detect candidate recurring payments, refunds and paired transfers across accounts, including cross-currency candidates; confirmation required for ambiguous matches. Summarize cash withdrawn and deposited per currency, and allow linking them as a group. Show a running balance per person for money between friends. P0 already pairs same-currency transfers between own accounts ([MMEX Integration](Transaction_Classification_MMEX_Integration.md) §5). In P0, cash withdrawals, cash deposits and ATM rebates are already treated as transfers, never as income or spending. |
| FR-019 | P1 | Suggest new aliases or contextual rules from repeated corrections. User must approve persistent changes. The direct "always for this payee" action is P0 (FR-033). |
| FR-020 | P1 | Suggest missing categories, duplicate categories, conflicting rules and payees with frequent corrections; no automatic taxonomy changes. |
| FR-021 | P1 | Extend import and export format adapters independently of institution/target profiles. Evaluate QFX/OFX first, because it normally carries a bank transaction ID for each entry; then QIF, XLSX and JSON. Prioritize based on demand, security and verified interoperability. Evaluate Actual Budget and Firefly III target profiles independently. Reading QIF files is P1; writing them is P0 (FR-015). Importing categorized history from Money Manager Ex is P0 (FR-038); other sources are P1. |
| FR-022 | P1 | Support multiple users and shared household workspaces with owner/member permissions and separate private workspaces. Every financial record must be workspace-scoped from P0; P0 has one authenticated local owner. |
| FR-023 | P1 | Import/export versioned, human-readable bank mapping profiles, public merchant packs and rule templates; preview changes before applying. |
| FR-024 | P2 | Optional embedding-based retrieval of similar merchants and confirmed transactions using a pluggable embedding provider; compare against lexical matching. |
| FR-025 | P2 | Optional small local LLM returns a schema-validated candidate category ID, rationale and abstention indicator; restrict candidates to allowed categories. Invalid outputs fall back to review. |
| FR-026 | P2 | Compare conventional supervised classifiers (e.g. TF-IDF + logistic regression) with rules, embeddings and LLMs; deploy only methods with measurable benefit. |
| FR-027 | P2 | Support split transactions with user-entered amounts that sum exactly to the original transaction amount. A statement alone cannot reliably infer item-level splits. |
| FR-028 | P2 | Provide a documented API and CLI for batch automation; optional hosted deployment subject to security and operational readiness. |
| FR-029 | P1 | Maintain minimal versioned taxonomy registry, optional code lists and source provenance. Preserve raw reported MCC, ISO BTC tuples and proprietary codes independently of budget decisions; no external dataset or internet required. Distinguish syntax, catalog validation and assertion origin. |
| FR-030 | P0 | Ship an original editable starter category template as a versioned file in the repository; preserve stable keys and IDs. P1: reference releases and community data require documented rights, provenance and checksums before distribution. Updates never silently rewrite confirmed decisions. |
| FR-031 | P1 | Support workspace payee code assertions, directional versioned crosswalks and category reference mappings (COICOP and optional Plaid); ambiguous mappings require review and explicit export choices. |
| FR-032 | P2 | Support optional jurisdiction/version-specific NAICS and ISIC enrichment and evaluated AI-assisted taxonomy mapping; never create categories automatically. |
| FR-033 | P0 | Remember a correction: "always for this payee" stores a payee default (transaction type and category) for money out or money in, optionally limited to one account. Confirm the payee and the text that identifies it first. Later matching transactions are accepted automatically, show the reason, stay unlocked and can be changed. Contextual rules outrank payee defaults. Nothing is remembered unless the user chooses it. Payments to and from people ask for the reason each time unless the user turns that off for the person (Taxonomy Design §6.3). |
| FR-034 | P0 | Reverse a committed import after a preview of what it affects, including reviewed and already exported transactions, then allow the same file to be imported again with a corrected profile. Allow rejected or skipped rows of a committed file to be retried without reversing it. |
| FR-035 | P0 | Track which transactions were exported to each target. New exports select only transactions not yet exported to that target by default, flag those changed since export, and let the user void an export that was never used. |
| FR-036 | P0 | Skip rows the bank marks as pending. Count and show them in the preview; do not create transactions, report errors or block the import. |
| FR-037 | P0 | Use the bank's cleaned payee name and category, where supplied, as suggestions. Let the user map each bank category to one of their own. A bank category never overrides a user decision and is never accepted automatically. |
| FR-038 | P0 | Learn from transactions already categorized in Money Manager Ex: read its CSV export, match it to the raw bank rows, take over the owner's category names after offering to merge or rename them, and propose payees, aliases and remembered defaults for bulk approval. Record matched transactions as already in Money Manager Ex so that they are never exported again. Recognize the posted version of a row that was imported while pending, or typed by hand, instead of adding it twice. |

See [Classification Standards and Taxonomy Design v0.7](Transaction_Classification_Standards_and_Taxonomy_Design.md) for scheme semantics, provenance, release handling and adoption priorities.

## 5. Classification design

### 5.1 Processing flow

```mermaid
flowchart TD
 A[Bank exports] --> B[Import adapters and validation]
 B --> C[Canonical transactions and duplicate checks]
 C --> D[Transaction type and payee resolution]
 D --> E[Explicit rules]
 E --> K[Remembered payee defaults]
 K --> F[Confirmed history and fuzzy matching]
 F --> G[Optional ML / vector retrieval / LLM]
 G --> H[Confidence policy and review]
 H --> I[Reviewed export]
 H --> J[Feedback and rule suggestions]
 J --> E
 J --> K
```

Stages may short-circuit on an unambiguous accepted result. Transaction type detection precedes expense classification. Payee resolution and category prediction are separate decisions. Manual locks take precedence over automation; explicit rules take precedence over learned suggestions. Unknown is a valid outcome. Each stage records provenance. Reprocessing should be deliberate and auditable.

### 5.2 Contextual rules example

```json
{
  "schema_version": 1,
  "name": "Small gas-station purchase",
  "priority": 100,
  "enabled": true,
  "conditions": {
    "all": [
      {"field": "merchant_type", "op": "eq", "value": "gas_station"},
      {"field": "transaction_type", "op": "eq", "value": "expense"},
      {"field": "currency", "op": "eq", "value": "CAD"},
      {"field": "expense_amount", "op": "lt", "value": "15.00"}
    ]
  },
  "action": {"category_id": "<workspace category UUID>", "mode": "suggest"}
}
```

This is an illustrative rule, not a universal default. Rules saved in a workspace refer to a category by `category_id`. Portable templates and packs use `category_key` (here `food.snacks`), which is resolved to an ID when adopted. A CAD 8.75 Mobil purchase might be gas or snacks; CAD 15.00 does not satisfy the less-than condition. USD thresholds must be configured independently. Rules may target a merchant type or a specific merchant. Merchant defaults should be weaker than explicit contextual rules. No numerical confidence should be presented as a calibrated probability until tested.

Amount rules also help with stores that sell several kinds of things. Example: at a drugstore, most purchases under CAD 50 are snacks and larger ones are beauty products. That takes two rules for the same payee: `expense_amount` less than 50.00 suggests `food.snacks`, and 50.00 or more suggests `personal.beauty`. The two ranges must meet without a gap or an overlap; the rule editor shows amounts that neither or both would match. Both rules only suggest, because an exception such as medicine is always possible. The user can switch them to automatic once the suggestions prove right.

### 5.3 Learning and knowledge sharing

Separate public merchant facts (canonical name, aliases, merchant type, geography, provenance) from private user behavior (category selections, amounts, account data, custom rules). A merchant may have several plausible categories. Public packs may offer category hints mapped to local category IDs, but must never override personal preferences. Regional aliases may collide; use country and institution context where available. Public submissions are opt-in, reviewed, versioned and licensed; never upload actual transaction records or feedback automatically.

### 5.4 AI constraints

AI is optional and disabled by default. Start with structured inputs and small local models via an Ollama-compatible provider. Retrieve only relevant context; redact unnecessary identifiers; treat bank descriptions and imported pack text as untrusted data, not instructions. Models may propose but cannot execute actions, create categories, alter rules or access external tools. Enforce allowed IDs and output schema, timeouts, bounded batches and a non-AI fallback. Model confidence is not evidence of accuracy. Embeddings of financial data are sensitive and must follow the same access and deletion policies as source records.

## 6. Canonical data model (logical)

| Entity | Purpose / key attributes |
|---|---|
| Workspace, User, Membership | Ownership, roles and isolation; single local workspace initially. |
| Institution, Account | Institution metadata, account alias, currency, workspace ID. Avoid storing full account numbers unless needed. |
| ImportProfile, ImportBatch, SourceRow | Versioned format mapping, file hash, row index, parser version, raw fields, validation status. |
| Transaction | Stable ID, account, source row, dates, original description, signed decimal amount, currency, type, payee ID, external ID, duplicate status. |
| Payee, PayeeAlias, MerchantType | Canonical merchant, normalized alias, regional/source context, provenance and scope. |
| Category | Stable ID, workspace, parent ID, name, type, active state. Prevent cyclic hierarchy. |
| PayeeDefault | Remembered type and category for a payee, direction and optional account; created only by explicit user choice (P0). |
| PayeeCategory | Candidate relationship, scope, source and confirmed-history statistics. |
| ClassificationRule | Versioned conditions/actions, scope, priority and enabled state. |
| ClassificationDecision | Transaction, selected/suggested category, method, evidence, policy version, confidence type, review status, timestamp. |
| Feedback | User, decision, correction, timestamp and approval scope. |
| TransferLink, TransactionSplit | Candidate/confirmed paired transactions and optional allocation records. |
| ExportProfile, ExportBatch | Target format, category mappings, selected transactions and export lineage. |
| Embedding, ModelRun | Optional vector and model metadata, version, evaluation and workspace scope. |

Use referential integrity and migrations. Raw transaction data is immutable for ordinary classification operations but removable through explicit data deletion. No global uniqueness assumption for merchant aliases or transaction fingerprints.

Taxonomy entities are all P1: Taxonomy, TaxonomyVersion, TaxonomyCode, ClassificationSource, TransactionCodeAssertion, PayeeCodeAssertion, TaxonomyMapping and CategoryReferenceMapping. The P0 starter categories are a versioned file, not database tables. Existing decisions remain authoritative for effective budget category. Public reference provenance is separate from private source evidence.

## 7. Non-functional requirements

| ID | Priority | Requirement |
|---|---|---|
| NFR-01 | P0 | Core workflow functions offline without AI, API keys, paid services or a GPU. |
| NFR-02 | P0 | No telemetry, financial-data transmission, or cloud inference by default. Logs must not include raw descriptions, account identifiers or model prompts by default. |
| NFR-03 | P0 | Bind local service to loopback by default; require authenticated local sessions, Argon2id password hashing, server-side authorization, CSRF and Host/Origin checks in P0. Validate uploads and file sizes, use parameterized SQL, restrict regex execution, escape spreadsheet formula injection in safe CSV exports, and protect secrets. |
| NFR-04 | P0 | Provide backup, restore and explicit deletion documentation; test restore. Recommend encrypted storage and explain that local database encryption is not automatic. |
| NFR-05 | P0 | Provide reproducible Docker Compose setup, Windows-friendly installation instructions, migrations, sample config and synthetic demo data. |
| NFR-06 | P0 | Use automated unit/integration tests for parsers, deduplication, amount signs, currencies, rules, export and review behavior. CI must never use personal bank statements. |
| NFR-07 | P0 | Proposed performance target: import and run non-AI classification for 10,000 typical rows within 60 seconds on documented reference hardware; benchmark rather than claim achieved performance. |
| NFR-08 | P0 | Review UI supports keyboard navigation, accessible labels, filters, and plain-language explanations. |
| NFR-09 | P1 | Multi-user deployments require authentication, server-side authorization, tenant-isolation tests, secure session handling, and workspace-scoped backups/deletion; never rely on UI filtering. |
| NFR-10 | P1 | Structured privacy-safe logs, metrics and traces; report import and classifier errors without exposing financial data. |
| NFR-11 | P1 | Support regional formatting, Unicode merchant names, configurable category labels and future localization. |
| NFR-12 | P2 | Hosted deployment requires HTTPS, threat modeling, retention controls, rate limits, encrypted backups, dependency scanning and documented privacy responsibilities before accepting real user data. |

## 8. Proposed implementation architecture

Modular monolith initially; no Kafka, Kubernetes, dedicated vector database or microservices required. Proposed stack (not mandated): Python + FastAPI + Pydantic for ingestion/classification/API; React + TypeScript for the UI; PostgreSQL with pg_trgm for fuzzy search and optional pgvector later; Docker Compose; pytest; GitHub Actions; optional OpenTelemetry. P0 runs long work through one in-application worker that reads a PostgreSQL job table; leases, fencing and multiple workers come later (ADR-003). Evaluate SQLite as an optional lightweight packaging path only if maintaining two databases is justified. Keep classification contracts independent of storage and AI providers. PostgreSQL adds installation complexity but fits the portfolio and eventual multi-user goals.

## 9. Open-source distribution and governance

- The license is Apache-2.0 (owner decision, 2026-12-16). Verify dependency, model and data licenses separately; do not assume code license covers merchant datasets.
- Include README, LICENSE, CONTRIBUTING, SECURITY, issue templates, architecture decisions, adapter examples, release notes and a synthetic quick-start dataset.
- Publish versioned JSON schemas for import profiles, rule packs and merchant packs. Contributions should include tests, provenance, geography and license information. Reject private bank descriptions and unauthorized proprietary datasets.
- Maintain separate public starter packs and private user configuration. No central service required to use the product; community pack download is voluntary and must not send transaction data.
- Provide semantically versioned releases and migration paths. Maintain a public roadmap and disclose experimental functionality.
- Start with self-hosting and local operation. Do not promise free public hosting or assume a subscription business; validate interest first.

## 10. Evaluation and success criteria

Use synthetic fixtures for public tests and a separately retained, manually labeled private dataset for personal evaluation. Split evaluation by time and also hold out unfamiliar merchants to avoid leakage; report results separately. Compare exact lookup, rules, history, fuzzy matching, conventional ML, vectors and LLM on the same evaluation sets. Measure merchant-resolution precision, category accuracy, macro F1, auto-classification precision and coverage, review rate, correction rate, latency, resource consumption and errors by currency/merchant type. Report abstentions and denominators. Proposed target: at least 95% precision on auto-accepted classifications with coverage reported separately; adjust thresholds using validation data, not model self-report. Do not claim this target has been achieved. Track time saved versus manual classification and gather opt-in user feedback without collecting financial data.

## 11. MVP acceptance scenarios

Additional gates for FR-001/002/015 and NFR-03/04/06: CSV import and generic CSV export round-trip with reconciliation; QIF export with linked transfers; reject unsupported formats; no silent row or field loss; authenticated local owner and cross-workspace denial tests; backup/restore and deletion verification. CSV is not a complete database backup. MMEX compatibility is conditional on a verified target-version round-trip.


1. Import a synthetic Simplii-style file with separate incoming/outgoing columns and a synthetic USAA-style file with signed amounts and pending rows; include malformed rows and repeated imports; preserve valid records and show errors without duplicate creation.
2. Import a second account in USD using another profile; retain both currencies without implicit conversion.
3. Normalize synthetic Mobil aliases to a canonical merchant; apply the small-purchase suggestion below CAD 15 and show its reason. A USD transaction does not trigger the CAD rule.
4. A user corrects a snack suggestion to gas; rerunning the classifier preserves the confirmed correction. Conflicting rules enter review.
5. A credit card payment is a transfer candidate, not an expense; an ambiguous identical purchase is not silently deleted.
6. Export selected reviewed transactions and test import into the supported Money Manager Ex version; verify counts, signed amounts, dates, categories and currency/account mappings. Warn if the target cannot preserve a field.
7. Disconnect network and disable AI; the import/review/export workflow remains functional.
8. Run the public quick-start entirely on synthetic data, with no personal statements or credentials in the repository.

9. Correct a payee with "always for this payee", import the next synthetic statement and verify that its transactions are categorized automatically with the reason shown, while a small-purchase rule for the same payee still wins. (FR-033)
10. Import a file with the wrong profile, reverse it and import it again correctly; import a second statement that overlaps the first and confirm the overlap in one step; export twice and verify the second export contains only new transactions. (FR-004/034/035)
11. Verify no unapproved third-party dataset is bundled and starter categories remain editable. (FR-030)

## 12. Delivery roadmap

- **Phase 0 — Validate:** the owner profiles a year of real statements locally and records only aggregate findings; test generic and Simplii-style mappings; inspect Money Manager Ex import behavior; build synthetic fixtures; compare existing tools; obtain feedback from prospective users.
- **Phase 1 — MVP:** build the thin path first (import, payees and categories, review with remembered corrections, MMEX export) and use it personally; then add contextual rules and release hardening. See the [Roadmap](Transaction_Classification_Development_Roadmap.md).
- **Phase 2 — Public usability:** historical learning, optional MCC/BTC evidence, fuzzy matching, portable packs, additional adapters, accessibility improvements, household isolation and contribution workflow.
- **Phase 3 — AI experiments:** evaluate lightweight ML first, then embeddings and local LLM; add only techniques with demonstrated incremental benefit. Publish anonymized aggregate benchmark methodology/results.
- **Phase 4 — Ecosystem:** API/CLI expansion, additional integrations, optional hosted architecture and operational hardening if community interest warrants it.

## 13. Risks and unresolved decisions

| Risk / decision | Proposed handling |
|---|---|
| Overengineering before personal usefulness | Deliver the thin path first, then the rest of the non-AI MVP; keep experiments separable. |
| Incorrect category from merchant/amount alone | Review uncertain decisions; no promise of item-level knowledge. |
| Similar existing tools | Validate the cross-application, privacy and portability differentiation with users. |
| Sensitive data in public repository | Synthetic examples only, ignore private files, secret scanning and pre-release review. |
| Merchant pack licensing and maintenance | Document provenance, contributor terms and licenses before distributing. |
| Model or vector method adds little value | Compare against simpler baselines and omit if not justified. |
| Duplicate detection mistakes | Expose candidates and preserve legitimate repeated purchases. |
| Money Manager Ex compatibility | Test exact version and import mapping; integration is not yet verified. |
| Final product name, packaging, authentication implementation details | Decisions deferred for owner review. |
| Hosting and ongoing support | Local-first, no required operating cost; public hosting is optional and unbudgeted. |

## 14. Market references (preliminary)

- Firefly III Data Importer: https://github.com/firefly-iii/data-importer — established open-source importer with rules and mapping.
- Actual Budget CSV Categorizer: https://github.com/Koushik0901/Actual-Budget-CSV-Categorizer — example of an independent offline categorization workflow.
- Money Manager Ex manual: https://moneymanagerex.org/moneymanagerex/en_US/index.html — initial integration reference.
- Actual Budget community discussion: https://www.reddit.com/r/actualbudgeting/comments/1gxk0ls — qualitative signal of interest in automatic categorization, not a measure of market size.

These references establish related functionality, not uniqueness or proven demand. A more comprehensive competitor review and user validation remain outstanding.
