# Transaction Classification — Settings Storage (Database Design)

**Draft v0.9.4 | 2026-12-17 | The file with `users`, `accounts` and `app_settings` exists and can be upgraded; the other tables do not exist yet**

## 1. One small file

The program keeps one SQLite file with the user's settings. **No table holds a transaction, a bank row, a balance or an export.** A test checks this against the schema (DB-01).

| Question | Answer |
|---|---|
| Where | The user's application data folder, for example `%LOCALAPPDATA%\TransactionClassification\settings.db` on Windows. The program creates this folder so that other users cannot read it ([Security](Transaction_Classification_Security_and_Privacy_Design.md) §4) |
| How big | Usually well under a few megabytes |
| Back it up | Copy the file while the program is closed, or use "Export settings" |
| Move to another computer | Copy the file or import the exported settings |
| Delete everything | Delete the file |

It is still private: payee names can include friends, an employer or a doctor. It is not encrypted by the program. It relies on the user's computer account and, where switched on, on disk encryption such as BitLocker.

**Why SQLite:** it is part of Python, needs no server, and one person changes a few settings a month. The reasons for leaving PostgreSQL are in ADR-016.

## 2. Tables

**Every setting belongs to a user** ([ADR-020](adr/ADR-020-ready-for-several-users-later.md)). Today there is exactly one, the local user. It is created with the file and has an ID, but no name. Every table except `users` has a `user_id`, which is part of its key; the list below does not repeat it. "Unique" always means unique for one user. A link to another table includes the `user_id`, so that the database refuses a link between two users. The user ID is never part of a transaction number, an exported file or exported settings.

Tables are added with the features that use them.

```mermaid
erDiagram
    ACCOUNTS }o--o| IMPORT_PROFILES : "usually uses"
    CATEGORIES |o--o{ CATEGORIES : "parent"
    PAYEES ||--o{ PAYEE_ALIASES : "recognized by"
    PAYEES ||--o{ PAYEE_CATEGORIES : "may be"
    CATEGORIES ||--o{ PAYEE_CATEGORIES : ""
    PAYEES ||--o{ PAYEE_DEFAULTS : "always"
    CATEGORIES ||--o{ PAYEE_DEFAULTS : ""
    ACCOUNTS |o--o{ PAYEE_DEFAULTS : "only for"
    CATEGORIES ||--o{ RULES : "sets"
    ACCOUNTS |o--o{ RULES : "only for"
    CATEGORIES ||--o{ BANK_CATEGORY_MAPPINGS : ""
```

| Table | Columns | Rules |
|---|---|---|
| `users` | id, preferences_revision, bank_categories_revision | One local user. No name, address or password. `preferences_revision` is one revision for all preferences in `app_settings`, and `bank_categories_revision` one for everything in `bank_category_mappings` |
| `accounts` | id, reference_key, name, institution, currency_code, import_profile_id?, changeover_date?, is_imported, is_active, revision | `reference_key` and `name` unique. The database refuses to change a `reference_key`. `revision` grows with every change (API Specification §2); other tables that the page can edit get one too. `import_profile_id` follows in M2. `name` is the exact name in the budget program. `is_imported` is false for accounts that exist only there, such as a credit card paid from here |
| `import_profiles` | key, name, is_active, revision, kind | The user's own layouts. `kind` is `bank` for bank files, or `history` for exports of budget programs (Import Profiles §7.1). Key and name are unique over both kinds; the key and the kind never change. Switched off, never deleted. Layouts that come with the program are files in `packs/` and are not stored here; they cannot be changed, only copied. |
| `import_profile_versions` | key, version, definition | Every saved version of a layout, as its checked JSON document (Import Profiles §7). A version never changes; a change adds the next one, and the newest is used |
| `target_profiles` | key, program, program_key, format, is_active, revision | The user's own target profiles (Export Design §2.3), with the same rules as `import_profiles`. `program_key` is the name as it is compared, as for payees, and unique for each format. Key and format never change. Profiles that come with the program are files in `packs/` and are not stored here |
| `target_profile_versions` | key, version, definition | Every saved version, as its checked JSON document. A version never changes |
| `categories` | id, template_key?, parent_id?, name, name_key, description, kind, is_active, revision | `name_key` as for payees. Unique under the parent, with one index for main categories and one for the others: in a single one, SQLite would accept the same main category twice, because it treats two `NULL` values as different. Kind is expense, income, transfer or neutral; the link to the parent includes it, so the database refuses a parent of another kind. The program checks that there are only two levels. No colon and no square brackets in names (Export Design §7.1) |
| `payees` | id, name, name_key, kind, ask_each_time, is_active, revision, merchant_type? | `name_key` is the name in lower case, with single spaces and one form of Unicode, and it is unique: SQLite itself ignores case only for letters without accents. Kind is merchant, person, payment_service, own_account, cash or other; a bank or an employer is other. `ask_each_time` starts as true for a person and a payment service. The texts of a payee that is switched off match no rows. `revision` also counts changes of its texts. `merchant_type` is a key from Taxonomy Design §3.1, or `NULL` if none was chosen. The table refuses one for a person, an own account and cash. The program checks the key, so that a new one needs no new table |
| `payee_aliases` | id, payee_id, institution, match, text | Match is `exact`, `prefix` or `contains`. Institution and text are saved as they are compared: in lower case and with single spaces. Institution, match and text are unique together for a user. A text for all banks has an empty institution, never `NULL`: SQLite treats two `NULL` values as different and would accept the same text twice. The program saves an empty institution only if all banks were chosen; an empty bank name is refused. A prefix and a `contains` text have at least two characters. That a `contains` text and a prefix with fewer than five characters match whole words only is a rule of the program (Engine Design §5.1), not of the table |
| `payee_categories` | payee_id, category_id | Possible categories of a payee; used as suggestions. All columns together are the key, so there is no order. The links refuse to delete a category that a payee has. The revision of the payee counts changes |
| `payee_defaults` | id, payee_id, direction, account_id?, transaction_type, category_id, layout_type, is_active, created_on | "Always for this payee", or the default that is only filled in if the payee has `ask_each_time`. One per payee, direction and account, also counting those that are switched off, with one index for all accounts and one for a single account, for the same reason as for categories. `layout_type` is the type that the bank's layout gave the row for which the user made the choice (Engine Design §8.1). `created_on` is the day on which the user chose type and category. The revision of the payee counts changes |
| `rules` | id, name, name_key, account_id?, conditions, category_id, priority, mode, is_active, revision | Conditions are checked JSON (Engine Design §7), with amounts as decimal text. The name is unique for a user, as for payees, because messages name the rule. An empty account means a general rule. Priority is `high`, `normal` or `low`. Mode is `suggest` or `automatic` |
| `bank_category_mappings` | institution, bank_category, category_id | Institution and bank category together are the key. Both are saved as they are compared: in lower case and with single spaces. Neither can be empty, so an account without a bank name has none |
| `app_settings` | key, value | `preferred_target` (the key of a target profile, or empty), `theme` (`harbor`, `evergreen`, `plum`) and `color_mode` (`system`, `light`, `dark`). A value that this version does not know counts as the default. |

IDs are UUIDs stored as text. Dates are `YYYY-MM-DD`. Amounts appear in one place only, as limits inside rule conditions, and are stored as decimal text, never as floating-point numbers.

### The reference key of an account

`reference_key` is part of every transaction number (Export Design §3), so it must never change. It is suggested when the account is created, for example `example-us-checking`, and cannot be edited afterwards. Renaming the account changes only `name`. If the settings file is lost, create the account again with the same reference key and the numbers stay the same. The key is therefore shown on the account page and included in the exported settings. Do not put a real account number in it; the program refuses keys with five or more digits in a row (API Specification §4.1).

## 3. Integrity

- Foreign keys are switched on for every connection, and tables are `STRICT`, so that SQLite refuses a value of the wrong type.
- A category that is in use can be archived or merged into another one, not deleted. Merging moves everything that uses it, raises the revision of each payee that changes, and deletes the category, in one transaction: all or nothing. This concerns `payee_categories`, `payee_defaults`, `bank_category_mappings` and `rules`.
- An archived category cannot be chosen for a payee, but a payee that has it already keeps it.
- A payee default or rule must get an active category that suits its type. One whose category was archived later keeps it, but makes nothing ready. Saving a choice together with a new payee and its identifying text is one transaction: all or nothing.
- A rule's account, payee and category are stored by ID and checked when the rule is saved. One that was archived or switched off later can stay, but not be chosen again; a condition can also name a payee or account that is switched off. The database protects the category and the account of a rule. Payees and accounts in conditions are inside the JSON, so the program itself refuses to delete a payee that a rule uses.
- `secure_delete` is switched on for every connection, so that deleted and replaced values are overwritten in the file (Security §7). The default depends on how SQLite was built.
- A payee can be switched off, or deleted together with its texts and choices.
- If an account gets another bank name and takes its texts along, the account, the texts, the mapped categories of the bank and the new revisions are saved in one transaction: all or nothing. A text that another payee has at the new bank stays where it is, and so does a mapped category for which the new bank has another one; that is not an error.
- One program instance uses the file at a time.
- A new file gets its name only when it is complete, so a start that was cut off leaves no half file.
- If the file cannot be used, the program does not start. Starting with empty settings would look as if everything were lost.

## 4. Upgrades

Alembic migrations are part of the release. At the start, the program compares versions:

| File is | Action |
|---|---|
| Current | Open |
| Older | Upgrade it as described below, and tell the user where the copy of the old file is |
| Newer than the program | Do not open; explain that a newer version is needed |
| Damaged | Do not change it; explain how to use a copy |

An upgrade works on another file, so the settings stay as they were until the last step:

1. Copy the file to `settings.new` and run the migrations there, all in one transaction.
2. Check the result: undamaged, every link valid, the same local user.
3. Save the old file as `settings-before-<number>.db`. The number is the new version of the tables, for example `0002`. If the name is taken, `-2` is added; a copy is never overwritten.
4. Replace `settings.db` in one step. Then delete all copies except the last three.

If a step fails, the program explains it and does not start. The old file is unchanged, and no copy is added. To go back to a copy, close the program, rename the copy to `settings.db` and use the earlier version of the program.

**Rules for migrations**

- A migration never changes after it was used. A new one gets the next number.
- SQLite changes most tables by replacing them. Links are switched off during the migrations, because SQLite would otherwise delete every row that links to the replaced table without an error. Triggers of a replaced table are gone and must be created again.
- Every version of the tables has a file with invented settings in `fixtures/synthetic/settings/`. It never changes either. A test fails if one is missing, and every later version must be able to upgrade all of them.

## 5. Exported settings

A readable JSON file with a schema version, for moving and sharing. The user picks what to include: categories, profiles, rules, payees, choices, accounts. **For sharing with others, only categories, profiles and rules without payee names are selected at first.** Importing shows what would be added or changed before it happens, and never replaces something silently.

## 6. Tests

| ID | Check |
|---|---|
| DB-01 | The schema contains no table or column for transactions, and after a full session the file contains none of the marker texts used in the test files |
| DB-02 | Migrations run from empty and from every released version; the copy is made before the settings are replaced |
| DB-03 | Foreign keys, uniqueness and allowed values are enforced by the database |
| DB-04 | Merging or renaming a category keeps every choice, rule and mapping that used it |
| DB-05 | Payee, identifying text and "always" choice are saved together or not at all |
| DB-06 | Export settings, import into an empty file: the same classification results and the same transaction numbers |
| DB-07 | A newer or damaged file is left untouched |
| DB-08 | A saved layout version never changes, and a layout is never deleted |

## 7. Later

**Different names in two budget programs** (P1): if someone uses two at once, a table can hold another name per target for accounts and categories. Until then, the names are those of the one program in use.

Other P1 ideas need little storage: code lists and category references (FR-029, FR-031) are read-only files shipped or installed separately. Suggestions from past choices (FR-016) read an export of the budget program in memory. If an AI experiment (P2) needs an index, it is built in memory from the same export, or the decision to store it goes through a new record, because embeddings of transactions are financial data.
