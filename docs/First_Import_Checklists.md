# Checklists for the first import into Money Manager Ex

Two checklists to tick, for the QIF export and Money Manager Ex (MMEX). Do A first: it uses only invented files, so nothing real can go wrong. The names of buttons are those of MMEX 1.9.5. If yours look different, note it.

**Report only counts, balances of invented accounts and the MMEX version.** Never real rows, names, amounts or screenshots of them.

## The import window of MMEX

The same for every import below. The settings matter each time, because MMEX does not remember them.

1. **File → Import from → QIF File…**, then choose the file with **Browse…**.
2. Set these:

| In the window | Set to | Why |
|---|---|---|
| **Account** | Not ticked | If it is ticked, all rows go into that one account, whatever the file says. It can be ticked already when the window opens |
| **Use account number instead of account name** | Not ticked | The file contains names |
| **From Date**, **To Date** | Not ticked | Otherwise rows are left out |
| **Duplicates** | Ticked, with **By transaction number** and **Skip** | Entries that are already there are skipped |
| **Include payee field in notes**, **Pattern match Payees**, **Color** | Not ticked | They change the entries |
| **Decimal Char** | `.` (a point) | The file is written this way |

3. Look at the tab **Account** in the window. No account may say `Missing`: MMEX would add it with the opening balance 0 and today as its opening date. `Warning` is normal for an account of another type than Checking, for example a credit card. Otherwise it means another currency: stop then.
4. Choose **OK**. MMEX asks "Do you want to import all transactions?" and has **No** selected. Choose **Yes**.
5. Read **Total Imported** in the message. **Duplicates Detected** stays at 0, also when entries are skipped. The tab **Log** has the line "Error: Transaction skipped as duplicate" for each skipped entry. Count skipped entries there, or subtract: entries in the file minus Total Imported.

## A. Invented import

The files are in `fixtures/synthetic/first-import`, in the folders `november` and `december`. A test checks that the numbers below fit the files.

**Done on 2026-12-26 with MMEX 1.9.5,** without the optional A6. The results are in [MMEX Integration §7](Transaction_Classification_MMEX_Integration.md).

### A1. Prepare MMEX

- [ ] Note the version: **Help → About**.
- [ ] Make a new, empty database: **File → New Database…**, for example `trial.mmb`. Choose the Canadian dollar as base currency.
- [ ] Add three accounts of the type Checking, with these names, currencies and opening balances. Set the opening date of each to 2026-11-01. The small letters in `example savings` are intended: MMEX has to find the account anyway.

| Name in MMEX | Currency | Opening balance |
|---|---|---|
| Example Chequing | CAD | 1000.00 |
| example savings | CAD | 500.00 |
| Example US Checking | USD | 800.00 |

### A2. Prepare the program

- [ ] Build the page once, in the folder `frontend`: `npm run build`.
- [ ] Start a trial in the main folder: `uv run --project backend scripts/try_program.py --new`. It has settings of its own, so nothing invented gets into your real ones. `--new` deletes the settings of an earlier trial.
- [ ] On the page **Accounts**, add three accounts. Leave the changeover date empty.

| Name | Bank | Currency | Reference key |
|---|---|---|---|
| Example Chequing | Example Bank | CAD | example-chequing |
| Example Savings | Example Bank | CAD | example-savings |
| Example US Checking | Example Bank US | USD | example-us-checking |

- [ ] On the page **Categories**, choose **Add the starter list**. Then add the category `Snacks/Drinks` for spending. MMEX does not know it yet.

### A3. November

- [ ] On the page **Start**, open the three files in `november` and choose the account of each. You should see 11, 2 and 3 transactions, and 1 skipped line in `us-checking.csv` that is still pending at the bank.
- [ ] Choose **Review the rows**. You should see **Needs review: 16**.
- [ ] Choose **Correct** for each of these texts. Where the last column says so, choose **Always for this payee** first, then **A new payee**.

| Text from the bank | Payee | Category | Next time |
|---|---|---|---|
| EFT CREDIT EXAMPLE EMPLOYER | Example Employer | Income: Salary | Always for this payee |
| POS MERCHANDISE CAFÉ EXAMPLE | Café Example | Snacks/Drinks | Always for this payee |
| POS MERCHANDISE EXAMPLE FISH & CHIPS | Example Fish & Chips | Food: Restaurants | Always for this payee |
| POS MERCHANDISE EXAMPLE "CORNER" SHOP | Example "Corner" Shop | Food: Groceries | Always for this payee |
| POS MERCHANDISE EXAMPLE HARDWARE | Example Hardware | Home: Improvement | Always for this payee |
| POS MERCHANDISE EXAMPLE GROCER | Example Grocer | Food: Groceries | Always for this payee |
| INTEREST EXAMPLE BANK | Example Bank | Income: Interest | Always for this payee |
| EXAMPLE BOOKS SAMPLEVILLE ON | Example Books | Hobbies | Always for this payee |
| EXAMPLE BAKERY SAMPLEVILLE ON | Example Bakery | Food: Snacks | Always for this payee |
| EXAMPLE PETS SAMPLEVILLE ON | Example Pets | Pets | Always for this payee |

- [ ] The second purchase at the café is ready by itself now, so it is no longer in the list.
- [ ] **The payment to a person,** 40.00 to Sample Person: choose **Correct**, the payee **Another name, only for this** with the name `Sample Person`, the category Gifts: Gifts, and **Just this one**.
- [ ] **The refund,** 25.00 from Example Hardware: the program suggests the category of the purchase, Home: Improvement. Choose **Confirm**.
- [ ] **The linked transfer,** 200.00 from Example Chequing to Example Savings: both sides are one line. Choose **Confirm**.
- [ ] **The transfer whose other side comes later,** 150.00 on 2026-11-30: open **Say where the other side is**, choose Example Savings as the other account, then **Confirm with only this side**.
- [ ] You should see **Needs review: 0**.
- [ ] On the page **Export**, choose Money Manager Ex (QIF). You should see **15 entries, among them 2 transfers**. `Snacks/Drinks` becomes `Snacks-Drinks`, because a slash starts a tag in MMEX.
- [ ] Save the file, and import it as described above.
- [ ] Compare with import 1 in the table below. Example Savings has 851.25, although the bank would show 701.25. **This is right for now. December evens it out.**
- [ ] Look into MMEX:
  - Café Example is there twice on 2026-11-03, with its accent.
  - The refund is a deposit in Home:Improvement, not income.
  - The 200.00 is one transfer that is in both accounts.
  - The category Snacks-Drinks is new.
  - There are still only three accounts, and `example savings` has its entries.

### A4. December, with the network switched off (SEC-09)

The files overlap: four entries are already in MMEX, among them the 150.00. Now its other side is in the file of Example Savings.

- [ ] Choose **Quit** on the page.
- [ ] Switch the network off: Wi-Fi off, and the cable unplugged. A web page such as `example.com` must not open now.
- [ ] Start the trial again, without `--new`: `uv run --offline --project backend scripts/try_program.py`. Your accounts, payees and categories are still there. The files are not, because the program keeps no transactions.
- [ ] Open the three files in `december` and choose the account of each.
- [ ] Choose **Review the rows**. You should see **Ready: 8** and **Needs review: 4**, which are the two sides of two transfers. Confirm both.
- [ ] On the page **Export**, you should see **10 entries, among them 2 transfers**. Save the file and import it.
- [ ] Compare with import 2 in the table below. The 150.00 must not be there twice.
- [ ] Import the same file once more, and compare with import 3.
- [ ] Everything worked without a network. Switch it on again.

If you already imported December with the network on, do these steps again up to saving the file. You do not need to import it.

### A5. What you should see

| Import | File | Entries in the file | Total Imported | Skipped | Example Chequing | Example Savings | Example US Checking |
|---|---|---|---|---|---|---|---|
| 1 | November | 15 | 15 | 0 | 1971.85 CAD | 851.25 CAD | 739.24 USD |
| 2 | December | 10 | 6 | 4 | 3345.95 CAD | 951.25 CAD | 715.91 USD |
| 3 | December again | 10 | 0 | 10 | 3345.95 CAD | 951.25 CAD | 715.91 USD |

**851.25 after import 1 is right for now. December evens it out.** The bank would show 701.25 for Example Savings: the 150.00 already counts in MMEX, but arrives in the bank's file only in December. After import 2, all three balances are those of the bank.

### A6. Optional, with the network on: does anything try to use it?

A4 shows that nothing needs a network. This shows that the page does not try to use one either.

- [ ] Start the trial again with `--new`. On its page, open the developer tools of the browser (F12) and choose **Network**.
- [ ] Tick **Preserve log**, then load the page again (F5), so that the list begins with the page itself.
- [ ] Go through A2 (from the accounts on) and A3 again, up to saving the file. You do not need to import it. Leave the developer tools open the whole time.
- [ ] Every address in the list starts with `http://127.0.0.1`. The list shows only the end of an address: point at it to see all of it, or add the column **Domain** with a right click on the header.
- [ ] Shorter: type `-domain:127.0.0.1` into the filter. It hides everything from this computer, so the list must be empty.

An address that starts with `blob:http://127.0.0.1` is the file that you save, and one with `chrome-extension://` belongs to an extension of your browser, not to this program. A private window usually has no extensions.

### A7. Report and clean up

- [ ] Report the MMEX version, Total Imported and the three balances after each import, whether A4 worked without a network, the result of A6 if you did it, and everything that looked different.
- [ ] Delete the saved files and `trial.mmb`.

## B. Real import, into a copy

**Done with MMEX 1.9.5, reported on 2026-12-31.** The results are in [MMEX Integration §7](Transaction_Classification_MMEX_Integration.md). Step B7 is next.

**Nothing is ever deleted in the real database.** Entries are deleted only in the copy, and only for this test. How the real database begins is in B7.

Only after A had the right results and they are recorded, including the session with the network switched off (A4).

### B1. Make the copy

- [ ] Close MMEX, so that the file is complete.
- [ ] In the file explorer, copy your database file (`.mmb` or `.emb`) and give the copy a clear name, for example `copy-for-test.mmb`. Leave the original where it is.
- [ ] Start MMEX. It may open the original by itself, so choose **File → Open Database…** and open the copy.
- [ ] The title of the window shows the name of the copy.

### B2. Get the copy ready

- [ ] **Before anything else: is the copy open, and not the real database?** Look for the name of the copy, for example `copy-for-test`, in the title of the MMEX window. If it is not there, stop and open the copy.
- [ ] Choose a changeover date, for example the first of a month. The program writes only rows from this day on.
- [ ] Compare the balance of each account in MMEX at the end of the day before with your bank statement. If it is wrong already, the balance after the import is wrong by the same amount. Correct the opening balance or the missing entry first, or note the difference.
- [ ] Look at the title once more. Then, **only in the copy**, delete the entries of these accounts that are dated on or after the changeover date and that the bank files contain. The program writes them again, and MMEX does not recognize the old ones, because they have no number from this program.
- [ ] If MMEX has an account locked up to a date, that date must be before the changeover date. MMEX leaves out entries in a locked period without a message.

### B3. Prepare the program

- [ ] Start the program with its real settings: `uv run --project backend transaction-classification`.
- [ ] Add your accounts. Each name must be the one in MMEX, except for capital letters. Enter the changeover date.
- [ ] Name your categories as in MMEX. MMEX adds every name that it does not have.
- [ ] Choose each reference key with care. It must never change later, or MMEX would add everything again.
- [ ] Download the bank files, starting on the changeover date or earlier. Open the files of all accounts together, so that both sides of a transfer are found.
- [ ] Note the number of skipped and invalid lines on the page **Start**. Skipped lines are pending at the bank and come with a later download.
- [ ] Review all rows. On the page **Export**, choose Money Manager Ex (QIF). Note the number of entries and transfers, and the number of entries for each account.
- [ ] Save the file.

### B4. Import

- [ ] The title of the MMEX window shows the name of the copy.
- [ ] Import the file as described at the top. **Account** and **Use account number instead of account name** are not ticked.
- [ ] Total Imported is the number of entries in the file.
- [ ] Import the same file again. Total Imported is 0.

### B5. Compare with the bank

- [ ] For each account, compare the balance in MMEX with the balance of the bank **on the last day of the file**. Leave out what is still pending at the bank.
- [ ] If a balance differs, look for the reason in this order:
  1. The balance was already wrong before the changeover date (B2).
  2. The bank counts pending rows.
  3. A transfer was confirmed with only one side, and the other side is not in the bank's file yet.
  4. Old entries on or after the changeover date were not deleted, so they are there twice.
  5. Rows were left out in the review, or were invalid.
- [ ] Look at a few entries: a purchase, a refund, a transfer between your accounts, and a payee with an accent or quotes, if you have one. Date, sign, payee and category are right.
- [ ] No account, and no category that you did not expect, was added.

### B6. Report and clean up

- [ ] Report only these: the number of entries in the file, Total Imported of both imports, and for each account "matches" or "differs". No names and no amounts.
- [ ] Delete the exported file and empty the recycle bin. It contains your transactions.
- [ ] Delete the copy, or keep it until you trust the result. Your original has not changed.

### B7. Later, in the real database

Only after B5 matched and the result is recorded.

- [ ] Make a copy of the database, now and before every later import.
- [ ] Delete nothing. For each account, the changeover date is **the day after your last entry** that you typed or imported by hand. Entries typed ahead, for example next month's rent, do not count. Set the date on the page **Accounts**, because the one of the test is still there.

Then these three, in this order:

1. [ ] **Before the export: is anything missing?** Rows from before the changeover date are never exported. Compare the balance on the day before it with the bank, and type missing entries by hand.
2. [ ] **In the review of the first export: is a purchase already there?** You may have typed it before the changeover date, and the bank posted it after. Compare the rows of the first five days with your last entries in MMEX, and choose **Leave out** for those that are already there.
3. [ ] **In every review: did MMEX enter it already?** This applies to entries typed ahead and to scheduled transactions. Switch scheduled transactions off for bank accounts, or leave out the bank row each time.

The program does not remember what you left out. If a later bank file has the same row again, leave it out again.
