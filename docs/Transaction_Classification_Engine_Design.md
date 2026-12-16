# Financial Transaction Classification Engine — Classification Engine Design

**Version:** 0.6 (initial engine design, aligned with documentation baseline v0.6)  
**Status:** Draft for review · 2026-12-15  
**Scope:** P0 deterministic engine; P1 adaptive learning; P2 evaluated optional AI.

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and governing decisions

This document specifies the core engine that converts normalized financial transactions into explainable, reviewable budget category decisions. It complements the six v0.6 documents in this directory; it does not replace their API or database contracts. The engine must remain useful offline without AI or external reference datasets. Use the simplest method that meets measured accuracy and coverage goals.

- Separate counterparty identity, financial activity, transaction type, external codes and budget category. A payee may not be a merchant, and a merchant may have several categories.
- Preserve original amounts, dates, descriptions and source lineage. Classification must not mutate financial facts.
- Protect manual locks, unresolved transfers and workspace boundaries before automatic classification.
- Explicit rules outrank learned behavior; unresolved equal-rank conflicts require review.
- Unknown and abstention are valid results. Never invent an MCC, category, purchase item or transaction split.
- Every decision is reproducible as far as retained evidence permits, attributable to a versioned method and understandable without model internals.

## 2. Architecture and delivery scope

```mermaid
flowchart TD
    A[Canonical transaction and revision] --> B{Manual lock?}
    B -->|Yes| Z[Preserve decision]
    B -->|No| C[Normalize and resolve type and payee]
    T[Optional reported MCC / BTC P1] --> C
    C --> D[Build permitted category context]
    D --> E[Explicit rules P0]
    E -->|Conflict| Q[Review]
    E -->|Match| P[Acceptance policy]
    E -->|No match| PD[Remembered payee default P0]
    PD -->|Enabled default| P
    PD -->|None| H[Confirmed history P1]
    H -->|Usable candidate| P
    H -->|Abstain or disabled| I[Merchant hints P0]
    I -->|Usable candidate| P
    I -->|Abstain| BC[Mapped bank category P0]
    BC -->|Mapped| P
    BC -->|None| J[Optional ML P2]
    J -->|Abstain or disabled| K[Optional vector retrieval and LLM P2]
    J -->|Candidate| P
    K --> P
    P -->|Accepted| S[Persist decision atomically]
    P -->|Suggest or abstain| Q
    Q --> F[User review and feedback]
    F -->|Always for this payee| PD
    F --> H
```

Fuzzy merchant matching (P1) belongs in entity resolution, not category selection. The optional stages are disabled by default and skipped if unavailable. A selected suggestion is terminal for that run; later stages cannot silently replace it. Weak nonselected candidates may be retained as bounded evidence for review or downstream inference. The orchestrator owns ordering and writes; stages are pure with respect to application state, though read-only provider calls are allowed through ports.

| Stage | Phase | Primary implementation |
|---|---|---|
| Description normalization/type identification | P0 | Python adapter functions, deterministic mappings |
| Payee resolution | P0/P1 | Exact aliases; pg_trgm later |
| Explicit rules | P0 | Validated JSON predicate evaluator |
| Remembered payee defaults | P0 | PostgreSQL relational lookup |
| Merchant category hints | P0 | PostgreSQL relational lookups |
| Acceptance and feedback | P0 | Application services, SQLAlchemy transactions |
| Historical statistics and recommendations | P1 | SQL aggregates, Python statistics |
| Supervised classification | P2 | scikit-learn |
| Embedding retrieval | P2 | Provider port, pgvector |
| Local LLM reasoning | P2 | Ollama provider, Pydantic validation |

No new services, message broker, dedicated vector database or cloud AI provider are required.

## 3. Engine contracts and module boundaries

The engine consumes canonical transactions and evidence only, never CSV rows or target export formats. CSV-first applies at the adapter boundary. Preserve effective confirmed locks and use effective user-confirmed labels only; unlock removes eligibility, undo restores eligibility only if prior effective state was confirmed. Model providers receive minimum authorized data and have no tools, database access or default external network transmission.


Suggested layout under the existing backend package: `domain/classification/` for immutable contexts, outcomes, predicate AST and policy; `application/classification/` for orchestration, run snapshots and review; `adapters/` for PostgreSQL repositories, lexical search and model providers. Keep FastAPI DTOs and SQLAlchemy models outside domain logic. Existing architecture owns imports, reference data, jobs and exports.

```python
from typing import Protocol

class ClassifierStage(Protocol):
    def evaluate(self, context: ClassificationContext) -> StageResult: ...
```

Conceptual types (not executable implementation):

| Context field | Meaning |
|---|---|
| workspace_id, transaction_id, input_revision | Authorization and concurrency identity |
| raw_text, normalized_text, normalization_version | Original and derived descriptions |
| account_id, account_type, institution_id, country | Relevant account context, not inferred from currency |
| amount, currency_code, transaction_date, transaction_type | Decimal financial facts and independent activity type |
| payee_resolution | Resolved ID or bounded candidate list with evidence and method |
| external_code_assertions | Source, raw value, release, validation status, assertion ID |
| permitted_categories | Active compatible IDs and labels, plus abstain |
| rule_versions, policy_version | Immutable selected configuration |
| history, merchant_hints | Optional workspace-authorized evidence and versions |

`StageResult`: outcome `candidate`, `abstain`, `conflict` or `error`; optional category ID; method and version; reason code and plain-language explanation; evidence references; optional score and score_kind; proposed action mode. An orchestration result distinguishes a terminal suggestion from weak evidence. Internal outcome names are not persisted decision outcome names. Exceptions become bounded typed errors; no sensitive descriptions in operational logs.

Payee resolution uses its own result with identity, alternatives, method and score. A stage must not write decisions, activate rules, change categories or call arbitrary tools. Inject repository/provider interfaces; fake providers are sufficient for unit tests. The orchestrator checks allowed categories again at commit time.

## 4. Normalization and financial activity (P0)

Normalization is deterministic and versioned. Run it during import to provide preview, then consume the stored normalized text in classification. A deliberate re-normalization creates a new revision, not a silent update.

1. Preserve the source text byte-for-byte or in the existing source-row representation; parse encoding through the selected profile.
2. Apply Unicode normalization (NFKC, on derived matching text only), casefold, trim and collapse whitespace.
3. Strip known bank-specific transaction prefixes using anchored profile rules. Split fixed-width merchant, city and region fields before collapsing spaces, and remove changing references such as order numbers, masked numbers and exchange-rate text, where the profile defines them. Extract transaction mechanism and useful branch/terminal/reference tokens into separate metadata when the format supports it.
4. Normalize punctuation conservatively. Do not remove all digits or blindly strip words; `7-Eleven` and `Studio 54` are meaningful names.
5. Return a matching key, display suggestion, extracted metadata and normalization version. Do not treat a normalization key as a unique merchant identity.

Synthetic examples:

| Raw description | Matching text | Extracted evidence |
|---|---|---|
| POS MERCHANDISE MOBIL@ - 4133 | mobil | profile-recognized branch token 4133 |
| POS PURCHASE DISNEY PLUS | disney plus | purchase prefix |
| POS PURCHASE AMZN Mktp CA | amzn mktp ca | purchase prefix; region not proven |
| EFT DEBIT EXAMPLE PROPERTY MGMT | example property mgmt | EFT debit; purpose unknown |
| CREDIT CARD PAYMENT | credit card payment | possible account movement |

Do not learn global stripping rules from one merchant. Preserve distinct marketplace/subscription descriptors.

### 4.1 Identifying transaction type (P0)

Rules depend on the type, so it must be decided the same way every time. After payee resolution, use the first step that applies and store which one it was in `transaction_type_method`:

| Order | Method | Source |
|---|---|---|
| 1 | `user` | The user set the type on this transaction |
| 2 | `payee_default` | An enabled remembered default for this payee, direction and account (§8.1) |
| 3 | `profile_pattern` | The first matching pattern in the import profile version, on the original description or the bank's category |
| 4 | `fallback` | The profile's setting for money out and money in, shown to the user as an assumption |

Profile patterns are an ordered, anchored list that the user can edit. The checked Simplii and USAA lists are in [Import Profiles](Transaction_Classification_Import_Profiles.md). Starting examples for a new bank:

| Text | Type |
|---|---|
| Credit card payment, payment received | `transfer_candidate` |
| Transfer between own accounts; cash withdrawal or deposit | `transfer_candidate` |
| Service charge, overdraft fee, interest charged | `fee` |
| Refund, return, reversal | `refund` |
| Person-to-person e-transfer | `transfer_candidate`, then ask what it was for ([Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6.3) |

Fallback when nothing else matched. A profile can override the default:

| Profile | Money out (negative) | Money in (positive) |
|---|---|---|
| Default for a new bank | `expense` (assumed) | `unknown` |
| Simplii (owner decision) | `expense` (assumed) | `income` (assumed) |
| USAA | `expense` (assumed) | `unknown`, usually a merchant refund |

A zero amount is always `unknown`. An assumed expense takes part in rules like any other expense; without this, most card purchases would be unknown and no expense rule would ever match. Report how many rows each method decided, so that a weak pattern list is visible after the first import.

Rules, hints and bank categories may only use these category kinds. A person may choose any category, and a remembered default may repeat that choice even when the kind does not match, for example a payment service filed under credit card payments; for an `unknown` transaction the UI also asks for the type and suggests one from the category.

| Type | Allowed category kinds |
|---|---|
| `expense` | expense, neutral |
| `fee` | expense |
| `refund` | expense, so the money returns to the category it came from |
| `income` | income |
| `transfer_candidate` | transfer, neutral |
| `unknown` | none automatically |

A transfer candidate therefore can never become an expense automatically, but a remembered default may file a monthly card payment, or transfers between the user's own accounts, under a transfer category. Refunds keep their source sign and go to the category of the original purchase. When that purchase is unknown, suggest the payee's last used category and send the row to review. P0 pairs same-currency transfers between own accounts by text, amount, sign and date ([MMEX Integration](Transaction_Classification_MMEX_Integration.md) §5). P1 pairs refunds and other transfers as candidates, never solely on matching amounts. Loan principal/interest is not inferable from statement text. P1 reported bank codes become an additional source between steps 2 and 3.

## 5. Merchant entity resolution

### 5.1 Exact matching (P0)

Search active workspace aliases by normalized key, considering institution and country applicability, followed by applicable canonical-name matches and public knowledge when installed. Proposed ranking: explicit scoped alias > workspace general alias > workspace canonical name > approved public match. Each alias matches either the whole key (`exact`) or its start (`prefix`). Prefix aliases handle names the bank cuts short and references that change every month. Within the same scope an exact match beats a prefix, and a longer prefix beats a shorter one. Require at least five characters for a prefix and preview what else it would match before saving. An ambiguous top-ranked match yields unresolved identity, not an arbitrary first row. Private aliases override public candidates only within their scope. Never merge payees automatically; manual assignment and alias creation are separate operations.

The same merchant is written differently by each bank, so one payee normally has one alias per institution. If no identity resolves, keep a display suggestion (the bank's cleaned payee name if supplied) and reviewable unresolved payee; do not create a global merchant entry automatically. Rules that explicitly inspect raw text can still work without a resolved identity. Category selection cannot rely on merchant attributes of an unresolved candidate as if confirmed.

If no alias matches, a profile pattern may name the payee, for example Cash for every ATM row ([Import Profiles](Transaction_Classification_Import_Profiles.md) §6). The user's own aliases always win.

### 5.2 Lexical matching (P1)

Use PostgreSQL `pg_trgm` similarity against normalized aliases, restricted to workspace or approved public data and relevant geography. Retrieve top K distinct payees (proposed K=5), collapse multiple aliases per payee by strongest evidence, and compare best score with runner-up. Short names, near-identical franchises, personal transfers and generic descriptors need extra caution. Proposed experimental starting thresholds: similarity >=0.85 and margin >=0.10 for strong *suggestions*, not validated probabilities or auto-merge criteria. Tune on confirmed aliases including hard negatives and unseen merchants. Record candidate IDs, similarity, margin, matching alias and algorithm version. Review confirmations may create a private alias with explicit approval.

## 6. Standards-based enrichment (P1)

Nothing in this section is built in P0. No code list ships with P0, so code predicates could never match. Follow Taxonomy Design v0.6. MCC strings retain leading zeros; syntax is four ASCII digits. A reported MCC belongs to the transaction; an inferred payee MCC is a distinct assertion, not bank evidence. BTC is a declared domain/family/subfamily tuple; proprietary codes retain issuer. Validation against a pinned authorized catalog is separate from syntax and semantic truth. Absent datasets do not block import or ordinary rules. No catalog redistribution until rights are verified.

Use code evidence as optional context rather than mandatory classifier stage. `reported_mcc` and `reported_btc` predicates require reported, validated evidence; missing, invalid, unresolved or conflicting assertions do not positively match. Do not expose raw-code predicates until ADR approval; retain raw values and warnings. Reference updates do not recategorize historical decisions. Record source assertion IDs, releases and crosswalk versions used. COICOP/Plaid mappings (P1) and NAICS/ISIC (P2) inform candidates, not effective category authority. Mapping ambiguity, unmapped and not-applicable are distinct states.

## 7. Declarative rules (P0)

Rules use immutable versioned JSON trees, stable category IDs, enabled flag, optional account scope and integer priority. API version and exact storage follow existing API/DB designs. Validate on creation, preview and activation. Reject unsupported fields/operators, incompatible category kinds, archived targets, cross-workspace IDs and dangerous patterns. No `eval`, scripts or network execution. Proposed limits from API: nesting 8, leaves 100, regex length 256; use a bounded/linear-time regex implementation or strict timeout with complexity limits. Validate engine availability before enabling regex rules.

| Field | Type / examples of operators |
|---|---|
| payee, merchant_type, account | Stable ID/key; eq |
| raw_text, normalized_text | String; eq, contains, regex |
| transaction_type, currency | Enum/code; eq |
| amount, expense_amount | Decimal strings; eq, lt/lte/gt/gte/range |
| date | ISO date; eq, comparisons, range |
| reported_mcc, reported_btc (P1) | Validated reported code or tuple; eq |

`amount` is signed; `expense_amount` is positive magnitude only for expense type, null otherwise. Parse Decimal without float conversions. Range bounds must state inclusivity; proposed default inclusive on both ends. No implicit currency conversion. `all` and `any` require nonempty child lists; missing values are not false evidence of a negative predicate. Proposed internal three-valued logic TRUE/FALSE/UNKNOWN: AND is false if any false, unknown if no false and at least one unknown; OR is true if any true, unknown if no true and at least one unknown. Only TRUE matches. No NOT operator in P0. Conflicting required code evidence is surfaced for review. A rule that does not depend on missing evidence may still match.

### 7.1 Example: small gas station purchases

```json
{
  "name": "Small gas station purchase (CAD)",
  "enabled": true,
  "priority": 100,
  "account_id": null,
  "conditions": {"all": [
    {"field":"merchant_type","op":"eq","value":"gas_station"},
    {"field":"transaction_type","op":"eq","value":"expense"},
    {"field":"currency","op":"eq","value":"CAD"},
    {"field":"expense_amount","op":"lt","value":"15.00"}
  ]},
  "action": {"mode":"suggest","category_id":"<workspace category UUID>"}
}
```

Opt-in heuristic, not shipped as an enabled universal default. A category template key such as `food.snacks` resolves to an active workspace ID before activation. The example requires the category to exist. Exactly CAD 15.00, USD 8.75, a refund or unknown currency does not match. With P1 codes, a validated reported MCC 5542 may suggest fuel instead, but cannot override an explicit rule; show contradictory evidence and send uncertain suggestions to review. A separate, explicitly higher-ranked reported-code rule can be configured if desired. A statement cannot determine whether snacks or fuel were purchased.

### 7.2 Precedence and conflict algorithm

1. Check lock and eligibility; protect financial activity safety.
2. Evaluate applicable enabled versions, capturing matched/unknown predicates and bounded evidence.
3. Rank by account-specific scope before workspace-wide scope, then descending numeric priority (pending ADR, aligned with API/DB proposal).
4. Consider all TRUE matches at the top rank. Identical category and action consolidate evidence; differing category or mode yields conflict, with no automatic fallback to lower-ranked rule.
5. If one outcome remains, route it to acceptance policy. A matched suggest rule stops the pipeline; learned stages cannot upgrade it to auto-accept.
6. If no rule matches, apply an enabled remembered payee default, then confirmed history (if enabled), then merchant hints, then the mapped bank category. Unknown predicates are recorded for explanation but are not matches.

Rule dry runs capture candidate and active snapshots without activating proposed rules or updating transactions. Rule suggestions from AI are drafts that must pass the same validator and user approval.

## 8. Merchant hints and candidate filtering (P0)

Resolve many-to-many payee-category associations against active workspace categories. A single explicit merchant default is a suggestion, not automatic acceptance in P0. Multiple plausible categories are shown with reasons; never select arbitrarily by ID or name. Merchant type and standards evidence may narrow candidates, but no source proves what was purchased. For broad merchants (Amazon, Walmart, Costco), abstain without contextual evidence. Candidate filtering uses transaction type and category kind as hard compatibility constraints, merchant/type/history as soft rankings. A missing category or absent mapping must not force an incorrect nearest match. Allow users to browse all compatible categories; optional AI gets an abstain choice and a broader permitted fallback if candidate pruning misses the correct choice.

### 8.1 Remembered payee defaults (P0)

A correction offers two choices: "just this one" (the default) and "always for this payee". The second stores a payee default:

- **Scope:** payee, direction (money out or money in) and optionally one account. An account-specific default beats a general one.
- **Content:** transaction type and category. Remembering both means a salary deposit or a monthly card payment stops needing review.
- **Recognition:** before saving, show the payee and the text that identifies it, for example `mobil`. If the payee is new or unresolved, create the payee and alias in the same step. Otherwise next month's transaction would not be recognized.
- **Effect:** later matching transactions are accepted automatically with method `payee_default` and the reason "You chose Automobile:Gas for Mobil on 15 December". They are not locked and are not confirmed labels for learning.
- **Precedence:** explicit rules win. If Mobil defaults to Automobile:Gas and a rule suggests Food:Snacks below CAD 15, a CAD 8.75 purchase gets the snack suggestion and a CAD 60 purchase gets Gas.
- **Existing transactions:** offer to apply the default to other unreviewed transactions of the payee through a normal classification run. Confirmed decisions never change.
- **Changing it:** the payee page lists its defaults, which can be edited or turned off. A later "always" choice replaces the earlier one.

For merchants that sell many kinds of things, such as Amazon or Costco, the UI should keep "just this one" selected and say that a single category may not fit.

**Payments to and from people** are never learned automatically, not even from a consistent history, because the same friend can repay a purchase once and lend money the next time. A payee marked as a person goes to review with the choices in [Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6.3. Choosing "repays something I bought" sets the type to `refund` and asks for the category of that purchase. The user can turn the question off for one person, for example for a monthly shared bill.

**From existing history (FR-038):** defaults can also be proposed from transactions the user already categorized in Money Manager Ex. Propose one only when the payee has at least two matched transactions in that direction and all have the same category. In a test on a real history this threshold gave 96% correct automatic categories once overlapping category names were merged. The user approves them in bulk. See [MMEX Integration](Transaction_Classification_MMEX_Integration.md) §7.

### 8.2 Bank categories (P0)

Some banks supply a category with each row. The user can map each bank category to one of their own, per institution. A mapped category is then suggested for review when nothing stronger applies. It is never accepted automatically, because bank categories are sometimes wrong. Bulk confirm in the review queue makes a first import quick: filter by bank category, check the list, confirm. Unmapped categories are shown as information only.

## 9. Decision policy and review state (P0)

Separate score from acceptance policy. Exact identity matching, rule match, historical frequency, model probability and cosine similarity have different meanings. Store typed score/method/version if present; don't fabricate a percentage for rules or compare raw scores across stages. User-defined rules are instructions, not statistically learned probabilities.

| Condition | Persisted outcome / action |
|---|---|
| Manual lock | Preserve; run item skipped_locked |
| Equal-rank divergent rules | conflict, category null, review |
| Eligible explicit auto_accept rule | auto_accepted; unlocked |
| Enabled remembered payee default | auto_accepted with method payee_default; unlocked |
| Explicit suggest, merchant hint or mapped bank category | suggested; review |
| No usable candidate or provider failure | unknown; review, record reason |
| Manual confirm/correct | confirmed; locked |
| Manual unknown | unknown; locked by default |
| Undo | undone event with explicit restored category, lock and effective state |

In P0 only explicit eligible rules and remembered payee defaults auto-accept; both are direct user instructions. Future learned auto-accept remains off until evaluation and explicit policy enablement; LLM self-reported confidence never qualifies by itself. Transfer guardrail, category compatibility, evidence conflict and revision checks cannot be bypassed by model output.

Proposed review-state derivation (API v0.6 open item): no current decision -> `unclassified`; explicit unknown with lock -> `unknown_locked`; effective confirmed or auto-accepted category -> `resolved`; suggestion, conflict, unlocked unknown or invalidated category -> `needs_review`. Undo uses restored effective state rather than its event name. Unlock retains the category but removes confirmed learning eligibility; proposed effective state becomes suggestion/needs_review until reconfirmed. API and DB v0.6 adopt this proposed baseline; persisted decision events remain append-only during ordinary operations, subject to authorized privacy purge. Generic PATCH cannot modify category or lock.

## 10. Orchestration, snapshots and persistence

At submission, authorize workspace and selection, freeze selected transaction IDs/input revisions, rule versions, policy version and enabled-stage config. Pin reference release, category eligibility snapshot and method/model versions used. P1 history should use a reproducible cutoff or immutable aggregate version; do not silently mix newly corrected labels into a running benchmark. Store sufficient evidence for replay; provider outputs may not reproduce bit-for-bit and should be treated as recorded observations.

```text
for each run item:
    read authorized context at captured revision
    if stale or locked: record skip; continue
    resolve context and evaluate ordered stages
    apply acceptance policy
    if dry_run: save proposed result only; continue
    begin database transaction
        verify revision, lock, active compatible category and workspace
        if stale or ineligible: mark item stale/skipped; commit; continue
        append classification decision (with prior decision pointer)
        update effective pointer, revision and lock flag
        mark run item completed with decision ID
    commit
```

Use existing PostgreSQL durable jobs and unique run/transaction item. Atomic decision+item commit prevents duplicate effects after retry; P0 has a single in-application worker, so the revision and lock checks above are sufficient; add lease and fencing checks before a second worker exists (ADR-003). Rerun an interrupted job rather than retrying silently; invalid rules or output are not infinitely retried. Avoid holding database locks while invoking models. Cancel at item boundaries; committed items remain committed and counts are reported. Dry run never mutates effective decision, active rules, payee aliases or feedback. The same item can be rerun only via explicit policy or new run; record stale separately from error.

Decision evidence includes normalization version, input revision, relevant feature values or authorized references, payee method, winning/conflicting rule version IDs, external assertion IDs, allowed candidate IDs, reason, typed score, model and policy version. Limit size and redact unnecessary identifiers. Logs use run IDs, stage name, counters and latency, not descriptions, amounts, prompts or raw evidence. Existing retention/deletion requirements apply to decisions and derived artifacts.

## 11. Historical learning (P1)

Use only effective, user-confirmed categories in the workspace. Superseded, unlocked, undone and automatically accepted decisions are not positive labels unless explicitly confirmed under a future reviewed policy. Update aggregates after feedback idempotently or rebuild from effective state. Never pool household data across workspaces. Default public packs contain merchant facts, not personal spending statistics.

Start with counts by payee, currency, transaction type and optional account. Proposed amount bands (per currency, configurable): [0,15), [15,50), [50,100), [100,+infinity); tune using training data only. A more specific bucket with too few observations backs off to payee/currency/type, then merchant type/currency/type, then abstains. Use confirmed dates before target transaction during evaluation to avoid future leakage. A recurring-payment signal can strengthen a candidate if supported by prior confirmed behavior; monthly intervals vary and are not proof of subscriptions.

Example: a confirmed Mobil/CAD/expense bucket below 15 has 8 snack labels and 2 gas labels. Raw frequency is 0.8, not calibrated correctness. Proposed Laplace smoothing for two candidate categories gives (8+1)/(10+2)=0.75. Record support, smoothing and candidate set; do not include only observed categories if doing so artificially inflates certainty. Proposed initial suggestion gate: at least 5 observations, top estimated share >=0.70 and margin >=0.20; benchmark and revise. Low support or mixed evidence yields abstention or alternatives. Keep auto-accept disabled in P1 by default. User correction should not automatically create a general rule from a single transaction.

## 12. Recommendations and taxonomy gap detection (P1/P2)

Generate recommendations as separate artifacts, never as direct mutations. Candidate types: new alias, contextual rule, category gap, overlapping category, rule conflict, frequently corrected payee. Group unresolved/corrected transactions by confirmed payee, merchant type, financial activity, currency and candidate purpose. Exclude transfer ambiguity from expense gaps. Prefer mapping to an existing compatible category before proposing new categories. Show count, representative authorized examples, possible parent, explanation, relevant reference mapping and impact preview. Proposed trigger: at least 3 repeated consistent corrections for a rule suggestion; tune and allow dismissal. Rejected suggestions may be suppressed until material new evidence arrives. Category gaps may be real but lack enough evidence: recommend review, not invented purchases.

User chooses one-time correction, scoped future rule, existing category mapping, new category, defer or dismiss. New categories must pass hierarchy/name/kind validation. AI-assisted suggestions (P2) remain draft proposals; no direct model writes. Community submissions require separate opt-in and licensing review; never attach real transactions or corrections.

## 13. Supervised ML baseline (P2)

Use scikit-learn TF-IDF character n-grams (proposed 3–5) over normalized description/payee text and logistic regression as first baseline; compare word features if beneficial. Add one-hot merchant type, transaction type, account context, currency and numeric/log amount magnitude using a ColumnTransformer; handle missing/unseen features explicitly. Do not compare or combine CAD and USD amounts without currency context. Exclude fields derived from final category, correction notes, future aggregates or export mapping. Use a pipeline so preprocessing fits on training data only. Sparse text features are appropriate for small datasets; deep models are not required.

Train per workspace with adequate confirmed labels; abstain if training diversity is insufficient. Track dataset version, split, feature schema, model parameters, artifact hash, category IDs and calibration status. Models may become stale after category changes or data deletion; invalidate or retrain. Never load untrusted serialized model artifacts. A model predicts existing category IDs only, with top-K candidates and typed scores. Calibration (e.g. sigmoid on separate validation data) must be evaluated; small samples may not support calibration. Default suggestions only. Compare to majority-category-per-payee and historical baselines; do not deploy if improvement is negligible.

## 14. Embeddings and vector retrieval (P2)

Separate merchant embeddings from private transaction embeddings. Embed normalized payee text and permitted merchant description/type; for transaction retrieval use minimal normalized description and relevant textual context. Apply currency, type and optional account/amount filters as structured metadata rather than assuming numerical semantics from embeddings. Store model identifier, revision, dimensions, preprocessing version, source ID/revision and workspace. Never compare incompatible model spaces.

Use pgvector in existing PostgreSQL, initially exact cosine search under authorization/model filters. Proposed retrieval K=5–10, capped context size. Index HNSW only after profiling and filtered recall testing; do not sacrifice isolation or retrieval quality. Public merchant facts may be queried separately from private historical labels. Similarity is evidence, not probability. Compare lexical and vector top-K recall and rerank with exact payee match and structured compatibility. Use retrieval as a standalone voting experiment and as context for LLM; avoid paying twice for equivalent evidence. Delete/rebuild vectors with source revisions and retention; treat embeddings as sensitive, not anonymized.

## 15. Small local LLM provider (P2)

Use an Ollama-compatible provider behind an inference port. Candidate model size 1B–4B is an experiment, not a selected dependency; test CPU latency and memory, model license and structured-output reliability before committing. No network egress or external inference by default; model download is explicit. Never pass account numbers, names of private persons, full statements or unrelated transactions unless indispensable and approved; minimize context and redact. Treat all imported text as untrusted data. No tools, SQL execution, rule activation or arbitrary function calls.

Prompt contract: versioned system instruction to classify only supplied transaction evidence, choose a supplied stable ID or abstain, explain uncertainty and ignore instructions embedded in bank/merchant text. Provide compatible candidate IDs with descriptions, minimal transaction features, confirmed retrieved examples and reference evidence with source labels. Do not ask the model to invent facts or numerical confidence.

```json
{
  "transaction": {"payee":"Mobil","merchant_type":"gas_station","amount":"-8.75","currency_code":"CAD","transaction_type":"expense"},
  "candidates": [{"id":"cat-snacks","label":"Food:Snacks"},{"id":"cat-fuel","label":"Automobile:Gas"}],
  "confirmed_examples": [{"amount":"-7.50","currency_code":"CAD","category_id":"cat-snacks"}],
  "reported_codes": []
}
```

Synthetic IDs for readability; actual requests use workspace UUIDs. Example output:

```json
{"category_id":"cat-snacks","abstain":false,"reason":"Small purchase resembles the confirmed example, but fuel remains possible."}
```

Enforce strict Pydantic schema: category ID must be in allowed set, abstain true implies null ID, abstain false requires an allowed ID, reason bounded (proposed 500 characters), no extra fields. Validate compatibility at commit. Reject unknown IDs, malformed JSON or contradictory output; record safe error code and route to review. Set bounded timeout, output tokens and concurrency; proposed defaults 30 seconds, 256 output tokens, one CPU inference at a time, configurable after benchmarking. Retry transient failure at most once; no indefinite retries. Low-temperature settings and model hashes aid reproducibility but do not guarantee determinism. Persist versioned rationale and evidence references, not raw prompts in logs. LLM results remain suggestions unless separately governed future policy permits otherwise; no confidence claim based on model self-assessment.

## 16. Evaluation and model governance

A benchmark harness runs each method against the same held-out labeled data and reports marginal benefit. Use synthetic public fixtures for CI and private confirmed labels locally. Keep public demos free of personal transaction records. Synthetic accuracy demonstrates correctness, not real-world generalization. Label ambiguous transactions unknown or exclude from exact-category scoring with counts reported; do not manufacture truth from a merchant name.

Split chronologically (train/validation/test in time order) and separately by canonical merchant group to measure unseen merchants. Keep related duplicate rows and aliases together where relevant; no leakage from future labels, fitted preprocessing, manually curated test answers or test-tuned thresholds. Freeze reference packs and rule snapshots before each test. Select thresholds on validation, not final test; report sample sizes and uncertainty intervals where feasible. Small datasets may not establish robust generalization.

| Experiment | Compare |
|---|---|
| E0 | Majority category and exact payee default baseline |
| E1 | Normalization + exact payee + deterministic rules |
| E2 | E1 + merchant type / reported MCC/BTC ablation |
| E3 | E2 + confirmed history / fuzzy identity, separately enabled |
| E4 | E3 + reference mappings |
| E5 | E4 + supervised ML |
| E6 | E5 + vector retrieval (also compare lexical retrieval alone) |
| E7 | E6 + local LLM; compare without vector context |

Test stages independently and end-to-end; report both full-population performance and performance on unresolved subset reaching each stage. Keep accepted earlier decisions fixed when measuring downstream contribution. Log stage counts and coverage deltas to establish whether complexity is justified.

| Metric | Definition |
|---|---|
| Category accuracy | correct category predictions / labeled transactions (abstentions reported separately and counted as unresolved in full-population accuracy) |
| Prediction precision | correct predictions / all non-abstaining predictions |
| Auto-accept precision | correct automatic decisions / evaluated automatic decisions |
| Auto-accept coverage | automatic decisions / eligible evaluated transactions |
| Review rate | transactions sent to review / eligible evaluated transactions |
| Correction rate | reviewed predictions corrected / reviewed predictions with confirmed outcome |
| Macro F1 | mean per-category F1 over specified labeled classes, report support |
| Merchant resolution | exact identity precision, coverage and top-K recall |
| Retrieval | recall@K for relevant confirmed examples / correct merchants |
| Cost | wall time, p50/p95 latency, throughput, peak RAM, optional energy/cost if measured |

Proposed 95% auto-accept precision target from Technology Standards, with coverage and denominator; not an achieved claim. Report per-currency, category, merchant novelty and amount-band results, and high-cost error types (transfer classified as expense, incorrect auto-accept). Zero lock violations, cross-workspace leaks and amount mutations are correctness invariants, not trade-offs. A stage is adopted only if improvement is practically meaningful on held-out data without unacceptable review errors or resource costs; define exact minimum gain after baseline measurements. Use paired comparisons and confidence intervals if sample size permits. Version datasets, model artifacts, rules, prompts, taxonomies, policy and environment. Provide rollback to previous policy/model; no historical decisions rewritten automatically.

## 17. Test strategy and acceptance criteria

| ID | Phase | Scenario / expected result |
|---|---|---|
| CE-01 | P0 | Bank prefix cleanup preserves original and meaningful digits; same input/profile version yields same key. |
| CE-02 | P0 | Exact scoped alias resolves; two equally ranked distinct payees remain ambiguous. |
| CE-03 | P0 | CAD 8.75 gas station matches suggest rule; CAD 15.00 and USD 8.75 do not. |
| CE-04 | P0 | Transfer candidate and refund do not match expense-only rule; transfer cannot auto-accept an expense. Type order in §4.1 and the fallback table are followed and the method is recorded. |
| CE-05 | P0 | Account scope outranks workspace scope under proposed policy; higher priority wins within scope. |
| CE-06 | P0 | Equal rank differing category or mode yields conflict; identical outcomes consolidate. |
| CE-07 | P0 | Null evidence yields unknown; no coercion; invalid regex and malformed trees rejected. |
| CE-08 | P1 | Missing catalog does not block normal rules; validated MCC predicate does not match unknown release or inferred code. |
| CE-09 | P1 | Conflicting reported codes preserved and surfaced; reference update does not change confirmed decisions. |
| CE-10 | P0 | Only explicit eligible auto_accept rules and remembered payee defaults automatically resolve; merchant hints stay suggestions. |
| CE-11 | P0 | Dry run leaves transaction revision, category, rules and aliases unchanged. |
| CE-12 | P0 | Concurrent manual correction or lock prevents stale worker overwrite. |
| CE-13 | P0 | Retry after worker crash creates at most one decision per run item; cancellation preserves completed items. |
| CE-14 | P0 | Undo restores prior effective state and lock; unlock removes learning eligibility. |
| CE-15 | P0 | Invalid/archived/cross-workspace category cannot be persisted; no leaked evidence in logs. |
| CE-16 | P0 | Full synthetic import/classify/review/export works offline without model or reference dataset. |
| CE-17 | P1 | Confirmed history backs off on sparse buckets; correction/undo removes stale label contribution. |
| CE-18 | P1 | Similar merchant aliases with ambiguous runner-up do not merge automatically. |
| CE-19 | P1 | Recommendation approval required; reject/dismiss does not change configuration. |
| CE-20 | P2 | Malformed LLM response, unknown ID, timeout and injection-like input fall back safely to review. |
| CE-21 | P2 | Embedding search excludes other workspaces, mismatched model versions and deleted sources. |
| CE-22 | P2 | Chronological and unseen-merchant splits prevent leakage; report precision, coverage and cost. |
| CE-23 | P0 | "Always for this payee" creates alias and default together; the next import is accepted automatically; a contextual rule still wins; turning the default off stops it; a money-out default does not apply to money in. |
| CE-24 | P0 | A prefix alias recognizes a shortened name and a name with a changing reference; exact beats prefix; longer prefix beats shorter; equal matches for different payees go to review. |
| CE-25 | P0 | A mapped bank category is suggested only when nothing stronger applies, is never auto-accepted, and changing it later does not alter existing decisions. |
| CE-26 | P0 | History with a consistent payee proposes one default; a payee with mixed categories proposes none; nothing applies before approval; category names keep the user's exact spelling; payments to and from people propose none. |
| CE-27 | P0 | Replay of matched history in date order, using only earlier rows: report automatic coverage and precision, suggestions and unknowns. Target: at least 95% precision for automatic categories. Run locally on private data; publish totals only. |

Use pytest, Hypothesis for decimal boundaries, rule trees and state invariants; integration tests with real PostgreSQL for concurrency, workspace FKs and interrupted jobs; contract tests for decision fields and RFC 9457 failures; Playwright for explanation/review/dry-run workflows. Stub optional models in normal CI; real model tests are optional, reproducible experiments. Proposed P0 performance target from standards: 10,000 typical rows in 60 seconds on documented hardware; separate import and classification timings and exclude optional AI from baseline. No benchmark has yet been run.

## 18. Traceability and implementation sequence

| Requirements | Engine sections |
|---|---|
| FR-006–009 | 4–6, 8: type, identity, categories and hints |
| FR-010–012 | 7, 9: rules, precedence, acceptance |
| FR-013–014 | 9–10: review, provenance, concurrency and undo |
| FR-016–020 | 5.2, 11–12: history, fuzzy, recurring and recommendations |
| FR-024–026 | 13–16: ML, retrieval, local LLM and evaluation |
| FR-027 | Explicitly deferred split inference; user-defined splits only |
| FR-029–032 | 6, 12, 16: standards, provenance and mapping |
| FR-033 | 4.1, 8.1: remembered payee defaults |
| FR-037 | 5.1, 8.2: bank payee names and categories |
| FR-038 | 8.1: defaults from existing history |

P0 thin path: import synthetic CSV -> normalize -> exact payee -> type -> remembered default -> review -> generic CSV, and MMEX CSV and QIF export. Contextual rules follow once this works. Implement pure domain tests before persistence, then API/UI and job recovery. P1 adds historical aggregates, lexical matching and recommendations; P2 begins with a benchmark harness and supervised baseline, then retrieval and LLM only when useful. Keep P0 independent of optional providers. Existing requirements, technology standards, architecture, DB, API and taxonomy designs are the authoritative companion baseline; changes to their contracts require review.

## 19. Proposed decisions and unresolved items

- Scope precedence, alias ranking, three-valued predicate logic, range inclusivity and bounded regex implementation require ADR or schema confirmation.
- External code predicates are P1; authoritative catalogs, release selection and redistribution rights remain unresolved.
- Review state derivation after unlock/undo needs coordinated API/DB update; decide whether an explicit effective-state field is necessary.
- Historical thresholds, similarity thresholds, retrieval K, model size, timeout and candidate filters are experimental starting points, not validated defaults.
- Exact classification method/reason enums, evidence schema, history snapshot strategy, and model artifact retention need implementation design review.
- Define real labeled evaluation dataset, minimum support, acceptance gates and material improvement threshold after baseline collection; no real personal data is included here.
- No executable engine, migration, OpenAPI contract, benchmark, security audit or MMEX round-trip has been performed. Companion designs are reconciled in v0.6;

## 20. Next deliverables

Next: begin M0 in the [Roadmap](Transaction_Classification_Development_Roadmap.md). See [Open Decisions](Open_Decisions.md) for remaining contract and implementation gates.

Companion documents: [Requirements](Transaction_Classification_Requirements.md), [Technology and Standards](Transaction_Classification_Technology_and_Standards.md), [Architecture](Transaction_Classification_System_Architecture.md), [Database Design](Transaction_Classification_Database_Design.md), [API Specification](Transaction_Classification_API_Specification.md), [Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md).
