# Financial Transaction Classification Engine — Database Design

**Draft v0.6 | 2026-12-15 | Proposed for review**

Companion documents: `Transaction_Classification_Requirements.md`, `Transaction_Classification_Technology_and_Standards.md`, `Transaction_Classification_System_Architecture.md` (all v0.6). This document elaborates their logical model into a proposed PostgreSQL design. It is not an executed migration or a tested production schema.

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Goals and decisions

- Preserve financial facts, raw import lineage and classification evidence independently.
- Support CAD and USD from P0, with explicit currency and no implicit exchange conversion.
- Establish workspace isolation in the first migration, even though shared household access is P1.
- Keep merchant identity separate from expense category; support multiple possible categories per merchant.
- Use normalized relational tables for authoritative data, JSONB for versioned declarative predicates, input snapshots and evidence, not as a replacement for relational integrity.
- Use PostgreSQL 17, SQLAlchemy 2.x, psycopg 3, Alembic, UUIDv4, Python Decimal and NUMERIC(20,8), consistent with the technology draft. Install pg_trgm when fuzzy matching is introduced (P1); pgvector is optional P2. No separate vector database.
- Preserve manually confirmed decisions and record corrections as new events. Ordinary history is append-only, but authorized deletion must remain possible.

### Naming and data conventions

Use snake_case plural table names; `id` UUID primary keys, `workspace_id` on private tables, `created_at`/`updated_at` TIMESTAMPTZ as appropriate. Event times are UTC; transaction dates are DATE. Use TEXT with CHECK constraints for evolving status codes rather than PostgreSQL enums initially. JSON documents have explicit schema versions and application validation. Monetary values cross the API as decimal strings; floats are not permitted for money. Currency precision is validated before inserting into NUMERIC, because PostgreSQL can round to declared scale. Reject NaN, infinity, excess scale and out-of-range input. Use nonnegative `expense_amount = -amount` only for transactions of type expense; do not use absolute value indiscriminately for refunds or income.

## 2. Entity relationship overview

```mermaid
erDiagram
 WORKSPACES ||--o{ MEMBERSHIPS : has
 USERS ||--o{ MEMBERSHIPS : joins
 WORKSPACES ||--o{ ACCOUNTS : owns
 INSTITUTIONS ||--o{ ACCOUNTS : serves
 ACCOUNTS ||--o{ IMPORT_BATCHES : receives
 IMPORT_PROFILES ||--o{ IMPORT_PROFILE_VERSIONS : versions
 IMPORT_PROFILE_VERSIONS ||--o{ IMPORT_BATCHES : configures
 IMPORT_BATCHES ||--o{ SOURCE_ROWS : contains
 SOURCE_ROWS ||--o| IMPORT_ROW_LINKS : maps
 TRANSACTIONS ||--o{ IMPORT_ROW_LINKS : traces
 ACCOUNTS ||--o{ TRANSACTIONS : records
 MERCHANT_TYPES ||--o{ PAYEES : describes
 PAYEES ||--o{ PAYEE_ALIASES : has
 PAYEES ||--o{ PAYEE_DEFAULTS : remembers
 PAYEES o|--o{ TRANSACTIONS : resolved_as
 PAYEES ||--o{ PAYEE_CATEGORIES : suggests
 CATEGORIES ||--o{ PAYEE_CATEGORIES : associated_with
 CATEGORIES o|--o{ CATEGORIES : parent_of
 RULES ||--o{ RULE_VERSIONS : versions
 CLASSIFICATION_RUNS ||--o{ CLASSIFICATION_DECISIONS : produces
 TRANSACTIONS ||--o{ CLASSIFICATION_DECISIONS : receives
 CATEGORIES o|--o{ CLASSIFICATION_DECISIONS : selects
 CLASSIFICATION_DECISIONS ||--o{ CLASSIFICATION_FEEDBACK : receives
 EXPORT_BATCHES ||--o{ EXPORT_ITEMS : contains
 TRANSACTIONS ||--o{ EXPORT_ITEMS : exported_as
 WORKSPACES ||--o{ JOBS : owns
```

Simplified diagram: current-decision pointer, duplicate candidates, public pack tables, audit events, export profile versions and future derived tables are detailed below. Multiple source rows can map to a single transaction; a row may map to at most one transaction in P0.

## 3. Physical model notation and integrity

Tables below list substantive columns. Unless marked nullable (`?`), columns are required. All private tables also have `workspace_id UUID NOT NULL`, `id UUID PRIMARY KEY` and `UNIQUE(workspace_id,id)` unless an explicit composite key is specified. Mutable entities have creation/update timestamps; immutable revisions/events have creation timestamps. All private foreign keys use `(workspace_id, referenced_id)` to prevent accidental cross-workspace relationships. Where account or transaction identity must also match, use a wider composite key. Public reference tables are separately identified and never contain private history.

Default FK deletion is RESTRICT/NO ACTION; only ownership-dependent rows are deleted through explicit, authorized purge workflows. Archiving is the normal operation for referenced categories, accounts, payees and rules. An archive flag is not a privacy deletion mechanism. Index referencing columns used in joins or deletion checks; PostgreSQL does not automatically index referencing foreign keys.

## 4. Workspace, identity and accounts (P0)

Additional identity persistence (global, not workspace-owned): `user_credentials(user_id PK/FK, password_hash, updated_at)` stores a versioned Argon2id encoded hash; `sessions(id UUID PK, user_id FK, token_digest UNIQUE, csrf_secret_or_digest, created_at, last_activity_at, absolute_expires_at, revoked_at)` stores no plaintext session token. Restrict access to authentication services. Password reset revokes sessions transactionally. Idle/absolute expiry defaults 30 minutes/12 hours; exact activity and CSRF implementation pending ADR-004. Bootstrap serializes first-owner creation.


| Table | Columns beyond common fields | Constraints / behavior |
|---|---|---|
| users (global identity) | id, display_name, status, created_at | No financial data; authentication credentials/session tables below; implementation details pending ADR-004 |
| workspaces (root) | id, name, status, created_at | One local workspace seeded initially |
| memberships | user_id, role, status | Unique workspace/user; role owner/member; prevent removal of last active owner under lock |
| currencies (reference) | code CHAR(3) PK, minor_units SMALLINT, enabled | CAD/USD seeded with two minor units; explicit supported-currency list |
| institutions | name, country_code?, external_key?, archived_at? | Workspace private institution metadata; optional ISO country code |
| accounts | institution_id?, name, account_type, currency_code, archived_at? | Account types checking/savings/credit_card/cash/other; do not require full account numbers |

P0 uses single-user authenticated local mode, not unauthenticated access. P1 adds identity and household lifecycle, workspace switching and owner/member authorization. Membership references global users; every financial query and mutation must be scoped using authorized workspace context, not a client-supplied identifier alone. Account currency is immutable after committed transactions exist in P0; create another account for a different currency. Multi-currency accounts would need an explicit future policy. Base reporting currency is not needed for classification.

## 5. Import and source lineage (P0)

| Table | Columns | Constraints / behavior |
|---|---|---|
| import_profiles | name, archived_at?, public_source_version_id? | Stable private profile identity |
| import_profile_versions | profile_id, version INTEGER, schema_version, mapping JSONB, format_key, parser_key, parser_options JSONB, checksum, created_by | Unique profile/version; immutable; mapping covers encoding, delimiter, date, column roles, status values, sign/decimal/currency mapping, ordered transaction-type patterns and the money-out/money-in fallback ([Import Profiles](Transaction_Classification_Import_Profiles.md)); MCC/BTC/proprietary code mapping is P1 |
| import_batches | account_id, profile_version_id, file_sha256 BYTEA, file_name?, file_size BIGINT, format_key, parser_version, status, revision BIGINT, raw_object_key?, retry_of_batch_id?, committed_at?, reversed_at?, reversed_by? | SHA-256 length 32; raw file location managed, not arbitrary path; counts derived from rows or reconciled cached summary |
| source_rows | batch_id, row_number BIGINT, source_locator JSONB, raw_fields JSONB, raw_record?, parsed_data JSONB?, status, errors JSONB, row_revision | Unique batch/row_number; preserve duplicate header fields using ordered arrays; errors have codes and field positions |
| import_row_links | source_row_id, transaction_id, account_id, link_kind, created_at | Unique source_row_id; link_kind created/existing; composite FKs ensure batch/transaction account match |
| import_commit_claims | account_id, file_sha256, committed_batch_id | Unique workspace/account/hash; atomically claimed only during successful commit; prevents duplicate committed file; deleted when the batch is reversed so the file can be imported again |
| duplicate_candidates | source_row_id, candidate_transaction_id, match_method, evidence JSONB, status, resolved_by?, resolved_at? | Unique row/candidate; match_method trusted_id/identical_count/similar; proposed/pending/same_transaction/distinct; no silent merge based only on fingerprint |

Store original file bytes through a managed private artifact abstraction until parsing and commit complete; proposed retention below. Preserve raw source row and raw field order (including empty values) even if original file is later removed. Mapping revisions are immutable; correcting a preview creates a new preview revision or replacement batch, never silently changes committed facts. Rejected rows remain visible and may be retried in a corrected batch with explicit lineage to the earlier row (optional `supersedes_source_row_id`).

### Import state and deduplication

`uploaded → previewing → preview_ready → committing → committed` with failed/canceled states, and `committed → reversed`. Preview readiness does not mean every row is valid. Row dispositions: pending (not yet processed), invalid, ready, duplicate_review, skipped_explicitly, skipped_bank_pending, linked_existing, created. `skipped_bank_pending` rows were marked pending by the bank (FR-036); they are counted but cannot be retried, because the posted version arrives in a later file. Commit records the explicit selection and reconciles counts for all rows; do not discard invalid or excluded rows silently.

1. Hash exact file bytes. Repeated file in same workspace/account resolves to the existing committed import; a preview can be regenerated safely before commit. Rows that were invalid or skipped in a committed batch can be retried in a follow-up batch (`retry_of_batch_id`), which contains only those rows and does not take a new file claim. Different accounts may import the same bytes deliberately.
2. Prefer a bank-provided stable external transaction ID only when the profile establishes its namespace and reliability. Use an account-scoped unique partial index on trusted ID + namespace. A conflicting amount/date for the same ID is a reviewable anomaly, not an overwrite.
3. For overlap without stable ID, compute a versioned SHA-256 fingerprint from canonical account-scoped date, signed decimal amount, currency and the original description with only Unicode NFKC, casefold and whitespace cleanup applied. Do not use `normalized_description`: it depends on the profile and normalization version, so a later change would stop old and new rows from matching. Do not use the bank's cleaned payee name or category either: the bank can change them between downloads. Include value date or reference when reliably present. Use deterministic canonical encoding, not ambiguous concatenation. Fingerprints are nonunique: two real purchases can share all fields.

   **Count matching.** For each fingerprint, compare the number of active transactions in the account (`e`) with the number of rows in the file (`n`). Propose the first `min(e, n)` rows in file order as already imported and the remaining `n - e` as new. Example: the account has two identical coffees and the new file has three, so two are proposed as already imported and one is new. Present the whole proposal as one summary that the user confirms once, with per-row override. Rows with the same date and amount but a different description are listed separately as possible duplicates and need an individual decision.
4. On commit, lock batch and account or use equivalent serializing mechanism, recheck overlap counts and candidates, claim file identity and persist canonical records + row links atomically. If new conflicts appeared after preview, return to review. Use bounded MVP file limits; chunked commits need durable checkpoints and an explicit partial-commit policy later.
   **Account check.** Run the same count for every other account in the workspace. If another account matches more rows than the chosen one, return a warning that the user must acknowledge before commit.
5. Persist count/amount reconciliation by currency and disposition. A linked-existing row contributes to source counts but not newly created transaction totals.

### Reversing an import

Reversal undoes a committed batch, for example after choosing the wrong profile. It runs in one database transaction:

1. Preview first: counts of transactions created by the batch, how many the user confirmed, how many were exported and to which target, and any follow-up retry batches. Confirmed or exported transactions require an explicit acknowledgement. The application cannot remove records already imported into another program, so it says so.
2. Set `reversed_at` on every transaction the batch created. Exception: a transaction that another active batch also links to is kept, and the preview lists it.
3. Reverse follow-up retry batches in the same operation, set the batch to `reversed` and delete its file claim.
4. Keep source rows, links, decisions and feedback as history. Reversed transactions are excluded from lists, review, overlap matching, trusted-ID uniqueness, exports, payee defaults and learning.

Reversal is not a privacy purge. A reversed batch cannot be restored; import the file again instead.

## 6. Canonical transactions (P0)

| Column | Type | Purpose |
|---|---|---|
| account_id | UUID | Account ownership |
| transaction_date | DATE | Bank posting date |
| value_date | DATE nullable | Optional separate source value date |
| original_description | TEXT | Original bank description |
| bank_payee_text / bank_category_text | TEXT nullable | Bank's cleaned name and category as first imported; suggestions only, never part of the fingerprint |
| normalized_description | TEXT | Derived text, versioned normalization |
| normalization_version | TEXT | Reproducibility |
| amount | NUMERIC(20,8) | Signed canonical amount |
| currency_code | CHAR(3) | Original currency; account currency match in P0 |
| transaction_type | TEXT | expense, income, transfer_candidate, refund, fee, unknown; confirmed transfer proposed as additional state |
| transaction_type_method | TEXT | user, payee_default, profile_pattern or fallback (Engine Design §4.1) |
| external_id / external_id_namespace | TEXT nullable | Bank ID and trusted namespace, both present or both absent |
| fingerprint / fingerprint_version | BYTEA / SMALLINT | Candidate detection only |
| payee_id | UUID nullable | Resolved private payee |
| payee_resolution_method | TEXT nullable | Exact alias, manual, future fuzzy etc. |
| current_decision_id | UUID nullable | Current classification event |
| classification_locked | BOOLEAN | Default false |
| revision | BIGINT | Optimistic concurrency; starts at 1 |
| archived_at | TIMESTAMPTZ nullable | Explicit removal from normal views, not purge |
| reversed_at | TIMESTAMPTZ nullable | Set when the import that created it is reversed |

Use composite account/currency FK referencing `accounts(workspace_id,id,currency_code)` and current-decision FK referencing `classification_decisions(workspace_id,transaction_id,id)`, added after both tables exist. Every current decision must belong to the transaction. Expense must have negative amount and income positive; refund/fee/transfer/unknown use adapter context and type-specific validation (zero amount rows flagged for review rather than blindly rejected). Never classify a card payment as an expense solely because it is negative. Corrections to imported financial facts require a separately audited transaction-edit workflow; category edits do not change amount or date.

`transaction_relationships` (P0 for same-currency transfers between own accounts, P1 for the rest): workspace, transaction_a_id, transaction_b_id, kind (transfer/refund), status, evidence, confirmed_by, confirmed_at. Reject self-links; canonicalize pair order for symmetric transfer links, use directional links for refunds; enforce one confirmed transfer counterpart per transaction via locked service or relationship participant table. Cash movements are the exception: several withdrawals can feed several deposits, so they are linked as a group, not a pair, and linking is optional (Import Profiles §6). Cross-currency pairing stores both original amounts without assuming equivalence. P0 pairs only as described in [MMEX Integration](Transaction_Classification_MMEX_Integration.md) §5. `accounts` stores `target_account_name` per export target, because the name must match exactly in MMEX.

## 7. Merchant and category knowledge (P0)

| Table | Columns | Constraints / behavior |
|---|---|---|
| merchant_types (public reference) | id, key, name, description | Unique stable key; gas_station, grocery_store, streaming_service etc. |
| payees | canonical_name, normalized_name, merchant_type_id?, country_code?, public_merchant_version_id?, archived_at? | Private merchant identity; normalized name is not globally unique |
| payee_aliases | payee_id, alias_text, normalized_alias, match_kind (exact/prefix), country_code?, institution_id?, normalization_version, source_kind, archived_at? | Index normalized alias; allow competing payees for ambiguous aliases; unique same-payee/context alias using NULLS NOT DISTINCT or equivalent |
| categories | parent_id?, category_key, name, kind, archived_at? | Unique workspace/key; stable key and UUID; kind expense/income/transfer/neutral (proposed); sibling-name uniqueness with NULLS NOT DISTINCT |
| payee_categories | payee_id, category_id, hint_source, ranking?, enabled | Unique payee/category/source; hints are not learned probabilities |
| payee_defaults | payee_id, direction, account_id?, transaction_type, category_id, enabled, created_from_feedback_id?, revision | "Always for this payee" (FR-033). direction is money_out/money_in; at most one enabled default per payee/direction/account using a partial unique index with NULLS NOT DISTINCT; account-specific beats general; category kind must be allowed for the type |
| bank_category_mappings | institution_id, bank_category, category_id | Unique institution/bank category (case-insensitive); used only to suggest (FR-037) |
| category_mappings | target_profile_id, category_id, external_key, external_label? | Unique profile/category; multiple local categories may map to one target |

Category hierarchy uses adjacency list (`parent_id`) plus recursive queries. Prevent cycles, self-parenting and invalid parent/child kind combinations under a workspace-level tree mutation lock. Archive rather than delete referenced categories; block archiving a parent with active children unless children are explicitly handled. Historical labels can be retained in decision snapshots. Renaming preserves key and ID. No hardcoded colon-delimited category identity: display paths such as Automotive:Gas are derived.

Payee resolution considers exact normalized aliases, institution and geography. If more than one candidate is equally applicable, require review. A public merchant record is a suggestion source; create a workspace payee overlay when used. This avoids mixing private and public identity namespaces. P1 adds lexical matching on normalized aliases with pg_trgm; threshold and tie margin require evaluation. Merchant identity corrections increment transaction revision and invalidate unconfirmed category proposals without overriding locked classifications.

### 7.1 Versioned taxonomy and assertions (P1)

None of these tables is created in P0. The starter categories ship as a versioned file in the repository and are copied into `categories` when the workspace is created. Raw source rows keep every column, so codes in already imported files can be extracted later.

The following extends the physical model; types/constraints below are proposed, not executed migrations. Shared reference entities are public; assertion and private source records follow §3 workspace ownership.

| Table | Scope / phase | Substantive fields and constraints |
|---|---|---|
| taxonomies | public P1 | id UUID, scheme_key TEXT unique, authority, dimension, jurisdiction |
| taxonomy_versions | public P1 | taxonomy_id, release_key, source_url, rights_status, checksum?, published_at?, installed_at?, status; unique taxonomy/release |
| taxonomy_codes | public P1 | version_id, code TEXT, parent_id?, label, status, effective dates?; unique version/code; same-version parent, acyclic hierarchy |
| classification_sources | public or private P1 | source_kind, publisher?, source_ref?, version?, rights_status, attribution?; explicit scope |
| transaction_code_assertions | private P1 | transaction_id, taxonomy_id, version_id?, code_id?, raw_code TEXT, raw_components JSONB?, source_id, source_row_id?, assertion_kind, validation_status, observed_at, supersedes_id? |
| category_templates / versions | public P1 | stable template key, immutable version, checksum, declarative rows with parent keys; original bundled starter |
| payee_code_assertions | private P1 | payee_id, taxonomy_id, version_id?, code_id?, raw_code, jurisdiction?, source_id, assertion_kind, validation_status, observed_at, supersedes_id? |
| taxonomy_mappings | public P1 | source_code_id, target_code_id, relation, conditions?, source_id, approval, mapping_set_version |
| category_reference_mappings | private P1 | category_id, target_code_id, relation, conditions?, approval, source_id, revision |

Use composite FKs `(taxonomy_id, version_id)` and `(version_id, code_id)` to ensure resolved codes belong to the selected release and scheme; code_id requires version_id. Parent references use same-version composite FK. Source scope must be global or same workspace: proposed separate public/private source references with XOR check and composite private FK (logical source_id above); finalize migration naming in ADR. Supersession must reference same workspace, subject and scheme; preserve conflicting assertions. Source-row links must refer to the same transaction via import lineage. Enforce these with composite keys and transactional checks, including cycle prevention. No mandatory external code on transactions or payees.

MCC raw values remain strings (four ASCII digits for syntactic validity); BTC preserves all three components and proprietary issuer context. Malformed raw values are retained as evidence, not rejected by code format constraints. `assertion_kind`: reported/inferred/user_asserted/community_asserted; `validation_status`: valid/invalid/not_checked/unknown_release. Source kind is separate. Corrections append superseding assertions; do not mutate imported facts or effective decisions. Optional code changes affecting classifier input increment revision and invalidate unconfirmed proposals. Confirmed locks remain intact.

Index `(workspace_id, transaction_id, taxonomy_id)` and equivalent payee key, plus `(workspace_id, taxonomy_id, raw_code)` for filtering; reference code lookup uses unique version/code. No unique assertion constraint on raw code alone. Reference imports pin checksums and rights; do not publish private provenance. Retention/purge includes assertions and private sources, with references removed in dependency order. Existing `category_mappings` remains authoritative for deterministic export; crosswalk relations are directional, many-to-many and cannot split amounts.

See [Classification Standards and Taxonomy Design v0.6](Transaction_Classification_Standards_and_Taxonomy_Design.md) for scheme semantics, provenance, release handling and adoption priorities.

## 8. Rules and immutable versions (P0)

| Table | Columns | Constraints / behavior |
|---|---|---|
| rules | name, active_version_id?, archived_at? | Stable private rule identity; active version belongs to same rule |
| rule_versions | rule_id, version, enabled, priority INTEGER, account_id?, conditions JSONB, action JSONB, category_id?, schema_version, checksum, created_by | Unique rule/version; immutable; category FK for classify/suggest actions; optional account scope |

Validate field types, operators, nesting, regex safety, category status and action before activation. Use canonical JSON for version checksums. No dynamic code execution. Store target category ID relationally; if JSON action includes it, validate consistency or omit it from JSON. On rule edits create a new version and atomically switch pointer. Archive disables future execution but retains version evidence.

Proposed precedence: manual lock > explicit rules > remembered payee defaults > confirmed history (P1) > merchant category hints > mapped bank category > optional ML/vector/LLM candidates (P2). Among explicit rules, account-specific rules outrank workspace-wide rules, then higher numeric priority wins within scope. This exact scope ranking is a new proposal requiring approval; equally ranked divergent category or action outcomes go to review, not creation-order tie breaking. Dry runs capture rule version IDs and policy version without modifying transactions.

Example rule: merchant_type gas_station AND transaction_type expense AND currency CAD AND expense_amount < 15.00 → suggest groceries.snacks. Default action suggest, not automatic acceptance. CAD 15.00, USD amounts, transfers, refunds and unknown currency do not match. A bank statement cannot distinguish all convenience purchases from fuel.

P1: optional `reported_mcc` and `reported_btc` predicates use declared reported evidence; missing/invalid required evidence does not match. Raw unvalidated predicates remain an open decision. Record assertion IDs and taxonomy/mapping releases in evidence; preserve amount-only rules and existing precedence.

## 9. Classification, review and feedback (P0)

| Table | Columns | Constraints / behavior |
|---|---|---|
| classification_runs | status, mode, policy_version, stage_config JSONB, rule_snapshot JSONB, selection JSONB, requested_by, job_id?, started_at?, completed_at? | mode apply/dry_run; immutable config after submission |
| classification_run_items | run_id, transaction_id, input_revision, status, result JSONB?, decision_id? | Unique run/transaction; retry-safe work unit; dry run never changes current pointer |
| classification_decisions | transaction_id, sequence_no, run_id?, prior_decision_id?, category_id?, outcome, method, rule_version_id?, evidence JSONB, reason, score?, score_kind?, policy_version, model_version_id?, actor_user_id?, input_revision, locked_after, created_at | Unique transaction/sequence; unique workspace/transaction/id; append-only ordinary writes; category nullable for unknown/conflict |
| classification_feedback | transaction_id, reviewed_decision_id?, resulting_decision_id, actor_user_id, action, previous_category_id?, selected_category_id?, comment?, created_at | Unique resulting decision; action confirm/correct/unknown/unlock/undo; same-transaction FKs |

Outcomes: suggested, auto_accepted, confirmed, unknown, conflict, undone (proposed codes). The resulting state of an undo is recorded explicitly, including effective category and lock flag; do not infer the current state from action name alone. Record rule/model versions, allowed candidate IDs, normalization version, relevant input features and explanations in evidence. Raw scores are method-specific and not treated as calibrated probabilities. For competing rules store all matched versions in evidence or add a decision-rule join table if query needs justify it.

### Atomic review and optimistic concurrency

- Lock transaction or use conditional update with expected revision (API If-Match). Validate category and workspace; append decision and feedback; update current pointer, lock flag and revision in one database transaction.
- Manual confirm/correct sets lock. Unknown may also be intentionally locked. Unlock retains category as an unlocked suggestion, sets needs_review and removes learning eligibility. Undo creates a compensating decision restoring prior effective category, lock and confirmation state rather than deleting history. Eligibility derives from restored effective user-confirmed state, not event name.
- Automated runs record input revision; if revision changed or a lock was applied, mark run item stale/skipped and never overwrite the newer state. Re-evaluate only via a fresh run or explicit retry policy.
- Batch review performs independent item checks and reports conflicts; no hidden partial success. Only effective user-confirmed classifications feed learning; superseded or undone choices do not inflate counts.

## 10. Exports (P0)

Versioned target profiles and writer identity are distinct. P0 format keys are `csv` for import, and `csv` and `qif` for export. Source locators retain CSV logical record ordinal (optional physical line); future formats may define other locator schemas. Persist immutable adapter/version metadata for import and export reproducibility; exact physical names are migration decisions.


| Table | Columns | Constraints / behavior |
|---|---|---|
| export_profiles | name, adapter_key, active_version_id?, archived_at? | Generic CSV and provisional Money Manager Ex adapter |
| export_profile_versions | profile_id, version, format_key, writer_key, config JSONB, schema_version, checksum | Immutable versions |
| export_batches | profile_version_id, requested_by, status, origin (generated/already_present), voided_at?, selection JSONB, unresolved_policy, mapping_snapshot JSONB, format_key, writer_version, media_type, job_id?, artifact_key?, sha256?, expires_at?, created_at | Explicit include/exclude/error policy; authorization required for download |
| export_items | batch_id, transaction_id, decision_id?, transaction_revision, row_order, snapshot JSONB, status, warnings JSONB | Unique batch/transaction; fixed snapshot of financial fields and mapped category; same-transaction decision FK |

A transaction counts as exported to a target when it has an item in a succeeded, non-voided batch for any version of that export profile. Default selection is the transactions not yet exported to that target. If `transactions.revision` is higher than the exported `transaction_revision`, report it as changed since export and do not re-export it automatically, because the target may already hold the earlier version. Voiding a batch that was never used makes its transactions eligible again. Transactions matched from existing MMEX history (FR-038) are recorded in a batch with origin `already_present`, which has no file and counts as exported.

Create export snapshot in a consistent database transaction; the worker renders only that snapshot, so subsequent edits do not silently change the file. Publish only completed artifacts using atomic finalization. No export mutates canonical records. Validate counts, dates, signed amounts and per-currency totals against selection. Report information loss, category mapping gaps and unresolved records. Spreadsheet-safe generic CSV and machine-import modes may differ; test actual Money Manager Ex round-trip before claiming compatibility.

## 11. Durable jobs and audit (P0)

| Table | Columns | Constraints / behavior |
|---|---|---|
| jobs | kind, status, payload JSONB, progress_done, progress_total?, cancel_requested_at?, safe_error_code?, correlation_id, created_at, started_at?, finished_at? | Nonnegative progress; payload holds resource IDs only |
| audit_events | actor_user_id?, action, resource_type, resource_id?, correlation_id, details JSONB, created_at | No raw financial text or credentials; workspace-scoped; explicit retention/deletion policy |
| idempotency_requests (deferred to the public automation API, FR-028) | actor_user_id, operation, key, request_digest, result_resource_id?, status, expires_at | Unique workspace/actor/operation/key; same key/different digest conflicts |

Queue states queued/running/succeeded/failed/canceled. P0 runs one worker inside the application process and takes a PostgreSQL advisory lock at startup so that a second worker cannot run by accident. The worker takes the oldest queued job. Import commit and reversal are single transactions; classification commits each transaction's decision together with its run item. On startup, any job left `running` is marked `failed` with an interrupted code and can be rerun safely, because committed effects are protected by the file claim, unique run items and revision checks. Cancellation is cooperative and committed effects remain visible. Enqueue import/classification/export jobs in the same transaction as corresponding durable workflow state.

Before a second worker or process is introduced, add attempts, leases, fencing tokens, `FOR UPDATE SKIP LOCKED` claims and bounded backoff as described in ADR-003. Do not log raw payloads. Job payloads should reference resource IDs instead of embedding financial records.

## 12. Public packs and private overlays (P1)

Public reference tables have no workspace ID. They are immutable after validation and contain only redistributable merchant facts, templates and adapter definitions.

| Table | Columns / keys |
|---|---|
| public_packs | id, pack_key unique, kind, publisher |
| public_pack_versions | id, pack_id, version, schema_version, checksum, license_identifier, provenance, manifest JSONB, validation_status; unique pack/version |
| public_merchant_versions | id, pack_version_id, merchant_key, canonical_name, merchant_type_id, country_code?, metadata JSONB; unique pack_version/merchant_key |
| public_merchant_aliases | id, merchant_version_id, normalized_alias, alias_text, geography?, provenance |
| workspace_pack_activations | pack_id, pack_version_id, activated_by, activated_at, deactivated_at?; one active version per workspace/pack |

Public bank profiles, category and rule templates can reside in validated manifest entries initially, materialized as private versioned records only on explicit adoption. Record source pack version and entry key on adopted records. Pack upgrades show diff and require approval; private edits are never overwritten. Public packs cannot contain personal history, transaction embeddings or executable plugins. License and provenance validation is required before distribution. Rollback switches activation or creates new private versions, preserving history; never mutate old versions in place.

## 13. Learning, AI and future features

### P1: history and recommendations

`confirmed_history_stats` (workspace, payee, category, currency, optional account, amount_band, count, last_confirmed_at, aggregation_version) is a rebuildable projection from current confirmed decisions; use an explicit unknown-band key and NULLS NOT DISTINCT uniqueness for nullable dimensions. Avoid increment-only counters that double-count corrections or undo; rebuild affected groups or use idempotent deltas. Amount bands are versioned and currency-specific.

`recommendations` (kind, evidence, proposed_change JSONB, status, reviewed_by?, reviewed_at?) stores suggestions for aliases, rules, missing categories, overlapping categories and frequent corrections. Approval invokes ordinary validated commands, not arbitrary JSON writes.

### P2: optional ML and embeddings

| Table | Columns | Constraints / intent |
|---|---|---|
| model_versions | provider, model_key, artifact_digest, task, feature_schema_version, config JSONB, license, created_at | Workspace-scoped trained model metadata; optional public model catalog separate |
| transaction_embeddings | transaction_id, source_revision, model_version_id, dimensions, embedding, created_at | Unique transaction/revision/model; sensitive private derived data |
| payee_embeddings | payee_id, source_revision, model_version_id, dimensions, embedding, created_at | Private merchant vectors; separate public vectors if ever needed |
| evaluation_runs | model_version_id?, dataset_ref, split_strategy, config, metrics JSONB, created_at | Accuracy, coverage, latency, F1, abstentions; no real fixtures in repository |

Use pgvector only once benchmark benefit is demonstrated. Choose model dimension after selecting embedding model; use model-specific dimension-constrained columns/tables or partial expression indexes, not a single incompatible ANN index across dimensions. Start with exact similarity under workspace/model filters; add HNSW only if profiling justifies it and verify filtered recall. Never retrieve another workspace's data. Embeddings are invalidated when input revision/model changes and deleted with source records. Model artifacts and evaluation datasets follow source retention; do not train on unconfirmed predictions. Compare lexical matching, history, TF-IDF/logistic regression and LLMs on identical held-out datasets (chronological and unseen merchant). 95% auto-accept precision is a proposed target with coverage reported, not an achieved result.

P2 splits: `transaction_splits` (transaction_id, category_id, amount, position, memo?) with unique transaction/position and same currency as parent. Enforce sum equals signed parent amount and compatible signs in a locked atomic replacement operation; a row CHECK cannot validate a cross-row sum. Add deferred constraint trigger if direct database writes must be defended. Define split-level classification/export semantics before implementing; do not count parent and splits twice. No item-level inference from bank statements.

## 14. Representative PostgreSQL DDL (illustrative subset)

This is a design sketch, not an executable standalone migration; referenced tables and constraints must be created in dependency order. UUIDs are supplied by application; timestamps use database defaults where shown.

```sql
CREATE TABLE transactions (
    id uuid PRIMARY KEY,
    workspace_id uuid NOT NULL REFERENCES workspaces(id),
    account_id uuid NOT NULL,
    transaction_date date NOT NULL,
    value_date date,
    original_description text NOT NULL,
    normalized_description text NOT NULL,
    normalization_version text NOT NULL,
    amount numeric(20,8) NOT NULL CHECK (amount <> 'NaN'::numeric),
    currency_code char(3) NOT NULL REFERENCES currencies(code),
    transaction_type text NOT NULL CHECK (transaction_type IN
        ('expense','income','transfer_candidate','refund','fee','unknown')),
    transaction_type_method text NOT NULL CHECK (transaction_type_method IN
        ('user','payee_default','profile_pattern','fallback')),
    external_id text,
    external_id_namespace text,
    fingerprint bytea NOT NULL CHECK (octet_length(fingerprint) = 32),
    fingerprint_version smallint NOT NULL,
    payee_id uuid,
    payee_resolution_method text,
    current_decision_id uuid,
    classification_locked boolean NOT NULL DEFAULT false,
    revision bigint NOT NULL DEFAULT 1 CHECK (revision > 0),
    archived_at timestamptz,
    reversed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (workspace_id, id),
    UNIQUE (workspace_id, account_id, id),
    FOREIGN KEY (workspace_id, account_id, currency_code)
        REFERENCES accounts(workspace_id, id, currency_code),
    FOREIGN KEY (workspace_id, payee_id) REFERENCES payees(workspace_id,id),
    CHECK ((external_id IS NULL) = (external_id_namespace IS NULL)),
    CHECK (transaction_type <> 'expense' OR amount < 0),
    CHECK (transaction_type <> 'income' OR amount > 0),
    CHECK (NOT classification_locked OR current_decision_id IS NOT NULL)
);
CREATE UNIQUE INDEX ux_transaction_external_id
    ON transactions(workspace_id, account_id, external_id_namespace, external_id)
    WHERE external_id IS NOT NULL AND reversed_at IS NULL;
CREATE INDEX ix_transaction_overlap
    ON transactions(workspace_id, account_id, fingerprint_version, fingerprint)
    WHERE reversed_at IS NULL;
CREATE INDEX ix_transaction_review_date
    ON transactions(workspace_id, transaction_date DESC, id DESC)
    WHERE archived_at IS NULL AND reversed_at IS NULL;
-- Add after classification_decisions exists with matching unique key:
ALTER TABLE transactions ADD CONSTRAINT fk_current_decision
    FOREIGN KEY (workspace_id, id, current_decision_id)
    REFERENCES classification_decisions(workspace_id, transaction_id, id);
```

The application validates currency minor units before binding amounts; database validation of scale beyond declared precision is not sufficient. Add consistent check constraints to all status and role fields. Migrations must include all omitted tables, constraints and seed data before use.

## 15. Index and query strategy

| Query | Proposed index |
|---|---|
| Review list by workspace/date | transactions(workspace_id, transaction_date DESC, id DESC) partial active |
| Account history | transactions(workspace_id, account_id, transaction_date DESC, id) |
| Payee transaction history | transactions(workspace_id, payee_id, transaction_date DESC) |
| Exact or prefix alias | payee_aliases(workspace_id, normalized_alias text_pattern_ops), active partial |
| Fuzzy alias P1 | GIN trigram index on normalized_alias plus workspace filter; benchmark |
| Category children | categories(workspace_id, parent_id) |
| Decision history | classification_decisions(workspace_id, transaction_id, sequence_no DESC) |
| Pending duplicate review | duplicate_candidates(workspace_id, status, source_row_id) |
| Next job | jobs(created_at, id) partial status queued |
| Remembered default | payee_defaults(workspace_id, payee_id, direction), enabled partial |
| Not yet exported | export_items(workspace_id, transaction_id, batch_id) |
| Run progress | classification_run_items(workspace_id, run_id, status) |
| Export retrieval | export_batches(workspace_id, created_at DESC, id) |

Use keyset pagination with stable tie-break ID. Review queue can join current decision and transaction; materialize only if profiling demonstrates need. Keep workspace predicates on private queries. Analyze EXPLAIN plans on synthetic representative workloads; avoid premature partitioning, warehouse schemas and redundant indexes. Queue claim query must not expose financial data to API users; workers use separate limited credentials.

## 16. Privacy, retention and migrations

Purge workflow requires authorized preview, reauthentication, durable operation status, blocked concurrent writes, scoped artifact deletion retries and derived-data invalidation. Keep minimal nonfinancial purge bookkeeping sufficient to prevent resurrection on restore; exact storage and backup restore ledger design remain ADR-008 work. Do not report deletion complete until live stores and artifacts are reconciled; disclose backup expiry separately.


Application authorization is mandatory P0. Consider PostgreSQL RLS as P1 defense in depth before multi-user release: use non-owner runtime roles, transaction-local workspace context and default-deny policies; test pooled connections, background workers and attempted cross-workspace reads/writes. Migration role separate from runtime role; do not grant ordinary app clients direct DB access. No public DB port. Local mode still requires session/CSRF/origin protections as described in architecture.

Proposed retention defaults (not approved): temporary raw file bytes removed after successful import commit or canceled preview, failed/inactive upload files after 7 days; export files expire after 7 days; retain raw rows, financial records, rules and classification evidence until explicit deletion; finished job records/logs 30 days, idempotency records (once introduced) 7 days subject to documented retry window. Retain minimal non-sensitive operation identities longer where necessary to prevent repeated effects. Never expire a file still required by a job. Explicit purge must cover raw rows, artifacts, decisions, feedback, snapshots, derived statistics, embeddings and trained private models as applicable. If source deletion would break lineage for retained transactions, require explicit policy and preview; full workspace purge removes all workspace data and files. Backups may retain deleted data until backup expiration; document encrypted storage and backup retention. Do not claim database encryption by default.

Use Alembic revisions in dependency order: (1) workspace/reference/account; (2) profiles/import/transactions/lineage; (3) merchant/category/rules and classification circular FKs; (4) jobs/review/export/audit; (5) taxonomy registry, public packs and learning; (6) optional AI, splits and idempotency for the public API. Exact ordering may move jobs ahead of imports to satisfy dependencies. Use expand/backfill/validate/contract for breaking changes; test fresh install and upgrade from previous supported release. Back up before destructive migrations; forward fix or tested restore, not unverified downgrade. Update schema documentation alongside migration PRs.

## 17. Verification and traceability

| Requirement | Database evidence / acceptance test |
|---|---|
| FR-001–005 | Versioned profile, raw row, account currency; exact reimport creates zero new rows; count matching proposes the correct rows and identical purchases survive; reversal restores the prior state and releases the file claim; reconcile counts and totals |
| FR-006–009 | Type independent of category; merchant aliases and category tree; cycle and cross-workspace reference rejected |
| FR-010–014 | Rule versions, deterministic priority, conflict review; CAD 8.75 suggests snacks; CAD 15 and USD do not; manual correction survives rerun; stale revision rejected; undo auditable |
| FR-033 | One enabled default per payee/direction/account; a contextual rule wins; confirmed decisions untouched; disabling stops future use |
| FR-034–035 | Reversal with confirmed, exported and shared transactions; retry of rejected rows; second export contains only new transactions; voided batch makes them eligible again |
| FR-036–037 | Pending rows counted, none created; the posted version imports once; bank category never auto-accepts |
| FR-015 | Export snapshot stays consistent after later edit; target import verified with synthetic fixture |
| FR-016–020 | Confirmed-only projections rebuild correctly after corrections and undo; fuzzy ambiguity and recommendations require review |
| FR-021–023 | Adapter mapping, workspace isolation, pack activation/rollback and private override preservation |
| FR-024–026 | Model/version-scoped retrieval, deletion propagation, held-out benchmark and AI-disabled operation |
| FR-027–028 | Exact split totals and workspace-scoped durable automation contracts when implemented |

Run PostgreSQL integration tests for simultaneous commits, duplicate source IDs, interrupted jobs, a correction made while classification runs, cross-tenant FKs, category cycles, competing reviews, backup/restore and migration upgrade. Test 10,000-row import and non-AI classification against architecture's proposed 60-second target on documented hardware. No test results yet. Public tests use synthetic transactions only.

Additional FR-029–032 verification (P1/P2): composite scheme/version/code integrity, same-workspace sources, malformed raw code retention, absent datasets, distinct reported/inferred evidence, immutable release snapshots, ambiguous crosswalks and authorized purge. P0 migrations create no taxonomy tables and seed only the original starter categories; P1 creates the registry before assertions, crosswalks and payee assertions.

## 18. Decisions to review before implementation

| Topic | Proposed decision / unresolved issue |
|---|---|
| Scope and identity | Single authenticated local workspace P0; identity provider/session design still open |
| Currency | Fixed account currency CAD/USD first; no FX or mixed-currency accounts yet |
| Duplicate strategy | Exact file claim; trusted external IDs only; count matching with one-step confirmation; reversible imports |
| Category semantics | Stable key and adjacency list; kind vocabulary and transfer state need API alignment |
| Rule ordering | Account-specific before workspace-wide then priority, all above remembered payee defaults; confirm desired precedence |
| History | Append-only events + current pointer; explicit undo and purge |
| Raw artifacts | Managed local storage abstraction; exact encryption and retention policy pending security ADR |
| Jobs | P0 single in-application worker; fencing before a second worker; file limits require tests |
| Public knowledge | Versioned public facts + private overlays; licensing review pending |
| AI | P2 only; model and vector dimensions not selected |
| Money Manager Ex | Actual import mapping and round-trip unverified |

## 19. Next deliverable

Next: begin M0 in the [Roadmap](Transaction_Classification_Development_Roadmap.md). See [Open Decisions](Open_Decisions.md) for remaining contract and implementation gates.
