# Transaction Classification — Development Roadmap

**Draft v0.9.4 | 2026-12-16 | Issue numbers are new since v0.8; none has been created on GitHub yet**

## 1. The plan in one picture

```mermaid
flowchart LR
    M0[M0<br/>Check facts,<br/>set up] --> M1[M1<br/>Program that<br/>starts and saves settings]
    M1 --> M2[M2<br/>Open files]
    M2 --> M3[M3<br/>Payees and<br/>categories]
    M3 --> M4[M4<br/>Review and<br/>remember]
    M4 --> M5[M5<br/>Export]
    M5 --> U([First useful version])
    U --> M6[M6<br/>Rules]
    M6 --> M7[M7<br/>First release]
    M7 -.-> L[M8+<br/>Later ideas]
```

M0 to M5 are the shortest way to something the owner can use every month. Milestones have an order, not dates. After M5, use it for a month or two and let that decide what comes next.

| Size | v0.7 | Now |
|---|---|---|
| Issues for the first release (M0–M7) | 37 | 32 |

## 2. M0 — Check the facts and set up

| Issue | What | Done when |
|---|---|---|
| M0-01 | Repository with README, license, CONTRIBUTING, SECURITY and `.gitignore` for private files | Present; secret scan of the history is clean. **Done** |
| M0-02 | MMEX test with two invented QIF files | Balances match and the second import adds only the new entries. **Passed;** balances still to be recorded |
| M0-03 | Compare two real downloads of the same period from each bank (OD-31) | The owner compares them locally and reports only whether the texts are identical. If not, the number scheme changes before any code. **Passed** for both banks |
| M0-04 | Tools: Python 3.14 and uv, Node LTS, lint, types, tests, secret scan and CI | A clean checkout passes on Windows and in CI; every dependency supports Python 3.14; UI-01, UI-03. **Done** |

Simplii also offers QFX files (Import Profiles §4). They bring no better store names, so reading them stays in M8.

## 3. M1 — A program that starts

| Issue | What | Done when |
|---|---|---|
| M1-01 | Start, free local port, open the browser with a start key, come back after closing the browser, quit | SEC-01 to 03, SEC-14, API-08. **Done** |
| M1-02 | Settings file with first tables for one local user (ADR-020), upgrades and automatic copy | DB-02, 03, 07. **Done** |
| M1-03 | API skeleton, errors, contract and generated types | API-01, 02, 06. **Done** |
| M1-04 | Page skeleton with accounts, including reference key and changeover date, and the choice of theme. The theme picker moves from the start page to a Settings page in the main menu, under "Appearance". The choice is saved through `/preferences` in the settings file, not in a cookie or browser storage, because the port changes at every start | Keyboard use; accounts survive a restart; UI-04. **Done** |

## 4. M2 — Open files

| Issue | What | Done when |
|---|---|---|
| M2-01 | CSV reader and profiles for Simplii and USAA | FIN-01 to 05, 17, 20. **Done,** except the parts of FIN-04 and FIN-17 that need the mapping screen and the export |
| M2-02 | Working session in memory: open, close, list, finish. With open files, the Quit button asks first | FIN-06, FIN-08; SEC-04 to 06. **Done** |
| M2-03 | Mapping screen, in four parts: more settings in a layout, saved layouts, unknown files in the session, the screen. **Done** | An unknown file can be mapped once and is recognized the next time |
| M2-04 | Type from patterns and fallback, in two parts: the type of each row with its reason, then patterns and fallback on the mapping screen. **Done** | CE-04 (the order; rules follow in M6), FIN-10, FIN-16 |
| M2-05 | Transaction numbers. **Done:** the calculation for rows and transfers, each open transaction with its number, and finding different rows that share one. The export uses them in M5 | FIN-07, 18, 29 to 31, 33 and the generated overlap test, except the warning of FIN-31 (M8) and stopping the export in FIN-33 (M5-02) |

## 5. M3 — Payees and categories

| Issue | What | Done when |
|---|---|---|
| M3-01 | Text cleanup and identifying texts, in two parts: the cleanup with its settings in the layouts, then recognizing the payee. **Done;** used for open rows from M3-02 on | CE-01, CE-02, CE-24 |
| M3-02 | Payees, including people, and their identifying texts, in four parts: 1. saving them (**done**), 2. the payee of each open row and trying a text (**done**), 3. the page, with names from the open files, cash and deleting (**done**), 4. bank names of accounts. **Done.** See the notes below | Managed on one page; DB-03 with two payees and the same text for all banks |
| M3-03 | Categories, in three parts: 1. saving them, with the starter list (**done**), 2. the page (**done**), 3. the possible categories of a payee, and merging. **Done.** See the notes below | DB-04 and TAX-07 for payees; M4-02 and M6-01 add their own settings. TAX-08. The list is approved as a starting point (OD-29) |

**Notes for M3-02 (owner decisions, 2026-12-22):**

- The same text for the same bank cannot be saved for two payees, also not a text for all banks (Settings Storage §2).
- When the user enters the bank of an account, the page suggests the bank names already in use.
- When the user renames the bank of an account and that bank has saved texts, the page says how many texts would stop matching and offers to take them along. If another account still uses the old name, they are copied, otherwise moved. A text that another payee has at the new bank is never overwritten; the page names it. If the bank name is cleared, the page only warns, because the texts would then apply to all banks. A change only in case or spaces asks nothing.
- The new bank name and all changes to the texts are saved in one transaction: everything or nothing. A text that stays behind because of a conflict is not an error; the rest is saved. Accounts and payees that are switched off count too.
- When the user adds a text from a row, the cleaned name is filled in. If a typed text matches no open row, the page says so before saving. It also shows before saving if a text would take rows away from another payee.
- Deleting a payee removes its name from the settings file. The question before it says that copies from before upgrades can still contain the name, and offers to delete them too, as a separate choice that is not selected at first (Security §7). It also says that without them there is no way back to the settings from before an upgrade.
- The page shows the bank of a text in the spelling of an account that uses it, and the saved lower-case form only if no account does.
- A text is for all banks only if the user chooses that. An empty bank name is refused.
- If a new text conflicts with a payee that is switched off, the page says that it is switched off.
- Cash rows find their payee by the kind `cash`, not by its name (Engine Design §5.1).
- A new text is for the whole name unless the user chooses the start. If other names without a payee start the same way, the page says how many and offers that start. It never switches by itself. Checked by the owner, counts only: 18 stores have several names, usually because of a branch number; they are 82 of 539 card rows.
- The bank of a text is chosen from the banks of the accounts. If no account has a bank name, the page explains that only "All banks" is possible, and links to the accounts.
- For a name from the open files, the page offers "New payee" and next to it "Add to an existing payee", with a search. Two banks often write the same store differently, and it should not become two payees.
- If copies of the settings cannot be deleted, the payee is still deleted. The page names the copies that are left, says to close the program that uses them, and offers to try again, although the payee is already gone.
- If a name comes from accounts at several banks, or from one without a bank name, no bank is filled in.
- Possible transfers stay among the names without a payee, with a note when they need none (Export Design §4).
- A payee that is switched off can get a name too. The page warns that its texts fit no rows and offers to switch it on, but never does so by itself.
- The merchant type of a payee waits for the rules (M6-01).

**Notes for M3-03 (owner decisions, 2026-12-23):**

- The starter list is added only when the user asks. An empty page offers it next to "Add category".
- The rules for names, kinds, archiving, deleting and merging are in Taxonomy Design §6.4.
- After a category is renamed, moved or merged, the page reminds the user to do the same in the budget program. Otherwise the next import would create the name there again.
- Before a merge, the page asks and says how many payees it concerns. Everything is saved in one transaction, or nothing.

## 6. M4 — Review and remember

| Issue | What | Done when |
|---|---|---|
| M4-01 | **Done.** Review list with filters, reasons, confirm many, leave out, undo, in six parts: 1. the rows with state, suggestion and reason (**done**), 2. decisions and undo (**done**), 3. the page (**done**), 4. the form to correct rows (**done**), 5. matching bank categories (**done**), 6. "Save and next", and the list keeps its place (**done**). See the notes below | CE-12, 14, 25; API-03, 04; UI-02; FIN-27 for choosing a category; usable with the keyboard only. Changing a payee, its texts or its possible categories, merging categories, or changing the bank name of an account gives the session a new revision, with a test; a decision based on the old state is refused with `412` |
| M4-02 | "Always for this payee", in five parts: 1. saving the choices, with merging and deleting (**done**), 2. rows that are ready or filled in, with the reason (**done**), 3. saving payee, text and choice with a correction, and undo (**done**), 4. the form (**done**), 5. the choices on the Payees page (**done**). **Done.** See the notes below | CE-23, CE-28, DB-05, CE-14: next month's rows are ready, or have the default filled in. "A rule still wins" in CE-23 is tested with M6-01 (**done**). Merging a category also moves the "always" choices, and the question before it counts them (DB-04) |
| M4-03 | **Done.** People and refunds, in four parts: 1. the original category of a refund (**done**), then the earlier purchases to choose from (**done**), 2. the question what a payment from or to a person was for (**done**), 3. layouts that say "ask each time", for checks deposited by phone and payments between people (**done**), 4. layouts that suggest the kind of a new payee (**done**) | FIN-27, FIN-28 |
| M4-04 | Learn from an existing budget, in seven parts: 1. opening the export, with a layout for MMEX (**done**), 2. matching the rows (**done**), 3. category names (**done**), 4. proposals and approval (**done**), 5. the page, in four pull requests: a. opening the export and what matches (**done**), b. category names (**done**), c. proposals and approval, with a link to the place for the cash payee if one is missing (**done**), d. another name for a new payee, and remembering in memory what the user left out (**done**), 6. replay, in two pull requests: a. the calculation and its API (**done**), b. the page (**done**), 7. exports of other programs, in three pull requests: a. reading them, with two amount columns, a column for the main category and transfers without a type (**done**), b. saving their layouts and trying them on an open export, with the number of entries that count as transfers (**done**), c. the mapping screen (**done**). The rules are in Export Design §6 | CE-26, 27; FIN-22. The replay with real files (CE-27) waits until the tests before real bank files pass (§7) |
| M4-05 | Look up a store: a button that opens a web search, as decided in OD-33 (Security §5.1). **Done** | SEC-13 |

**Notes for M4-01** (owner, 2026-12-23):

- A row can be confirmed with a payee, a known type and a category. A possible transfer needs a category of the kind transfer or neutral.
- **Choosing a category can set the type** (part 2), but only for a possible transfer and an unknown type. The page shows the new type before the user confirms. An expense category makes money in a refund and money out spending. An income category makes money in income, and is refused for money out. A transfer category makes a possible transfer. A neutral category changes nothing: a possible transfer stays one, and for an unknown type the user chooses the type. All other types stay as they are, so a refund never becomes income by choosing a category: income categories are refused for it.
- "Confirm many" takes only rows with a complete suggestion, and is one undo step. "Select all" leaves out payees that are asked about each time.
- A new name typed in a correction counts for those rows only and is not saved.
- A decision belongs to the account and the transaction. It ends when no open file contains the row; the page says how many before.
- A payee or category that a confirmed row uses cannot be deleted. A merge gives confirmed rows the category that stays.
- Undo has up to 100 steps. It never brings back a category or payee that no longer exists: after a merge, the category that stays is used; after a deletion, the row goes back to review and says why. A test for each.
- **After a `412`** the page loads the new data and keeps the selection (part 3) and whatever was typed in the open correction (part 4). It says that something changed, and the user confirms again. It never repeats a decision by itself. With a test.
- **A change in the same tab**, such as creating a payee during the review, causes no `412` on the next click: the page takes over the new revision (part 3). With a test. Changes that cannot affect a row, such as the theme, do not count.
- The page shows the messages for deleting a payee or category that a confirmed row uses, and says how many decisions are lost before a file is closed or gets another account (part 3; `own_decisions` in the API).
- **A category that does not suit the type** (part 4): the form says why and offers the type that suits as one button, for example "Change to possible transfer". The type changes only with that click. For a refund, income is not offered: there the user changes the type. Nothing is offered either for a category that is neither spending nor income, because two types suit it, and for several rows that need different types.
- **A confirmed row before the changeover date** (part 3) shows "Won't be exported: before the changeover date". The counts on the page list these rows separately.
- **Another payee in the form** (part 4) takes away the old suggested category. If exactly one possible category of the new payee suits, it is chosen, and the user sees it before confirming. A category that the user chose or confirmed stays.
- **A typed name that a saved payee has** (part 4): the form offers to use that payee, and says so if it is switched off.
- **"Save and next"** (part 6, before M4-02): saves the correction and opens the next row that needs review, in the order and with the filters of the list. The form shows the position, for example "3 of 40"; rows that were finished this way still count, so the total stays. A complete row without changes is confirmed as shown, also with "Confirm". After the last row, the form closes and says how many before it still need review.
- **The list keeps its place** (part 6): when the form closes, the list is where it was, with the keyboard focus on that row, or on the next one if it left the list. After a visit to another page, such as Payees, the decisions, the filters and the place are still there. What was entered in an open form is not kept. All this is only in memory.
- **Bank categories** (part 5) are matched on the page Categories, for each bank name. They go along if an account gets another bank name, and a merge moves them; the question before both counts them. The form to correct rows shows what the bank said, and why an archived match suggests nothing. A change in another tab is marked with its new value, and never overwritten without a refusal first.
- **Only rows that are shown can be selected** (part 3), at most 100 at once. Another filter or another part of the list ends the selection, so that nobody confirms rows that they do not see.
- Marked as unknown is a state of its own that nothing automatic changes.

**Notes for M4-02** (owner, 2026-12-23):

- "Always for this payee" saves a new payee and its identifying text in the same step ([Engine Design](Transaction_Classification_Engine_Design.md) §8.1), so the user does not have to go to the Payees page. "Just this one" still saves nothing.
- **A new payee needs its kind** (part 4). "Store" is selected at first. For a person or a payment service, "always" becomes "use as default".
- **The text is shown before saving** (part 4). It starts as the whole cleaned name, and a shared start is offered, as on the Payees page. A saved payee that does not recognize the row yet gets the text in the same step. Cash rows need none.
- **A shared start for several rows** (addition to part 4; owner, 2026-12-24) ends at a whole word and has at least five characters. Before saving, the form shows how many other open rows it would match, with their names, and marks those that belong to another payee. Tests with one name that the bank cut at 15 characters and one complete name (**done**).
- **Rows of one store from two banks** (addition to part 4; owner, 2026-12-24): the form explains that each bank needs its own text, and suggests no start for all banks (**done**).
- **If the layout gives another type** than the choice was made for (Engine Design §8.1), the choice is only filled in (part 2). "Select all" leaves the row out, the user can still select it, and the row shows both types, for example "Your choice: spending. The bank's text looks like a transfer." A test in which "Select all" and "Confirm many" do not confirm such a row.
- **The reason** shows the year if it is not the current one (part 2).
- **Undo** restores the rows at once, then offers to remove the choice or to bring back the one that it replaced (parts 3 and 4). A new payee and its text stay, and the page says so.
- **A choice that was brought back is exactly as it was** (part 3), also switched off, with its day, its type of the layout and its account. A test with a choice that was switched off (**done**).
- **A choice that would never do anything is refused** (part 3): the program tries it, and if it would not recognize the payee of each row afterwards, nothing is saved.
- **Several choices for one payee in a row, in the same tab, never cause a refusal** (parts 3 to 5). The page takes over the new revision of the payee each time, as for the review. Tests in parts 2 and 3 show that the revision in each answer is enough for the next one. The form has its own test (part 4); so does the Payees page (part 5).
- **After a refusal** (part 4; owner, 2026-12-24) the form keeps everything that was entered, names the rows that would not be recognized, and offers to confirm "just these" without the choice.
- **Rows with different types from the layout** (part 4; owner, 2026-12-24): before saving, the form says for which type the choice will be, and that later rows of the other types stay in review. The first one in the order of the list counts, whatever the order of the selection. With a test.
- **The Payees page** (part 5) lists the choices of each payee with their place, day and exception. It changes category and type, switches a choice off or on, and deletes it. Direction and account cannot be changed: for another place, there is another choice. New choices are not made there, but with a correction in the review or from the proposals of a budget. A deleted choice can be brought back exactly as it was until the user leaves the page.
- **Deleting a payee** also deletes its choices, and the question counts them (part 1).
- Confirmed rows never change because of a new choice.

**Notes for M4-03** (owner, 2026-12-24):

- **A refund of another amount** gets no suggestion. Instead, the form shows up to three earlier purchases from the same payee in the open files, the newest first, with date, amount and category. One click takes over the category, and the user still confirms the row. In the owner's files (counts only), 2 of 11 refunds match a purchase exactly, 7 have the store with another amount, and 2 have no purchase.
- **The purchase comes before the "always" choice,** with the rules in ADR-006 and Engine Design §8.2 (**done**).
- **The kind of a new payee** (part 4): a pattern of a layout can suggest it with its own field, `suggested_kind`, because `payee_kind` decides the payee. Simplii's `INTERAC E-TRANSFER RECEIVE` and `INTERAC E-TRANSFER SEND` and USAA's `Zelle` suggest "Person". The user sees it in the form and can change it, for example for a landlord. Phone deposits suggest no kind.

**[ADR-006](adr/ADR-006-classification-precedence-acceptance-policies.md)** is accepted by the owner, since 2026-12-31 also the order among rules (OD-09).

## 7. M5 — Export: first useful version

| Issue | What | Done when |
|---|---|---|
| M5-01 | Transfers between own accounts, in four parts: 1. the rules and the numbers (**done**), 2. decisions in the session and the API, with undo (**done**), 3. the review shows a pair as one line and asks about the others (**done**), 4. the same changeover date for all accounts (**done**). A row that the user filed under Transfer:Friends is never paired as one, with a test (owner, 2026-12-24). See the notes below | FIN-21, FIN-24, FIN-34 |
| M5-02 | **Done.** Target profiles, export check and choice of dates, in three parts: 1. the target profiles, with `mmex-qif`, `mmex-csv` and `general-csv` (**done**), 2. the export check in the program and the API (**done**), 3. the page Export (**done**). See the notes below | TGT-01, 03, 05; TGT-02 and TGT-04 for the entries; FIN-12, 32, 33 (stopping the export); API-07 for the check |
| M5-03 | **Done.** QIF and CSV writers, and saving the file, in three parts: 1. the writers (**done**), 2. the export in the program and the API, with the names that change (**done**), 3. saving on the page (**done**). See the notes below | FIN-23, 25; SEC-07; TGT-02, TGT-04 and API-07 for the written files. The export check notices if two categories get the same name in the file, for example `A/B` and `A-B` when a slash becomes a hyphen, names both and stops the export |
| M5-04 | **Done.** Import steps in the page, and a recorded MMEX test of the real output, in three parts: 1. the import steps, and the accounts that the open budget does not have (**done**), 2. SEC-01 and SEC-09 for the running program, invented files for two overlapping months and [two checklists](First_Import_Checklists.md) (**done**), 3. the recorded imports: the invented one passed with MMEX 1.9.5 on 2026-12-26 ([MMEX Integration §7](Transaction_Classification_MMEX_Integration.md)), also the session with the network switched off; the real import into a copy passed too, reported on 2026-12-31 (**done**). See the notes below | Testing Strategy §8 |
| M5-05 | Copy a target profile and change it, with a preview, and choose the preferred one (owner, 2026-12-25), in three parts: 1. saving and using own profiles, and safe texts for every separator (**done**), 2. the preferred profile, and where a hint comes from (**done**), 3. the page to copy and change, with the preview (Export Design §2.3) (**done**). After M5-04, so that the first real import does not wait for it, but needed for version 1.0 | FR-043; the general CSV of FR-015; DB-03 for the new table. A profile with another separator than a comma is safe from formulas too, also if a spreadsheet splits its lines at commas, with a test. Until then, no such profile comes with the program. For a profile that did not come with the program, the page says where a hint comes from, for example "Note from this profile: …", with a test (owner, 2026-12-26) |
| M5-06 | A clearer layout (owner, 2026-12-26), in five parts: 1. a wider page (**done**), 2. the menus "Steps" and "Setup" (**done**), 3. the page Start (**done**), 4. a bar on the page Review that stays visible (**done**), 5. tooltips (**done**). Part 3 of M5-05 comes afterwards, so that its page is built once. See the notes below | UI-05; UI-01 also for the color of "needs review" on the page, on cards and on hints; axe-core on Start (empty and with files), Review and Export; all six combinations of theme and mode |
| M5-07 | Choose a bank file right after adding an account, or later for a saved one (owner, 2026-12-30). See the notes below. **Done** | FR-001; a file for each case, also after a change in another tab |

**Notes for M5-02** (owner, 2026-12-25). The rules are in Export Design §2.2.

- **Undecided rows are never written** (OD-40). "Export without these 12 rows" shows their total per account, and says that the balance in the budget differs from the bank by these totals until they are exported.
- **Two rows with the same number:** the message names both, with date, amount and payee, and one of them can be left out. The same bank row in two open files is written once, with a test.
- A confirmed row before a changeover date that was set later is not exported either.
- The export check lists all waiting transfers with their number and their total for each currency.

**Notes for M5-01** (owner, 2026-12-25). The rules are in Export Design §4.

- **A pair is one line in the review** (part 3, **done**), with both dates if they differ, and is confirmed with one click for both sides. It is ready only if both rows are ready because of an "always" choice. The form for a pair offers no "always", because a transfer needs no payee (owner, 2026-12-25).
- **A warning** when the user rejects a pair or writes it as ordinary rows (part 3, **done**), because this is not remembered and a later export could add it a second time.
- **A row that waits** (parts 2 and 3, **done**): the user names the other account, writes the row anyway, or says that the other account is not in this program. Then it becomes an ordinary entry with a payee and a category. The page warns before writing money in, not for money out (owner, 2026-12-25). No waiting row is left out silently.
- **The changeover date** (part 4, **done**): when the user sets it for one account, the page offers to use the same date for the others (Export Design §5.1).
- **Transfer:Own Accounts** is found by its fixed key (part 2, **done**).
- **Cash, rebates of machine fees and payments to people never wait** (part 1, **done**; Export Design §4). Card payments do. Remembering the other account comes later (§10).

**Notes for M5-03** (owner, 2026-12-25). What the writers do is in Export Design §7.2.

- **No text can run as a formula** in a spreadsheet, as `SECURITY.md` promises (SEC-07). This is about every text in a CSV file: account, payee, category and note, also names that the user typed. A text that starts with `=`, `+`, `-` or `@`, also after spaces, gets an apostrophe in front. A tab or a line break becomes a space, wherever it is. The wide signs `＝`, `＋`, `－` and `＠` count too, and so does a sign after a semicolon, a tab or a `|` inside a text. Only the file changes, never the original text (part 1, **done**). In the owner's files (counts only), 0 of 992 bank texts and 0 of 259 names change because of this.
- **Real amounts stay numbers.** They are written by the program and are never treated as text, so `-41.23` stays as it is. A payee called `-41.23` gets the apostrophe.
- **This goes for every CSV file, without an exception,** also for `mmex-csv`. In the owner's files (counts only), 0 of 204 payees, 0 categories and 0 of 992 bank texts start with such a sign.
- **The export check names every name that this rule changes,** because the budget program would create a second payee (parts 2 and 3, **done**).
- **A changed name does not stop the export,** also a slash that becomes a hyphen. The page says what it leads to and what to do, for example: "Food/Drinks becomes Food-Drinks. Your budget program may add this as a new category. Rename it here and there to avoid that." One of the owner's 55 budget categories has a slash. Changed bank texts in the notes are only counted.
- **One line for each category to rename** (owner, 2026-12-26). If a changed category has others below it in the file, the page shows only the one to rename, with the number of categories below it (part 3, **done**). A category that is changed itself gets its own line.
- **Two categories with the same name in the file stop the export.** The page names both. Only categories in this export count (part 2, **done**).
- **An account name with square brackets stops a linked transfer in QIF.** The page asks the user to rename the account in both programs. The writer refuses such a name in any case (part 2, **done**).
- **The file name** has the key of the profile and the days, for example `mmex-qif_2026-10-01_2026-10-31.qif`, and the reference key after the profile if only one account is chosen (part 2, **done**).
- **For the general CSV** the page says in one sentence: to open it in Excel with correct accents, use Data > From Text/CSV. The files have no mark (BOM) at the start.
- **Rows without a category** are only listed (Export Design §2.2). For the CSV file of MMEX, the page also says what will happen: MMEX uses the payee's default category, otherwise `Unknown`. The text comes from the target profile.
- **Near the button** the page says: "Create your accounts in your budget program first. New ones would be added as bank accounts." The program does not know which accounts exist there or of what type they are.
- Tests: each of these beginnings in each text column, read back as a spreadsheet would, and next to them a negative amount that is still a number. Also that the export check names a changed name.
- **The status in the README** is updated in the pull request for M5-03 (part 3, **done**). It says what works then, and nothing more, for example: "Status: in development, not released yet. It opens bank files, recognizes payees, suggests categories, lets you review every row and writes a file for your budget program. It has not been tested with real imports yet, and there is no installer." The rest of the README is checked for other sentences that are out of date.

**Notes for M5-04** (owner, 2026-12-26).

- **The import steps are sentences in the target profile** (Export Design §2.1). Missing accounts only warn (part 1, **done**). Two accounts that would become one in the budget program stop the export (Export Design §2.2, **done**).
- **Two checklists in docs,** as steps to tick (part 2, **done**: [First Import Checklists](First_Import_Checklists.md)). *A, invented import,* into a new, empty MMEX database: accounts in CAD and USD, a linked transfer, a refund, a payment to a person, a category that MMEX does not know yet, and a second export that overlaps the first. Each step says how many entries are imported and skipped, and the balance of each account. *B, real import,* into a copy of the database: how to make the copy, the settings in the import window, and what to compare with the bank afterwards. Both say that "Account" and "Use account number instead of account name" stay unticked, and that comparing balances needs a right opening balance (MMEX Integration §4.2). The accounts are created before the import, because MMEX gives a new one the opening balance 0 and the current day as its opening date.
- **SEC-09** gets a test of the running program, and one invented session that the owner does with the network switched off (part 2; the test is **done**, the session by hand, step A4 of the checklist, is **done** too, and A6 looks at the browser's network list).
- **Nothing is deleted in the real database.** There, the changeover date is the day after the last entry by hand. Entries are deleted only in the copy, after checking that the copy is open (Export Design §5.1).
- **`tested_versions`** gets the version after the invented import (**done**: 1.9.5 for `mmex-qif`). The sentence "It has not been tested with real imports yet" in the README was removed after the real one (part 3, **done**). Only QIF is tested; `mmex-csv` stays "not tested yet".
- The owner reports only counts, balances of invented accounts and the MMEX version, never real rows.

**Notes for M5-06** (owner, 2026-12-26).

- **The wider page** (part 1, **done**): the page is up to 1200 px wide. What is read or filled in stays at 672 px: paragraphs, forms and single fields. Lists, cards and tables of transactions use the whole width; tables with only totals do not. In a narrow window, or at 400% zoom, everything is in one column, and a table that does not fit scrolls by itself.
- **Two menus** (part 2, **done**): "Steps" with Start, Review and Export as three cards, and "Setup" at the top right beside Quit. The counts come with the open files.
- **What the steps say** (part 2, **done**). Start: "No files open", "3 files open" or "1 file needs an account". Review: "12 rows need you", or a check mark with "All checked". Export: "After the review", "Ready to export", "Partly saved" or "Saved". "After the review" is only a hint: Export always opens, and exporting without the undecided rows stays possible. Added while building: "1 file needs a layout", "No rows yet" and "Nothing to export", for example if every row is left out.
- **"Saved"** (part 2, **done**; owner decision, 2026-12-27) appears only if every row that can be exported was in a file saved since its last change. Otherwise it says "Partly saved", or "Ready to export" if no row is in a saved file as it is now. The page Export keeps two cases apart. Never in a saved file: "Not saved yet: Example Savings, 12 rows." In a saved file, but changed since: "Changed after saving: Example Savings, 3 rows. If you haven't imported the file yet, save a new one and use that. If you have, make the change in your budget program too, because importing again can skip these rows or add them twice." Rows that are left out are not missing. Saving the same rows for another program, or a smaller part again, changes nothing. A change that is taken back counts as no change. A new name for a payee or category changes its rows; one for an account does not. Undecided rows are not missing, because the card "Review" counts them. **Transfers:** if a program links transfers, its file has one entry for both sides, so a side that is opened and confirmed later counts as saved. If the entry would now be different, for example with another payee, account, date or number, both sides are changed. If the file has one entry for each side, the new row is not saved yet. **Rows that are not wanted any more:** if a saved row is left out later, the page says "Left out after saving: Example Savings, 1 row. The saved file still has it. If you haven't imported the file yet, save a new one and use that. If you have, delete the entry in your budget program." For a row marked as unknown, it starts with "Marked as unknown after saving" and says "correct or delete". These rows are not missing. The message ends with a new file for the account and day, or when the row is put back. All this is only in memory and ends with the files.
- **"Need you" counts exactly the rows that would stop the export,** also those marked as unknown and waiting transfers. A transfer is two rows. Yellow counts have the exclamation mark, "All ready" has a check mark.
- **A row in two files** counts for both files, but once in the total. This is explained only when it happens, in one sentence below the list: "3 rows are in two files and count once in the total."
- **The page Start** (part 3, **done**): a list of files with Details, a box with the next step, and dropping files onto the page. A file dropped on another page is ignored. "Finish" and the totals per account stay below the list. A problem is never hidden behind Details. The heading is "Open your bank files" or "Your bank files"; the menu says "Start". Decided while building:
  - A file says its account, days, rows and currency in one line, and "7 rows need you" or "All ready". Until it can be read, the choice of its layout and account is visible. Afterwards, the account is in the details, together with the totals and the first rows.
  - Details are closed at first, for each file on its own, and stay as they are while the page is open. This is not remembered (owner, 2026-12-27).
  - The number of invalid lines is always visible, with the first three and their reasons, and so are rows that are still pending. The details list all.
  - The box names only one step, in this order: open files, layout, account, review, export. After everything is saved, it says so.
  - Files can be dropped anywhere on this page, with the same limits as for the button. Files that are dropped while others are still opening are not opened, and there is no queue. A message says how many, and stays until the next files are opened (owner, 2026-12-27).
- **The bar on the page Review** (part 4, **done**; owner, 2026-12-27). It stays at the top while the page scrolls; there is no second scroll area. The filter is above it and scrolls away.
  - Line 1: the row groups with their counts. Line 2: "Select all", how many rows are selected, and the buttons with Undo.
  - Two groups get shorter names: "Confirmed, not exported" and "Before changeover". If the groups do not fit on one line, these two appear only if they have rows or are the chosen group.
  - It is frozen only if the window is at least 1024 px wide and 600 px high, so rows stay visible in a low window and at 400% zoom.
  - The message after an action takes the place of the number of selected rows. A long message, an error or the question about a saved choice adds a third line for a moment.
  - A success message goes when another row is selected. An error stays until the next action, or until the user closes it. "Undo" is always in the bar.
  - If a button applies to fewer rows than are selected, the bar says so, for example "5 rows selected, 2 can't be confirmed". The full explanation is below the bar, and screen readers get it with the button.
  - It also says "2 already left out" and "1 already unknown", unless this is so for all selected rows. "Select all" gets the explanation why it leaves rows out.
  - With seven or more groups in a window narrower than 1200 px, the groups need two lines. Then the bar has three.
  - Another group starts at its first row. A row that gets the focus is never behind the bar.
- **Tooltips** (part 5, **done**; with Base UI). They open when the mouse rests on the button or the keyboard reaches it, also if it is greyed out, and close with Escape. Their text is connected to the button for screen readers too. They do not open on a touch screen. **Nothing that the user needs to know before a click is only in a tooltip** (owner, 2026-12-27). On the page Review, "Leave out" and "Mark as unknown" have one only in the bar, not in every row:
  - Close: "Takes this file out of the program. Your download is not changed."
  - Add files: "Rows that are in several files of an account count once."
  - Quit: "Stops the program. It asks first if files are open."
  - Leave out: "These rows are not exported. You can put them back."
  - Mark as unknown: "For rows you can't decide about yet."
  - Undo: "Takes back your last step, also if it was about several rows."
  - Save and next: "Confirms this row and opens the next one that needs you." For a transfer: "Confirms both rows and opens the next one that needs you." The form itself also says that this button confirms.
- Colors come only from `theme.css`.

**Notes for M5-07** (owner, 2026-12-30, **done**).

- The form for a new account has "Save and choose a bank file" beside "Save", but not for an account that exists only in the budget program. The form is checked and the account is saved first. Then the browser's file window opens. The browser can block it, and no page can see that, so the page shows a button for the same right after saving. Every saved account that can have bank files has the button "Choose a bank file" too.
- It is one file, and it gets this account. Whatever happens to the file, the account stays saved, and the page says so: no file was chosen, it was not opened and why, or it is open for this account, with the number of rows and its layout.
- **A known layout:** the page Accounts stays, so that the next account can follow. **An unknown one:** the screen that describes it opens, with the account chosen, and leads to Start afterwards. It does not open by itself while the question about the same changeover date is open, because the question would be lost, or if the same content is open for another account. Then there is a link. If several layouts fit, the user chooses one on Start.
- **The same content is open for another account:** the page names that account and offers to close the new file. Nothing is closed without a click. With decisions, closing is only possible on Start, which asks first.
- A layout still belongs to the format of a bank and not to an account.

**Before real bank files are used:** SEC-01 to 07 and SEC-09 pass, and the first import goes into a copy of the database.

## 8. M6 — Rules

| Issue | What | Done when |
|---|---|---|
| M6-01 | Rules, in four parts: 1. conditions, limits and which rule wins, as a calculation (**done**), 2. the merchant type of a payee (**done**), 3. saving rules, with the API (**done**), 4. rules in the review and in the replay of a budget (**done**). **Done.** See the notes below | CE-03, 05 to 07, 10; TAX-05; SEC-08. Merging a category also moves the rules, and the question before it counts them (DB-04, TAX-07). A rule wins over an "always" choice (the open part of CE-23) |
| M6-02 | Rule editor, in three parts: 1. the trial run, 2. the page with the rules and the form, 3. the warning for gaps and overlaps | CE-11; drugstore example |
| M6-03 | Edit the patterns and the fallback of a saved layout (P0). The mapping screen then also offers "Ask each time" and the suggested kind for a pattern. Warns when the change can move rows to or from `transfer_candidate`, because a linked transfer has another number and would be imported twice (Export Design §3). Columns, dates and amounts follow in M8 | FIN-35; the next file uses the new version |
| M6-04 | Built-in list of known brands (from M9; owner, 2026-12-31), right after M6-01, in three parts: 1. the list and the search in it (**done**), 2. suggestions in the form of the review (**the API is done**, the form follows), 3. "Suggest merchant types" on the page Payees. See the notes below | FR-042 (P1 part); invented brands in the tests; names that a bank cut short |
| M6-05 | A category without looking for it, in three parts: 1. the form fills in the category of a chosen payee (**done**), 2. a usual category for each merchant type: saving it, the calculation, merging and archiving, 3. the page for it, with proposals. Parts 2 and 3 follow after M6-04. See the notes below | The form shows the same as the list for each step of ADR-006; "Select all" leaves out rows with a usual category |

**Notes for M6** (owner, 2026-12-31). The rules are in Engine Design §7, the order in ADR-006.

- **Simpler than the first design:** one list of conditions instead of nested groups, no text patterns, and a currency in every amount limit (part 1 of M6-01, **done**).
- **The page says whether the number itself is included,** for example "less than 50.00" and "50.00 or more" (part 2 of M6-02).
- **The merchant type is optional.** Its keys are in Taxonomy Design §3.1 (part 1 of M6-01, **done**), the choice on the page Payees too (part 2 of M6-01, **done**). The page with the rules says how many payees have none (part 2 of M6-02).
- **The trial run counts the rows that would go back to review,** because a rule that only suggests also comes before an "always" choice (part 1 of M6-02).
- **For which account?** The form for a rule asks this first, with "All accounts" or one account. The condition is called "Is one of these accounts" and is meant for several. If it has only one, a hint says that the rule for one account comes first, and offers to change it with one click (part 2 of M6-02; owner, 2026-12-31).
- **Deleting a payee that a rule uses** is refused, and the message names the rule. Switching the payee off still works (part 3 of M6-01, **done**).

**Notes for M6-04** (owner, 2026-12-31).

- **The source** is the [Name Suggestion Index](https://github.com/osmlab/name-suggestion-index) of the OpenStreetMap community. [ADR-013](adr/ADR-013-reference-data-licensing-taxonomy-mappings.md) is approved only for this list: with a fixed version, source, license and checksum, and with the license text in the repository. Merchant codes and all other outside lists stay open.
- **Only what is needed:** names for Canada, the US or everywhere, with a merchant type, in a compact file in `packs/`. A script makes it. It is run by hand before a release, and the changes are looked at in a pull request. The program never downloads anything.
- **A small list of our own** for online stores and subscriptions, in a separate file, because the source has only physical places. It has only names that are generally known, never names from the owner's files or budget.
- **Suggestions in the form:** up to five names with their merchant type, saved payees first. One click fills in both. Nothing is chosen or saved by itself, and a suggestion never makes a row ready. A saved payee is only chosen, never changed. None for people, payees that are asked about each time, cash and possible transfers, as for "Look up", which stays. Saved payees are found with the same search as brands, and have only their own type. People, own accounts, cash and payees that are switched off are never suggested. A click does not switch to "always", and the form says that the type is saved only with it (owner, 2027-01-02).
- **A brand with several types** has one line for each. They stay together, with the name first, for example "Example Tire: Gas station" (with a colon, because some types have parentheses in their name; owner, 2027-01-02). A brand counts once of the five, also with several lines. A type that the rest of the text names comes first, even if the list does not have it for this brand (owner, 2027-01-01).
- **Short and common names:** a name of up to four letters must match a whole word, and single everyday words are left out of the list. Changed (owner, 2027-01-01): well-known brands that are an everyday word stay, but only up to two country or company words and one group with a digit can follow them. Names with up to three letters or digits always follow this rule (Engine Design §8.4).
- **"Suggest merchant types" on the page Payees** (part 3): shows saved payees without a type and the suggested one. The user can change or untick each line, and nothing is saved before a click. If a brand has several types, none is ticked. People and cash are left out.
- **An online search for stores** as an option is only researched afterwards, as a document with a proposal. OD-33 stays as it is until the owner decides.

**Notes for M6-05** (owner, 2027-01-02).

- **One calculation.** The form asks the program what the rows would show with the chosen payee. It has no order of its own (Engine Design §8.2; part 1, **done**).
- **A usual category for each merchant type,** one or none, is a setting. It is changed on the page Categories, like the matched bank categories.
- **The program proposes it** from the saved payees of the type, and saves nothing without a click. It proposes a category if at least three payees of the type have a clear one, and more than half of these have the same. Clear means an "always" choice for money out, or only one possible category. Department stores, online stores and drugstores start with none, because they sell many things.
- **It is only a suggestion,** never makes a row ready and is not a rule. Its place is after the possible categories of the payee, at the same rank as the matched bank category. If those two differ, both are shown and the user chooses.
- **The list shows it too.** "Select all" leaves such rows out, and the message says how many rows were left out for this reason. The user can still select them one by one. Once one is confirmed with "always", the store no longer needs the guess.
- **New payees get it too,** from a brand that was clicked or a merchant type that was chosen.
- **A refund** gets it if nothing stronger applies. Income and possible transfers never do.
- **Not for people and payees that are asked about each time.** They only have their own default and the steps before.
- **An archived category** stays saved but is not suggested, and the form says why. Merging a category moves it.
- **The form says where the category comes from,** for example "Your usual category for fast food".
- Part 2 adds the new step to ADR-006 and to Engine Design §8.2.

## 9. M7 — First release

| Issue | What | Done when |
|---|---|---|
| M7-01 | Installation for Windows, with notes for macOS and Linux | Someone else installs it from the instructions and runs the demo |
| M7-02 | Full test run with a whole month in the browser (Testing Strategy §7), accessibility, speed and offline check | Testing Strategy §11; results published |
| M7-03 | User guide, demo files, screenshots, release notes. The guide says to start each download at least one full day before the last one ended (Export Design §3) | Uses invented data only |

## 10. Later

| Idea | Phase | Requirements |
|---|---|---|
| **M8: other programs and formats.** Read OFX, QFX, QBO and QIF; write OFX; leave out what an earlier export contains; a second budget program, fully tested; Excel files; edit the columns, dates and amounts of a saved bank layout, with a warning when transaction numbers change (FIN-31; patterns and fallback: M6-03); text cleanup on the mapping screen, with a warning about saved texts that would no longer match; a default layout for an account; accept a fixed currency sign and thousands separators in amounts, if the layout names them | P1 | FR-021, 044 |
| M9: better suggestions. Past choices from an existing budget; joining payees while learning from it (see below), similar spelling, recurring payments, balance per person | P1 | FR-016 to 020, 042 |
| M10: sharing. Bank layouts, target profiles and rules as files to export and import; merchant codes; more languages. A hint in a shared target profile is plain text, and the page says that it comes from the profile (Export Design §2.1; owner, 2026-12-26). The file does not say which profile it was copied from, because that can be a name that the user chose (Export Design §2.3; owner, 2026-12-29) | P1 | FR-023, 029, 031; NFR-10, 11 |
| When a bank needs it: skip rows at the end of a bank file | P1 | FR-001 |
| Small improvement: a link to a payee opens its own entry on the page Payees, not just the page. First for "Test with your past"; other pages can use it too | P1 | FR-008 |
| M11: AI experiments. Compare a conventional classifier, embeddings and a small local model with the simple methods | P2 | FR-024 to 026 |
| M12: splits, command line, more formats, industry codes | P2 | FR-021, 027, 028, 032 |
| Remember the other account for a payee, so that a monthly card payment does not wait each time. A setting of its own, saved only if the user chooses it (owner, 2026-12-25) | P1 | FR-015 |
| Small improvement: choose the search engine for "Look up" (OD-33) | P2 | FR-042 |
| After version 1.0: your own brands and words on a page, saved in the settings. They come before the shipped ones, and an update never overwrites them (owner, 2027-01-01) | P2 | FR-042 |
| M13: public demo. Invented files only, no login, nothing kept; opening other files is switched off | P2 | Only after OD-39 |
| M14: hosted mode for several people. Login through an identity provider, PostgreSQL, HTTPS, privacy duties, sessions across several processes | P2 | Only after OD-39; new requirements, because FR-022, NFR-09 and NFR-12 stay withdrawn |

M8 comes first, because the program should be useful for people who do not use MMEX, and for the owner after a change of program. The second program is chosen by demand; HomeBank, GnuCash and Actual Budget are free and can be tested by anyone.

**Joining payees while learning from a budget** (M9, owner decision, 2026-12-24): if the user gives a new payee a name that a saved payee or another one in the list has already, the page offers to join them. Joining puts their texts and categories together. If their "always" choices differ for the same direction, neither is taken over, and the row says so. Nothing is joined without a click. Until then, such a name is refused (Export Design §6).

M13 and M14 do not depend on M8 to M12. What they need is in [ADR-020](adr/ADR-020-ready-for-several-users-later.md). The program on one's own computer stays the main product.

These are options, not promises. Each starts only when the one before has shown its value.

## 11. Requirements by milestone

| Requirements | Milestone |
|---|---|
| FR-001–003, 006, 036, 039 | M2 |
| FR-004, FR-040 | M0, M2, M5 |
| FR-005 | M1, M2 |
| FR-007–009, 030 | M3 |
| FR-010–012 | M6 |
| FR-013, 014, 033, 037, 038, 042 | M4 |
| FR-015, 018 (P0 part), 041, 043 | M5 |
| NFR-01–03, 06, 08 | All, from the start |
| FR-045 | M1 |
| NFR-04 | M1 |
| NFR-05, 07 | M7 |

## 12. Working method

- One issue at a time, small pull requests, checks green before merging.
- An issue names its requirements and tests, what is out of scope, and what shows that it is done.
- Definition of done: [Technology and Standards](Transaction_Classification_Technology_and_Standards.md) §11.
- If building shows that the design is wrong, change the document in the same pull request and note it in the [changelog](CHANGELOG.md).

## 13. Risks

| Risk | Handling |
|---|---|
| A bank does not repeat its texts exactly | M0-03 found no difference. If it happens later, other ways exist: ignore the changing part in the profile, or a changeover date per download |
| MMEX behaves differently from its source code | M0-02 now, M5-04 with real output |
| Design without end | M0 and M1 can start now. [Open Decisions](Open_Decisions.md) lists what must be settled before which issue |
| One person, limited time | M5 is useful on its own |

## 14. Next

1. M5 is done, also the real import into a copy. The owner starts with the real database as in step B7 of the [checklists](First_Import_Checklists.md); a problem found there comes first.
2. M4 is done, except the replay with real files (M4-04, CE-27). It no longer has to wait, and the owner does it.
3. M6, rules: M6-01 is done. Of M6-04, part 1 and the API of part 2 are done, and part 1 of M6-05. Next are the suggestions in the form, then part 3 of M6-04, then parts 2 and 3 of M6-05 (owner, 2027-01-02).
