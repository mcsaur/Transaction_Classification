# Transaction Classification — Import Profiles

**Draft v0.9.4 | 2026-12-22 | Simplii and USAA layouts checked against real downloads; both profiles work, with type patterns**

This document describes each supported bank file and how its rows become transactions in the open session. [Engine Design](Transaction_Classification_Engine_Design.md) covers classification, [Export Design](Transaction_Classification_Export_Design.md) the output.

All sample rows are invented. Never paste rows from a real statement here.

## 1. Two different things: format and profile

- A **format** is the kind of file. P0 reads CSV only, with one CSV reader for every bank.
- A **profile** describes one bank's layout: which column means what, how dates and amounts are written, and which texts reveal the transaction type.

Simplii and USAA both use CSV, so they need two profiles and no second reader. A bank with another CSV layout needs only a profile, made on the mapping screen. QFX, Excel and other file types need a new reader and come later (FR-021).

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

A profile assigns each column one role. Unassigned columns are ignored.

| Role | Required | Use |
|---|---|---|
| `transaction_date` | Yes | With an explicit date format; never guessed |
| `original_description` | Yes | Bank's unedited text; used for recognizing payees, type patterns and the transaction number |
| `amount`, or `money_out` and `money_in` | Yes | Converted to one signed amount; money out is negative |
| `bank_payee` | No | Bank's cleaned name; a suggestion when creating a payee, without the city (§7) and not for people |
| `bank_category` | No | Bank's category; a suggestion, and evidence for type where the profile says so |
| `status` | No | Separates pending from posted rows |
| `external_id`, `currency`, `value_date` | No | Used when the bank supplies them |

Header names are compared after trimming spaces and ignoring case, because Simplii puts spaces around its names. Values are trimmed for use; the original text is shown unchanged.

## 3. Rules for every bank

**Pending rows are skipped.** A pending row can change its text, amount and date when it posts. Its number would change too, and the budget program would keep both versions. Skipped rows are counted and shown, and are not errors. The posted version arrives with a later download.

**The transaction number uses the bank's original text only.** The cleaned payee name and category can change between downloads of the same transaction ([Export Design](Transaction_Classification_Export_Design.md) §3).

**Overlapping downloads are normal.** If two open files of one account contain the same transaction, it is kept once. Across months, the budget program skips what it already has, if it can compare numbers (Export Design §5).

**The user picks the account.** Neither bank names the account in the file, and two USAA accounts produce identical layouts and file names. The wrong account gives wrong numbers and wrong entries, so the page shows account name, currency, date range and totals prominently before the export. The same file opened for two accounts gives a warning. Files that only overlap give none, because single equal rows, such as a monthly fee, can be real in both accounts.

**Type comes from patterns first, then from the profile's fallback.** See Engine Design §4.1. Each profile sets its own fallback for money out and money in.

**How a CSV file is read.**

- UTF-8, with or without a BOM, unless the layout names Windows-1252. The encoding is never guessed, because a wrong guess would change the text and with it the transaction numbers. A file with accents in UTF-8 is also refused for a layout with Windows-1252.
- Lines end with LF, CRLF or CR.
- **One line is one row.** A missing quotation mark makes only its own line invalid. Otherwise all rows up to the next quotation mark would silently become one. A bank that writes line breaks inside a text needs an extension first.
- The first line that is not empty is the header. If a bank writes other lines above it, such as its name, the layout says how many. They are left out without a look at them.
- A row needs exactly as many columns as the header. Lines with nothing but empty values are counted as empty, not as errors. Extra lines at the end of a file are shown as invalid rows, so that nothing disappears silently.
- From the header on, header, rows, invalid rows and empty lines add up to all lines. An invalid row is reported with its line and a reason.
- Amounts are digits with an optional sign and a decimal point, for example `-1234.56`. A layout can name the comma as decimal character instead; then a point is invalid. Thousands separators and currency signs are invalid for now. Too many decimals are invalid, never rounded (OD-07).
- Dates must match the format exactly, and the year is 1970 or later, so that `0026` is noticed.
- Limits: 20 MiB, 50,000 lines below the header, 100 columns and 2,000 characters per value (OD-20).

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
- The text starts with a mechanism such as `POS MERCHANDISE`. It is removed from the matching text; the original text still shows it. The words are `POS MERCHANDISE`, `POS PURCHASE`, `POS REFUND`, `RETAIL PURCHASE RETURN`, `INTERAC E-TRANSFER RECEIVE`, `INTERAC E-TRANSFER SEND`, `MISCELLANEOUS PAYMENTS`, `MISCELLANEOUS PAYMENTS EFT`, `INTERNET BILL PAYMENT`, `UTILITY BILL PAYMENT`, `EFT DEBIT`, `EFT CREDIT`, `PERSONAL LOANS`, `INSURANCE`, `INSURANCE EFT`, `NSF FEE`, `CURRENT CREDIT ADJUSTMENT`, `CURRENT CREDIT ADJUSTMENT EFT REVERSAL` and `INTEREST`. The longest one that fits is removed. If nothing follows them, the text stays. `ABM DEPOSIT` and `ABM WITHDRAWAL` stay, because their payee is Cash (§6).
- Automatic payments end with the word `CHEQUE`, although they are not checks. It is removed only after `MISCELLANEOUS PAYMENTS`, `EFT DEBIT`, `INSURANCE` and `UTILITY BILL PAYMENT`, also if `EFT` follows them.
- A store number such as `@ - 4133` at the end is removed. Other numbers stay.
- After `POS MERCHANDISE`, the merchant name is cut to 15 characters, so `EXAMPLE HARDWARE` arrives as `EXAMPLE HARDWAR`. Aliases for this bank often need to match the start of a name (Engine Design §5.1).
- Purchases in another currency contain text such as `9.00 USD@1.40000000`. It is removed from the matching text. The CAD amount is the transaction amount.
- Some subscriptions add a different reference every month. Match the start of the name.

Type patterns, first match wins:

| Original description starts with | Type |
|---|---|
| `POS REFUND`, `RETAIL PURCHASE RETURN` | `refund` |
| `CURRENT CREDIT ADJUSTMENT` (a reversed payment) | `refund` |
| `NSF FEE` | `fee` |
| `INTERNET BILL PAYMENT MASTERCARD`, `INTERNET BILL PAYMENT VISA` | `transfer_candidate` (card payment). Other bill payments stay spending |
| `ABM DEPOSIT`, `ABM WITHDRAWAL` | `transfer_candidate`, payee of the kind `cash` (see §6) |
| `INTERAC E-TRANSFER` | `transfer_candidate`, payee is the person named. `INTERAC E-TRANSFER RECEIVE` and `INTERAC E-TRANSFER SEND` suggest to ask each time and the kind "Person" (owner decision, 2026-12-24); the user says what it was for ([Taxonomy Design](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6.3) |
| `INTEREST` | `income` |

Fallback, set by the owner: **money out is `expense`, money in is `income`**. Both are shown as assumed. E-transfers have their own pattern, because money between friends is usually neither income nor spending. Type alone does not choose a category, so these rows still go to review.

### Quicken and Sage files from Simplii (for M8)

Simplii also offers files for Quicken (`.qfx`) and Sage 50 (`.aso`). Both are **the same OFX 1.02 file**; only one header line and the time differ. One reader covers both, if it recognizes the content (`OFXHEADER`) and not the file ending.

| Compared with the CSV file | OFX |
|---|---|
| Rows, dates, amounts | Equal, in the same order |
| Store names | Not longer: also cut to 15 characters |
| Start of the text | A code such as `EF9C` instead of words such as `POS MERCHANDISE` |
| Extra | Currency, account number, closing balance, a type and an ID for each row |

What follows from this:

- **CSV stays the first format.** OFX adds checks, not better names.
- **One format per account.** The texts differ, so the same transaction gets another number from CSV than from OFX. Changing the format of an account needs a new changeover date.
- **The account number can prevent the wrong account.** The page shows at most the last four digits. The full number is never saved, logged or exported.
- **The bank's ID is not used as it is.** It consists of the account number, the date and the position within the day. It would carry the account number into other programs, and it changes if the bank ever inserts a row. In two CSV downloads the order within each day stayed the same.
- **The type is only a hint.** `CHECK` is also used for automatic payments, and `POS` for refunds.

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
- Two kinds of rows use fixed positions. Split them before collapsing spaces:
  - **Card rows**: merchant (25), city (13), region (2). The city position may hold a phone number or website instead. `Description` often ends with the city, so it is removed there (§7). Counted by the owner on 2026-12-26: in 61 of 248 card rows, and no city was cut short. They are recognized by exactly 40 characters and two capital letters at the end. A row without a region is shorter and stays whole; the user corrects its payee by hand.
  - **Bank payments**, recognized by the 11 asterisks at position 29, not by their length of 43 or 39 characters: company (16), a space, purpose (10), a space, reference (15) that starts with `***********`. Only the company names the payee; the purpose is a word such as `PURCHASE` or `PAYROLL`.
  - All other rows are plain text.
- Changing references are removed from the matching text: order numbers after `*`, masked numbers such as `***********0000`, and the code after `BILL` in card bills. An order number or code is one word at the end with at least five letters and digits, one of them a digit. So the store in `PAYPAL *EXAMPLE` stays. If a code is missed, the start of the name still matches.
- Payments with Zelle start with `Zelle: `, which is removed, and then name the person. The bank's name is not suggested for them.
- `Category Pending` and `Uncategorized` mean the bank has no category. A posted row can still say `Category Pending`.
- The bank's categories are useful but sometimes wrong, so they only suggest.
- Cash withdrawals have no keyword in the text. The bank's `Cash` category is the only signal.
- Amounts are in USD, including purchases made in Canada.

Type patterns, first match wins:

| Field | Condition | Type |
|---|---|---|
| Original description | starts with `USAA FUNDS TRANSFER` | `transfer_candidate`. No payee from the layout: M5-01 handles these rows by pairing the two sides ([Export Design](Transaction_Classification_Export_Design.md) §4) |
| Original description | starts with `ATM REBATE` | `transfer_candidate`, payee of the kind `cash` (see §6) |
| Original description | starts with `Zelle` | `transfer_candidate`, ask each time, suggested kind `person`. The other side can be a friend or the user's own account |
| Original description | starts with `DEPOSIT@MOBILE` | `unknown`, ask each time: the bank says `Income`, but a deposited check can be anything, often a repaid expense (OD-37) |
| Bank category | is `Cash` | `transfer_candidate`, payee of the kind `cash` (see §6) |
| Bank category | is `Credit Card Payment` | `transfer_candidate` |
| Bank category | is `Income`, `Interest Income` or `Paycheck`, and money comes in | `income` |

Do not use the bank category `Transfer` as a type pattern: it was seen on ordinary purchases. Fallback, set by the owner (OD-23): money out is `expense`; money in is `unknown`, because it is usually a merchant refund.

**Payment services hide the store.** A row from a service such as PayPal names the service, not the store, and the bank usually has no category for it. Such a payee is asked about each time, like a person (`ask_each_time`), because one "always" choice would file every purchase under the same category. A default can be filled in and accepted or changed (OD-38). Card rows such as `PAYPAL *EXAMPLE` do name the store and are treated normally.

A transfer between two USAA accounts appears once in each file, with opposite signs. Both rows are kept, one per account, and filed under a transfer category. They are paired so that the QIF export can write one linked transfer ([Export Design](Transaction_Classification_Export_Design.md) §4).

## 6. Moving cash between accounts

Some people move money between banks or countries in cash: withdraw from one account, then deposit into another. **Neither step is spending or income.**

Rules in P0:

- Withdrawals, deposits and ATM rebates are `transfer_candidate` with the payee of the kind `cash`, whatever its name, and whichever machine was used. ATM rows name the machine's location, so without this every location would become its own payee.
- The starter category is `transfer.cash`. Choosing "always for this payee" once for money out and once for money in covers all later cash rows.
- An ATM rebate belongs with the withdrawal. The machine's fee is inside the withdrawn amount and the rebate returns it. Filing the rebate under bank fees would show a negative fee that was never recorded as a cost.
- A withdrawal and a deposit can be in different currencies. Both keep their own amount and currency. Nothing is converted.

**Do not match withdrawals to deposits one to one.** Several withdrawals can feed one deposit, deposits can follow days later, and sometimes only part of the cash is deposited. Cash that is not deposited was spent or is still in hand, and the bank files cannot say which. The user may file such an amount under a spending category; splitting one withdrawal between transfer and spending is P2 (FR-027).

P1 adds a cash summary for the open files: total withdrawn less rebates, and total deposited, side by side per currency. It helps the user notice cash spending that no category shows. 

## 7. Profile file

Profiles are versioned data, not code. The shipped ones live in `packs/import-profiles/`, each in a file named after its key. A profile contains only what the program uses today:

```json
{
  "schema_version": 1,
  "key": "usaa-bank-csv",
  "name": "USAA",
  "format_key": "csv",
  "header": ["Date", "Description", "Original Description", "Category", "Amount", "Status"],
  "columns": {
    "transaction_date": {"name": "Date", "format": "YYYY-MM-DD"},
    "original_description": {"name": "Original Description"},
    "bank_payee": {"name": "Description"},
    "bank_category": {"name": "Category", "empty_values": ["Category Pending", "Uncategorized"]},
    "amount": {"name": "Amount", "money_out": "negative"},
    "status": {"name": "Status", "import": ["Posted"], "skip": ["Pending"]}
  },
  "type_patterns": [
    {"field": "original_description", "op": "starts_with", "value": "USAA FUNDS TRANSFER", "type": "transfer_candidate"},
    {"field": "bank_category", "op": "eq", "value": "Paycheck", "type": "income", "direction": "money_in"}
  ],
  "type_fallback": {"money_out": "expense", "money_in": "unknown"},
  "text_cleanup": {
    "fixed_positions": [
      {"name_length": 25, "length": 40, "capitals_at_end": 2, "city": {"position": 26, "length": 13}},
      {"name_length": 16, "marker": {"position": 29, "text": "***********"}}
    ],
    "remove_at_start": ["Zelle:"],
    "references": ["masked_number", "order_number", "bill_code"]
  }
}
```

A bank with a column for each direction has `money_out` and `money_in` instead of `amount`: `"money_out": {"name": "Funds Out"}, "money_in": {"name": "Funds In"}`.

`name` is what the page shows. These fields say how the file is written, and can be left out if the first value fits:

| Field | Values |
|---|---|
| `encoding` | `utf-8`, `windows-1252` |
| `delimiter` | `,`, `;`, tab or `\|` |
| `decimal_character` | `.`, `,` |
| `lines_before_header` | 0 to 50 |

`"money_out": "negative"` is the usual sign of an amount. In files with `"positive"`, such as those of some credit cards, the sign is turned around.

**Checks when a profile is loaded:**

- **Unknown fields are refused,** so that an older program never silently ignores a field of a newer one. The same holds for a repeated field.
- `schema_version` is the version of this description. A new optional field does not change it, because older programs refuse the field anyway. It grows when an existing field changes its meaning.
- Either `amount`, or both `money_out` and `money_in`. Every used column is in the header, and no column is used twice. A column that no role uses may have no name or a repeated one, for example after a delimiter at the end of the header.
- `format` is one of `YYYY-MM-DD`, `MM/DD/YYYY`, `DD/MM/YYYY` and `DD.MM.YYYY`.
- A status cannot be imported and skipped at once.
- **Type patterns** (Engine Design §4.1): at most 100, and the first that fits decides. `field` is `original_description` or `bank_category`, the latter only with a category column. `op` is `starts_with` or `eq`; there are no regular expressions or other code. `type` is one of the six types, and the optional `direction` (`money_out`, `money_in`) limits a pattern to one direction. `value` has 1 to 100 characters. A value that looks like a date or an amount, or that has five or more digits in a row, is refused, because it could carry part of a transaction or an account number into a shared layout.
- An optional `payee_kind` in a type pattern says the kind of the payee of the rows that it decides. Only `cash` is allowed so far. It is used only when no text of the user fits, and the payee is found by its kind, not by its name (Engine Design §5.1). The mapping screen does not offer it yet.
- An optional `suggested_kind` only fills in the kind in the form for a new payee. Only `person` is allowed so far. The user can change it, for example for a landlord. One row that the pattern decides is enough. The mapping screen does not offer it yet (M6-03).
- **The difference:** `payee_kind` decides which payee a row gets, and `suggested_kind` never does. A pattern with both is refused.
- `type_fallback` gives the type when no pattern fits, for each direction. Without it, money out is `expense` and money in is `unknown`.
- **Text cleanup** (Engine Design §4): `text_cleanup` is optional, and so is each of its fields. It changes only the text that payees are recognized by, never the original text or a transaction number. All words follow the same limits as the `value` of a type pattern.

| Field | Meaning |
|---|---|
| `fixed_positions` | Rows in which the name takes the first `name_length` characters. A row is one of these if everything given fits: its whole `length`, the number of `capitals_at_end`, and a `marker` with its `position`, counted from 1. A length or a marker is required. `city` says where the city is, with its `position` and `length`; it is removed from the end of the bank's own name for the payee, also with the region after it, which is the `capitals_at_end` of the same row. It stays if the name of the store in the bank's text ends with it too, such as `HOTEL SAMPLEVILLE`, or if nothing would be left. The first that fits is used; at most 10 |
| `remove_at_start` | Fixed words at the start. The longest that fits is removed; at most 100 |
| `remove_at_end` | Fixed `words` at the end, only `after` one of the given beginnings, for example `{"words": "CHEQUE", "after": ["EFT DEBIT"]}` |
| `references` | Which kinds of changing parts are removed: `foreign_amount` (`9.00 USD@1.40000000`), `store_number` (`@ - 4133`), `masked_number` (`***********0000`), `order_number` (`*2K4AB1CD3`), `bill_code` (`BILL 2K4AB1CD3`). There are no text patterns or other code |

- **A profile cannot contain a transaction.** A column name that looks like a date or an amount is refused: the file probably has no header, and its first row would be saved. Files without a header are not supported. Status and empty category values are limited to 10 of 40 characters each, because they are copied from rows.

**Recognizing a file.** The header must have the same names in the same order, and nothing extra. Spaces at the ends and case do not matter. A header that matches no profile opens the mapping screen. A file with a changed header is never read with the old profile silently.

**The user's own layouts** are saved in the settings file with all their versions (Settings Storage §2). Key and name are unique, also against the layouts that come with the program, and the key never changes. A file is compared with the layouts that come with the program and the user's own that are switched on. An open file keeps the version it was opened with. A saved layout that breaks a rule of a newer program is listed, but not used.

The header is read in each way that a known profile names. Encoding, delimiter and the lines before the header must fit too. If no profile fits, or several do, the file opens without one, and the program keeps it as it was sent until the user gives it a layout. Then only the rows are kept: another layout means opening the file again. Until then, every line but the first counts towards the limit of the session.

**Trying a layout.** A layout that is not finished can be tried on such a file (API Specification §3). The program suggests roles from common English column names and offers every date format in which all dates are valid. With several, the user chooses (FIN-04). It never guesses the sign of the amounts. If the first line looks like a transaction, the preview says so, and such a layout cannot be saved.

**From row to transaction:**

- With two columns, exactly one is filled, and its amount has no sign. Otherwise the row is invalid, because the direction would be unclear.
- A pending row is skipped before anything else is checked. A status in neither list makes the row invalid.
- A row without original text is invalid, because the text is part of the transaction number.
- The original text is kept exactly, also with spaces at its ends.
- **The type.** A zero amount is `unknown`. Otherwise the first pattern that fits decides; if none does, the fallback for the direction, shown as assumed. A pattern compares without spaces at the ends and without differences in case; spaces inside count. A missing bank category fits no pattern. The type is not one of the values in an ordinary transaction number. It does decide whether two rows can be paired as a transfer between own accounts, and a linked transfer has another number. So a changed pattern can change the number of a row (Export Design §3).

**Ask each time.** With an optional `"ask_each_time": true`, a pattern suggests that a new payee is asked about each time. It counts for the rows that the pattern decides, and one such row is enough. "Ask each time" is then selected in the form when the payee is first saved, and the user can turn it off. Payees that are saved already never change. The mapping screen does not offer it yet.

### 7.1 Layouts for exports of budget programs

To learn from an existing budget (Export Design §6), the program reads an export of the budget program. Such a file has an account column and no text from the bank, so it has a layout of its own kind. The shipped ones live in `packs/history-layouts/`. A bank file is never read with one, and an export never with a bank layout. `placeholders` of the category column names what the program writes if an entry has no real category, such as `Unknown`; such a name starts as ignored.

```json
{
  "schema_version": 1,
  "key": "mmex-csv-export",
  "name": "Money Manager Ex",
  "format_key": "csv",
  "header": ["ID", "Date", "Status", "Type", "Account", "Payee", "Category", "Amount", "Currency", "Number", "Notes"],
  "columns": {
    "transaction_date": {"name": "Date", "format": "YYYY-MM-DD"},
    "account": {"name": "Account"},
    "payee": {"name": "Payee"},
    "category": {"name": "Category", "placeholders": ["Unknown"]},
    "amount": {"name": "Amount", "money_out": "negative"},
    "entry_id": {"name": "ID"},
    "entry_type": {"name": "Type", "transfer": ["Transfer"]}
  }
}
```

The fields for how the file is written, the checks of the header and the rule for unknown fields are the same as for a bank layout. The columns are different:

| Column | Meaning |
|---|---|
| `transaction_date`, `account`, `payee`, `category` | Required. A row without an account is invalid. An empty payee or category is allowed |
| `amount`, or `money_out` and `money_in` | Either one signed column, or one for each direction. Then one of the two has the amount, without a sign. The other one is empty or zero. If both are zero, the amount is zero |
| `main_category` | Optional. For programs that write the main category in a column of its own. Both names are joined as `Main:Sub`; if one is empty, the other one is the name. `placeholders` then contain the whole name |
| `entry_id` | Optional. Rows with the same ID and account are one entry with several categories. Its amount is the total. If one of these rows cannot be read, none is used |
| `entry_type` | Optional. The values in `transfer` mark entries between the user's own accounts. If there is such a column, only it decides |

**Transfers without `entry_type`** (owner decision, 2026-12-25): an entry is a transfer if its payee is the name of an account in the export, also of one that is not known here, or if the payee starts with one of the whole words in `transfer_starts`, such as `Transfer :`. Case and extra spaces do not matter. `transfer_starts` belongs to the `payee` column and is refused next to `entry_type`, because it would have no effect.

**Split entries without `entry_id`** are not recognized. Each part is an entry of its own. It normally finds no bank row, but it can still teach a category for its payee.

Currency signs and thousands separators make an amount invalid, as in a bank file (Roadmap §10, M8).

The number of decimals comes from the currency of the account in this program. Rows of an account that is not found are counted, but not read.

**Own layouts.** An export that no layout fits stays open, and a layout can be tried on it and then saved (API Specification §3.3 and §4). If several layouts fit, the user chooses one. A key or a name is used only once, for bank layouts and for these together. The preview says how many entries count as transfers and which accounts were found, so that a wrong setting is easy to notice.

`transfer_starts`, `placeholders` and the values in `transfer` are copied from the export. They are limited to 10 of 40 characters each. As in a type pattern (§7), one that looks like a date or an amount, or that has five or more digits in a row, is refused. They are chosen on the mapping screen (§8.1).

## 8. Mapping screen

The screen that creates profiles. It offers the same choices as the CSV import window in Money Manager Ex, which the owner already knows, with the file's own columns shown instead of an ordered field list. It opens from an open file that no layout fits, or after choosing such a file for an account on the page Accounts (M5-07), at its own address. Back and Save lead to the open files.

| Area | What the user does |
|---|---|
| File and account | The file is already open. The user chooses its account, because without it amounts and totals cannot be shown |
| Settings | Encoding, delimiter, decimal character and lines before the header. If the file cannot be read like this, the screen says why |
| Columns | Sees the first 20 rows of the file in a table and picks a role from a list above each column (§2), or "Ignore". A column without a name of its own can only be ignored |
| Dates and amounts | The date format, from those in which every date is valid. One signed column, with money out negative or positive, or separate out and in columns |
| Bank extras | Each value of the status column is imported or skipped. The values that mean no category are typed, with the values found in that column as suggestions |
| Types | A list of patterns in order: text or category from the bank, starts with or is, the words, the direction, the type. Lines can be added, removed and moved. Below it, the type for money out and money in if no pattern matches. Each pattern says how many rows of the file it decides |
| Result | The first 20 transactions after mapping, each with its type and reason, and the invalid rows with their reasons. Rows read, skipped and invalid; total money out and in; how many transactions have each type |
| Save | Names the layout; its key comes from the name and never changes. The layout is saved and the file is read with it |

Rules:

- Suggest roles from header names, but let the user confirm. Only date formats in which every date is valid are offered; with exactly one it is chosen, with several the user chooses. **The sign is never suggested:** the user says whether money out is negative or positive, and the totals let them check it.
- The result always belongs to the settings on the screen. While the program reads the file again, the screen says so and shows nothing from older settings. An answer that arrives after a newer request was sent is ignored.
- Save is possible only when date, text and amount are mapped, the program accepts the layout, the first line does not look like a transaction, and at least one row is read. Invalid rows are allowed, but if more than 10% of the rows are invalid, Save asks first and names the most likely cause, taken from the most frequent problem.
- **Patterns are never suggested,** and neither are texts of the bank, because they can contain names of people. The screen asks for the bank's fixed words. Only categories found in the file are suggested, without those that mean no category.
- A pattern that decides no rows is allowed. The screen says whether nothing in the file matches it, or an earlier pattern already decides the rows that match. Skipped, invalid and zero rows do not count.
- A pattern that is not filled in is left out of the result and locks Save. So does a category pattern after its column was removed: it stays, with an explanation.
- If the layout was saved but the file did not get it, for example because another tab changed the open files, a second try does not save it again.
- The result is the profile file of §7. It contains no transactions.

### 8.1 For the export of a budget program

The page "Learn from a budget" leads to this screen if no layout fits the open export. It uses the same parts for how the file is written, the columns, dates and amounts, and saving. The differences:

| Area | What the user does |
|---|---|
| Account | Nothing to choose. The export names its accounts, and one of its columns says which |
| Columns | The roles of §7.1. There are no types, patterns or statuses |
| Transfers | With a column for the type, marks each type that means a transfer. Without one, can add fixed words before the name of the other account. The screen never suggests such words, because payees can be names of people |
| Names that mean no category | Typed, with the names found in the export as suggestions |
| Result | The number of entries, how many of them are transfers or have several categories, money in and out for each account, the accounts that were not found, the invalid lines, and the first 20 entries |

- At least one entry must be readable before the layout can be saved, so at least one account of the export must have the same name here. The screen names those that were not found.
- Without a column for the ID, the screen says that entries with several categories are not recognized.
- The user may have to rename an account on another page first. So what was chosen on this screen stays in the memory of the page until the layout is saved or the export is closed. It is not stored.
- Rows of accounts that were not found do not count when the share of invalid rows is worked out.
- After saving, the export is read with the layout, and the page "Learn from a budget" shows what matches.

### 8.2 What is not on the screen yet

| What | When |
|---|---|
| Editing the patterns and the fallback of a saved layout, which saves a new version. A change that can move rows to or from `transfer_candidate` warns that numbers of transfers can change (Export Design §3) | M6-03 |
| Editing the columns, dates and amounts of a saved layout. A change of the original text, date or amount column warns that transaction numbers change, and saves a new version | P1, M8 |
| The text cleanup (§7). Until then, a layout made here gets only the general cleanup: lower case and single spaces | P1, M8 |
| Making a layout the default for an account | P1, M8 |
| Skipping rows at the end of a file, and a header that is not the first line after the skipped lines | P1, when a bank needs it |
| Exporting and importing a layout as a file, to share it | P1, M10 |

The same screen layout will serve the **output** side: choose which fields to write, their order, names and formats, and preview the file. Profiles for MMEX ship ready to use ([Export Design](Transaction_Classification_Export_Design.md) §2).

To add a bank: open its file, describe it here, compare the totals with the bank's website, and save. To contribute a profile, write an invented sample file and expected results; real rows are never accepted.

## 9. What a check on real files showed

Counts only, from 621 rows in three bank files. No transactions are recorded here.

| Question | Result |
|---|---|
| Rows with unknown type under the v0.4 rules | 91 |
| Rows with unknown type under the profiles above | 3, all USAA money in, plus 7 pending rows skipped |
| USAA rows that move money between USAA accounts | 45 of 224 |
| USAA posted rows with a usable bank category | 208 of 217 |
| Simplii `POS MERCHANDISE` names cut at 15 characters | 140 of 215 |
| Simplii: distinct names after simple cleanup; names covering 80% of rows | 125; 57 |
| USAA ATM rebates on the same day and account as a cash withdrawal | 13 of 13 |
| Identical rows on one day that look like real repeat transactions | Present in both banks, so count matching is needed |

**Second USAA download, 2026-12-17.** Six months of one account, 314 rows, downloaded about two days after the first file:

| Question | Result |
|---|---|
| Posted rows of the first file that came back with the same date, amount, text and transaction number | 98 of 98 |
| Pending rows of the first file that changed when they posted | 3 of 3: text in all, amount in two, date in one |
| New rows on a day that the first file already contained | 4, three of them formerly pending |
| Posted rows that need the counter | 5 |
| Rows with unknown type | 10 with the old patterns, all pay; now 2, both mobile deposits |
| Rows from a payment service that do not name the store; of these without a bank category | 10; 7 |
| Stores that the bank filed under two or three different categories | 3 |

**Second Simplii download, 2026-12-17.** 158 rows in CSV, downloaded about two days after the first file, and the same period as OFX:

| Question | Result |
|---|---|
| Rows of the first file in the shared period that came back with the same date, amount, text and transaction number | 143 of 143 |
| New rows on a day that the first file already contained | 0 |
| Days on which the order of the rows changed | 0 of 25 |
| OFX rows that match a CSV row in date, amount and store | 158 of 158 |

**Fixed words and positions, 2026-12-22.** Counted by the owner, for the text cleanup:

| Question | Result |
|---|---|
| Simplii: words before the name | `POS MERCHANDISE` 222, `POS PURCHASE` 61, e-transfers received 29 and sent 13, `MISCELLANEOUS PAYMENTS` 13, `INTERNET BILL PAYMENT` 12, `EFT DEBIT` 8, `PERSONAL LOANS` 7, `INSURANCE` 5, `RETAIL PURCHASE RETURN` 5, `POS REFUND` 3, `EFT CREDIT` 3, `NSF FEE` 3, `CURRENT CREDIT ADJUSTMENT` 3, `UTILITY BILL PAYMENT` 2, `INTEREST` 1 |
| Simplii: rows ending with `CHEQUE` | All rows with the four beginnings in §4, and no others |
| USAA: card rows with a region | 248, all with exactly 40 characters; no other kind of row has 40 |
| USAA: card rows without a region | 1, with 33 characters |
| USAA: rows with a code after `BILL` | 9, each with exactly one last word of 12 letters and digits, at least 7 of them digits. The rule in §5 matches these and nothing else in the files of both banks |

**How the files are written, 2026-12-19.** Checked by the owner in three USAA and two Simplii files:

| Question | Result |
|---|---|
| Amounts of 1,000 or more | 60, all written like `1234.56` |
| Amounts with more than two decimals | 0 |
| Encoding and line ends | Plain ASCII, which is valid UTF-8; no BOM; LF |

So both banks repeat their texts, skipping pending rows is necessary, and the last days of a download can still be incomplete. The transaction numbers handle all three.

These counts test type identification only. They say nothing about category accuracy. A full year would give a better picture of yearly bills.
