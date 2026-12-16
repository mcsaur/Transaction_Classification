# Financial Transaction Classification Engine — Import Profiles

**Draft v0.5 | 2026-12-15 | Simplii and USAA layouts checked against real downloads; profiles not yet implemented**

This document describes each supported bank file and how it becomes canonical transactions. It governs bank-specific details. [Engine Design](Transaction_Classification_Engine_Design.md) governs classification, [Database Design](Transaction_Classification_Database_Design.md) governs storage.

All sample rows are invented. Never paste rows from a real statement here.

## 1. Two different things: format and profile

- A **format** is the kind of file. P0 reads CSV only, with one CSV reader for every bank.
- A **profile** describes one bank's layout: which column means what, how dates and amounts are written, and which texts reveal the transaction type.

Simplii and USAA both use CSV, so they need two profiles and no second reader. A bank with another CSV layout needs only a profile, made in the mapping wizard. QFX, Excel and other file types need a new reader and come later (FR-021).

| | Simplii | USAA |
|---|---|---|
| Columns | `Date, Transaction Details, Funds Out, Funds In` | `Date, Description, Original Description, Category, Amount, Status` |
| Date | `MM/DD/YYYY` | `YYYY-MM-DD` |
| Amount | Two unsigned columns, exactly one filled | One signed column, negative is money out |
| Row order | Oldest first | Newest first |
| Pending rows | Not present | Marked in `Status` |
| Bank's own category | No | Yes |
| Cleaned payee name | No | Yes, in `Description` |
| Transaction ID | No | No |
| Account or currency in the file | No | No |
| Account currency | CAD | USD |

## 2. Column roles

A profile assigns each column one role. Unassigned columns stay in the raw source row.

| Role | Required | Use |
|---|---|---|
| `transaction_date` | Yes | With an explicit date format; never guessed |
| `original_description` | Yes | Bank's unedited text; used for matching, type patterns and overlap detection |
| `amount`, or `money_out` and `money_in` | Yes | Converted to one signed amount; money out is negative |
| `bank_payee` | No | Bank's cleaned name; a suggestion when creating a payee |
| `bank_category` | No | Bank's category; a suggestion, and evidence for type where the profile says so |
| `status` | No | Separates pending from posted rows |
| `external_id`, `currency`, `value_date` | No | Used when the bank supplies them |

Header names are compared after trimming spaces and ignoring case, because Simplii puts spaces around its names. Values are trimmed for use; the raw row keeps them unchanged.

## 3. Rules for every bank

**Pending rows are skipped.** A pending row can change its text, amount and date when it posts, so importing it would create a transaction that its posted version does not match. Skipped pending rows are counted and shown in the preview, do not block the import and are not errors. The posted version arrives with a later download.

**Overlap uses the bank's original text only.** The cleaned payee name and category can change between downloads of the same transaction. They are never part of the fingerprint.

**The user picks the account, and the app checks it.** Neither bank names the account in the file, and two USAA accounts produce identical layouts and file names. Before commit, compare the file with the history of every account in the workspace. If it matches another account better than the chosen one, warn and ask. The first import of an account cannot be checked this way, so the preview shows the account name and currency prominently.

**Type comes from patterns first, then from the profile's fallback.** See Engine Design §4.1. Each profile sets its own fallback for money out and money in.

## 4. Simplii profile

```csv
Date, Transaction Details, Funds Out, Funds In 
10/02/2026,POS MERCHANDISE EXAMPLE GROCER,41.23,
10/02/2026, POS PURCHASE EXAMPLE STREAM,12.34,
10/05/2026, INTERAC E-TRANSFER RECEIVE Sample Person,,111.00
10/06/2026,RETAIL PURCHASE RETURN EXAMPLE HARDWAR,,22.22
10/07/2026, POS PURCHASE EXAMPLE APP 9.00 USD@1.40000000,12.60,
```

Details to handle:

- Some descriptions start with a space. Each row ends with a comma when `Funds In` is empty.
- The text starts with a mechanism such as `POS MERCHANDISE`. Strip it from the matching text and keep it as evidence.
- After `POS MERCHANDISE`, the merchant name is cut to 15 characters, so `EXAMPLE HARDWARE` arrives as `EXAMPLE HARDWAR`. Aliases for this bank often need to match the start of a name (Engine Design §5.1).
- Purchases in another currency contain text such as `9.00 USD@1.40000000`. Strip it from the matching text and keep it as evidence. The CAD amount is the transaction amount.
- Some subscriptions add a different reference every month. Match the start of the name.

Type patterns, first match wins:

| Original description starts with | Type |
|---|---|
| `POS REFUND`, `RETAIL PURCHASE RETURN` | `refund` |
| `CURRENT CREDIT ADJUSTMENT` (a reversed payment) | `refund` |
| `NSF FEE` | `fee` |
| `INTERNET BILL PAYMENT` followed by a card network name | `transfer_candidate` (card payment) |
| `ABM DEPOSIT`, `ABM WITHDRAWAL` | `transfer_candidate` (cash, see OD-25) |
| `INTEREST` | `income` |

Fallback, set by the owner: **money out is `expense`, money in is `income`**. This includes e-transfers sent and received. Both are shown as assumed. Type alone does not choose a category, so these rows still go to review until a payee is remembered.

## 5. USAA profile

```csv
Date,Description,Original Description,Category,Amount,Status
2026-12-14,"EXAMPLE BAKERY                   121426","EXAMPLE BAKERY                   121426",Category Pending,-3.33,Pending
2026-12-11,"Example Pets","EXAMPLE PETS #100        SAMPLEVILLE  ON",Pet Food & Supplies,-44.44,Posted
2026-12-10,"USAA Transfer","USAA FUNDS TRANSFER CR",Transfer,222.00,Posted
2026-12-08,"Sample St Sampleville","90000001 SAMPLE ST       SAMPLEVILLE  ON",Cash,-77.77,Posted
2026-12-08,"ATM Fee Rebate","ATM REBATE",Atm Fee,1.11,Posted
```

Details to handle:

- Import only rows whose `Status` is `Posted`. Skip `Pending`. Any other value is an error the user sees.
- `Original Description` is the matching text. `Description` is `bank_payee`.
- Card rows use fixed positions in 40 characters: merchant (25), city (13), region (2). Split them before collapsing spaces. The city position may hold a phone number or website instead.
- Remove changing references from the matching text: text after `*` in order numbers, and masked numbers such as `***********0000`. Keep them as evidence.
- `Category Pending` and `Uncategorized` mean the bank has no category. A posted row can still say `Category Pending`.
- The bank's categories are useful but sometimes wrong, so they only suggest.
- Cash withdrawals have no keyword in the text. The bank's `Cash` category is the only signal.
- Amounts are in USD, including purchases made in Canada.

Type patterns, first match wins:

| Field | Condition | Type |
|---|---|---|
| Original description | starts with `USAA FUNDS TRANSFER` | `transfer_candidate` |
| Original description | starts with `ATM REBATE` | `refund` (of a bank fee) |
| Bank category | is `Cash` | `transfer_candidate` |
| Bank category | is `Credit Card Payment` | `transfer_candidate` |
| Bank category | is `Income` or `Interest Income` | `income` |

Do not use the bank category `Transfer` as a type pattern: it was seen on an ordinary purchase. Fallback: money out is `expense`; money in is `unknown`, because it is usually a merchant refund.

A transfer between two USAA accounts appears once in each file, with opposite signs. Both rows are kept, one per account, and filed under a transfer category. Linking them as a pair is P1 (FR-018).

## 6. Profile file

Profiles are versioned data, not code. The shipped Simplii and USAA profiles live in `packs/import-profiles/`. Shape of the USAA profile (shortened; the schema is finalized in M2-01):

```json
{
  "schema_version": 1,
  "key": "usaa-bank-csv",
  "format_key": "csv",
  "header": ["Date", "Description", "Original Description", "Category", "Amount", "Status"],
  "columns": {
    "transaction_date": {"name": "Date", "format": "YYYY-MM-DD"},
    "original_description": {"name": "Original Description", "fixed_width": [25, 13, 2]},
    "bank_payee": {"name": "Description"},
    "bank_category": {"name": "Category", "empty_values": ["Category Pending", "Uncategorized"]},
    "amount": {"name": "Amount", "money_out": "negative"},
    "status": {"name": "Status", "import": ["Posted"], "skip": ["Pending"]}
  },
  "type_patterns": [
    {"field": "original_description", "op": "starts_with", "value": "USAA FUNDS TRANSFER", "type": "transfer_candidate"},
    {"field": "bank_category", "op": "eq", "value": "Cash", "type": "transfer_candidate"}
  ],
  "type_fallback": {"money_out": "expense", "money_in": "unknown"}
}
```

The header list lets the app recognize the file and suggest the profile. A header that matches no profile opens the mapping wizard. A changed header never imports with the old profile silently.

## 7. Adding another bank

1. Open the file in the mapping wizard and assign column roles, date format and sign.
2. Check the preview: dates, signs, totals of money in and out, and how many rows each type method decided.
3. Add type patterns for texts that fell back wrongly. Saving creates a new profile version.
4. To contribute a profile, write an invented sample file and expected results. Real rows are never accepted.

## 8. What the owner's files showed

Counts only, from 621 rows: about three and a half months of one Simplii account and six weeks of two USAA accounts.

| Question | Result |
|---|---|
| Rows with unknown type under the v0.4 rules | 91 |
| Rows with unknown type under the profiles above | 3, all USAA money in, plus 7 pending rows skipped |
| USAA rows that move money between USAA accounts | 45 of 224 |
| USAA posted rows with a usable bank category | 208 of 217 |
| Simplii `POS MERCHANDISE` names cut at 15 characters | 140 of 215 |
| Simplii: distinct names after simple cleanup; names covering 80% of rows | 125; 57 |
| Identical rows on one day that look like real repeat transactions | Present in both banks, so count matching is needed |

These counts test type identification only. They say nothing about category accuracy. A full year would give a better picture of yearly bills.
