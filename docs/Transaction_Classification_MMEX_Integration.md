# Transaction Classification — Money Manager Ex Integration

**Draft v0.9.4 | 2026-12-31 | Importer behavior read from the source code of release 1.9.5; QIF files of the program imported into 1.9.5 with invented data and with real files (§7)**

Money Manager Ex (MMEX) is the first supported budget program. This document covers only what is special about it. Transaction numbers, transfers, the changeover date and learning from an existing budget work the same for every program and are in [Export Design](Transaction_Classification_Export_Design.md).

## 1. Two ways in

| | QIF (recommended) | CSV |
|---|---|---|
| Duplicates | MMEX can skip what it already has | Everything is added again |
| Transfers between own accounts | Real, linked transfers | A withdrawal and a deposit with a transfer category |
| Accounts per file | Several | One |
| Setup in MMEX | A few options at every import | Map the fields once and save a preset |

Use one or the other for a period, never both. Two target profiles describe them: `mmex-qif` and `mmex-csv`.

**Capitals do not count in MMEX.** In the source code of 1.9.5 (`tables_en.sql`, checked by the owner on 2026-12-26), a category name is unique below its parent, and the names of payees and accounts are unique, all with `COLLATE NOCASE`. So `Food-Drinks` and `food-drinks` are one category there. `NOCASE` covers only the letters A to Z. The export check (Export Design §2.2) ignores capitals for every letter, so it is a little stricter for letters such as `É`.

**To learn from an existing MMEX budget,** choose **Export as → MMEX CSV File** with all accounts, and open the file as in Export Design §6. The ready-made layout fits if MMEX is set to English, the date format of the export is `YYYY-MM-DD` and the CSV delimiter in the MMEX options is a comma. Read from the source code of 1.9.5: a transfer is written once for each account, with the name of the other account as payee, and an entry with several categories as one row for each, all with the same ID. If category names change, rename them in MMEX first, so that the import finds them.

## 2. What the MMEX CSV importer does

| Behavior in 1.9.5 | What it means |
|---|---|
| Imports into the one account chosen in the window | One file per account |
| Does not check for duplicates | Never import the same period twice. Set the dates in the program before exporting CSV |
| Creates only withdrawals and deposits | Transfers get a transfer category |
| Lists Account, Currency, Status, ID and Balance but ignores them | Not written |
| Creates unknown categories and payees without asking | Use the exact MMEX names |
| Without a category, uses the payee's default category in MMEX, otherwise `Unknown` | Rows without a category are written and only listed (Export Design §2.2). These can only be transfers between own accounts, and only if the user had no active category Transfer:Own Accounts when the transfer was confirmed. Every other row needs a category to be confirmed or ready. The page says what MMEX does with them (M5-03) |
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
PExample US Savings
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
| `N` | Transaction number ([Export Design](Transaction_Classification_Export_Design.md) §3) |
| `L` | Category, or another account's name in square brackets for a transfer |
| `M` | The bank's original text |
| `^` | End of the entry |

### 4.1 Rules that follow from how MMEX reads QIF

- **Account names must be the same as in MMEX, but capitals from A to Z do not count.** The import looks up every account by its name (`get_name_data_n`), also the other account of a transfer. `É` and `é` are different, and so are other spaces. An unknown name creates a new account. The page Export compares the names with an MMEX export when one is open, and reminds the user otherwise.
- **Two accounts here whose names differ only in capitals would become one in MMEX.** So the export stops if the file names both, also if one is only the other side of a transfer, and the page asks to rename one.
- Unknown payees and categories are created too.
- **A transfer within one currency is written once,** in the section of the account the money leaves. MMEX fills in the other side.
- A linked transfer between currencies would have to be written twice with the same date, number, payee and note (P1).
- Transfers lose their payee in MMEX. The text is added to the note.
- A slash in a category name starts a tag. It is replaced with a hyphen, and the preview shows this.
- Entries in an account that is locked for that date are left out without a message. Compare the totals.

### 4.2 Importing in MMEX

The page shows these steps after every export. The texts are in the target profile `mmex-qif` (`import_steps` and `import_notes`):

1. Make a copy of the database.
2. Open the QIF import and choose the file.
3. Leave **Account** unticked. If it is ticked, all rows go into that one account, whatever the file says (`accountCheckBox_` in `qif_import_gui.cpp`). MMEX ticks it by itself if the window is opened for an account.
4. Leave **Use account number instead of account name** unticked too, because the file contains names.
5. Tick **Duplicates**, choose **By transaction number** and **Skip**. MMEX has this off at every start and does not remember it.
6. Choose **OK**. MMEX asks "Do you want to import all transactions?" with **No** selected, so choose **Yes**. Compare "Total Imported" with the number of new transactions you expect.
7. Compare each balance with the bank. This works only if the opening balance in MMEX is right.

Things to know:

- Do not choose "By amount and exact date" or "By amount and nearby date". In 1.9.5 they ignore the account and the direction, so a purchase can be mistaken for a different one of the same amount. In the checked files, 68 of 621 rows share their day and amount with another row.
- "Duplicates Detected" stays at 0 with this method, even when entries are skipped. The import log lists them as "Error: Transaction skipped as duplicate". Both look alarming and are normal.
- An entry deleted in MMEX comes back if its period is imported again.
- Changing a category in MMEX is safe: the entry is still recognized and not overwritten.

## 5. Other MMEX import formats

OFX is a bank download format without a place for a category, so it is not written for MMEX. XML uses the same importer as CSV. WebApp belongs to the mobile companion.

## 6. Test against a real history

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

## 7. Recorded imports, and what is still to check

**Invented import of 2026-12-26: passed.** The owner did [checklist A](First_Import_Checklists.md) with MMEX 1.9.5 on Windows, with QIF files that the program wrote.

| Import | Total Imported | Chequing | Savings | US Checking |
|---|---|---|---|---|
| 1. November | Not noted (15 expected) | Not noted | Not noted | Not noted |
| 2. December, overlaps November | Not noted (6 expected) | 3345.95 CAD | 951.25 CAD | 715.91 USD |
| 3. December again | 0 | 3345.95 CAD | 951.25 CAD | 715.91 USD |

All noted numbers are the expected ones. The checklist was changed in two points: the accounts had names without "Example", and Savings was renamed to `savings` in MMEX only before import 3.

- **Seen in MMEX:** both purchases at the café on the same day, with the accent in the payee; the refund as a deposit in the category of the purchase; both transfers once each, also the one whose other side came a month later.
- **An account name with other capitals is found.** Import 3 used `savings`, and no account was added.
- **Not noted:** quotes in payees and notes, and the new category `Snacks-Drinks`.
- **Without a network (SEC-09, step A4):** the imported files were made with the network on. On the same day, the owner repeated the December session with the network switched off, up to saving the file, and it worked.

**Real import into a copy: passed.** The owner did [checklist B](First_Import_Checklists.md) with MMEX 1.9.5 and a QIF file of real bank rows, and reported it on 2026-12-31. Real names and amounts are never recorded.

| Compared | Result |
|---|---|
| Total Imported of the first import, with the number of entries in the file | Matches. The numbers were not noted |
| Total Imported of the same file again | 0 |
| Balance of each account in MMEX, with the bank | Matches |
| Date, sign, payee and category of a few entries | Right |
| Quotes in payees and notes | Right |
| Accounts and categories that were not expected | None |

| Check | How |
|---|---|
| **Passed 2026-12-16:** the second import adds only what is new, skips identical purchases it already has, and skips the other side of a transfer when it comes later. Category names with `&` are read | Two small invented QIF files: 2 imported, 6 skipped, as expected |
| **Passed 2026-12-26:** balances after two overlapping exports of the program, payees with accents, a refund, an account name with other capitals | Checklist A, see above |
| **Passed, reported 2026-12-31:** quotes in payees and notes | Checklist B, see above |
| **Passed, reported 2026-12-31:** real files | Checklist B, into a copy, see above |
| Renamed categories in MMEX are found, not created again | Later |
| **Passed 2026-12-17:** two real downloads of the same period have identical texts | Both banks (OD-31) |

Always use a copy of the MMEX database.
