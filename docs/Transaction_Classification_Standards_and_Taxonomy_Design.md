# Financial Transaction Classification Engine — Classification Standards and Taxonomy Design

**Version:** 0.7 · **Status:** Proposed design · **Date:** 2026-12-15  
**Companion documents:** Requirements, Technology and Engineering Standards, System Architecture, Database Design, API Specification (all v0.6).  
**Priority:** P0 = MVP; P1 = enrichment/community; P2 = advanced experimentation.

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and scope

Adopt established classification systems where they provide useful evidence, while preserving user-defined budgeting categories and local-first operation. This document is the companion taxonomy design for the coordinated v0.6 revisions; all designs remain proposals. The companion Classification Engine Design implements these design principles.

The application MUST distinguish who a counterparty is, what activity a bank recorded, what a purchase was for, and how the user wants to categorize it. No external taxonomy alone answers all four questions. Standards support interoperability and explainability; the project does not claim ISO certification, payment-network compliance or statistical reporting compliance.

## 2. Standards selection

| Scheme | Authority / baseline | Purpose | Adoption |
|---|---|---|---|
| MCC | ISO 18245:2023; applicable network code-list release | Merchant business activity | P1 optional reported codes and enrichment |
| BTC | ISO 20022 external bank transaction code sets and valid combinations | Financial activity | P0 internal types informed by standard; P1 optional reported codes |
| COICOP | UN Statistics Division, COICOP 2018 | Household consumption purpose | P1 reference mappings |
| Internal budget taxonomy | Project-owned, workspace customizable | User-facing budget categories | P0 |
| Plaid PFC | Plaid PFC v2, vendor-defined | Interoperability reference | P1 optional mapping, subject to rights |
| NAICS | National statistical agencies; country and edition explicit | Industry of an establishment | P2 optional enrichment |
| ISIC | UN, edition to be selected | International industry classification | P2 optional enrichment |
| External application categories | Target application/profile version | Export interoperability | P0 generic CSV, and MMEX CSV and QIF |

ISO 18245 defines merchant classification by business activity, not item-level purchases. ISO 20022 supplies external code sets and valid BTC combinations, separately maintained from message schemas. COICOP is a statistical classification of consumption, not a complete household cash-flow taxonomy. Plaid is a vendor taxonomy, not a formal international standard. These distinctions are normative for our design.

### 2.1 Scope guardrails

**v0.4 change:** external codes (MCC, BTC, proprietary) and the taxonomy registry are P1. P0 keeps the separate dimensions, the internal transaction types and the original starter categories. The reasons are that no code list ships with P0, so code predicates could never match, and that the first target bank export (Simplii-style CSV) has no code column. Every source column is kept in the raw row, so codes can be extracted from earlier imports later.

MVP must work without any downloaded reference dataset, internet connection, model or MCC in the source file. Do not make an external code required for a transaction, payee, category, rule or export. Full standards ingestion, crosswalk editors, industry lookups and semantic graph infrastructure are not P0 requirements. Use PostgreSQL relational tables and validated JSONB only where helpful; no graph database or dedicated taxonomy service is needed.

## 3. Classification dimensions

| Dimension | Subject | Example | Cardinality |
|---|---|---|---|
| Identity | Workspace payee/counterparty | Mobil | Zero or one effective resolved identity per transaction; candidates may be multiple |
| Merchant type | Payee | `gas_station` | Existing internal primary type; optional external associations |
| Merchant code | Transaction or payee | MCC `5541` | Multiple sourced assertions; reported transaction code distinct from payee hints |
| Industry | Establishment/payee | NAICS code | Multiple candidates by jurisdiction/activity |
| Financial activity | Transaction | BTC combination; internal `expense` | Zero or more external assertions; one effective internal type |
| Consumption purpose | Transaction/category mapping | Motor fuel | Optional; may be ambiguous |
| Budget category | Transaction | `automobile.gas` | One effective category in MVP, future splits |
| Export mapping | Category and target profile | Automobile:Gas | Profile-specific, explicit |

A payee need not be a merchant (employer, individual, bank, landlord). Do not assign an MCC to every counterparty. MCC at a merchant location or terminal can differ from the brand-level association. A reported MCC is a source fact, not a guarantee of the purchased item or a globally verified merchant identity.

```mermaid
flowchart LR
  S[Source row] --> T[Canonical transaction]
  S --> O[Reported code assertions]
  T --> P[Resolved workspace payee]
  P --> H[Merchant type and external hints]
  O --> E[Classification engine]
  H --> E
  T --> E
  R[Rules and confirmed history] --> E
  E --> D[Budget category decision]
  D --> C[Optional consumption crosswalk]
  D --> X[Export profile mapping]
```

## 4. MCC — merchant classification

Represent codes as strings, preserving leading zeroes; validate four ASCII digits for MCC. Record scheme, release if known, provider/network context and original value. A well-formed code is not necessarily a valid code in a particular release. If no authorized code list is installed, mark membership validation `not_checked`; do not claim validation. Use `unknown_release` only when a list is installed but the code's own release cannot be determined.

Illustrative associations (not a distributable MCC catalog): `5541` service stations, `5542` automated fuel dispensers, `5411` grocery stores. A fuel-dispenser code is stronger evidence of fuel than a general service-station code, but still not proof of product or amount.

| Hypothetical Mobil purchase | Reported MCC | Candidate | Handling |
|---|---|---|---|
| CAD 8.75 | 5541 | Food:Snacks | Conditional user rule may suggest; review if uncertain |
| CAD 8.75 | 5542 | Automobile:Gas | Fuel evidence; review conflicting user rules |
| CAD 75.00 | absent | Automobile:Gas | Merchant hint or explicit rule, not a reported MCC |
| USD 8.75 | absent | Unknown | CAD threshold must not apply |

Payee-level inferred codes must not be copied into a transaction's reported-code field. Preserve conflicting assertions, including differences between sources; expose conflict evidence rather than choosing silently. Permit merchant rules to use reported MCC separately from inferred MCC; default to reported-only for MCC predicates unless the user explicitly opts into inferred data.

## 5. ISO 20022 — bank transaction codes and internal types

A BTC consists of domain, family and subfamily identifiers. Store the tuple, not just the last component. Preserve proprietary bank codes and issuer separately; do not label them ISO codes unless the source explicitly identifies them as such. Validate combinations against a pinned authorized release when available. Preserve an unknown code even when it cannot be mapped.

The existing P0 `transaction_type` enum remains `expense`, `income`, `transfer_candidate`, `refund`, `fee`, `unknown`. A confirmed transfer type is deferred to the existing P1 pairing design. External BTC data is evidence for selecting internal types; mapping is contextual and may depend on direction, account type, bank semantics and pairing. A card payment is a payment mechanism, not necessarily an expense. A credit transfer can be salary, reimbursement, a gift or an internal transfer.

| Activity | Internal handling | Budget treatment |
|---|---|---|
| Card purchase | expense if purchase evidence supports it | Candidate expense category |
| Card balance payment | transfer_candidate | Exclude from automatic expense classification |
| ATM withdrawal, cash deposit, ATM rebate | transfer_candidate | Transfer:Cash; never income or spending automatically (Import Profiles §6) |
| Salary deposit | income if supported | Income:Salary |
| Bank charge | fee | Banking:Fees |
| Refund | refund | Category of the original purchase (§6.2); preserve original sign; later link to purchase |
| Person-to-person payment | transfer_candidate until the user says what it was for | Ask each time (§6.3) |
| Loan repayment | unknown or expense/transfer candidate depending on evidence | Do not infer principal/interest split |

Direction and signed amount are retained independently. A bank description alone cannot establish final transfer pairing or identify individual loan components. A BTC crosswalk MUST support abstention, and MUST NOT force classification of ambiguous movements.

## 6. COICOP and the default budget taxonomy

Use COICOP 2018 as a reference for consumption purpose, not as the application's mandatory category hierarchy. A workspace may rename, move, add or archive categories without changing external standards. COICOP sorts household spending into 13 divisions; non-consumption cash flows, such as transfers, income and loan payments, require separate treatment.

### 6.1 How the starter categories were chosen

Bank categories are often too general, and a list that grows by hand collects overlapping names, such as Gas next to Automobile:Gas. The starter list follows six rules:

1. **Two levels.** A parent answers "which part of life", a child answers "what exactly". Reports can use either level.
2. **One place for each purchase.** If two categories could both be right, merge them or write down the difference.
3. **Purpose, not store.** The same store can sell food, medicine and clothing.
4. **Only categories someone would act on.** Split when it helps a budget decision, not because a standard has a code for it.
5. **Transfers are not spending.** Own accounts, cash, card payments and money between friends are kept apart from income and expenses.
6. **No "Miscellaneous".** Shopping:General is the one deliberate exception, for stores that sell everything. The unsure rest stays in review.

Proposed original starter categories (not a reproduction of a third-party taxonomy). Every `parent.child` key has a parent, such as Food, which is installed first. The COICOP column is a project reading for orientation, not an official mapping.

| Kind | Stable key | Display path | Nearest COICOP 2018 division |
|---|---|---|---|
| expense | food.groceries | Food:Groceries | 01 Food and non-alcoholic beverages |
| expense | food.snacks | Food:Snacks | 01, or 11 if served |
| expense | food.restaurants | Food:Restaurants | 11 Restaurants and accommodation |
| expense | food.fast_food | Food:Fast Food | 11 |
| expense | bills.rent | Bills:Rent | 04 Housing and utilities |
| expense | bills.utilities | Bills:Utilities | 04 |
| expense | bills.internet | Bills:Internet | 08 Information and communication |
| expense | bills.telephone | Bills:Telephone | 08 |
| expense | bills.insurance | Bills:Insurance | 12 Insurance and financial services |
| expense | home.improvement | Home:Improvement | 04 or 05, by item |
| expense | home.furnishings | Home:Furnishings | 05 Household goods |
| expense | home.supplies | Home:Supplies | 05 |
| expense | automobile.gas | Automobile:Gas | 07 Transport |
| expense | automobile.tolls | Automobile:Tolls | 07 |
| expense | automobile.maintenance | Automobile:Maintenance | 07 |
| expense | automobile.loan | Automobile:Loan | Not applicable |
| expense | health.medical | Health:Medical | 06 Health |
| expense | health.pharmacy | Health:Pharmacy | 06 |
| expense | health.fitness | Health:Fitness | 09 Recreation, sport and culture |
| expense | personal.clothing | Personal:Clothing | 03 Clothing and footwear |
| expense | personal.beauty | Personal:Beauty | 13 Personal care and other |
| expense | pets | Pets | 09 |
| expense | entertainment.subscriptions | Entertainment:Subscriptions | 08 or 09, by service |
| expense | entertainment.activities | Entertainment:Activities | 09 |
| expense | hobbies | Hobbies | 09 |
| expense | education | Education | 10 Education |
| expense | travel.lodging | Travel:Lodging | 11 |
| expense | travel.activities | Travel:Activities | 09 |
| expense | gifts.gifts | Gifts:Gifts | By item |
| expense | gifts.donations | Gifts:Donations | Not applicable |
| expense | shopping.general | Shopping:General | Mixed |
| expense | taxes | Taxes | Not applicable |
| expense | banking.fees | Banking:Fees | 12 |
| expense | banking.loan_payments | Banking:Loan Payments | Not applicable |
| income | income.salary | Income:Salary | Not applicable |
| income | income.benefits | Income:Benefits | Not applicable |
| income | income.interest | Income:Interest | Not applicable |
| income | income.other | Income:Other | Not applicable |
| transfer | transfer.own_accounts | Transfer:Own Accounts | Not applicable |
| transfer | transfer.cash | Transfer:Cash | Not applicable |
| transfer | transfer.credit_card | Transfer:Credit Card Payment | Not applicable |
| transfer | transfer.friends | Transfer:Friends | Not applicable |
| neutral | unallocated.cash | Unallocated:Cash (cash spent, purpose unknown) | Unknown |

Existing category kinds (`expense`, `income`, `transfer`, `neutral`) remain unchanged. Unknown/unclassified is a review state, not an expense category required for every workspace. Category labels are editable, keys and UUIDs are stable; colon paths are derived. Do not auto-create categories from a standard, model or incoming file without user approval.

### 6.2 Refunds

A refund goes back to the category of the original purchase, not to income. Returning a 60.00 shirt lowers Personal:Clothing by 60.00, so the budget shows what was really spent. If the original purchase is unknown, suggest the category last used for that payee and leave the row in review.

### 6.3 Money between friends

The bank text for a person-to-person payment names the person but not the reason, and the same friend can repay a purchase one week and lend money the next. The application therefore asks each time and offers these choices:

| What happened | Category | Effect on the budget |
|---|---|---|
| A friend repays something you bought for them | The category of that purchase, like a refund | Spending falls to your own share |
| A friend sends money to help you, or you repay them | Transfer:Friends | None; it is neither income nor spending |
| You send money to help a friend, or they repay you | Transfer:Friends | None |
| You pay a friend for your share of something | The category of what it was for | Counts as spending |
| It was a gift and nobody expects it back | Gifts:Gifts when sent, Income:Other when received | Counts |

The payee is the person. Adding up Transfer:Friends for one person shows who is ahead: money sent minus money received. A view of that balance per person is P1. If a loan becomes a gift, change its category.

P1 mappings can associate `automobile.gas` with the relevant COICOP motor fuel class and `food.snacks` with one or more appropriate food classes. A mixed basket or broad budget category may map to multiple consumption purposes and cannot be automatically allocated by amount. Transfers, salary and loan principal may be explicitly `not_applicable` to COICOP. Do not claim COICOP-compatible totals without a verified mapping and adequate transaction evidence.

## 7. Interoperability and crosswalk semantics

Crosswalks are directional and versioned. Mapping A to B does not imply B to A. Adopt project-defined relationships: `exact`, `source_broader`, `source_narrower`, `related`, `conditional`. The direction is always relative to the source. Multiple alternatives are allowed; distinguish a candidate hint from an approved export mapping. A mapping never automatically splits a monetary amount. Explicit unmapped and not-applicable statuses are separate from an absent mapping.

P0 retains the existing `category_mappings` table for deterministic target application export. P1 general taxonomy crosswalks supplement it rather than replacing it. A many-to-many crosswalk must not introduce an ambiguous export destination: require an explicit profile-specific choice or flag for review. Record source release, target release, rationale, author, conditions, provenance and approval. No unrestricted code in conditions.

Plaid PFC v2 may be supported as an optional external import/export taxonomy after checking rights and compatibility. No Plaid subscription or API call is required. NAICS and ISIC are optional industry hints, not MCC equivalents or spending categories; specify regional edition and avoid assuming a one-to-one crosswalk. Support localization through translated labels and descriptions without translating stable identifiers.

## 8. Proposed logical data model

Extend the existing PostgreSQL model, preserving `merchant_types`, `payees`, `categories`, `payee_categories`, `category_mappings`, `classification_decisions`, `classification_feedback` and public/private pack separation. Do not introduce a competing source of truth for current budget category. The following names are proposed for the next database revision, not executable DDL.

| Entity | Key fields and constraints | Phase |
|---|---|---|
| `taxonomies` | id, scheme_key unique, authority, dimension, jurisdiction | P1 |
| `taxonomy_versions` | id, taxonomy_id, release_key, source_url, rights_status, checksum?, published_at?, installed_at?, status; unique taxonomy/release | P1 |
| `taxonomy_codes` | id, version_id, code, parent_id?, label, status, effective dates?; unique version/code; same-version parent; no cycles | P1, populated only from permitted data |
| `classification_sources` | id, source_kind, publisher?, source_ref?, version?, rights_status, attribution? | P1 |
| `transaction_code_assertions` | workspace_id, transaction_id, taxonomy_id, version_id?, code_id?, raw_code, raw_components?, source_id, assertion_kind, validation_status, observed_at, supersedes_id? | P1 |
| `payee_code_assertions` | workspace_id, payee_id, taxonomy_id, version_id?, code_id?, raw_code, jurisdiction?, source_id, assertion_kind, validation_status, observed_at, supersedes_id? | P1 |
| `taxonomy_mappings` | id, source_code_id, target_code_id, relation, conditions?, source_id, approval, mapping_set_version | P1 public crosswalk |
| `category_reference_mappings` | workspace_id, category_id, target_code_id, relation, conditions?, approval, source_id, revision | P1 private crosswalk |
| `category_templates` and versions | project/community pack manifest and declarative category rows with stable template keys | P0 a versioned file in the repository, no tables; P1 managed packs |

Public merchant code associations may be part of existing versioned public merchant packs in P1; no private payee records enter the public registry. A code assertion references a known scheme even when the release is unknown; if code_id exists it MUST belong to the selected scheme and version. Preserve raw BTC components separately or as validated structured JSONB; a release-specific canonical tuple key can be used for lookup. A code may be deprecated yet remain valid historical evidence. Avoid mutable global labels in historical explanations; preserve versioned evidence and display snapshots where necessary.

```mermaid
erDiagram
 TAXONOMY ||--o{ TAXONOMY_VERSION : releases
 TAXONOMY_VERSION ||--o{ TAXONOMY_CODE : contains
 TAXONOMY_CODE o|--o{ TAXONOMY_CODE : parent
 TRANSACTION ||--o{ TRANSACTION_CODE_ASSERTION : has
 PAYEE ||--o{ PAYEE_CODE_ASSERTION : has
 CLASSIFICATION_SOURCE ||--o{ TRANSACTION_CODE_ASSERTION : provenance
 CLASSIFICATION_SOURCE ||--o{ PAYEE_CODE_ASSERTION : provenance
 TAXONOMY_CODE o|--o{ TRANSACTION_CODE_ASSERTION : resolved_code
 TAXONOMY_CODE o|--o{ PAYEE_CODE_ASSERTION : resolved_code
 CATEGORY ||--o{ CATEGORY_REFERENCE_MAPPING : maps
 TAXONOMY_CODE ||--o{ CATEGORY_REFERENCE_MAPPING : target
 TAXONOMY_CODE ||--o{ TAXONOMY_MAPPING : source
 TAXONOMY_CODE ||--o{ TAXONOMY_MAPPING : target
```

Workspace-owned entities require composite workspace-scoped foreign keys and authorization consistent with Database Design §3. Private source records must be workspace-scoped; public reference provenance can be globally readable, but never embed private source references in public records. Prevent cross-workspace references and validate source scope. Index assertions by workspace, subject, scheme and code; index reference lookups by version/code. Append corrections with supersession; preserve history subject to retention/deletion requirements. No full-text search or vector indexing required in P0.

## 9. Provenance and confidence

Separate assertion origin, observation/verification and code validation; they are different concepts. Suggested controlled values:

| Field | Values / interpretation |
|---|---|
| `assertion_kind` | `reported`, `inferred`, `user_asserted`, `community_asserted` |
| `source_kind` | `bank`, `user`, `community_pack`, `reference_dataset`, `rule`, `history`, `fuzzy`, `ml`, `llm` |
| `validation_status` | `valid`, `invalid`, `not_checked`, `unknown_release` |
| verification | Optional reviewer, timestamp and verification basis; user confirmation does not make an inference bank-reported |
| score | Optional typed score, method/version; not automatically a calibrated probability |

A transaction's imported evidence is immutable except audited source correction or deletion under policy. User confirmation of a budget category does not confirm a merchant code. Community approval validates the contribution process, not every transaction at that merchant. A syntactically valid code can be semantically wrong. Keep independent payee resolution and classification confidence, and do not promote AI predictions to training labels.

## 10. Import and API contracts

CSV is the sole P0 input format; external-code mappings belong to the versioned institution profile, not the CSV parser. Canonical evidence remains format-independent. Preserve raw reported values and provenance even when validation is unavailable. Private assertions, embeddings and mappings follow workspace authorization and deletion controls; only licensed, reviewed public reference material may ship.


Extend import profiles with optional mappings for MCC, BTC components, proprietary transaction code and issuer. Source scheme must be declared; never infer it from a four-digit field alone. Keep unknown/invalid optional codes as warnings and retain source rows; do not reject otherwise valid financial records solely because a reference dataset is missing. If a mapping is malformed, preview reports the issue. Existing duplicate fingerprints and canonical amount/date fields remain unchanged.

Illustrative additive transaction response fragment (synthetic data; no actual identifiers):

```json
{
  "transaction_type": "expense",
  "amount": "-8.75",
  "currency_code": "CAD",
  "external_code_assertions": [
    {
      "scheme": "MCC",
      "release": null,
      "raw_code": "5541",
      "assertion_kind": "reported",
      "source_kind": "bank",
      "validation_status": "not_checked"
    }
  ]
}
```

P1: extend existing `W/transactions/{id}` detail and import preview rows with optional evidence, using `W = /api/v1/workspaces/{workspace_id}`. Proposed read-only `GET /api/v1/reference/taxonomies` and `GET /api/v1/reference/taxonomies/{id}/versions` expose installed public metadata; code-list browsing may be deferred until a dataset exists. Also P1: workspace-scoped payee assertions and category reference mappings, with authenticated writes, audit, ETag/If-Match and RFC 9457 errors consistent with API Specification. Imported assertions are not writable via generic metadata PATCH. API additions require updated OpenAPI and contract tests; exact field names remain subject to review. No external codes or private provenance in operational logs.

## 11. Classification engine integration

P0 stage sequence remains: normalize → type/counterparty resolution → explicit rules → remembered payee defaults → merchant hints → acceptance/review. Protect confirmed locks before category mutation. In P1, add optional standards evidence to `ClassificationContext`; no new mandatory stage. P1 also uses confirmed history and fuzzy merchant matching; P2 optionally uses ML, embeddings and LLM. Existing account scope and numeric priority rules remain authoritative; equally ranked conflicting actions go to review. Reported MCC/BTC informs suggestions but does not override an explicit user rule or lock. Transfer safety remains a guardrail: unresolved transfers cannot automatically be treated as expenses.

P1 optional rule predicate fields: `reported_mcc`, `reported_btc` (structured tuple or canonical key). Missing or invalid/unresolved required evidence does not match; raw-code predicates without catalog validation remain deferred pending ADR-013. Only reported, catalog-validated, unambiguous codes may positively match reported-code predicates. Explicitly distinguish missing-value handling from boolean negation. Example rule below assumes the schema extension for a validated reported MCC has been approved:

```json
{
  "conditions": {
    "all": [
      {"field":"transaction_type","op":"eq","value":"expense"},
      {"field":"merchant_type","op":"eq","value":"gas_station"},
      {"field":"currency","op":"eq","value":"CAD"},
      {"field":"expense_amount","op":"lt","value":"15.00"},
      {"field":"reported_mcc","op":"eq","value":"5541"}
    ]
  },
  "action":{"category_id":"<workspace category UUID>","mode":"suggest"}
}
```

The existing amount-only gas-station rule remains possible when MCC is absent. It is an opt-in heuristic, not a universal rule. Record assertion IDs, mapping versions and rule version in decision evidence. A taxonomy update must not silently change historical decisions or user locks. Dry runs may show impact; applying changes requires the normal acceptance policy and concurrency controls.

### 11.1 Category gap detection (P1/P2)

Group repeated unresolved or corrected transactions by confirmed merchant, financial activity and candidate purpose. Recommend a new category only when existing categories appear inadequate; compare against reference mappings and existing names. Show sample counts, explanations, candidate parent and possible mappings. A user may map to an existing category, create a category, defer or reject. No automatic changes. P2 AI may rank candidates, but candidate filtering must retain an unknown/abstain option and allow fallback to the full permitted taxonomy to avoid false exclusions.

## 12. Reference data lifecycle and open-source governance

Each distributable dataset requires explicit license/permission assessment separate from the proposed Apache-2.0 code license. Public accessibility does not imply redistribution rights. Do not bundle ISO publications, payment-network tables, Plaid tables or other third-party catalogs until permission, attribution and derivative-work conditions are verified. This document does not establish such rights. Use original starter categories and synthetic fixtures. If permitted, support user-provided reference files locally without publishing them; never bypass access restrictions.

A dataset manifest should include scheme, authority, release, jurisdiction, source URL, retrieval date, checksum, format/schema version, license expression or `LicenseRef` with terms, attribution and provenance. Record approval before redistribution. Keep code-list releases immutable; stage imports, validate code uniqueness, parent integrity, valid BTC combinations and mapping targets; preview additions/deprecations/changes; activate explicitly; retain historical releases while referenced. Rollback changes the active pointer, not past decisions. Never auto-download or upload private data. Reject malformed, oversized or executable packs; use existing declarative pack trust model. Review licensing and source provenance on community pull requests; separate public merchant facts from private aliases and personal transactions, corrections, embeddings and amounts. Publish no real user transaction fixtures.

## 13. Acceptance and evaluation

| ID | Phase | Acceptance test |
|---|---|---|
| TAX-01 | P0 | CSV without MCC/BTC imports and classifies using existing rules; no network/model required. |
| TAX-02 | P1 | Preserve reported MCC as string; missing catalog produces unverified status, not invented validity. |
| TAX-03 | P1 | Invalid optional code retained with warning; canonical amount and row lineage unchanged. |
| TAX-04 | P1 | Preserve complete BTC tuple and proprietary code separately; ambiguous credit transfer does not become spending. |
| TAX-05 | P0 | CAD 8.75 matches configured CAD threshold; CAD 15.00 and USD 8.75 do not. P1: MCC absent does not match reported-MCC predicate. |
| TAX-06 | P0 | User lock and prior decision survive new evidence; dry-run does not mutate effective category. |
| TAX-07 | P0 | Category rename preserves key/ID and decision references; workspace B cannot read workspace A categories (P1: or assertions). |
| TAX-08 | P0 | Starter template installs valid category hierarchy and works without third-party datasets. |
| TAX-09 | P1 | Merchant inferred MCC is distinguishable from reported transaction MCC; conflicting sources visible. |
| TAX-10 | P1 | One-to-many mapping remains ambiguous; no automatic export selection or amount split. |
| TAX-11 | P1 | New release deprecates code without invalidating historical references; rollback preserves history. |
| TAX-12 | P1 | Missing category suggestion requires explicit user approval; unlicensed dataset blocked from distribution. |
| TAX-13 | P2 | Compare classification with and without external code evidence on identical held-out confirmed data. |

Evaluation must report coverage of reported codes separately from accuracy, including accuracy by code availability, currency and merchant ambiguity; measure precision of automatic acceptance, review rate, false transfer/expense classifications and candidate recall. Compare rules-only baseline against standards-enriched stages and optional AI; use chronological and merchant-held-out splits as appropriate, prevent leakage from corrections and future reference updates, report sample size and uncertainty. Do not assume codes improve accuracy without measurement. Use synthetic or appropriately authorized private data; publish only non-identifying aggregate results or synthetic benchmarks.

## 14. Impact on existing documents and traceability

| Existing document | Proposed change before implementation |
|---|---|
| Requirements §§4–6 | Extend FR-002 optional code mappings, FR-006 financial activity, FR-008 merchant hints, FR-009 taxonomy template/mapping, FR-010 optional predicates, FR-014 provenance; add taxonomy versioning and rights acceptance requirements. FR-020/023/024–026 cover future recommendations/packs/AI. |
| Technology and Engineering Standards §6 | Add MCC, BTC, COICOP reference use and vendor/industry taxonomy distinctions; require source-specific licenses and pinned reference releases. |
| System Architecture §§5–8, 13 | Add a reference data module within modular monolith, optional code evidence on context, public/private zones and versioned pack ingestion; no new infrastructure. |
| Database Design §§5–9, 12–13 | Add optional import mapping fields and assertion/reference tables; retain internal types and effective category pointer; introduce versioned crosswalks P1. |
| API Specification §§5–9, 13–14 | Add optional evidence and public metadata read contracts; later private mapping/association endpoints; update schema and tests. |

Proposed ADR-012: multi-dimensional classification and standards adoption. Proposed ADR-013: reference data licensing, release pinning and crosswalk semantics (coordinate with existing ADR-009 community trust). The five companion v0.6 drafts incorporate these targeted amendments. FR-029–032 now identify taxonomy infrastructure, starter templates and rights, P1 crosswalks, and P2 industry enrichment. Existing FR-002/006/008/009/010/014 are extended without renumbering. Do not implement competing schemas.

## 15. Delivery sequence and open decisions

P0: establish independent dimensions, the original starter template, internal BTC-inspired types and test cases. Ship no code lists. P1: scheme/release metadata, optional reported code ingestion and provenance, lawful reference data ingestion, merchant associations, COICOP crosswalks, optional Plaid mapping, community governance and recommendation review. P2: industry classification and evaluated AI-assisted mapping. Add complexity only when evidence and user needs justify it.

Open decisions: authoritative MCC dataset and license; exact ISO 20022 release and allowed redistribution; COICOP dataset terms and verified detailed mappings; Plaid terms; jurisdiction/edition for NAICS/ISIC; whether raw MCC predicates without catalog validation are ever exposed; final default category template; exact database constraints and API fields; taxonomy update retention and migration behavior. No datasets downloaded, no crosswalk validated at detailed code level, no implementation or compliance audit performed. Illustrative code examples are not authoritative catalogs.

Next: begin M0 in the [Roadmap](Transaction_Classification_Development_Roadmap.md). See [Open Decisions](Open_Decisions.md) for remaining contract and implementation gates.

## 16. Primary references

- ISO 18245:2023, official description: <https://www.iso.org/standard/79450.html>
- ISO 20022 external code sets and BTC combinations: <https://www.iso20022.org/catalogue/additional-content-messages/external-code-sets>
- UN Statistics Division, COICOP 2018: <https://unstats.un.org/unsd/econstats/classifications/coicop>
- Plaid PFC migration/version documentation: <https://plaid.com/docs/transactions/pfc-migration/>
- US Census NAICS reference: <https://www.census.gov/naics/>
- Statistics Canada NAICS 2022 reference: <https://www.statcan.gc.ca/en/subjects/standard/naics/2022/v1/introduction>
- UN classifications registry (ISIC and other classifications): <https://unstats.un.org/unsd/econstats/classifications/classifications>

The ISO, ISO 20022, UN COICOP and Plaid reference descriptions were checked for this draft. Full normative texts, code datasets and redistribution terms were not reviewed; the remaining links are pointers for future validation. Project-specific design decisions are proposals, not requirements imposed by those authorities.
