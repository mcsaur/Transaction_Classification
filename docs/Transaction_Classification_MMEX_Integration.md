# Transaction Classification — Money Manager Ex Integration

**Draft v0.8 | 2026-12-16 | Importer behavior read from the source code of release 1.9.5; duplicate skipping confirmed by a first import test**

This document describes what the program writes for Money Manager Ex (MMEX), how duplicates are avoided, and how the program learns from what is already there.

## 1. The job

Today, bank files are imported into MMEX as they are, and payees and categories are fixed by hand afterwards. This program takes over that step.

```mermaid
flowchart LR
    B[Bank files] --> P[Clean payee, type and category]
    H[MMEX export, once] -. learn .-> P
    P --> R[Review what is uncertain]
    R --> Q[QIF file, all accounts]
    Q --> M[MMEX import<br/>skips what it already has]
```

Success: after the import, nothing needs to be edited in MMEX.

**Who does what:** the program cleans and forgets. MMEX keeps the transactions and recognizes duplicates.

| | QIF (recommended) | CSV |
|---|---|---|
| Duplicates | MMEX can skip what it already has | Everything is added again |
| Transfers between own accounts | Real, linked transfers | A withdrawal and a deposit with a transfer category |
| Accounts per file | Several | One |
| Setup in MMEX | A few options at every import | Map the fields once and save a preset |
| Also useful for | Other programs that read QIF | Spreadsheets and most other programs |

Use one or the other for a period, never both.

## 2. What the MMEX CSV importer does

| Behavior in 1.9.5 | What it means |
|---|---|
| Imports into the one account chosen in the window | One file per account |
| Does not check for duplicates | Never import the same period twice. Set the dates in the program before exporting CSV |
| Creates only withdrawals and deposits | Transfers get a transfer category |
| Lists Account, Currency, Status, ID and Balance but ignores them | Not written |
| Creates unknown categories and payees without asking | Use the exact MMEX names |
| Without a category, uses the payee's default category in MMEX, otherwise `Unknown` | Do not write rows without a category unless the user wants it |
| Rejects rows before the account's opening date | Warn |

## 3. The CSV file for MMEX

One file per account, UTF-8, comma-separated, one header row: Date (`YYYY-MM-DD`), Payee, Amount (money in is positive), Category (full path), Number and Notes (the bank's original text).

```csv
Date,Payee,Amount,Category,Number,Notes
2026-10-02,Example Grocer,-41.23,Food:Groceries,TC1-AHTRXSOBAV4MHFBU,POS MERCHANDISE EXAMPLE GROCER
```

Settings in the MMEX window, saved as a preset: the six fields in this order, date format `YYYY-MM-DD`, delimiter `,`, encoding UTF-8, "Positive values are deposits", and 1 row ignored from the start.

## 4. The QIF file for MMEX

One file holds all exported accounts. Text is UTF-8, dates are `YYYY-MM-DD`.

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
NTC1-276J6QRVUMLUHB3N
L[Example US Savings]
MEXAMPLE FUNDS TRANSFER DB
^
D2026-12-11
T-44.44
PExample Pets
NTC1-QEXAMPLEONLYAAAA
LPets
MEXAMPLE PETS #100
^
```

| Line | Content |
|---|---|
| `!Account` block | Account name, type and currency; starts each account |
| `D`, `T`, `P` | Date, signed amount, payee |
| `N` | Transaction number (§4.1) |
| `L` | Category, or another account's name in square brackets for a transfer |
| `M` | The bank's original text |
| `^` | End of the entry |

### 4.1 Transaction numbers

MMEX compares the number of each entry with the numbers it already has, in all accounts, and skips the entry if it finds one. So the same bank row must get the same number every time, although the program remembers nothing. The number is therefore **computed from the row itself**.

| Part | Value | Example |
|---|---|---|
| Scheme | `TC1` | `TC1` |
| Account | The account's reference key, which never changes | `simplii-chequing` |
| Date | As `YYYY-MM-DD` | `2026-10-02` |
| Amount | Signed, with the currency's number of decimals | `-41.23` |
| Text | The bank's original text: Unicode NFC, trimmed, single spaces, otherwise unchanged | `POS MERCHANDISE EXAMPLE GROCER` |
| Counter | 1 for the first row with the same account, date, amount and text in a file, 2 for the second, and so on | `1` |

These six values are written as a JSON list without extra spaces, hashed with SHA-256, shortened to 80 bits and written in Base32:

```text
["TC1","simplii-chequing","2026-10-02","-41.23","POS MERCHANDISE EXAMPLE GROCER",1]
-> TC1-AHTRXSOBAV4MHFBU      (second identical purchase: TC1-JNJP7LJFGYDKYRAO)
```

**Why the counter works.** Two coffees for the same price on one day are two real purchases: numbers 1 and 2. If the first download ends after the first coffee and the next one contains both, number 1 is skipped and number 2 is added.

**Transfers between own accounts** appear in two bank files but must become one entry. Their number uses both accounts in the direction of the money, the date of the money-out side, the amount without sign and the counter:

```text
["TC1-transfer","example-us-checking","example-us-savings","2026-12-08","200.00",1]
-> TC1-276J6QRVUMLUHB3N
```

**Rules that keep it stable:**

- The bank's cleaned name and category, the program's cleanup, the payee and the chosen category are never part of the number. They can change.
- Pending rows are never exported, because their text and amount can still change.
- If a profile would read another column as the original text, or the date differently, the numbers change. Such an edit shows a warning.
- The scheme is frozen once it has been used for real data. Another scheme needs a new decision and a new changeover date.
- If two different rows in a session get the same number, the export stops and says so.

**Checked so far:** with a script and three real files, all 621 rows got different numbers; 7 of them needed the counter. In a simulated second download of 266 overlapping rows, exactly the 92 new rows had new numbers. The simulation assumes that a bank repeats its text unchanged. That still has to be checked with two real downloads (OD-31).

### 4.2 Rules that follow from how MMEX reads QIF

- **Account names must match MMEX exactly.** An unknown name creates a new account. The program compares names with an MMEX export when one is open, and reminds the user otherwise.
- Unknown payees and categories are created too.
- **A transfer within one currency is written once,** in the section of the account the money leaves. MMEX fills in the other side.
- A linked transfer between currencies would have to be written twice with the same date, number, payee and note (P1).
- Transfers lose their payee in MMEX. The text is added to the note.
- A slash in a category name starts a tag. It is replaced with a hyphen, and the preview shows this.
- Entries in an account that is locked for that date are left out without a message. Compare the totals.

### 4.3 Importing in MMEX

The page shows these steps after every export:

1. Make a copy of the database.
2. Open the QIF import and choose the file. Leave **Account** unticked, so that the names in the file are used.
3. Tick **Duplicates**, choose **By transaction number** and **Skip**. MMEX has this off at every start and does not remember it.
4. Import, and compare "Total Imported" with the number of new transactions you expect.

Things to know:

- Do not choose "By amount and date". In 1.9.5 it ignores the account and the direction, so a purchase can be mistaken for a different one of the same amount. In the checked files, 68 of 621 rows share their day and amount with another row.
- "Duplicates Detected" stays at 0 with this method, even when entries are skipped. The import log lists them as "Error: Transaction skipped as duplicate". Both look alarming and are normal.
- An entry deleted in MMEX comes back if its period is imported again.
- Changing a category in MMEX is safe: the entry is still recognized and not overwritten.

### 4.4 The changeover date

Everything entered in MMEX before this program was used has no such number, so MMEX cannot recognize it. Each account therefore gets a changeover date:

1. Pick a date, for example the first of a month.
2. Everything before it stays as it is in MMEX. The program shows these rows but does not export them.
3. Delete entries in MMEX that are dated on or after it and were imported or typed by hand. The program writes them again, categorized and with numbers.

This also settles rows that were imported while still pending, and expected payments typed in advance: choose a date before them.

## 5. Transfers between own accounts (P0)

The program pairs two rows when they are in two different own accounts, have the same currency and amount, opposite directions, the same date, and both look like own transfers. Equal pairs are matched by count. Up to three days apart is proposed, not paired automatically. In a check on real files, 19 of the 20 transfers in one account matched the other account on the same day.

**Open the files of all accounts together.** When one side is missing:

| Situation | What happens |
|---|---|
| The money-out side is open; the other account is known | Written as a transfer |
| Only the money-in side is open | Waits. The other account's file will bring it. The user can write it anyway; if both sides have the same date, MMEX skips the second one |
| The other account exists only in MMEX, such as a credit card paid from here | Written from the side that is open. Same currency only |
| The other account is unknown | The user names it once, or writes an ordinary row with a transfer category |

Waiting transfers are listed before the export, because the program will not remember them next month.

Cash moved between accounts does not match one to one ([Import Profiles](Transaction_Classification_Import_Profiles.md) §6). It stays as ordinary rows under `Transfer:Cash`.

## 6. Other MMEX import formats

OFX is a bank download format without a place for a category: useful to read (P1), not to write. XML uses the same importer as CSV. WebApp belongs to the mobile companion.

## 7. Learning from what is already in MMEX (FR-038)

A user may already have categorized months by hand. That work is the best starting point. It needs to be read once:

1. In MMEX, choose **Export as → MMEX CSV File** with all accounts. Open this file together with the bank files of the same period.
2. Rows are matched by account, date and amount; equal rows by count. Unmatched rows are listed, not guessed.
3. Every category name is listed with its count. The user keeps, renames or merges names. A vague one, such as Miscellaneous, is decided payee by payee. Placeholders such as `Unknown` are ignored.
4. For each bank text, the program proposes a payee, an identifying text and, where past choices agree, an "always" choice. Payees with mixed categories and people get no "always" choice.
5. The user approves. Only approved settings are saved; the export is discarded with the session.
6. Set the changeover date (§4.4).

If category names change, rename them in MMEX first, so that the import finds them.

## 8. Test against a real history

**Method.** A script matched all 621 bank rows to an MMEX export and replayed them in date order. For each row it used only earlier rows to choose a category, and compared the result with the user's own choice. Five rows without a real category were left out. Counts only; no transactions are recorded here.

| Last four weeks, 264 rows | Categories as entered | After merging five overlapping names |
|---|---|---|
| Chosen automatically | 165 (62%) | 165 (62%) |
| Of those, right | 87% | 96% |
| Suggested, right | 60 | 60 |
| Suggested, wrong | 23 | 23 |
| No idea, new payee | 16 | 16 |

This run let the history decide payments between friends, which are now asked about each time. Without those nine rows, 156 rows (59%) are automatic, at the same 96%.

- **Two matching past choices are the right threshold.** One gives 77% automatic rows but only 93% right. Three gives 52% and is hardly more precise.
- **Overlapping category names cause most automatic errors.** Cleaning them up matters more than any model.
- **General stores stay suggestions.** They were filed under several categories, sometimes for good reason.

Limits: one household and a few months, and the cleanup rules were written with these files in view. Repeat it with the real program (CE-27).

## 9. Still to check with real imports

| Check | How |
|---|---|
| **Passed 2026-12-16:** the second import adds only what is new, skips identical purchases it already has, and skips the other side of a transfer when it comes later. Category names with `&` are read | Two small invented QIF files: 2 imported, 6 skipped, as expected |
| Balances after both imports | -276.02 and 201.05 expected; not yet recorded |
| Payees with accents, notes with quotes | Next test file |
| Renamed categories in MMEX are found, not created again | Next test file |
| Two real downloads of the same period have identical texts | Owner compares locally (OD-31) |
| The installed MMEX version | The design assumes 1.9.5 |

Always use a copy of the MMEX database.
