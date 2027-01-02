# Documentation changelog

## Unreleased

`scripts/check.py` needs less time: up to four Python tests run at the same time, with `pytest-xdist`. At most four page tests run at the same time, so that they do not give up waiting on a slow computer.

First part of M6-05: the form fills in the category of a chosen payee.

- New: the form shows the category that the list would show with this payee, and says why. An "always" choice fills in its type too. With another payee, both change; what the user chose stays.
- New in the API: `POST /session/try-payee` says what rows would show with another payee.
- Changed: the form had its own, shorter calculation. It filled in a category for possible transfers and unknown types, which changed the type. Now it does the same as the list: it fills in nothing there, and offers a refund with one button.
- Owner decisions: what the form fills in, and the plan for a usual category for each merchant type (parts 2 and 3).

Second part of M6-04, first half: the API for suggestions. Nothing changes on the page yet; the form follows.

- New: a row about an unknown store comes with up to five saved payees and known brands, each with its merchant types. Nothing is chosen or saved by it.
- New: an "always" choice for a new payee can save its merchant type too.
- Owner decisions: saved payees are found like brands and come first, but never people, own accounts, cash or payees that are switched off. A name and its type are shown with a colon.

First part of M6-04: the list of known brands and the search in it. Nothing changes in the program yet; the suggestions in the form follow.

- New: `packs/brands/` with about 3,600 names and their merchant types from the Name Suggestion Index (BSD 3-Clause), and our own short list of online stores and subscriptions. A script makes the long list, and it is run by hand.
- New: the search finds names that a bank cut short, and names after the star of a payment service.
- New: `packs/brands/words.json` has the words that the search uses, in English and French. If a file with brands is damaged, the program starts without them and says so.
- New rule in AGENTS.md: lists of words, names or brands are data in `packs/`, not code.
- Owner decisions: well-known brands that are everyday words stay in the list, but only up to two country or company words and one group with a digit can follow them. The same is true for names with up to three letters or digits. If the rest of the text names a type, it comes first.

Fourth and last part of M6-01: rules take effect. There is no page for them yet; it follows with M6-02.

- New: an automatic rule makes rows ready, and one that only suggests fills in the category. Each row names the rule. A rule comes before an "always" choice.
- New: if rules disagree, or the category of the rule is archived, the row stays in review and says why. If a refund pays back a purchase with another category, the row shows both.
- New: "Test with your past" uses the rules as they are now, and names those that made rows ready and wrong. Before, nothing that was saved counted.
- A rule never applies to a payee whose rows the user called a transfer or a refund, if the bank's layout found something else.
- New in the API: `rule` of a row, three reasons for a category, and `wrong_rules` in `/session/history/replay`.

Third part of M6-01: rules can be saved, for now only through the API. The review uses them with part 4, and the page for them follows with M6-02.

- New in the API: `/rules`. A rule has a name, one account or all, conditions, a category, a priority and a mode. New rules only suggest.
- New: the page Categories also counts rules, and merging a category moves them.
- New: a payee that a rule uses cannot be deleted. The message names the rule. Switching the payee off still works.
- Fixed: after a merge, the page Categories counts the matched bank categories correctly at once, not only after a reload.
- Changed in the settings: version `0015` of the tables. The old file is kept as a copy.

The test that nothing leaves the computer (SEC-09) now says which program was started, if there was one. It allows only one command, with which Python asks for the Windows version on a busy computer: `cmd.exe /c "ver"` from the Windows system folder.

`minimatch`, which only development tools of the page use, is updated to 11.0.25 because of known problems. It was used one day before it was seven days old, as an exception (owner, 2026-12-31).

Second part of M6-01: the merchant type of a payee. Rules that use it follow.

- New: a payee can have a merchant type, such as "Gas station". It is optional. The page Payees shows it and has 29 types, sorted by name. People, own accounts and cash have none.
- New merchant types: fast food, cannabis store, car repair, subscriptions, and insurance and finance.
- New in the API: `merchant_type` of a payee.
- Changed in the settings: version `0014` of the tables. The old file is kept as a copy.
- Owner decisions: the built-in list of known brands moves from M9 to M6-04, and ADR-013 is approved for this list only.

First part of M6-01: the calculation of rules. Nothing changes in the program yet; saving rules and using them in the review follow.

- New: conditions about the payee, merchant type, account, type, currency, text, amount and date, and which rule wins. All conditions of a rule must be true, and each can have several values.
- New: the list of merchant types that a payee can have (Taxonomy Design §3.1).
- Owner decisions: OD-09 is settled, so ADR-006 has no open part. Rules have no nested groups and no text patterns, and every amount limit has its currency. The package `google-re2` is not needed.

Last part of M5-04: the real import is recorded. M5 is done; next is M6, the rules.

- New: real bank files were imported into a copy of a Money Manager Ex 1.9.5 database, with QIF. The balances matched the bank, and importing the same file again added nothing. The numbers of entries were not noted (MMEX Integration §7).
- Changed: the README no longer says that real imports are untested.

M5-07: choose a bank file on the page Accounts.

- New: the form for a new account has the button "Save and choose a bank file". The file is opened for this account. If its layout is not known yet, the page to describe it follows. The normal "Save" stays.
- New: every account that can have bank files has the button "Choose a bank file".
- New: if the same content is already open for another account, the page names it and offers to close the new file.

M4-05: look up a store.

- New: a row with an unknown store has the button "Look up", also in the form to correct it. It shows the search words, which you can change, and opens the search with DuckDuckGo in a new tab. Nothing is sent before you press the button for the search, and the program itself sends nothing.
- New: there is no such button for people, payees that you are asked about each time, cash and possible transfers. Longer numbers and amounts are left out of the words at the start.

Third part of M5-05, second half: the page to copy and change budget programs. M5-05 is done.

- New: every budget program in the settings can be copied, and your own can be changed: the columns with their names and order, the separator, dates, amounts, categories, and what the budget program does with the file. The preview next to it shows a file with invented entries.
- New: a copy says which one it was copied from. The page reminds you to check the import steps, on every new copy and after a change of the file, until you save other steps or say that they are right. The page Export says it too, above the steps.
- New: if a budget program was changed in another tab, you can replace that version or load it.
- New: if a name belongs to a profile that is switched off, the message says so.
- New in the API: a target profile can have `copied_from` and `steps_to_check`. Both are optional and never change a file. New code `TARGET_NAME_TAKEN_BY_SWITCHED_OFF`.

Third part of M5-05, first half: the list of budget programs. The page to copy and change them follows.

- New: the page Settings lists the budget programs. It says which ones come with the program, which are your own, preferred or switched off, and which versions were tested. Your own can be switched off and on.
- Changed: if two accounts would become one because the budget program ignores capitals, the page Export says that this rule comes from the profile, and that a clearly different name helps.
- New in the API: `POST /target-profiles/preview` shows the file that a draft makes of invented entries.

Last part of M5-06: tooltips.

- New: seven buttons say what they do when the mouse rests on them or the keyboard reaches them: Close, Add files, Quit, Leave out, Mark as unknown, Undo, and Save and next. Escape closes the text. Screen readers read it with the button.
- New: the form with "Save and next" says that this button confirms the row too.

Fourth part of M5-06: the bar on the page Review. Tooltips follow.

- New: the groups of rows, the number of selected rows and the buttons for them stay at the top while the rows scroll. What an action did, with "Undo", is visible there too. An error stays until the next action, or until you close it. In a narrow or low window, the bar scrolls away, so that rows stay visible.
- New: the bar says how many of the selected rows a button leaves out, for example "5 rows selected, 2 can't be confirmed". Screen readers read the full explanation with the button.
- Changed: another group starts at its first row, also if you are far down in the list.
- Changed: two groups have shorter names, "Confirmed, not exported" and "Before changeover". The filter is above the groups.

Third part of M5-06: the page Start. The bar on the page Review and tooltips follow.

- New: a box names the next step, for example "Choose the account of example.csv" or "12 rows need you", with a link to it.
- New: bank files can be dropped onto the page Start. If others are still opening, a message asks you to drop them again. A file that is dropped on another page is ignored; before, the browser left the program to show it.
- Changed: each file says in one line what it contains and how many of its rows need you. "Details" shows the rest. Problems are always visible.
- Changed: if rows are in several files, one sentence says how many, and that they count once in the total. Otherwise there is no such text.
- Fixed: the name of a step now includes what it still needs, as it is on the page. People who speak to the computer can use what they see.
- New in the API: `undecided` for each file and `in_several_files` in `GET /session`.

Second part of M5-06: two menus. The page Start and tooltips follow.

- New: the menu "Steps" shows Start, Review and Export as three cards. Each says what it still needs, for example "1 file needs an account", "12 rows need you" or "Ready to export". After saving, Export says "Saved" if every decided row is in a saved file as it is now. Otherwise it says "Partly saved", and the page Export names the rows that were never saved, and those that were changed, left out or marked as unknown after saving.
- Changed: Accounts, Payees, Categories and Settings are in the menu "Setup" at the top right, beside Quit.
- New in the API: `rows` in `GET /session`, with the rows that would stop an export and those that would be written, also how the saved files differ from the rows now.

First part of M5-06: a wider page. The menus, the page Start and tooltips follow.

- Changed: the page uses up to 1200 px, so tables and lists have more room. Paragraphs, forms and fields stay at 672 px, because long lines are hard to read.
- Changed: "More filters" in the review has three columns in a wide window, and links that look like buttons are only as wide as their text.
- Fixed: at 400% zoom, the page Start scrolled sideways. Now only the table does, also with the keyboard, and screen readers say that it can be scrolled.

Second part of M5-05: the preferred budget program, and where a hint comes from. The page to copy and change profiles follows in part 3.

- New: "Start with this one next time" on the page Export. The page then opens with this budget program. Nothing is remembered without the tick. If the budget program is switched off, the page asks again.
- New: hints of an own profile say where they come from, for example "Note from this profile: …".
- New in the API: `preferred_target` in `/preferences`. The tables stay the same.

Found while trying "Contains" with real files: a gas station with a name of four letters was refused.

- Changed (owner decision, Engine Design §5.1): "Contains" needs two characters instead of five. It still matches whole words only: `fuel` matches `main st fuel` and `paypal *fuel`, but not `fuels` or `refuel`.
- New: before saving a text, the page says how many different names fit if it cannot list all.
- Changed in the settings: version `0013` of the tables accepts these short texts. The old file is kept as a copy.

- New (owner decision, Engine Design §5.1): "Contains" compares a text with whole words anywhere in a name. `lender` matches `eft example lender inc.` and `paypal *lender`, but not `lenders`, `lender12` or `lender's`. It needs five characters and decides only if no whole name, no start and no cash pattern of the bank fits. If texts of two payees fit equally well, the row goes to review. The program never proposes it.
- New: before saving, the page says how many rows stay cash, how many go to review, and that an "always" choice makes every new name with this text ready.
- Changed in the settings: version `0012` of the tables accepts the new way to compare. The old file is kept as a copy.

Found in the first import of real files: one payee of Simplii arrived under three names, because the bank writes `EFT` or `EFT REVERSAL` before some of them.

- Fixed: the layout of Simplii also removes `EFT` after `MISCELLANEOUS PAYMENTS` and `INSURANCE`, and `EFT REVERSAL` after `CURRENT CREDIT ADJUSTMENT`. Types and transaction numbers stay the same. A saved text that starts with `eft` no longer matches such a row, which then goes to review: change the text on the page Payees.

Found in the first import of real files: a store with a name of three letters plus the location could not get one text for all its names.

- Changed (owner decision, Engine Design §5.1): the start of a name needs two characters instead of five. With two to four characters, it matches whole words only: `mac` matches `mac windsor`, but not `macys` or `mac's convenience`. From five characters on, nothing changes. The program still never proposes a start with fewer than five characters.
- New: before saving, the page says that short texts match whole words only. If a short start for one bank would win over texts of other payees for all banks, it names them and says how to keep both.
- Changed in the settings: version `0011` of the tables accepts short starts. The old file is kept as a copy, as with every upgrade.

Found in the first import of real files: a category that was missing in the review could only be added on another page.

- New: "New category" beside the category in the form to correct rows opens the form for a category in a dialog. Afterwards the new category is chosen, and everything entered in the form stays. The same button is on the page Payees beside "Possible categories".
- New: if the name exists already in the same place, the dialog offers that category, or offers to use an archived one again.
- New: a new category makes the open rows load again before the dialog closes. If a row looks different afterwards, the form says how, and the user confirms that they looked at it first. If the rows cannot be loaded, "Try again" does not save the category a second time.
- Clearer: if "Confirm" is refused because the form had old rows, it says whether the rows were loaded again, and to check them and confirm once more.
- Changed: the button that adds a possible category to a payee is called "Add to list". The form for a new category says that a refund belongs to a spending category.

Found in the first import of real files: the form to correct rows could not confirm a transfer that waits for its other side, and did not say where to answer.

- New: the form asks where the other side is, below the type, and saves the answer and the correction in one step. Before a category is chosen, it says that this question may come. The warning about an answer is next to the buttons, and screen readers announce it. If only some of the rows wait, or if a possible other side is open, it says so and refers to the list.
- New: beside "Always for this payee", the form says if the other account will be asked about again each time.
- Fixed: correcting a transfer that was confirmed with only one side removed its other account without a word, so it was exported as an ordinary entry. Now it stays, unless the row becomes something else.
- New in the API: `other_side` in `POST /session/decisions`.

Found in the first import of real files: a new store had no suggested payee name in the review.

- Fixed: the form to correct rows starts with the bank's name for the payee, or with the cleaned text, as on the page Payees. Each word of the cleaned text gets a capital there, but not in the text to recognize the payee by. Several rows get a name only if all have the same. A cash row starts with "Cash".
- New: a row without a payee says what the bank calls it, for example "No payee yet. The bank calls it Example Bakery.", with the button "Add Example Bakery". It only opens the form. A row without a name from the bank has the button too, a possible transfer does not. If a saved payee has that name, the row and the form suggest this payee instead.
- New in bank layouts: `city` in `fixed_positions` says where the city is. It is removed from the end of the bank's name, also with the region after it. It stays if the name of the store ends with it, or if nothing would be left. The USAA layout uses it.
- Changed: the bank's name is not suggested for rows that the layout takes for payments to people.
- Changed in the API: rows have `suggested_payee`, and in `/session/names-without-payee` it replaces `bank_payee`.

First part of M5-05: own target profiles are saved and used. There is no page for them yet; the preferred profile and that page follow in parts 2 and 3.

- New: own target profiles in the settings, with two new tables and all their versions, and addresses to add, change and switch them off. The page Export lists those that are switched on.
- New: the export is refused if its own profile was changed or switched off since the check, for example in another tab. The page then checks again. Other profiles and an open review are not affected.
- New: in a CSV file with another separator than a comma, a formula after a comma inside a text is made safe too, and so is one in the name of a column.
- An own profile cannot name tested versions. Its key and format never change, and its name is used once for each format.
- Stricter: the name of a budget program in a profile cannot have an invisible character.
- Corrected in Database Design and API Specification: target profiles are saved like bank layouts, in two tables without the shipped ones, and are changed with `PATCH`.
- Decided (Export Design §2.3): how a copy says that its budget program skips known entries, and that a copy keeps its hints.

Third part of M5-04, first half: the recorded import with invented files. The real import into a copy follows.

- New: QIF files of the program were imported into Money Manager Ex 1.9.5, with the expected balances and nothing added twice. MMEX Integration §7 has the results, and what was not noted.
- New in the target profile `mmex-qif`: 1.9.5 is a tested version, so the page Export no longer says "Not tested yet" for it. The two CSV profiles still say it.
- Confirmed: the program works with the network switched off, from opening the files to saving the export (SEC-09).
- Confirmed: Money Manager Ex finds an account whose name has other capitals.
- Clearer in Export Design §2: an import of invented data into the real program is enough for a tested version.

Second part of M5-04: ready for real files. The recorded import follows in part 3.

- New: two [checklists](First_Import_Checklists.md) for the first import into Money Manager Ex, one with invented files and one for a copy of the real database.
- New: invented bank files for two overlapping months, with the counts and balances that each import must have.
- New: SEC-09 and the rest of SEC-01 are tested with the running program. Nothing but `127.0.0.1` is used in two whole sessions.
- New: `scripts/try_program.py` starts the program with settings of its own, so invented accounts never get into the real ones.
- Corrected in the steps for Money Manager Ex and in MMEX Integration §4.2: the two methods that must not be chosen are called "By amount and exact date" and "By amount and nearby date", and the question before the import has "No" selected.

First part of M5-04: the import steps. The security tests for real files and the checklists follow.

- New: after saving, the page shows what to do in the budget program, step by step, and what can surprise the user there. The sentences are `import_steps` and `import_notes` in the target profile, not a separate text file as planned before.
- New: if an export of the budget is open, the page Export names the accounts in the file that it does not have, and similar names. This only warns.
- New in target profiles: `account_names` says whether capitals count in the names of accounts. For Money Manager Ex they do not, for the letters A to Z. Corrected in MMEX Integration §4.1, which said that the names must match exactly.
- New: two accounts that would become one in the budget program stop the export, for example `Savings` and `SAVINGS` for Money Manager Ex. The page names both.
- The page says which export the accounts were compared with.
- The steps for Money Manager Ex say which two checkboxes stay unticked, and every profile says that comparing balances needs a right opening balance.
- Corrected in MMEX Integration §4: a transfer without a payee is written with the name of the other account.
- Decided: the whole month in the browser (Testing Strategy §7) belongs to M7-02.

Last part of M5-03: saving the file on the page Export. M5-03 is done; next is M5-04, the import steps and the first recorded import.

- New: the button "Save the file". Afterwards the page says how many entries and transfers to compare after the import, and asks to delete the file. If something has changed since the check, it checks again and does not save by itself.
- New: the page lists each account, payee and category that is different in the file, and what to do. Of the categories only those to rename, with the number of categories below them.
- New in target profiles: `hints`, sentences that the page shows, such as what the program does with an entry without a category. They are plain text, and one with a line break or an invisible character is refused.
- Corrected: two categories that would become one also stop the export if they are only above the categories in the file, for example `Food/Drinks:Out` and `Food-Drinks:In`.
- README: what works now, and what does not.

Second part of M5-03: the export in the program and the API. The button that saves the file follows.

- New: `POST /session/export` checks again and answers with the file. It is refused if something has changed since the check, or if something stops it. The program keeps no copy.
- New: the export check names every account, payee and category that is written differently, and counts the changed notes.
- New: two categories that would have the same name in the file stop the export, and so does an account with a square bracket in its name that gets a linked transfer in a QIF file. The page Export names them.
- New: the name of the file has the profile, the account if only one is chosen, and the days.
- New in MMEX Integration §1: capitals do not count for the names of categories and payees in MMEX.
- Decided for part 3: the page shows one line for each category to rename, with the number of categories below it.

First part of M5-03: the writers for QIF and CSV. Nothing uses them yet; the export in the API and the button on the page follow.

- New: a writer for QIF and one for CSV. They take everything that is special about a budget program from its target profile.
- New: no text in a file can start a new line or field, and none in a CSV file can run as a formula, also not with the wide forms of the signs or after a semicolon, a tab or a `|` inside a text. Amounts stay numbers (Export Design §7.2).
- New in target profiles: `account_currency` says whether a QIF file has the currency of an account in its description.
- Corrected: MMEX Integration §2 now agrees with Export Design §2.2. Rows without a category are only listed, and both say which rows these can be.
- Decided for the next parts: two categories with the same name in the file stop the export, changed names are listed with what to do, and what the file is called.

Last part of M5-02: the page Export. M5-02 is done; next is M5-03, which writes and saves the file.

- New: the page Export, after Review in the menu. The user chooses the budget program, the accounts and the days, and sees the totals for each account, what stops the export and what is not in the file. The file cannot be saved yet, and the page says so.
- New: links from the export to the rows that need a decision. The review then shows only these rows.
- New: warnings if the program loses categories, transfers or the check for duplicates, and if no import into it was tested (TGT-05).
- Decided for M5-03: no CSV file can contain a text that runs as a formula, also not one for a certain budget program. Security §5 no longer makes an exception, so it agrees with `SECURITY.md`. The export check will name every name that is changed.

Second part of M5-02: the export check in the program and the API. The page follows, and the files are written in M5-03.

- New in the API: `POST /session/export-preview` says what would be written for a budget program, with totals for each account, what stops the export and what the program does not keep. `GET /target-profiles` lists the programs.
- New: rows without a decision are never entries, also if the user exports without them. All waiting transfers are listed with their totals.
- Added to Export Design §2.2: a possible other side stops the export also for a row that was confirmed before the other file was open. Otherwise the same transfer could be in the budget twice.

First part of M5-02: target profiles. Nothing uses them yet; the export check and its page follow.

- New: the profiles `mmex-qif`, `mmex-csv` and `general-csv` describe what a budget program expects of a file. A profile with unknown fields, with code, with a format without a writer or with a contradiction is refused. No version is called tested.
- Changed (Export Design §2): `category_style` has no `levels`, because categories always have two here. `import_steps` follows in M5-04, and `linked_transfers` cannot be `all` yet.
- Decided (OD-40; FR-015 changed): undecided rows are never written. The user can export without them. New section Export Design §2.2 with the rules of the export check.
- New: notes for M5-03 about texts that a spreadsheet could run as a formula.
- Changed: M5-05 is new, for copying and changing a target profile. The profiles moved from M5-03 to M5-02. The number of issues in the roadmap is right again.

Last part of M5-01: the same changeover date for all accounts. M5-01 is done; next is M5-02.

- New: when the user sets a changeover date for an account, the page offers it for the others. It says what changes for each one, also how many open rows will not be exported. Only accounts without a date are selected at first.
- New in the API: `POST /accounts/changeover-date` saves one date for several accounts, all or nothing.

Third part of M5-01: transfers between own accounts on the review page.

- New: a pair is one line with both accounts, both texts, and both dates if they differ. Every decision is for both sides. "Not one transfer" takes it apart after a warning. The form for a pair has nothing to remember, because a transfer needs no payee.
- New: a row that waits says so. The user can name the other account and wait for its file, confirm the transfer with only this side, or say that the other account is not in this program. The page warns before money in is confirmed alone and before a row becomes an ordinary entry.
- New: possible other sides are listed and can be accepted or refused. The page says how many rows wait, and a filter shows them.
- Fixed: a side of a pair that was corrected to something else, such as spending, could be confirmed without a payee.
- New in the API: `pairs_as_one`, `other_sides` and `rows_found` for the rows, and `original_text` of a possible other side.

Second part of M5-01: decisions about transfers between own accounts, in the session and the API. The page follows.

- New: the review finds the other side of each transfer. Both sides of a pair are confirmed, left out, put back and undone together. The category Transfer:Own Accounts is filled in, also if the user renamed it.
- New: the user can pair or separate two rows, name the other account and wait for its file, write a transfer with one side, or say that the other account is not in this program.
- Changed: a row that looks like a transfer is not ready before its other side is known, also with an "always" choice.
- New: each settled transfer has its number, once. Money out that is written alone keeps its number when the other side is opened later, so the page will warn only for money in. The export uses the numbers in M5-02.
- New in the API: `POST /session/transfers`, `transfer` and `can_be_transfer` for each row, a filter and counts, the reason `own_transfer`, and the codes `TRANSFER_NOT_SETTLED` and `NOT_A_TRANSFER`. It replaces two addresses that were planned but never built. `decision.payee` and `decision.category` can be `null`.

First part of M5-01: the rules for transfers between own accounts. Nothing uses them yet; decisions and the page follow.

- New: the program can find the two sides of a transfer, propose a pair if it is not certain, and say which rows wait for their other side. Cash, rebates of machine fees and payments to people never wait. Equal transfers get different numbers.
- Corrected (Export Design §4; owner decisions, 2026-12-25): a pair is filled in and confirmed with one click, not accepted by itself, as AGENTS.md says. New rules for waiting rows and for two accounts with different changeover dates.

Owner decisions, 2026-12-25: looking up a store, and the order of the next steps.

- Decided: OD-33. "Look up" opens a web search with only the store name, after the user has seen the search words and could change them. Security has a new section §5.1 about it.
- Changed: M5 comes before M4-05.

Seventh part of M4-04, last step: the mapping screen for exports. M4-04 is done, except for the replay with real files, which waits (Roadmap §7).

- New: the page "Describe the export of your budget". The user says what the columns of an unknown export mean, which entries are transfers and which names mean no category. The page shows what the program reads, with the number of transfers, the accounts that were not found, and money in and out for each account.
- New: what was chosen there stays in the memory of the page until the layout is saved or the export is closed, so that an account can be renamed in between.

Seventh part of M4-04, second step: saving layouts for the exports of budget programs. The mapping screen follows.

- New: an export that no layout fits stays open instead of being refused. If several fit, the user chooses one on the page "Learn from a budget".
- New: own layouts for such exports are saved. Table version 0009: `import_profiles` has the column `kind`. A key or a name is used only once, for bank layouts and for these together.
- New in the API: `/history-layouts`, `PATCH /session/history`, `POST /session/history/preview`, the code `HISTORY_WITHOUT_LAYOUT`, and `layout_key` and `layout_choices` for `/session/history`. `layout_name` can be `null`.
- Changed: the fixed words in such a layout (`transfer_starts`, `placeholders` and the types of transfers) cannot look like a date, an amount or an account number.
- Removed: the code `UNKNOWN_LAYOUT`. Nothing answers with it any more.

Seventh part of M4-04, first step: reading the exports of other budget programs. Saving their layouts and the page follow.

- New in history layouts (Import Profiles §7.1): `money_out` and `money_in` for exports with two amount columns, `main_category` for a main category in a column of its own, and `transfer_starts` for programs that mark a transfer only in the payee.
- New: if an export has no type of an entry, an entry whose payee is the name of an account in the export is a transfer. The layout for Money Manager Ex has a type, so nothing changes there.
- Changed: extra spaces in the name of an account do not matter any more when an export is read.
- Corrected: the example in Import Profiles §7.1 lacked the placeholder `Unknown`, which the layout file has.

Sixth part of M4-04: the replay of a budget (CE-27).

- New: the page "Test with your past" shows how often the program would have been right with the past rows. Rows that are ready and wrong come first, with the payees that caused them. Each payee links to its proposal, or to the page Payees if it is saved. The test changes nothing.
- New in the API: `GET /session/history/replay` says how many past rows would have been ready, suggested or left to the user, and how many of them right, by month. Each day is tested only with what the days before teach. It also names the payees that caused rows that are ready and wrong. It saves nothing.
- Changed: the program now decides which payees are ticked at first and sends it with each proposal (`is_ticked_at_first`), so that the page and the replay use the same rule.

Fifth part of M4-04, last step: other names for new payees, and what was left out.

- New: a new payee of a budget can get another name before it is saved. The page lists the changed names and reminds the user to rename them in the budget program too. A name that another payee has is refused.
- New: what the user left out is remembered in memory until the export is closed, and never comes back ticked by itself.
- New in the API, for the proposals and their approval: `budget_name`, `new_name`, `renamed`, `left_out` and `is_left_out`.

Fifth part of M4-04, third step: the payees of a budget. Another name for a new payee follows.

- New: a page that lists the payees that the program could learn from the open export, with their texts, "always" choices and possible categories. The user unticks or changes what is not right, and saves all at once or in parts.
- New: the page names what is missing before it, such as open category names or a payee for cash, and the names of the banks that get no proposal.
- The Save button of both long lists, category names and payees, stays visible at the bottom of the window. It never covers the row that has the keyboard focus.
- New in the API, for the proposals: `suitable_kinds` and `is_recognized`.

Fifth part of M4-04, second third: the category names of a budget.

- New: a page that lists the category names of the open export, the most frequent first. For each one, the user chooses an existing category, a new one with a kind, "Ignore", or to decide for each payee. All choices are saved together, and names can stay open.
- New: the page asks before unsaved choices are lost, in the program and when the tab is closed or loaded again. Closing the export asks if saved choices for category names would be lost.
- New in the API, for `/session/history`: `category_names` and `category_names_decided`.

Fifth part of M4-04, first third: the page "Learn from a budget".

- New: the Start page leads to a page that opens the export of a budget program and shows for each account what matches the bank files, what does not, and what is not clear. It names accounts that were not found, and invalid lines.
- "Finish" and Quit name an open export in their question. Before, Quit asked about "0 open files", and the Start page offered no "Finish".
- Owner decisions for the next two steps, category names and payees, are in Export Design §6. A new payee can get another name; joining two payees comes later (Roadmap §10).
- New in the API: `history_name` in the answer of `/session`.

Fourth part of M4-04: proposals from the budget and their approval (CE-26). There is no page for it yet.

- For each payee of the budget, the program proposes texts that identify it and, if the past entries agree, an "always" choice. Mixed payees and people get no choice. The user decides about vague categories payee by payee.
- Owner decision: a payee with several categories, or with too few entries for an "always" choice, gets its categories as possible ones, which are only suggested.
- Only what the user approves is saved, all or nothing. Saved payees and choices are never replaced.
- New rules in Export Design §6: shared starts, which entries count, how the type is found, and what gets only a note.
- New in the API: `/session/history/proposals` and `/session/history/approval`, and the code `WRONG_PROPOSAL`.

Third part of M4-04: the category names of the budget. There is no page for it yet.

- For each name, the user chooses an existing category, a new one with a kind, "ignore", or to decide payee by payee. Nothing is chosen or added before that. The same name and placeholders such as `Unknown` have a suggestion.
- Names that cannot be added as they are say why. A missing main category is added too.
- New in Export Design §6: which rows count, how the kind is suggested (also from the matched bank rows; owner decision), and that the choices are kept only in memory.
- New in history layouts: `placeholders` (Import Profiles §7.1).
- New in the API: `/session/history/category-map`, and the codes `WRONG_CATEGORY_NAME` and `NAME_CANNOT_BE_ADDED`.

Second part of M4-04: matching the budget with the bank files (FIN-22). There is no page for it yet.

- Rows are matched by account, date and amount, and equal rows by count. If it is not clear which belongs to which, they are listed and nothing is guessed.
- Rows without a match are listed. Those from days that only one side covers are counted.
- New in the API, for `/session/history`: `matches` and `files_not_counted`.

First part of M4-04: opening the export of a budget program (FR-038). There is no page for it yet.

- New: layouts for exports of budget programs, a kind of their own, with one for Money Manager Ex (Import Profiles §7.1).
- The export is kept only in memory. Transfers and entries with several categories are recognized. Accounts are found by their name.
- Owner decisions (Export Design §6): how rows that are not clear, category names, accounts and payees are treated.
- New in the API: `/session/history` with `POST`, `GET` and `DELETE`, and the code `HISTORY_ALREADY_OPEN`.

Fourth part of M4-03: bank layouts that suggest the kind of a new payee. M4-03 is done.

- New: a pattern of a bank layout can suggest the kind of a new payee (`suggested_kind`), so far only "Person". The Simplii layout uses it for Interac e-Transfers, the USAA layout for Zelle. The user sees it in the form and can change it.
- Owner decision: this is a field of its own. `payee_kind` decides which payee a row gets, and `suggested_kind` never does. A pattern cannot have both.
- New in the API: `suggested_kind` in the names without a payee and in the pattern of `type_reason`.

Third part of M4-03: bank layouts that say "ask each time" (OD-37).

- New: a pattern of a bank layout can suggest that a new payee is asked about each time (`ask_each_time`). The USAA layout uses it for checks deposited by phone and for Zelle, the Simplii layout for money sent and received by Interac e-Transfer.
- Owner decision (roadmap): layouts will also suggest the kind of a new payee (M4-03, part 4). The mapping screen offers both settings with M6-03.
- "Ask each time" is then selected when such a payee is first saved, on the Payees page and in the form of the review. The user can turn it off. Saved payees do not change.
- The form of the review now shows "Ask each time" for every new payee. Before, only the kind decided.
- New in the API: `ask_each_time` in `remember`, in the names without a payee and in the pattern of `type_reason`.

Second part of M4-03: the question what a payment from or to a person was for (FIN-27).

- For a person who is asked about each time, the form asks "What was this for?". The answer sets type and category, and the user still confirms. Choosing a category without an answer stays possible.
- Without the usual category, the user chooses another one. The program never adds it.
- Owner decision (ADR-006): for these people, what the user sent them is never suggested for a refund, and the form shows no earlier purchases. The gift category is never suggested for money from them, but can be chosen.
- The answer is not saved. The planned field `purpose` is removed from the API Specification, because type and category say enough.
- Owner decision: if a refund has no earlier purchase to choose from, the form says how many from the payee still need review, or that there are none. For money in of an unknown type, it says nothing if there are none. New in the API: `purchases_in_review`.

Addition to the first part of M4-03: earlier purchases to choose from.

- For a refund of another amount, the form shows up to three earlier purchases from the same payee. One click takes over the category, and the user still confirms.
- If a decision or undoing sends refunds back to review, the message says how many and why.
- Owner decision (ADR-006): for a refund, the "always" choice for purchases comes before the possible categories. The step for the purchase now also says "same account".
- New in the API: `earlier_purchases` and `refunds_back`.

First part of M4-03: the original category of a refund (FIN-28).

- A refund gets the category of an earlier purchase from the same payee for the same amount, if that is confirmed or ready. Otherwise the "always" choice for purchases or the possible categories of the payee count. The row says why.
- Owner decision (ADR-006): the purchase comes before an "always" choice for refunds. If they differ, the row stays in review and shows both.
- If money comes in and the type is unknown, the form offers "Refund to …" with one button.
- Corrected (Taxonomy Design §6.2, Engine Design §4.1): the program cannot know the category "last used" for a payee, because it stores no transactions.
- After a change of a choice, the program says itself why rows went back to review, now also because of a purchase.
- New in the API: `as_refund`, `day`, `back_because`, the reasons `same_purchase`, `purchase_choice` and `several_purchases`, and the effect `other_purchase`.

More about the "always" choices on the Payees page (M4-02).

- Saving, switching, deleting and bringing back a choice all say in the same words how many open rows became ready, how many went back to review, and why. If no row changed, the message stays short. `PATCH`, `DELETE` and `bring-back` answer with both numbers.
- Deleting a payee also removes its deleted choices from memory. "Bring back" then says that the payee no longer exists.

Addition to part 5 of M4-02: bringing back a deleted "always" choice.

- After deleting a choice, the Payees page says how many open rows went back to review, and offers "Bring back" until the user leaves the page. The choice returns exactly as it was. A newer one for the same payee, direction and account is not overwritten.
- New in the API: `POST /payee-defaults/{id}/bring-back` and the code `CHOICE_EXISTS`. `DELETE /payee-defaults/{id}` now has an answer instead of `204`.

Fifth part of M4-02: the "always" choices on the Payees page. M4-02 is done.

- The page lists the choices of each payee. The user can change category and type, switch a choice off or on, and delete it. A choice with an archived category says why it does nothing.
- Several changes of one payee in a row are never refused. A change in another tab is not overwritten.
- New in the API: `suitable_types` for each choice.
- Packages that are added by hand must also be at least seven days old (AGENTS.md, Technology and Standards).

Addition to part 4 of M4-02, and more automatic checks.

- If the selected rows come from different banks and have different names, the form explains that each bank needs its own text, instead of suggesting a shared start. Rows that the payee recognizes already need no text.
- `scripts/check.py` checks the API contract with the recommended rules of Redocly. `redocly.yaml` has the rules, also for the editor.
- More rules of Ruff, for example for slow loops, log messages, and texts that are joined by accident. Prettier also checks the files for GitHub.

Corrections to the API contract, found with the Redocly linter. The program itself behaves as before.

- The earliest changeover date was written as `ge`, which is not part of JSON Schema. It is now in the description of the field.
- Every address has `4XX` for a refused request, beside `default` for any other error. The contract names the license.

The API contract now says that every address needs the session cookie. The program already checked this; nothing changes in how it works.

Addition to part 4 of M4-02: what a text would match besides the corrected rows.

- The form to correct rows counts and lists only the other open rows that the text fits. It says before saving if a corrected row would not be recognized.
- Names that already belong to another payee are marked, also on the Payees page.
- A start that several names share ends at a whole word or number, never at a sign such as `#`.
- New in the API, for `/session/try-text`: `row_ids`, `chosen_not_recognized`, and `payees` for each name.

Fourth part of M4-02: the form to correct rows offers "Always for this payee".

- "Just this one" is selected at first and saves nothing. "Always for this payee", or "Use as default" for a payee that is asked about each time, saves the choice. A new payee gets its kind and its text in the same step.
- After a refusal, the form keeps what was entered, names the rows that would not be recognized, and offers "just these" instead. New in the API: `row_ids` in an error.
- If the layout gave the selected rows different types, the first one in the order of the list counts, and the form says so before saving.
- The page tests no longer write a warning about a missing canvas.

Third part of M4-02: a correction can save the choice, and undo can take it back. The form follows in part 4.

- Payee, identifying text and "always" choice are saved together with the correction, or not at all (DB-05). The other open rows are ready at once.
- A choice that would never do anything is refused, because the program would not recognize the payee.
- After undoing such a correction, the page offers to remove the choice, or to bring back the one that it replaced, exactly as it was. A new payee and its text stay.
- New in the API: `remember`, `became_ready`, `/session/undo-choice`, and the codes `ROWS_NOT_ALIKE`, `PAYEE_KIND_MISSING` and `PAYEE_NOT_RECOGNIZED`.

Second part of M4-02: "always" choices work on open rows.

- A row whose payee has a choice is ready, with the reason and its day. If the bank's layout gives another type, or the payee is asked about each time, the row is only filled in and stays in review. "Select all" leaves both out.
- A choice with an archived category does nothing, and the row says so.
- A row for which undoing could not bring back the user's decision stays in review, even if a choice would make it ready.
- New in the API: the state `ready`, the reason `payee_default`, and `choice` for each row.
- Roadmap, notes for M4-02: a choice that undo brings back is exactly as it was, and several choices in a row never cause a refusal.

First part of M4-02: saving "always" choices. The form and the rows do not use them yet.

- A choice has a payee, money out or money in, all accounts or one, a type and a category. A new one for the same place replaces the old one.
- A category with a choice cannot be deleted. A merge moves the choices, and the question before it counts them (DB-04). Deleting a payee deletes its choices, and the question counts them.
- Table version 0008. New in the API: `/payee-defaults`, and `payee_defaults` in the answer after a merge.
- [ADR-006](adr/ADR-006-classification-precedence-acceptance-policies.md) is accepted, except for the order among rules (OD-09). OD-24, the wording, is decided.
- Engine Design §4.1 and §8.1: an "always" choice does not make a row ready if the bank's layout gives another type. Before, it could have hidden a possible transfer.
- API Specification §3.1: a text that takes rows from another payee is shown before saving, not refused.
- System Architecture §4: a row that is ready can also be marked as unknown.

Sixth part of M4-01: "Save and next". M4-01 is done.

- "Save and next" in the form for one row saves it and opens the next row that needs review, in the order and with the filters of the list. The form shows the position, for example "Row 3 of 40 that need review".
- Complete rows can be confirmed in the form without a change, with both buttons.
- When the form closes, the list shows the part with that row, with the keyboard focus on it, or on the next one if it left the list.
- A visit to another page keeps decisions, filters and the place in the list. A filter for something that was deleted there is removed.
- API: `from_row_id` in the filter of the rows, and `offset` in the answer.

Additions to the fifth part of M4-01, after its review.

- The form to correct rows shows what the bank called the category, for example "Your bank says: Pharmacy.".
- If a matched category is archived, the review, the correction form and "Match bank categories" say that it is not suggested because of that.
- "Match bank categories" marks what another tab changed and shows the value that is saved now next to the user's choice.
- Corrected: after coming back from another tab, saving could overwrite a change there without a refusal, and a choice was lost if the other tab had removed that match.
- After another bank name, the matches that were not taken along are named, as the texts are.
- API: `archived_match` in the category of a row. `categories_left` is now a list instead of a number.

Fifth part of M4-01: matching the categories of the banks.

- New on the page Categories: "Match bank categories". The user chooses one of their categories for each category that a bank sends. Nothing is matched by itself.
- The review suggests that category if the payee gives none that suits, and says why. It never confirms the row.
- A matched category cannot be deleted. A merge moves the matches, and the question before it counts them (DB-04).
- If an account gets another bank name, its matches can be taken along together with the texts of the payees, all or nothing. This was missing in the design.
- Table version 0007. New in the API: `/bank-category-mappings`, `/session/bank-categories`, the reason `bank_category` and the code `WRONG_BANK_CATEGORY`.
- Roadmap: a sixth part of M4-01, "Save and next" and a list that keeps its place, and a note for M4-02.

Fourth part of M4-01: the form to correct rows.

- "Correct" for one or several rows: payee, category and type, confirmed as one undo step. Rows keep what they show unless the user chooses something else.
- The form says which type each row gets. If a category does not suit, it says why and offers the type that suits as one button. Income is never offered for a refund.
- A payee can be only a name for these rows. If a saved payee has the name, the form offers it and says if it is switched off.
- After a `412`, what was entered stays, and the user confirms again.
- New in the API: `row_ids` in the filter of the rows, `suitable_types` and `fitting_type` in each row.
- Corrected: `type_with_category` ignored a type that the user had chosen. Decisions were right, only what the API announced was wrong.

Third part of M4-01: the page for the review.

- New page "Review": the open rows with state, amount, type, payee, category and the reason for each. Filters, and the number of rows in each state.
- Confirm, leave out, mark as unknown and put back, for one or several rows, and undo. After a decision, the keyboard focus moves on to the next row.
- "Select all" leaves out payees that are asked about each time. Only rows that are shown can be selected.
- If something else changed in the meantime, the page shows the new state, keeps the selection and asks to decide again. It never repeats a decision by itself.
- Confirmed rows before the changeover date are listed separately and say that they won't be exported. New in the API: `is_before_changeover` and `confirmed_before_changeover`.
- Closing a file or changing its account asks first if decisions are lost. Deleting a payee or category that a confirmed row has says why it is refused.
- New development tool: axe-core 4.14 (MPL-2.0), only for tests. It is not part of the program.
- Roadmap: three points for the form in part 4.

Second part of M4-01: decisions and undo.

- New in the API: `POST /session/decisions` confirms, corrects, leaves out, puts back or marks rows, all or none. `POST /session/undo` takes back up to 100 steps.
- Choosing a category sets the type of a possible transfer or an unknown type. The other types are strict, also for the user, so a refund never becomes income (Engine Design §4.1 changed).
- A name typed in a correction is only for these rows and is not saved.
- A payee or category that a confirmed row uses cannot be deleted. After a merge, confirmed rows and older undo steps use the category that stays. Undoing never brings back something deleted: the row goes back to review and says why.
- New state "marked as unknown" (System Architecture §4).
- Roadmap: what the page does after a `412` and after changes in the same tab (part 3).

First part of M4-01: the rows of the review.

- New in the API: `POST /session/rows` finds open rows with a filter. Each has a state, a suggested category if exactly one possible category suits its type, and a reason. No row is ready by itself yet.
- Changed: a saved change of an account, payee or category gives the session a new revision. A change based on the old state is refused with `412`.
- API Specification: the filter is in the body instead of the address, because it can contain a name. `GET /session/rows/{row_id}` is removed, because the list has everything already.
- Owner decision OD-08: a confirmed row never changes by itself, except after a merge that the user started; undo covers the open session.
- ADR-006: text written anew without the wording for stored decisions. It stays Proposed.
- Roadmap: M4-01 has five parts, with the owner's decisions for them.

Third part of M3-03: possible categories and merging. M3-03 and M3 are done.

- New: a payee can have possible categories, chosen in its form. The review will suggest them (M4); nothing is ever chosen by itself. An archived category stays with the payees that have it, but cannot be chosen again.
- New: a category can be merged into another one of its kind. The page asks first and says how many payees will change. Payees, their revisions and the deleted category are saved in one transaction, or nothing.
- New: the Categories page shows how many payees use a category. One that is used offers "Merge" instead of "Delete", because the program refuses to delete it.
- New in the API: `category_ids` of payees, and `/categories/{id}/merge`. New codes: `UNKNOWN_CATEGORY`, `ARCHIVED_CATEGORY` and `CANNOT_MERGE`.
- Roadmap: M4-01 also gives the session a new revision after a merge, and after other possible categories of a payee.

Second part of M3-03: the Categories page.

- New: a menu entry "Categories" lists them by kind and in two levels, and adds, changes, moves, archives and deletes them.
- New: without categories, the page offers the starter list and shows it before anything is saved.
- New: archiving a main category asks first and says how many categories below it are archived too. Using it again says that they stay archived.
- New: after another name or place, the page reminds the user to change the budget program too (Taxonomy Design §6.4).
- The list is long, so the message about the last change stays at the top of the window until the next one.
- The list stands still while a form is open. If another tab moves or deletes the category, the form stays and says so.
- Fixed on the Payees page: if another tab deleted the payee of an open form, the form and what was typed disappeared, and all buttons stayed locked until a reload. The same happened to the payee search for a name in the open files. Both now stay open.

First part of M3-03: saving categories.

- New: categories in two levels are saved, changed, moved, archived and deleted. A category that is still used cannot be deleted. Archiving a main category also archives those below it.
- New: the starter list is a file in `packs/starter-categories/`, with short descriptions that tell similar categories apart. It is added only when the user asks, and only if there are no categories yet.
- Owner decision (Taxonomy Design §6.4): the kind of a category never changes, main categories can be chosen too, and a merge works only within one kind.
- Owner decision (Export Design §7.1): names have no colon and no square brackets. In QIF, a category in square brackets is a transfer to the account with that name, and an import can create that account.
- Changed in Settings Storage §2: `categories` also has `name_key`, `description` and `revision`. Two indexes instead of one keep the names unique, because SQLite would accept the same main category twice.
- Roadmap: M5-03 checks that two categories do not become the same one in the file; M4-02 and M6-01 extend the merge; a changed bank name of an account also gives the session a new revision (M4-01).

Fourth part of M3-02: bank names of accounts. M3-02 is done.

- New: the bank of an account suggests the banks of the other accounts.
- New: if another bank name would leave saved texts behind, the page asks before saving. The texts are moved, or copied if another account still uses the old name. A text that another payee has at the new bank stays and is named.
- New: if the bank is cleared, the page warns that its texts are no longer used for the account.
- Owner decision (Database Design §3): the account, its texts and the revisions of the payees are saved in one transaction. An error takes all of it back. A text that stays because of a conflict is not an error.
- New in the API: `/accounts/{id}/try-bank`, and `take_texts` when changing an account.

Third part of M3-02, second half: names from the open files, cash, and deleting a payee.

- New: the Payees page lists the names in the open files that no payee has. Each can become a new payee, with name, text and bank filled in, or be added to an existing payee, which is found with a search. Nothing is saved before the user saves it.
- New: if cash rows have no payee, the page offers a payee for cash, or to switch on one that is switched off. If several are in use, it names them.
- New: a payee can be deleted. The question says that copies from before upgrades can still contain the name, and offers to delete them as a separate choice.
- Owner decision (Security §7): copies have their own section while there are any, so that deleting copies that are in use can be tried again, also after a reload. The question says that there is no way back to the settings from before an upgrade afterwards.
- Owner decision (Export Design §4): transfers need no payee only if both accounts are in the program. The page says so, and adds the condition of the same currency, because other pairs are not linked before P1.
- New in the API: names without a payee come with their banks, the bank's own name for the payee, and how many of their rows could be transfers.

Third part of M3-02, first half: the Payees page.

- New: a page lists the payees with their texts, with a search. It adds and changes payees, and adds, changes and removes texts.
- New: before a text is saved, the page shows which open rows fit it, which rows it would take from other payees, and how many files are not counted.
- Owner decision (Engine Design §5.1): "the whole name" is selected at first. If other names without a payee start the same way, for example with another branch number, the page says how many and offers the shared start. It never switches by itself. In the API, this is `shared_start` in the answer of `/session/try-text`.
- Owner decision: the bank of a text is chosen from the banks of the accounts. Nothing is selected at first. If no account has a bank name, the page explains that only "All banks" is possible.
- Owner decisions for the second half are in the roadmap: adding a name from the files to an existing payee, and trying again to delete copies that are in use.

Second part of M3-02: the payee of each open row.

- New: every open row has its payee, or a reason why it has none. The page shows it under the text of the first rows.
- New: a pattern of a bank layout can say that the payee is cash (`payee_kind`). The Simplii and USAA layouts use it. The user's own texts come first.
- New in the API: the names without a payee, and trying a text without saving it.
- Corrected (Import Profiles §5): `USAA FUNDS TRANSFER` promised a payee "Own account transfer". M5-01 handles these rows by pairing them.
- Owner decision (roadmap, M4-01): a changed payee gives the session a new revision, and a decision based on the old state is refused.

Additions to the first part of M3-02 (owner decisions).

- Corrected: a text with an empty bank name is refused. Before, it was saved as a text for all banks. In the API, all banks is now `null`, and the bank of a new text must always be there.
- For the page (roadmap): banks are shown in the spelling of an account, and deleting the copies is a separate choice that is not selected at first.

First part of M3-02: saving payees and their texts.

- New: tables `payees` and `payee_aliases` (version 0004 of the settings), and `/payees` in the API to add, change, switch off and delete them. The page follows in part 3.
- Owner decision (Security §7): a deleted name must really be gone. `secure_delete` is switched on for every connection to the settings file. `/settings-copies` lists and deletes the copies from before upgrades, which can still contain the name.
- Changed (Settings Storage §2): a text for all banks has an empty bank instead of `NULL`, so a plain unique rule covers it. Names are compared by a simplified form, because SQLite ignores case only for letters without accents.
- Owner decision (Engine Design §5.1): cash rows find their payee by its kind, not by the name "Cash".
- Owner decisions (roadmap): possible categories move to M3-03 and the merchant type to M6-01. What happens to saved texts when a bank is renamed is settled.

Second part of M3-01: recognizing the payee. M3-01 is done.

- New: the program finds the payee of a cleaned text by identifying texts. The answer is one payee, a conflict between several, or none, with the text that decided. Nothing uses it yet, because payees are saved from M3-02 on.
- Owner decision (Engine Design §5.1): the order is bank, then exact before prefix, then length. "This bank" is the bank name of the account, without case and extra spaces. Texts are simplified, not cleaned.
- Corrected (Settings Storage §2): a plain `UNIQUE` in SQLite would accept the same text for all banks twice.
- Owner decisions for M3-02 are in the roadmap: suggest bank names, offer to rename the bank of saved texts, fill in the cleaned name, and say when a typed text matches no open row.
- Checked by the owner (Import Profiles §9): the rule for codes after `BILL` matches all 9 rows and nothing else.

First part of M3-01: text cleanup.

- New: every transaction has a cleaned text, which payees will be recognized by. The page shows it under the text from the bank. The original text and the transaction number do not change.
- New: layouts can have `text_cleanup` (Import Profiles §7): fixed positions, words at the start and at the end, and kinds of changing references. The Simplii and USAA layouts have the words and positions that the owner counted. Layouts made on the mapping screen get only the general cleanup until M8.
- Corrected (Engine Design §4, owner decision): fixed positions are split before spaces are joined. Before, the steps contradicted each other.
- Corrected (Import Profiles §5, owner decision): text after `*` is removed only if it looks like a code. Before, `PAYPAL *EXAMPLE` would have lost its store.
- Owner decision: if nothing is left after the cleanup, the whole text stays. USAA card rows without a region stay whole.

M2-05: transaction numbers.

- New: every open transaction of an account has its number, once, also if two files contain it. Different rows with the same number are found; the export will stop because of them (M5-02). Numbers are not shown on the page or in the API yet.
- Owner decision (Export Design §3 completed): the recipe did not say how accents are written. They stay as they are, in UTF-8, and are never escaped. A fourth test value has an accent. The three earlier values are unchanged.
- Corrected: the generated overlap test cannot split downloads "at any point". The later one must start with a whole day; otherwise an identical purchase could be skipped as known. Export Design §3 names this limit, and the user guide (M7-03) will say how to avoid it.
- Owner decision: the warning in FIN-31 moves to M8, because the columns of a saved layout cannot be edited before.

TGT-04 agrees with Export Design §4.

- Owner decision (Export Design §10 corrected): TGT-04 expects the same transactions, amounts and numbers for every target, except for linked transfers. Before, it contradicted §4, where a target that links transfers gets one entry with a `TC1-transfer` number instead of two ordinary entries.

Second part of M2-04: patterns and fallback on the mapping screen. M2-04 is done.

- New: the mapping screen describes how rows get their type: patterns in order, and a type for each direction if none matches. The result shows how many transactions have each type.
- New: the preview takes `type_patterns` and `type_fallback`, and returns the number of transactions per type and what each pattern does.
- Owner decision: a pattern that decides no rows is allowed, and the screen says whether nothing matches it or an earlier pattern was first. Patterns and texts of the bank are never suggested.
- Owner decision (roadmap): editing the patterns and the fallback of a saved layout is M6-03 (P0). Editing columns, dates and amounts stays in M8.
- Corrected: Import Profiles §7 said that a new pattern never changes a transaction number. That is wrong for transfers between own accounts, because a linked transfer has a `TC1-transfer` number. Export Design §3 now says so, and FIN-35 will test the warning.

First part of M2-04: the type of each row.

- New: every transaction has a type (spending, fee, refund, income, possible transfer, unknown) and a reason: a pattern of the layout, the fallback for its direction (shown as assumed), or a zero amount. The page shows both in words, never as a probability.
- New: layouts can have `type_patterns` and `type_fallback` (Import Profiles §7). The Simplii and USAA layouts have the patterns of Import Profiles §4 and §5. The mapping screen saves the defaults until part 2.
- Owner decision (OD-23, closed): money in that no pattern fits stays unknown for USAA. Simplii stays as decided: money in is income.
- Owner decision: Simplii card payments are `INTERNET BILL PAYMENT MASTERCARD` and `INTERNET BILL PAYMENT VISA`; other bill payments stay spending.
- Owner decision: patterns test "starts with" or "is", without case and spaces at the ends. A value with five or more digits in a row is refused. Payee hints and "ask each time" in patterns follow in M3-02 and M4-03.
- ADR-006 records the decision on OD-23 and stays Proposed. The roadmap notes at M4-01 which old wording to remove before it is approved.

Fourth part of M2-03: the mapping screen. M2-03 is done.

- New: a file that no layout fits opens a screen to describe it: settings, a role for each column, date format, sign, status values and values that mean no category, with the result and totals. Saving stores the layout and reads the file with it.
- New: the preview also returns the different values of the status and category columns.
- Owner decision (Import Profiles §8 corrected): the sign is never suggested; the user chooses it. Rows to skip at the end and a later header row are not available yet.
- Owner decision: invalid rows do not block Save, but above 10% Save asks first and names the most likely cause. An answer to older settings is never shown. Values that mean no category are typed, with the column's values as suggestions.
- Roadmap: editing a saved layout and a default layout for an account go to M8 (P1); skipping rows at the end is P1, when a bank needs it; exporting and importing a layout file goes to M10.


Third part of M2-03: a file with an unknown layout stays open.

- New: a file that no layout fits, or several do, opens without a layout. Only files that are too large, too long, empty or not text are refused. The page says so, and offers the layouts that fit.
- New: `POST /session/files/{id}/preview` tries a draft layout and changes nothing. `PATCH /session/files/{id}` also takes `profile_key`. New codes `LAYOUT_ALREADY_CHOSEN` and `LAYOUT_DOES_NOT_FIT`.
- Owner decision: such a file is kept as it was sent only until it has a layout. Every line but the first counts towards the limit of the session.
- Owner decision: roles are suggested from common English column names only. Dates and signs are never guessed.
- Corrected: the checks of `main` were cancelled by a run of a pull request, so the badge in the README looked red although nothing had failed.

Second part of M2-03: the user's own layouts are saved and recognized.

- New: tables `import_profiles` and `import_profile_versions` (version 0003 of the settings), and `GET`, `POST` and `PATCH /import-profiles`. The screen follows in part 4.
- Owner decision: the key of a layout never changes. Key and name are unique, also against the layouts that come with the program.
- Owner decision: layouts are switched off, never deleted. Every version is kept and the newest one is used. An open file keeps its version.
- Owner decision: a column that no role uses may have no name or a repeated one.
- Changed in Settings Storage §2: layouts that come with the program are not stored, so `institution` and `is_builtin` are gone. New test DB-08.

First part of M2-03: layouts describe more kinds of CSV files.

- New: a layout has a readable name, which the page shows, and can set delimiter, decimal character, encoding, the number of lines before the header, and positive amounts for money out.
- New: a file is recognized by its header and the way it is written.
- Owner decision: files can be in Windows-1252 if the layout says so. The encoding is never guessed. This replaces "only UTF-8 is read" from M2-01, which contradicted FR-002.
- Owner decision: a layout cannot contain a transaction. Column names that look like a date or an amount are refused, and status values are few and short. Files without a header are not supported.
- New code `WRONG_ENCODING` in the API Specification §2.

Second part of M2-02: the page that opens bank files. M2-02 is done.

- New: the Start page opens one or several files, asks for the account of each, and shows period, totals, the first transactions, and skipped and invalid lines with the reason.
- New: totals per account, with each transaction counted once.
- New: a warning if the same content is open for two accounts (FIN-08).
- Owner decision: Finish and Quit ask first while files are open. Closing one file does not.
- Owner decision: dates appear as `2026-10-02` and amounts as `-1,234.56 CAD`, whatever the language of the browser.

First part of M2-02: the working session and its API.

- New: bank files can be opened, given an account, listed and closed through the API. They exist only in memory. The page follows in part 2.
- New: each transaction counts once if files of one account overlap. Identical purchases in one file are all kept.
- Owner decision: the program itself refuses to stop while files are open, until the page names the state that may be discarded.
- Owner decision: the user always chooses the account. A file with an unknown layout is refused until the mapping screen exists (M2-03).
- New: the marker test (SEC-04, SEC-05) runs the real program and searches its folder, temporary files and console output.
- New in the API Specification §3: state and revision, overlapping files, and the codes for files that cannot be opened.

Second part of M2-01: the profiles for Simplii and USAA. M2-01 is done.

- New: `packs/import-profiles/` with both bank layouts, and the step from a row to a transaction. The page does not use them yet.
- New in Import Profiles §7: what a profile may contain, how a file is recognized, and when a row is invalid. Unknown fields and other format versions are refused.
- Owner decision: a profile contains only what the program uses. Type patterns follow in M2-04, fixed text positions with the text cleanup.
- New: an invented file with expected results for every shipped profile, in `fixtures/synthetic/bank-files/`. A test fails if one is missing.

First part of M2-01: the CSV reader.

- New: a reader for CSV files of any bank, and exact amounts and dates. The page does not use them yet; opening files follows in M2-02.
- New in Import Profiles §3: how a CSV file is read. One line is one row, so a missing quotation mark cannot swallow other rows.
- Owner decisions: too many decimals make a row invalid (OD-07); 20 MiB per file and 50,000 rows per session (OD-20); only UTF-8 is read, with or without a BOM.
- New in Import Profiles §9: how both banks write amounts and text.
- Corrected: `AGENTS.md` named an outdated state of the code.

Second part of M1-04: accounts. M1-04 and with it M1 are done.

- New: an Accounts page that lists, adds and changes accounts, and `GET`, `POST` and `PATCH /accounts`.
- Owner decision: a reference key has small letters, digits and hyphens, and never five or more digits in a row. It is suggested from the bank and the name.
- Owner decision: currencies are CAD, USD, EUR and GBP at first. The currency of an account is fixed.
- Owner decision: accounts are switched off, not deleted.
- New in the API Specification: the rules for accounts (§4.1) and the codes `NAME_TAKEN` and `REFERENCE_KEY_TAKEN`.

First part of M1-04: main menu and Settings page.

- New: a main menu with "Start" and "Settings". The theme picker moved to the Settings page, under "Appearance".
- New: the choice of colors is saved at once and survives a restart. The program puts it into the page before sending it.
- New in Technology and Standards §9.2: addresses of pages, focus after a change of page, and requests without the internet.

Second part of M1-03: contract and preferences. M1-03 is done.

- New: `contracts/openapi.json` and the page's types are generated from the code. The checks fail if one of them is outdated; `uv run scripts/check.py --fix` renews both.
- New: `GET` and `PATCH /preferences` for theme and color mode. The page uses them from M1-04.
- New: version 2 of the tables, with one revision for all preferences of a user. **The settings file is upgraded at the next start,** and an earlier version of the program cannot open it afterwards.
- New codes: `OLD_REVISION` and `MISSING_REVISION`.
- Owner decision: ADR-007 no longer asks for Spectral and oasdiff.

First part of M1-03: errors of the API.

- New: every error under `/api/v1/` has the documented shape with a fixed code, also for refused access and unknown addresses. Errors never repeat what was sent.
- New: the program's window shows only the kind and the place of an unexpected error, not its text (System Architecture §8).
- New in the API Specification §2: the statuses `405` and `500`, and the list of codes. Unreadable JSON gets `400`.

Second part of M1-02: upgrades of the settings file. M1-02 is done.

- New: settings of an earlier version are upgraded at the start, and the program says where the copy of the old file is. The last three copies are kept. A failed upgrade leaves the settings as they were.
- Changed in Settings Storage §4: the copy is named after the version of the tables, not of the program, and it is saved after the upgrade worked but before the settings are replaced. A failed upgrade can therefore not push out a good copy.
- New in Settings Storage §4: rules for migrations.
- New: `fixtures/synthetic/settings/` has invented settings for every version of the tables.

First part of M1-02: the settings file.

- Owner decision: ready for several users later, with one local user now (ADR-020). Every setting belongs to a user. Login, PostgreSQL and hosting are not built.
- New: OD-39, whether to host the program or offer a public demo. The roadmap lists them as M13 (demo) and M14 (hosted mode), both P2.
- New: the program creates `settings.db` at the first start, with the tables `users`, `accounts` and `app_settings`. A newer, damaged or locked file is explained and left untouched, and the program does not start.
- Corrected: `accounts` has a `revision`, as the API Specification already said.
- Corrected: migrations are in `adapters/migrations/`, because they have to be part of the installed program.
- The permissions of the private folder are now corrected at every start, also on Windows (Security §4).

Last part of M1-01: coming back to a running program. M1-01 is done.

- New: a second start opens the page of the running program again, with a new start key. The open review is kept. A lock makes sure that only one program runs.
- New in Security §4: the private folder. The settings file will be there too.
- New in the API: `POST /start`, only for a second start of the program.
- M1-04: the theme picker moves from the start page to a Settings page in the main menu, under "Appearance". The choice is saved through `/preferences` in the settings file, not in a cookie or browser storage, because the port changes at every start.

Third part of M1-01: the Quit button.

- New: the button stops the program, and the page then says that it has stopped.
- The page decides by the status and the `code` of an answer, never by its text (API §2).
- M2-02 now includes asking first when files are open.

Second part of M1-01: only the page that the program opened can use it.

- Owner decision: the protection without a login is approved as described in ADR-018 and Security §4 (OD-32).
- New: the start key, the session cookie, the checks of Host, Origin and change header, and the security headers.
- New limits in Security §2: who else can receive the cookie or see the start key. The cookie has the port in its name, so that two running programs do not disturb each other.
- The terminal no longer shows the address, because it is useless without the key.
- Corrected: ADR-017 still called the comparison of downloads open.

First part of M1-01: one command starts the program on a free port of `127.0.0.1`, opens the browser, shows the built page and stops cleanly on Ctrl+C.

- CONTRIBUTING shows how to build the page and start the program.

## v0.9.4 — 2026-12-17

- Checked: Simplii also repeats its texts exactly. The transaction numbers are safe to build, and M0-03 is done (OD-31).
- Owner decisions: checks deposited by phone (OD-37) and purchases through PayPal (OD-38) are asked about each time. A default can be filled in and accepted or changed; this works for every payee that is asked about each time (CE-28).
- New: what Simplii's Quicken and Sage 50 files contain. Both are the same OFX file; reading it stays in M8.
- SECURITY.md explains how to report a security problem privately.

## v0.9.3 — 2026-12-17

Results of a second, longer USAA download. Only counts are recorded.

- Checked: the bank repeats the text of posted rows exactly, so the transaction numbers stay the same (OD-31). Simplii is still to be checked.
- Fixed in the USAA profile: pay is income; Zelle is asked about like other payments between people; a second fixed-width text layout for bank payments.
- Proposed: ask each time about checks deposited by phone (OD-37) and purchases through PayPal (OD-38).
- M0-04 is done.

## v0.9.2 — 2026-12-16

First code: the project setup (M0-04).

- Owner decision: shadcn/ui on Base UI with Tailwind CSS for the page (OD-36).
- New: CONTRIBUTING with the setup steps, one command for all checks, and the same checks on GitHub for Windows, macOS and Linux.
- The theme file and its contrast test exist already. Saving the choice follows in M1-04.
- Changed: HTTPX2 replaces HTTPX, because FastAPI's test client moved to it. TypeScript 6 is used until the code checker supports version 7.

## v0.9.1 — 2026-12-16

- Owner decision: three color themes to choose from, Harbor, Evergreen and Plum, each light and dark. Harbor is the default (FR-045, OD-35).
- New: color values and rules in Technology and Standards §9.1, tests UI-01 to UI-04, and an API path for preferences.
- Proposed: shadcn/ui with Tailwind CSS for the page (OD-36).

## v0.9 — 2026-12-16

Final design review before coding. Results are in Open Decisions §6.

- Owner decision: the program must not depend on Money Manager Ex (OD-34, ADR-019). New document Export Design; the MMEX document now holds only what is special about MMEX.
- New: target profiles describe a budget program in a data file (FR-043). An invented second program is part of the tests.
- New: formats and programs with their order; OFX and a second program come first after the release (M8).
- New (P1): leave out what an earlier exported file contains (FR-044).
- Learning works with a CSV export of any budget program.
- Fixed gaps: coming back after closing the browser, choice of dates, transfers at the edges, changed mappings, unreadable rows.
- All Python packages were found for Python 3.14 on Windows, macOS and Linux.
- Later milestones were reordered: M8 formats and programs, M9 suggestions, M10 sharing, M11 AI, M12 the rest.

## v0.8.1 — 2026-12-16

- MMEX import test passed (OD-18): the second import added only the new entries.
- Category list accepted as a starting point (OD-29).
- New: look up an unknown store with a button; an offline list of known brands follows in P1 (FR-042, OD-33).
- ADR-016 explains why later AI work does not need PostgreSQL.

## v0.8 — 2026-12-16

The program cleans the data and forgets it. All documents were revised; most were rewritten and shortened.

- Owner decision: transactions are not stored. They exist only while files are open (FR-039, ADR-015).
- Owner decision: MMEX handles duplicates. Each transaction gets a number computed from its own content, so that MMEX recognizes it in later downloads (FR-040, ADR-017).
- Owner decision: no login. The local page is protected by a one-time start key instead (ADR-018).
- Owner decision: one SQLite file for settings replaces PostgreSQL and Docker (ADR-016).
- New: changeover date per account, so that entries made before the program was used are not added twice (FR-041).
- New rule for transfers when only one of the two files is open.
- Withdrawn: households and members (FR-022, NFR-09), reversing an import (FR-034), export tracking (FR-035) and a hosted service (NFR-12).
- The first release now has 29 planned issues instead of 37. Issue numbers are new.
- Accepted: ADR-001 and ADR-007. Superseded: ADR-002, 003, 004, 005, 008 and 011.
- Still to check before coding: the MMEX import test (OD-18) and whether the banks repeat their texts unchanged (OD-31).

## v0.7.1 — 2026-12-16

- Owner decision (OD-12): the license is Apache-2.0. Added the LICENSE file.
- Owner decision (OD-28, closed): money between friends is tracked as proposed in v0.7.
- Added "What to settle before coding" to Open Decisions.
- Added the Docker Compose part of ADR-011 to the approvals needed in M0. Setup in M0 depends on it, but it was missing from the list.
- Added an example and a test for two amount rules on one store.
- Renamed the starter category `Bills:Telephone` to `Bills:Mobile`.

## v0.7 — 2026-12-16

Changed: Requirements, Standards and Taxonomy Design, Engine Design, Import Profiles, MMEX Integration, Testing Strategy and the indexes. Other documents keep the v0.6 label.

- Added a project README: purpose, how it works, status, goals, technology, roadmap and license status.
- Stated the three goals in Requirements §1: personal tool, open source, portfolio.
- New starter category list with the rules behind it (OD-29). Example names changed to match, for example `Automobile:Gas` and `Food:Snacks`.
- Owner decision (OD-30, closed): refunds return to the category of the original purchase.
- Money between friends: ask each time; repayments lower the original category, the rest is `Transfer:Friends` (OD-28).
- Removed descriptions of personal habits from the documents.

## v0.6.1 — 2026-12-15

Other documents keep the v0.6 label.

- Tested the approach against the owner's categorized history. Over the last four weeks, 62% of rows would be categorized automatically at 96% precision, once overlapping category names are merged. Totals and limits are in MMEX Integration §8.
- Learning from history now starts with a category cleanup step.
- Added handling for rows that were imported while pending or typed by hand, so that the bank's final version does not duplicate them (FIN-26).
- Simplii e-transfers are transfer candidates (OD-28, to be confirmed).
- A remembered choice may use any category, even if its kind does not match the transaction type.
- New open decisions OD-28, OD-29 and OD-30.

## v0.6 — 2026-12-15

- Owner decision (OD-27, closed): QIF output is part of the first version, next to CSV. CSV stays the only input format.
- MMEX Integration: added the QIF file, the rules MMEX applies when reading it, and the import settings that skip duplicates.
- Moved pairing of same-currency transfers between own accounts from P1 to P0, because QIF needs both sides. Other pairing in FR-018 stays P1.
- History is read from the MMEX CSV export, which holds all accounts in one file.

## v0.5.2 — 2026-12-15

Other documents keep the v0.5 label.

- Stated the purpose in the owner's words: raw bank files in, one clean file out, nothing left to edit in Money Manager Ex.
- Added MMEX Integration: the exact output file, and importer behavior read from the 1.9.5 source code.
- Added FR-038: learn payees, categories and defaults from transactions the owner already categorized, and mark them as already imported.
- Specified the mapping screen (Import Profiles §8), modeled on the options of the MMEX CSV import window.
- New open decision OD-27: QIF as a second output, because it supports real transfers and duplicate detection.

## v0.5.1 — 2026-12-15

Small addition; the other documents keep the v0.5 label.

- Owner decision (OD-25, closed): cash withdrawn from one account and deposited in another is a transfer, never income or spending.
- Added cash rules to Import Profiles §6. ATM rebates are treated as part of the withdrawal instead of as a fee refund.
- Added starter categories for cash and own-account transfers, test FIN-21, and a P1 cash summary under FR-018.

## v0.5 — 2026-12-15

Changes after comparing the design with real Simplii and USAA downloads. Only counts and invented samples are recorded.

- Added [Import Profiles](Transaction_Classification_Import_Profiles.md) with both bank layouts, type patterns and steps for adding a bank.
- Added FR-036 (skip pending rows) and FR-037 (bank payee name and category as suggestions).
- The transaction type fallback is now set per bank profile. Simplii: money out is expense, money in is income (owner decision).
- Type patterns can also use the bank's category, which is the only sign of a cash withdrawal in USAA files.
- Aliases can match the start of a name, because Simplii cuts merchant names to 15 characters.
- Overlap matching uses the bank's original text only, never its cleaned name or category.
- The preview warns when a file seems to belong to another account.
- New open decision OD-25: how to treat cash deposits.

## v0.4 — 2026-12-15

Scope changes requested by the owner after a design review. ADR details remain proposed.

- Moved the documents from `specs/` to `docs/`, which is where AGENTS.md already pointed.
- Roadmap: thin path first (import, payees, review, export), then rules and hardening. Milestones M4–M6 are renumbered: M4 is review and remembered corrections (was M5), M5 is export (was M6), M6 is contextual rules (was M4).
- Added FR-033 (remember a correction), FR-034 (reverse an import) and FR-035 (track exports). FR-001–032 keep their numbers.
- Added an explicit order for identifying transaction type, and a table of which category kinds each type accepts.
- Overlapping statements are matched by counting identical rows and confirmed in one step.
- Moved to later phases: MCC/BTC evidence and the taxonomy registry (FR-029, now P1), job leases and fencing, and `Idempotency-Key` support.
- Resolved contradictions: classification starts automatically after import; a transaction with no decision is `unclassified`; workspace rules use `category_id` and portable packs use `category_key`; matching text uses Unicode NFKC; `not_checked` means no code list is installed and `unknown_release` means a list is installed but the code's release is not known; the currency field is `currency_code`.
- Python 3.14 replaces 3.13, which now receives security fixes only.
- AGENTS.md shortened; details live in the governing documents.

## v0.3 — 2026-12-15

- Explicit CSV-only P0 transaction input/output; future formats are candidates. Separate format handlers from institution/target profiles and canonical records.
- Requirements: retain numbered FR/NFR identifiers; clarify CSV scope, local authentication and durable jobs.
- Standards and architecture: clarify adapter interfaces, authenticated offline deployment, durable worker semantics, and internal versus public API.
- Database and API: align format metadata, provenance, canonical `canceled` state and seven-day completed idempotency retention; leave executable contracts pending.
- Taxonomy and engine: preserve validated reported-code semantics, confirmed labels, protected classifications and optional AI.
- Security and testing: align parser safety, artifact lifecycle, privacy, synthetic fixtures and round-trip verification.
- Roadmap: align MVP milestones, MMEX feasibility spike, ADR-014 and release gates.
- Add documentation index and open decisions register; remove stale next-document instructions. Preserve v0.2 originals.

## v0.2

Added standards-based multi-dimensional classification, reference data governance, FR-029–032, engine design, security, testing and roadmap drafts.

## v0.1

Initial requirements, technology standards, architecture, database and API designs; taxonomy design subsequently added.

Documentation versions are independent of software SemVer. No implementation or test result is asserted by this history.
