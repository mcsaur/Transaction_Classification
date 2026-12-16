# Financial Transaction Classification Engine — Money Manager Ex Integration

**Draft v0.7 | 2026-12-16 | QIF and CSV output requested by the owner; importer behavior read from the source code of release 1.9.5; not yet tested by importing a file**

This document governs what the application writes for Money Manager Ex (MMEX), and how it learns from what is already there. [Import Profiles](Transaction_Classification_Import_Profiles.md) governs the bank files coming in.

## 1. The job

Today, bank files are imported into MMEX as they are, and payees and categories are fixed by hand afterwards. This application takes over that manual step:

```mermaid
flowchart LR
    B[Raw bank file] --> P[Clean payee, type and category]
    H[History already categorized in MMEX] --> P
    P --> R[Review only what is uncertain]
    R --> Q[QIF file, all accounts, recommended]
    R --> F[CSV file, one per account]
    Q --> M[MMEX import]
    F --> M
```

Success means: after importing the clean file, nothing needs to be edited in MMEX.

**Two outputs in the first version.** The user picks one for each export; both come from the same reviewed transactions.

| | QIF (recommended) | CSV |
|---|---|---|
| Transfers between own accounts | Real, linked transfers | A withdrawal and a deposit with a transfer category |
| Importing the same file twice | MMEX can skip what it already has | Everything is doubled |
| Accounts per file | Several | One |
| Setup in MMEX | Choose options in the import window | Map the fields once and save a preset |
| Also useful for | Other programs that read QIF | Spreadsheets and most other programs |

Do not import both files for the same transactions: that enters them twice.

## 2. What the MMEX CSV importer does

| Behavior in 1.9.5 | What it means for this application |
|---|---|
| Imports into the one account chosen in the window | Write one file per account |
| Uses Date, Payee, Amount or Withdrawal/Deposit, Type, Category, SubCategory, Tags, Number, Notes and custom fields | These are the only columns worth writing |
| Lists Account, Currency, Status, ID and Balance but ignores them on import | Never rely on them. Currency comes from the chosen account |
| Creates only withdrawals and deposits, never transfers | Transfers arrive as a withdrawal or deposit with a transfer category (§4) |
| Does not check for duplicates | Importing a file twice doubles everything. The application must track what was already sent (FR-035) |
| Creates any category or payee it does not know, without asking | A spelling difference makes a second category. Use the exact MMEX names |
| Reads a category path with a colon, such as `Automobile:Gas` | One Category column is enough |
| With no category, uses the payee's default category in MMEX, otherwise `Unknown` | Never write an uncategorized row unless the user chooses to |
| Rejects rows dated before the account's opening date | Warn if the user enters that date |
| Saves field order and settings as a preset, which can load automatically per account | The owner sets this up once |

## 3. The CSV file for MMEX

One file per account, UTF-8, comma-separated, with one header row.

| Order | MMEX field | Content |
|---|---|---|
| 1 | Date | `YYYY-MM-DD` |
| 2 | Payee | Clean payee name, spelled as in MMEX |
| 3 | Amount | Signed, money in is positive |
| 4 | Category | Full path as in MMEX |
| 5 | Number | Short reference unique to the transaction, to trace it back |
| 6 | Notes | Bank's original text |

```csv
Date,Payee,Amount,Category,Number,Notes
2026-10-02,Example Grocer,-41.23,Groceries,TC-000101,POS MERCHANDISE EXAMPLE GROCER
2026-10-05,Cash,555.00,Transfer:Cash,TC-000102,ABM DEPOSIT
```

Settings in the MMEX window, saved as a preset: the six fields in this order, date format `YYYY-MM-DD`, delimiter `,`, encoding UTF-8, "Positive values are deposits", and 1 row ignored from the start.

## 4. The QIF file for MMEX

One file holds all selected accounts. Text is UTF-8 and dates are `YYYY-MM-DD`.

```text
!Account
NExample US Checking
TBank
D[USD]
^
!Type:Bank
D2026-12-08
T-200.00
PTransfer to Example US Savings
NTC-000201
L[Example US Savings]
MUSAA FUNDS TRANSFER DB
^
D2026-12-11
T-44.44
PExample Pets
NTC-000202
LPets:Supplies
MEXAMPLE PETS #100
^
```

| Line | Content |
|---|---|
| `!Account` block | Account name, type and currency. Starts each account's section |
| `D`, `T`, `P` | Date, signed amount, payee |
| `N` | Unique reference, never reused in any account |
| `L` | Category path, or another account's name in square brackets for a transfer |
| `M` | Bank's original text |
| `^` | End of the entry |

### Rules that follow from how MMEX 1.9.5 reads QIF

- **Account names must match MMEX exactly.** A name it does not know creates a new account. The application stores the MMEX name for each account, compares it with the names found in the MMEX history export, and warns about any that are missing there.
- **Same for payees and categories:** unknown ones are created.
- **A transfer within one currency is written once**, in the section of the account the money leaves. MMEX fills in the other side.
- **A linked transfer between currencies is written twice**, once per account with its own amount. Date, number, payee and note must be identical in both, otherwise MMEX creates two transfers.
- **Transfers lose their payee in MMEX.** The payee text is added to the note.
- **A slash in a category name starts a tag.** Replace it with a hyphen, as MMEX's own export does, and show the change in the preview.
- Transactions in an account that is locked for that date are left out without a message. Compare the imported total with the total shown by the application.
- An account's opening date is moved earlier if a transaction is older, unlike CSV, which rejects the row.

### Settings in the MMEX QIF window

- Leave **Account** unticked, so that the names in the file are used.
- Tick **Duplicates**, choose **By transaction number** and **Skip**. This works because every entry has a unique number.
- It only recognizes entries that came from this application. Transactions entered earlier have no such number, so §7 marks them as already present.

## 5. Pairing transfers between own accounts (P0)

QIF needs both accounts of a transfer. The application pairs two rows when all of these hold:

1. Both are `transfer_candidate` rows with the payee Own account transfer, in two different accounts of the workspace.
2. Same currency, same amount, opposite signs.
3. Same date. If no match exists on that date, up to three days apart is proposed for review but not paired automatically.
4. Equal rows are paired by count, so two transfers of the same amount on one day give two pairs.

In a check on real files, 19 of the 20 transfers in one USAA account matched the other account on the same day, with no ambiguous match.

**When the other side is missing**, for example because that account's file has not been imported yet, the row is held back and listed as waiting. The user can:

- import the other file;
- name the other account, including one that exists only in MMEX, such as a credit card paid from here. The row is then written as a transfer to that account. Only for accounts in the same currency;
- or export it as an ordinary row with a transfer category.

Once one side has been exported as an ordinary row, the other side is exported the same way, so that the money is not counted twice.

Cash moved between accounts does not match one to one ([Import Profiles](Transaction_Classification_Import_Profiles.md) §6). It stays as ordinary rows under `Transfer:Cash` in both outputs.

## 6. Other MMEX import formats

| Menu item | Use as output? |
|---|---|
| OFX | No. It is a bank download format with no standard place for a category. Useful as a bank file to read |
| XML | No. Same importer as CSV, so no benefit |
| WebApp | No. It belongs to the MMEX mobile companion |

## 7. Learning from what is already in MMEX (FR-038)

A user may already have categorized months of transactions by hand. That work is the best possible starting point and must not be repeated.

1. In MMEX, choose **Export as → MMEX CSV File** and select the accounts. This one file holds all of them, with the columns ID, Date, Status, Type, Account, Payee, Category, Amount, Currency, Number and Notes. The ordinary CSV export covers one account at a time.
2. The application reads that file with a shipped profile and matches its rows to the raw bank rows of the same account by date and amount. Transfers appear once per account. Equal rows are matched by count, as with overlapping statements. Unmatched rows are listed, not guessed.
3. It lists every category name found, with counts, and points out names that seem to overlap, such as `Gas` next to `Automobile:Gas`. The user decides which to merge or rename **before** anything is learned. Each old name is mapped to a new one, so that the history uses the new list. A vague old name, such as Miscellaneous, is mapped payee by payee instead. The result becomes the category list; the starter categories are only for users without a history. Placeholder names such as `Unknown` and `Category Pending` are ignored for learning and listed for review.
4. For each bank text it proposes a payee, an alias and, where the user was consistent, an "always for this payee" default. Show how often each category was used. If a payee was filed under several categories, propose no default and list it for review. Payments to and from people never get a default.
5. The user approves proposals in bulk. Nothing becomes a rule without approval.
6. Two kinds of rows need care, because the bank will send them again:
   - **Rows imported while still pending.** Their text, amount or date can change when they post. Mark them as provisional.
   - **Rows typed by hand** that no bank file contains yet, such as an expected loan payment. Mark them as expected.

   When a later bank file has a row in the same account that resembles one of these (same direction, up to five days apart, and the same payee or an amount within 10%), show both and ask whether it is the same transaction. If so, do not export it again; tell the user which MMEX entry to correct.
7. All other matched transactions are recorded as **already in MMEX**, so the next export leaves them out. Without this step the first export would duplicate everything imported by hand.

The same matched rows are the first real test of the classifier (§8).

## 8. Test against a real history

**Method.** All 621 bank rows matched the MMEX export by account, date and amount. Rows were then replayed in date order. For each one, only earlier rows were used to predict the category, and the result was compared with the user's own choice. Five rows without a real category were left out. Counts only; no transactions are recorded here.

Rules tested: cash and own-account transfers recognized by text; accept automatically when the payee was seen at least twice in the same direction and always with one category; otherwise suggest the most common one; for a new payee, suggest from the bank's category.

| Last four weeks, 264 rows | Categories as entered | After merging five overlapping names |
|---|---|---|
| Accepted automatically | 165 (62%) | 165 (62%) |
| Of those, correct | 87% | 96% |
| Suggested, correct | 60 | 60 |
| Suggested, wrong | 23 | 23 |
| No idea, new payee | 16 | 16 |
| Right category without typing | 77% | 83% |

This run let the history decide payments between friends. Nine of the automatic rows were of that kind. Asking about them each time (Taxonomy Design §6.3) leaves 156 automatic rows (59%) at the same 96%.

What this says:

- **Two consistent choices is the right threshold.** Accepting after one raises coverage to 77% but lowers precision to 93%. Asking for three lowers coverage to 52% and barely improves precision.
- **Overlapping category names cause most automatic errors,** not the method. Cleaning them up first matters more than any model.
- **General stores stay suggestions.** Online marketplaces, warehouse clubs, department stores and drugstores were filed under several categories, sometimes for good reason.
- **A simple method is enough for the first version.** No machine learning was involved.

Limits: one household and a few months. The name cleanup rules were written with these files in view, so a new bank or a new month may do somewhat worse. Repeat the test with the real code and the next statements (CE-27).

## 9. Still to verify by a real import

- A QIF file with two accounts: one linked transfer, no new accounts, and nothing added when the same file is imported again.
- For CSV, preset order and settings above give the expected dates, signs and categories.
- Changing category names in MMEX first, then importing a file that uses the new names: no duplicates are created.
- Non-ASCII payee names, and notes that contain commas or quotes.
- Which MMEX version is installed for the test. The design assumes 1.9.5.

Use a copy of the MMEX database for the first test.
