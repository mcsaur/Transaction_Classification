# Transaction Classification — Export Design

**Draft v0.9.4 | 2026-12-22 | Works with any budget program (owner decision, ADR-019); Money Manager Ex is the first one supported**

This document describes what every export has in common. What is special about one program is in that program's own document, for now [MMEX Integration](Transaction_Classification_MMEX_Integration.md).

## 1. Three layers

```mermaid
flowchart LR
    A[Reviewed transactions<br/>neutral] --> B[Target profile<br/>data file per program]
    B --> C[Writer<br/>code per format]
    C --> D[File]
```

| Layer | Knows | Does not know |
|---|---|---|
| Transactions | Account, date, exact amount, currency, payee, type, category, transfer, original text, number | Any budget program or file format |
| **Target profile** | What one program expects: format, columns, date style, category style, how it treats duplicates and transfers, the import steps for the user | How to write a file |
| **Writer** | How to write CSV, QIF or OFX correctly | Any budget program |

So a new program usually needs a new profile, not new code. A new format needs one new writer, which every profile can use. **No name of a budget program appears in the core, the services or the writers**; a test checks this (TGT-01).

## 2. Target profiles

A target profile is checked data, like a bank layout. The shipped ones live in `packs/target-profiles/`, those of the user in the settings (§2.3). Example:

```json
{
  "schema_version": 1,
  "key": "mmex-qif",
  "program": "Money Manager Ex",
  "tested_versions": ["1.9.5"],
  "format": "qif",
  "options": {
    "date_format": "YYYY-MM-DD",
    "accounts_per_file": "many",
    "account_currency": "in_description",
    "category_style": {"separator": ":", "replace": {"/": "-"}},
    "note": "original_text"
  },
  "capabilities": {
    "categories": true,
    "linked_transfers": "same_currency",
    "duplicates": "by_number",
    "account_names": "any_case_a_to_z"
  }
}
```

| Capability | Values | Effect |
|---|---|---|
| `categories` | yes, no | If no, the page says before the export that categories will not arrive |
| `linked_transfers` | `none`, `same_currency`. `all` follows with transfers between currencies (P1) and is refused until then | Decides how transfers are written (§4) |
| `duplicates` | `by_number`, `by_content`, `none` | Decides what the page tells the user about overlapping periods (§5) |
| `account_names` | `exact` (default), `any_case_a_to_z` | Decides whether an account with other capitals is the same one (§2.2). The second value ignores them only for the letters A to Z |

Users can copy a profile and change it on a page of its own (§2.3): the columns, their order and names, the date format and the amounts, with a preview. That covers most programs that read CSV.

`tested_versions` stays empty until an import into the real program has been recorded. Invented data is enough for it (§9). The page shows untested profiles as "not tested yet".

### 2.1 What a profile can say

| Field | Rule |
|---|---|
| `format` | `qif` or `csv`. A format without a writer is refused |
| `date_format` | One of the formats that bank layouts have, never a pattern with code |
| `accounts_per_file` | `one` or `many`. A CSV file with several accounts needs a column for them |
| `money_out` | `negative` (default) or `positive`. QIF only knows the first one |
| `decimal_character` | `.` (default) or `,` |
| `category_style` | Needed if the program reads categories. `separator` stands between the two levels, in QIF always a colon. `replace` names single characters and what is written instead, never a colon, a square bracket or the separator |
| `note` | `original_text`, or left out |
| `account_currency` | Only for QIF. `in_description` writes the currency into the description of the account, for example `D[USD]`. Left out: the file does not say it |
| `delimiter`, `columns` | Only for CSV. Each column has a `name` for the first row and a `content`: `date`, `account`, `payee`, `amount` or `money_out` and `money_in`, `currency`, `category`, `number`, `note`. Each is used at most once, and a name that could run as a formula is refused, also after a comma if the file has another separator |

A profile can also have `hints`, sentences that the page shows as they are. `without_category` says what the program does with an entry that has no category. `saved_file` says what helps with the file after it is saved. `import_steps` says what to do in the budget program, in this order, and `import_notes` what can surprise the user there; each has at most 10 sentences. They are in the profile and not in a separate text file, so that everything about a program is in one place (owner, 2026-12-26). So the program itself names no budget program. A hint has at most 300 characters and is shown as plain text: no HTML and no links that can be clicked. A profile with a line break, an invisible character or another space than the normal one in a hint is refused (owner, 2026-12-26). For a profile that did not come with the program, the page says where a hint comes from: a single sentence begins with "Note from this profile: …", and a line above the import steps names the profile, for example "These steps come from the profile Example Budget." (M5-05; owner, 2026-12-27).

What would contradict itself is refused, so that nothing gets lost without a word: for example a program that compares numbers without a column for them, or a category column for a program that does not read categories. A CSV file cannot contain linked transfers.

### 2.2 The export check

Before a file is written, the user chooses the program, the accounts and the dates, and sees the number of entries and the totals per account. Rules approved by the owner on 2026-12-25 (parts 2 and 3 of M5-02):

| Stops the export | Only listed, with counts |
|---|---|
| Undecided rows: those that need review or are marked as unknown, and transfers that wait or are only proposed | Rows before the changeover date |
| Two different rows with the same number | Rows that were left out by hand |
| An open file without an account or a layout | Rows that cannot be read, and rows that are pending at the bank |
| Nothing to export | Rows without a category, see below |
| Two categories of this export, also those that are only above another one, that would have the same name in the file. Capitals do not count | Names that are written differently, each with its old and new name |
| Two accounts that the file names, also as the other side of a transfer, that are one for the program by its `account_names` (owner, 2026-12-26) | |
| An account that gets a linked transfer and has a square bracket in its name, for QIF | How many notes are not exactly the text of the bank |

- Only rows of the chosen accounts and dates stop the export. Waiting transfers are always all listed (§4).
- **Undecided rows are never written** (OD-40). The user can export without them. The page then says how many they are and their total for each account, because accounts can have different currencies. It also says that the balance in the budget differs from the bank by these totals until the rows are exported. To export them later, the user opens the same bank file again.
- **Two rows with the same number** always stop the export. The message names both, with date, amount and payee, and the user can leave one of them out. The same bank row in two open files is no conflict: it is written once.
- **The date of a transfer** is the day on which the money left, also for its other side. So both sides are in the export or neither is.
- **Two accounts that would become one** are both named, and the user gives one of them a clearly different name, here and in the budget program. If this happens because capitals do not count, the page says that the rule comes from the profile, and that other capitals are not enough (owner, 2026-12-29). A program that counts capitals allows such names, and a file that does not name its accounts cannot mix them.
- **A linked transfer is written if one of its accounts is chosen.** The page says so. If the other account is exported later, the number is the same, and a program that compares numbers skips it.
- **A possible other side stops the export,** also for a row that the user confirmed or wrote alone before the other file was open. The user says whether they are one transfer. Otherwise the pair could be found later, get another number, and be in the budget twice.
- **Every open row is counted exactly once:** written, undecided, left out, before the changeover date, or not chosen.
- **Rows without a category** are written and only listed. These can only be transfers between own accounts, and only if the user had no active category Transfer:Own Accounts when the transfer was confirmed. Every other row needs a category to be confirmed or ready. A program that links transfers needs no category for them, so there it does not matter.
- **A transfer without a payee** gets the name of the other account.
- **The page Export** comes after Review in the menu. It starts with all accounts and days, and asks for the budget program. Each reason that needs a decision has a link to its rows; the review then shows only these, at most 200 at once. The choices are kept in memory until the page is closed.
- **"Export without these rows" counts only for the rows that the user saw.** If other rows are undecided later, the user is asked again.
- **Every account, payee and category that is written differently** (M5-03) is named by the export check, because the budget program could create a second one. This is about characters that the profile replaces, and about names that could run as a formula. Only names in this file count. It does not stop the export. For categories, the page shows one line for each one to rename, with the number of categories below it.
- **A profile without a tested version** is shown as "not tested yet".
- **The file is what was checked.** If something has changed since, the export is refused, and the page shows the check again. It never saves by itself. A change of the chosen target profile counts too, also switching it off, because the file would be another one. A change of another profile does not, and an open review is not affected, because a profile cannot change a row (owner, 2026-12-26).
- **After saving,** the page names the file and the number of entries and linked transfers to compare after the import, and asks the user to delete the file afterwards. For QIF it says before saving that the accounts have to exist in the budget program, because new ones would be added as bank accounts. Below the message, it shows the `import_steps` and `import_notes` of the profile (M5-04).
- **What the saved files have** (M5-06): the page also says which rows were never saved, and which were changed, left out or marked as unknown after saving. The rules are in the Roadmap ("Notes for M5-06"). **Known limit** (owner, 2026-12-27): these messages are not kept separately for each budget program. A new file for the account and day of a row ends a message, also if it is for another program. For example, a CSV file ends the message about an older QIF file. This concerns only someone who saves the same rows for several programs.
- **Accounts are compared with the open export** of the budget program (§6), if there is one and the file names its accounts. Whether capitals count is said by `account_names` in the profile. The page names each account that is not there, and the similar name if only case or spaces are different. It also says what was compared, with the name of that export's layout, because it can come from another program. It only warns, because an account without entries can be missing in that export (owner, 2026-12-26).

### 2.3 Own profiles

Approved by the owner on 2026-12-26 (M5-05). Done in three parts: saving and using them, the preferred profile, and the pages to list, copy and change them.

- **A shipped profile is copied, never changed.** A change of an own one is a new version, and saved versions stay as they are. A profile is switched off, never deleted. One that is switched off, or that breaks a rule of a newer program, is listed but not used.
- **The key and the format never change,** and a key is used once. A name is used once for each format, compared without case and extra spaces, also with the shipped ones. A name with an invisible character is refused, because two names could look the same.
- **An own profile is never called tested.** It names no `tested_versions`, and the program refuses any. Even a small change can break an import.
- **"Skips what it already has" stays a careful choice** (part 3). A profile says this with `duplicates`: `by_number` means that the budget program skips entries with a known transaction number. A copy keeps the value of its original, because the format is the same: a copy of `mmex-qif` starts with `by_number`, and a copy of either CSV profile with `none`. The field explains: "Only choose this if you have tested it. Otherwise a second import of the same days creates everything twice."
- **A copy keeps the hints, and the user can change them** (part 3). They can become wrong, so the page asks to check them: on every new copy, because they still name the other program, and after a change of the columns, the separator, the date format, the amounts or the linked transfers. This does not stop the user from saving. The reminder stays, also after saving something else, until the user saves the steps or says that they are right (owner, 2026-12-29). A change of the decimal character counts as a change of the amounts. If the file changes after the user said that the steps are right, but before saving, the page asks again. After an export, the page Export says it too, above the steps, with a link to the profile in a new tab, because the page would otherwise forget the saved file. It never stops the export (owner, 2026-12-30).
- **The preview uses invented entries** (part 3): a purchase, a refund, a category with a slash, a text that starts like a formula, and a transfer. The dates are October 2 and 31, so that it shows which part is the month. The file is made by the same code as a real export, and shown as text. A long line scrolls sideways and does not wrap, so one line of the preview is one line of the file (owner, 2026-12-29). Nothing is saved.
- **What follows from the columns has no field of its own** (owner, 2026-12-29). A column for the category means that the program reads categories, and one for the note that the bank's text is written. Adding or removing the column for the account decides whether a file can have several accounts.
- **Linked transfers can be switched off in a QIF copy** (owner, 2026-12-29). The page warns: after an import, a change gives transfers other numbers, so importing the same days again adds them twice.
- **Capitals in the names of accounts** can be chosen too (`account_names`), because this is only one more choice (owner, 2026-12-29).
- **A copy says which original it was copied from** (owner, 2026-12-29), so that the user knows where its settings come from.
- **Two optional fields of an own profile,** `copied_from` and `steps_to_check`, say which profile it was copied from, and that its steps are still to be checked (owner, 2026-12-29). Profiles without them stay valid. They never change the exported file. A change of them, like any change of a profile, makes no saved row "Changed after saving", because these messages compare only rows. "Copied from" can contain a name that the user chose, so it is left out when a profile is saved as a file to share (M10).
- **If a name is taken by a profile that is switched off, the message says so** (owner, 2026-12-29), for example "Example Budget is already the name of a profile that is switched off. Rename that one or choose another name."
- **The name of a copy is empty at first.** The key comes from the first name and never changes. The names of the exported files contain it, so they keep the first name, and the page says so (owner, 2026-12-29). If the key is taken, for example by a profile with the same name in the other format, the new one gets the format at its end: `my-budget-qif`.
- **The list** is on the page Settings, under "Budget programs". It says which profiles come with the program, which are preferred or switched off, which versions were tested, and which cannot be used any more. Every usable profile can be copied, and only an own one can be changed or switched off.
- **A change in another tab** is never overwritten unseen: saving is refused once, and what was typed is kept. The user can then save again, which replaces the other version, or load that version and lose what was typed. The message says both (owner, 2026-12-30).
- **The preferred profile** (part 2) is remembered only if the user ticks "Start with this one next time" on the page Export. Every profile can be the preferred one, also a shipped one. The page starts with it, but a choice made since the page was opened wins. If it is switched off, or breaks a rule of a newer program, the page starts as if none were preferred, without an error, and chooses no other one by itself. The choice is kept, so it counts again if the profile is switched on again. The list of profiles (part 3) marks such a profile as preferred and switched off, so that the user knows this (owner, 2026-12-27).

## 3. Transaction numbers

Bank downloads overlap, and this program remembers nothing. So every transaction gets a number that is **computed from the bank row itself**. The same row always gets the same number. Programs that compare numbers can then skip what they already have.

| Part | Value | Example |
|---|---|---|
| Scheme | `TC1` | `TC1` |
| Account | The account's reference key, which never changes | `simplii-chequing` |
| Date | As `YYYY-MM-DD` | `2026-10-02` |
| Amount | Signed, with the currency's number of decimals | `-41.23` |
| Text | The bank's original text: Unicode NFC, trimmed, single spaces, otherwise unchanged | `POS MERCHANDISE EXAMPLE GROCER` |
| Counter | 1 for the first row with the same account, date, amount and text in a file, 2 for the second, and so on | `1` |

These six values are written as a JSON list without extra spaces, in UTF-8. Accents and other letters stay as they are and are never escaped, so `É` is not written as `\u00c9`. The list is hashed with SHA-256, shortened to the first 80 bits and written in Base32:

```text
["TC1","simplii-chequing","2026-10-02","-41.23","POS MERCHANDISE EXAMPLE GROCER",1]
-> TC1-AHTRXSOBAV4MHFBU      (second identical purchase: TC1-JNJP7LJFGYDKYRAO)

["TC1","simplii-chequing","2026-10-02","-41.23","CAFÉ EXAMPLE",1]
-> TC1-I4GIHGXVUSU4DW35      (the same if the file writes É as E and an accent)
```

**Why the counter works.** Two coffees for the same price on one day are two real purchases: numbers 1 and 2. If the first download ends after the first coffee and the next one contains both, number 1 is already known and number 2 is new.

**Its limit.** A download can end anywhere, but it must start with a whole day. If a later download started between the two coffees, the second one would be counted as number 1, and the budget program would skip a real purchase as already known. So each download should start at least one full day before the last one ended. The program cannot notice this, because it remembers nothing. In both checked pairs of real downloads, the first day of the later one was complete (Simplii 6 of 6 rows, USAA 8 of 8).

**Transfers between own accounts** appear in two bank files but must become one entry. Their number uses both accounts in the direction of the money, the date of the money-out side, the amount without sign and the counter:

```text
["TC1-transfer","example-us-checking","example-us-savings","2026-12-08","200.00",1]
-> TC1-276J6QRVUMLUHB3N
```

**Where the number goes:**

| Format | Field |
|---|---|
| QIF | `N`. Some programs show it as a check number |
| CSV | A column, named as the profile says |
| OFX | `FITID`, the field made for exactly this purpose |

**Rules that keep it stable:**

- The bank's cleaned name and category, the program's cleanup, the payee, the chosen category and the target program are never part of the number. They can change.
- Pending rows are never exported, because their text and amount can still change.
- The same transaction has a different text in the CSV and OFX files of a bank, so an account stays with one format. A change needs a new changeover date.
- If a bank layout would read another column as the original text, or the date differently, the numbers change. Such an edit shows a warning.
- **The type matters for transfers.** It is not a value in either recipe, but only rows that look like own transfers are paired (§4), and a program that links transfers then gets one entry with a `TC1-transfer` number instead of two ordinary numbers. If a row that was already exported moves to or from `transfer_candidate`, it can get another number, and the budget program adds it again. Changing the patterns or the fallback of a saved layout shows a warning in that case (M6-03, FIN-35). Changes between other types never change a number.
- The scheme is frozen once it has been used for real data. Another scheme needs a new decision and a new changeover date.
- If two different rows in a session get the same number, the export stops and says so.

**Checked so far:** with a script and three real files, all 621 rows got different numbers; 7 of them needed the counter. In a simulated second download of 266 overlapping rows, exactly the 92 new rows had new numbers. Two real downloads from each bank then confirmed it: all 98 posted USAA rows and all 143 Simplii rows had the same number again (OD-31).

## 4. Transfers between own accounts

Rules approved by the owner on 2026-12-25. Two rows are **paired** when they are in two different own accounts, have the same currency and amount, opposite directions, the same date, and both look like own transfers (type `transfer_candidate`). Equal pairs are matched by count. If one row is left over, it must not matter which one: with different texts, the pair is only proposed.

| What was found | What happens |
|---|---|
| **Paired:** it fits in only one way | Both sides are filled in and confirmed together |
| **Proposed:** one to three days apart; several ways to pair, for example one amount out and the same amount into two accounts; a person or a payee that is asked about each time; a row that the user confirmed before | The user decides. The nearest day comes first |
| **Waiting:** it looks like an own transfer, but no open file has the other side | See below |
| **Never paired and never waiting:** cash, rows that the user filed under Transfer:Friends or Transfer:Cash (found by their fixed keys), different currencies, rows that were left out or marked as unknown | Ordinary rows |

**A pair is not ready by itself.** Only automatic rules and "always" choices make a row ready ([ADR-006](adr/ADR-006-classification-precedence-acceptance-policies.md)). So a pair is confirmed with one click for both sides, also with "Confirm many". It is ready only if both rows are ready because of an "always" choice.

- **The review shows a pair as one line,** with both accounts, and with both dates if they differ. The numbers above the list still count the rows of the bank, so a pair counts as two.
- **What the user says** (part 2 of M5-01): two rows are one transfer or not, the other account, or that it is not in this program. If a transfer was written with only one side and the other side turns up later, it is offered as its other side and never written a second time.
- **The form to correct a row asks it too** (owner decision, 2026-12-26), if the row stays a possible transfer and waits. One answer counts for all rows of the form. If only some of them wait, or if a possible other side is open, the form says so and refers to the list. Waiting for a file can only be said in the list, because the form confirms the rows.
- **A pair needs no payee.** It gets the category Transfer:Own Accounts, if the user has it, because programs that do not link transfers need a category. It is found by its fixed key (`transfer.own_accounts`), whatever its name.
- **Decisions about transfers are not remembered.** If a row is exported as an ordinary entry and later opened again together with the other account, it can be paired. It then gets a transfer number, and the budget has it twice. The page warns about this when the user rejects a pair or writes one as ordinary rows. Beside "Always for this payee", the form says that the other account is asked about again each time, if the row can wait. Remembering the other account for a payee is planned (P1).

In two files of the owner (counts only), 20 pairs were found, all on the same day. No day had the same amount twice, and no unrelated rows would pair by chance.

| The target program | What is written |
|---|---|
| Links transfers | One entry, in the account the money leaves |
| Does not | Two ordinary entries, one per account, each with its own number and a transfer category |

**Open the files of all accounts together.** When one side is missing and the program links transfers:

| Situation | What happens |
|---|---|
| The money-out side is open; the other account is known | Written as a transfer, without a warning: its number uses the day on which the money left, so it stays the same when the other side is opened later |
| Only the money-in side is open | Waits. The other account's file will bring it. The user can write it anyway, after a warning: only if both sides have the same date is the number the same, and the second one recognized |
| The other account exists only in the budget program, such as a credit card paid from here | Written from the side that is open. Same currency only |
| The other account is unknown | Waits until the user chooses, see below |

**Cash never waits** (owner decision, 2026-12-25). This means rows with a payee of the kind cash, and rows whose pattern in the bank's layout has `payee_kind` `cash`: withdrawals, deposits and rebates of machine fees, whichever category the user chooses for them. They have no other side in a bank file. They are ordinary rows, and an "always" choice makes them ready. Payments to people do not wait either. A card payment does, also with an "always" choice, because its other side can come later.

**A row that waits** (owner decision, 2026-12-25). The other account may not be in this program at all: in one account of the owner, 6 transfers have no other side in the files. The user can choose:

- **The other account is in this program:** the user names it, and the row waits until its file is open. Or the user writes it anyway. The page warns only for money in, because only that number can change later. It does not warn if the other account has no bank files, because then nothing comes later.
- **The other account is not in this program:** the row becomes an ordinary entry with a payee and a category, and no longer waits.

The name of the other account counts only for the open session. **A waiting row is never left out silently:** the export check lists all of them with their number and their total for each currency.

Two cases at the edges:

- **Waiting in the first days of a file.** The other side was probably exported last time. The page marks such rows and suggests leaving them out. This is only for money in during the first three days: a transfer is written with the side that the money leaves, so leaving out money out could lose the transfer.
- **Around the changeover date.** The date of the money-out side decides, compared with the changeover dates of both accounts. Before both, the transfer is already in the budget program and neither side is exported. From both dates on, it is exported. In between, the program asks, because it cannot know whether the budget has it already. An account that exists only in the budget program has no say. The same date for all accounts avoids the question, so the page offers it when a date is set (§5.1).

**Which transfers need a payee.** A paired transfer needs none: it names the other account instead. This takes both accounts in this program, also one that exists only in the budget program, and the same currency. Everything else is written as an ordinary row and needs a payee: payments to a card or account that is not in this program, transfers between currencies (until P1), cash, and payments to people. So the Payees page keeps possible transfers in its list and says when they need none.

Cash moved between accounts does not match one to one ([Import Profiles](Transaction_Classification_Import_Profiles.md) §6). It stays as ordinary rows.

## 5. Avoiding duplicates

| The target program | What the user can do |
|---|---|
| Compares numbers (`by_number`) | Export overlapping periods freely |
| Compares date, amount or payee (`by_content`) | Overlaps usually work, but identical purchases can be lost. The page warns when the export contains such rows |
| Does not compare (`none`) | Choose the dates for the export. Later (P1): open the last exported file as well; the program reads its numbers and leaves those rows out. Nothing is stored |

### 5.1 The changeover date

Everything entered in the budget program before this program was used has no such number. Each account therefore gets a changeover date:

1. Pick a date, for example the first of a month.
2. Everything before it stays as it is. The program shows these rows but does not export them.
3. No old entry may be dated on or after it, or it would be there twice. The simplest and safest way is the day after the last entry that was typed or imported by hand: then nothing has to be deleted. The owner's real database begins this way (2026-12-26). With an earlier date, delete the old entries from that day on. The program writes them again, categorized and with numbers.

An earlier date also settles rows that were imported while still pending, and expected payments typed in advance: choose a date before them. If nothing is deleted, leave such a row out in the review instead. The same applies to a purchase that was typed before the changeover date and posted by the bank after it, and to entries that the budget program makes by itself ([checklist B7](First_Import_Checklists.md)).

**The same date for the other accounts.** When the user sets a new date for an account, the page offers it for the others. It lists those that have bank files and another date or none, and says what the new date changes for each. If the new date is later, or the first one, that includes how many open rows it takes out of the export. Only accounts without a date are selected at first, because another date in an account that is used already changes what is exported. Nothing changes without the user, and the selected accounts are saved together or not at all.

**Changing to another budget program** works the same way: move the old data with that program's own tools, set a changeover date, choose the other target profile. Categories, payees, rules and "always" choices stay.

## 6. Learning from an existing budget (FR-038)

Months that someone has already categorized by hand are the best starting point. They are read once from an export of the budget program:

1. Export the old transactions as CSV. The columns are mapped on the same screen as a bank file: date, account, payee, category, amount. A ready-made layout for Money Manager Ex is included ([Import Profiles](Transaction_Classification_Import_Profiles.md) §7.1). An export that no layout fits stays open until it has one.
2. Open this file together with the bank files of the same period. Rows are matched by account, date and amount; equal rows by count. Unmatched rows are listed, not guessed.
3. Every category name is listed with its number of rows, the most frequent first. For each one, the user chooses (see below). A vague one, such as Miscellaneous, is decided payee by payee.
4. For each bank text, the program proposes a payee, an identifying text and, where past choices agree, an "always" choice. Payees with mixed categories and people get none.
5. The user approves. Only approved settings are saved; the file is discarded with the session.
6. Set the changeover date (§5.1).

**Rules** (owner decisions, 2026-12-24):

- **Accounts** are found by their name. Differences in case and extra spaces do not matter, unless two accounts here differ only in that; then the name has to be exactly the same. The page names those that it does not find, and the user renames them here. The names have to be right for the export anyway.
- **Transfers and entries with several categories** are matched, but teach nothing. Such a split entry is matched by its total. Rows belong to one split entry only if both the ID and the account are the same: a transfer has one ID in two accounts, and each side is matched in its own account. How transfers are found if the export does not mark them is in Import Profiles §7.1.
- **Equal rows with different texts are not guessed.** If the budget has different payees or categories for rows with the same account, date and amount, and the bank texts differ too, nobody can tell which belongs to which. They are listed as "not clear" and teach nothing. The same goes for equal rows if one side has more of them than the other and nobody can tell which one is left. Bank texts are compared after the cleanup.
- **Equal rows are clear if one side is all the same:** two coffees with the same text and payee, or two equal texts with different payees, can be paired in any order.
- **Days that only one side covers** are counted, but not listed one by one. An export of several years next to a bank file of one month would otherwise list thousands of entries.
- **For each category name** there are three choices, and nothing is added until the user chooses:
  - Use one of the existing categories. It is selected if the name is the same, without differences in case.
  - Add it as a new one, with a kind that the user confirms, because the export does not contain it.
  - Ignore it. Its rows teach no category, but still the payee. A placeholder such as `Unknown` starts like this.
- A name with a colon in the wrong place, with more than two levels or with square brackets cannot be added as it is (§7.1). The page says why and offers the other choices.
- **The rows of a name** are all rows of the export with it, also those of transfers and each part of a split entry, whether or not a bank file matches them.
- **The kind of a new category is suggested,** and the user confirms it (owner decision, 2026-12-24). A main category and those below it are counted together, because they always have the same kind:
  1. Transfer, if most of the matched bank rows are possible transfers, or if most rows of the export are transfers. Many people enter their transfers as ordinary deposits and withdrawals, so the export alone does not show them. A split entry does not say which category its bank row belongs to, so its bank row does not count here.
  2. Otherwise income or spending, if at least 70% of the rows of the export go in that direction.
  3. Otherwise nothing is suggested, and the user chooses.

  The words of the name are not used, because names can be in any language. If the main category exists already, its kind is the only possible one.
- **A missing main category is added too,** with the same kind, if one below it is added. The page says so first.
- **The choices are kept only in memory** and end with the export. A new category stays, also if the choice changes later.
- **Categories are saved in a step of their own,** before the payees, because the proposals need them.
- **Payees** are saved all together or not at all. A new one starts as a store, or as a person if the bank's layout suggests it, and the user can change that. Payees that are asked about each time get no "always" choice.
- **A bank name for which the budget has several payees** gets no proposal, only a note. The same goes for a name that the user's own texts give another payee, or whose payee or text is switched off.
- **The text** is the whole name, for the bank of the account. If a payee has several names at a bank, the start that they share is proposed instead (Engine Design §8.1), by the same rules as in the review: it ends at a whole word, has at least five characters and is for one bank, so an account without a bank name gets whole names. No name of another payee may start like that. The page shows which other names without a payee it would fit. A payee that is asked about each time always gets whole names, because the names of people often start alike.
- **An "always" choice is proposed** for all accounts, if at least two entries in one direction have a category and all of them have the same one. Entries that no bank file covers count too. Ignored names and entries without a category do not count and do not make a payee mixed.
- **If a payee has entries with a vague name,** the user can choose its category, unless its other entries have several. One entry is enough then, because the user decides.
- **The type** follows from the category and the bank's layout, as if the user corrected the rows (Engine Design §4.1). If they get several types, most of them decide, and later rows of the others stay in review. Where the layout only assumes the type, the budget counts: money that came in with a category for spending is a refund. If the layout says something that the category does not suit, no choice is proposed.
- **What is saved is never replaced.** A saved payee keeps its name, kind and choices, and only gets what is missing.
- **Cash** gets no text and no new payee. Its rows are counted, because their payee is found by its kind. If there is no payee of that kind yet, the page says so and links to the place where the user can add it.
- **Possible categories instead of an "always" choice** (owner decision, 2026-12-24): for a payee with several categories in one direction, all of them are proposed as possible categories. If a direction has one category but too few entries for a choice, that one is proposed too, because more than half of the stores in a real budget had a single entry. They are listed the most used first, each with its number of entries. The user can leave out each one before saving. Only categories that the user took over or added in the step before are proposed, never ignored or archived ones. They are only suggested later and make no row ready, so the user confirms each one. A person and a payee that is asked about each time get none, because the user is asked what each payment was for.
- **Only proposals can be approved.** The user can leave out payees, texts and choices, change the kind of a new payee, and choose another category. A payee without a text that finds it is refused.
- **Replay** (CE-27; owner decisions, 2026-12-25): tests how good the program would have been with the past rows. It saves nothing and changes nothing. What leaves the computer has only counts: documents, chats and logs. The page also names the payees and rules that caused rows that are ready and wrong (see below).
  - *Only earlier rows:* it goes through the past day by day. The rows of a day are tested with what the days before teach: entries of the budget, matches, and names of the bank. Rows of the same day do not count, because their order is not reliable. Otherwise the result would always be close to 100% and say nothing.
  - *Nothing else that is saved counts,* except what the next points name, because it can come from later rows: no payees, texts, "always" choices, categories of the bank or decisions about open rows. So people that the user set to "ask each time" are not known either, only those that the layout suggests. The changeover date does not count, because the rows before it are never ready.
  - *Two things come from today:* the categories, and what the user chose for each category name. They say what is right, but not which payee has which category.
  - *Rules count as they are today,* from the first day (owner decision, 2026-12-31), so that the user sees what they would have done. They may have been made because of later rows, so the result can look better than real use, and the page says so. A condition about a payee or its merchant type means the saved payee that has the name of the budget, or that this name became. It applies only once the days before taught the payee; until then, both are unknown.
  - *Each day, everything is approved that the page would tick at first.* A start that would also fit other names is left out, and a vague name gives no choice. As in real use, what was approved once stays: an "always" choice also when later rows of the payee have another category. Texts and possible categories are added as more rows come. The page says that this assumes that the user never corrects a choice, so real use can be somewhat better.
  - *What is counted:* a row is ready, has one suggested category, or is left to the user (no suggestion, or several categories to choose from). Ready and suggested rows are right if they have the category of the budget. The payee does not matter for this. "Ready and wrong" is the most important number, because the user would not have looked at those rows. A refund is suggested the category of an earlier purchase, as in the review.
  - *Transfers are not searched for,* because only one day is tested at a time. A card payment that would wait in the review can count as ready here.
  - *Not compared,* each with its number: transfers and split entries of the budget, rows that are not clear, rows without an entry, entries without a category, names of categories that are ignored, vague, not decided yet or archived, and cash. Cash is not "left to the user": its payee is found by its kind, and the replay does not know the one that the user has. For each of these, the replay also says how many rows would have been ready, because the user would not have looked at them either.
  - An ordinary entry with a category for transfers is compared. Otherwise, a card payment that becomes spending would not show up as wrong.
  - *By month,* by the date of the bank row, so that the user sees whether it gets better. Every bank row is counted exactly once.
  - *The page* "Test with your past" is reached from the open export. "Ready and wrong" comes first, with its share of the ready rows. This is the only share on the page. Then come all counts together, the counts by month with the oldest first, and what is not compared. If category names are not decided yet, it says how many rows this concerns and links to them. A share is never rounded to 0% or 100%.
  - *The payees that caused "ready and wrong"* are listed there, folded away at first (owner decision, 2026-12-25): the name and the number of rows, most first, without dates, amounts or texts of the bank. Each one links to its proposal, where the user can take its "always" choice away before saving. A saved payee links to the page Payees. Many of them have no "always" choice in the proposals any more, because the whole budget has several categories for them; the list says so. The names are in no log and not in the address of the page, because the browser saves addresses.
  - *When it runs:* each time the page opens, so also after payees or categories were saved. Not when the user only comes back to the browser tab.
- **One export at a time.** Its rows count towards the limit of the session. "Finish" and Quit discard it too, and name it in their question.
- **The page** (owner decisions, 2026-12-24) is reached from the Start page and is not in the menu, because it is needed only once or a few times. It has three steps:
  1. *What matches:* the counts per account come first. The lists of rows without a match, or that are not clear, are closed until the user opens them. They show at most 100 of each and say how many there are.
  2. *Category names:* only an existing category with the same name and "Ignore" for a placeholder are selected at first, never "Add". The user can save with names still undecided. Before saving, the page says next to the button how many categories it adds, with the main ones that are missing, by kind, for example "Adds 9 categories: 6 spending, 1 income, 2 transfer", and that the kind cannot be changed later. It asks no extra question. A kind that the user changes counts for the main category and all new ones below it; the page names them right there, for example "Also changed: Hobby:Paint". Without a suggestion, the kind has to be chosen.
  3. *Payees:* they are ticked at first, except those whose shared start would also fit other names. The order is: payees that need a look, then those that get an "always" choice, then the rest, and within each group those with the most rows first. A payee needs a look if its shared start fits other names, or if its category in the budget is vague. The Save button counts what it saves, for example "Save 187 payees, 86 with an 'always' choice". The user can save the ticked ones now and the others later; saved ones leave the list.
     - Only categories that suit the type of the rows can be chosen for an "always" choice.
     - The program decides what is ticked at first and sends it with each proposal, so that the page and the replay cannot differ.
     - A payee can be ticked only if there is something to save. A new one needs a text.
     - If something was left out when a payee was saved, it stays in the list in a group of its own at the end, and is not ticked.
     - What the user left out is remembered in memory until the export is closed (owner decision, 2026-12-24). A payee, text, "always" choice or category that the user unticked never comes back ticked by itself, also if a text becomes a shared start after another bank file was opened. It is remembered with Save, also without a ticked payee. If a category is merged, the other one stays left out.
- **Another name for a new payee** (owner decision, 2026-12-24): the user can change the name of a new payee before saving, because names in a budget are often untidy. Texts are changed on the Payees page, where they can be tried first.
  - The program remembers in memory which payee a name of the budget became. So a saved payee leaves the list, and what was left out is still proposed for it, also if its name is changed again later. If the payee is deleted, the name of the budget is proposed again.
  - A name that a saved payee or another one in the budget has already, without differences in case, is refused with a clear message at each payee, and nothing is saved. This also goes for payees of the budget that are not in the list, because later they would be joined without a question. Joining the two is planned for later (Roadmap §10, M9).
  - After saving, the page lists each changed name, old and new, until the export is closed. It reminds the user to rename it in the budget program too. Otherwise the next import creates the payee there a second time.
- **The Save button stays visible** at the bottom of the window in steps 2 and 3, with the counts next to it or on it, because the lists are long (owner decision, 2026-12-24). It never covers the row that has the keyboard focus (WCAG 2.2, 2.4.11): the page keeps its space free when it scrolls. In a window that is lower than 320 px, for example at a very high zoom, it stays at the end of the list instead.
- **Unsaved work on the page:** if the user changed something in step 2 or 3 and did not save it, the page asks before it is left, in the program and when the tab is closed or loaded again. Without a change, it does not ask. What is only suggested is no change. Closing the export asks if choices for category names would be lost.

Checked by the owner with a real export, counts only: all 614 bank rows of three accounts matched by account, date and amount. Of 9 groups of equal rows, 1 is not clear (2 rows). Of 203 combinations of payee and direction, 107 have a single entry, 86 have one category and at least two entries, and 10 have several categories. Of 55 category names, 14 are in the starter list, and none has more than two levels. 12 of 204 payees have several categories.

## 7. File formats

| Format | Read | Write | Notes |
|---|---|---|---|
| CSV | **P0** | **P0** | Every program differs, so columns are always a profile setting |
| QIF | P1 | **P0** | Old, but carries categories and transfers |
| OFX | P1 | P1 | Carries a transaction ID, but has no place for a category |
| QFX, QBO | P1 | No | Like OFX with additions from Intuit. Reading is fine; writing needs a bank ID from Intuit |
| Excel (XLSX) | P1 | P2 | Some banks offer nothing else |
| CAMT.053 | P2 | P2 | Bank standard, common in Europe |
| MT940 | P2 | No | Older bank standard |
| Plain-text accounting (Beancount, hledger) | No | P2 | Popular with developers |

P1 and P2 formats are added one at a time, each with invented test files and a program that uses it.

### 7.1 Names in QIF

These rules belong to the format, not to one program:

- **A category in square brackets is a transfer to the account with that name.** An import can create that account without asking; the owner checked this in the source code of a program (`qif_import_gui.cpp`). Category names therefore cannot contain square brackets.
- **A colon separates the levels of a category,** so a name cannot contain one either.
- Both are refused when a category is saved, also for users of other formats, so that changing the budget program needs no renaming.
- Replaced characters can make two names equal: if a slash becomes a hyphen (`category_style`, §2), `A/B` and `A-B` are the same category in the file. The export check notices this and names both (M5-03).

### 7.2 What every writer does

Approved by the owner on 2026-12-25 (M5-03).

- **UTF-8 without a mark (BOM) at the start,** because some programs take the mark for a part of the first column name. Lines end with CR and LF.
- **Every text is one line.** A tab, a line break or another control character becomes a space. So no text can end an entry in QIF or start a new field.
- **No text in a CSV file can run as a formula** in a spreadsheet. A text that starts with `=`, `+`, `-` or `@`, or with the wide form of these signs, gets an apostrophe in front, also after spaces and invisible characters. The same goes for such a sign after a semicolon, a tab or a `|` inside a text, because some spreadsheets split a line there although the file has commas. In a file with another separator, a comma counts too (M5-05). In a file with commas it is no danger, because the text is in quotation marks there. This is for every text column, and only in the file: the original text and the transaction number stay as they are. Amounts and dates are written by the program and stay as they are.
- **Amounts are exact.** Zero has no sign.
- **QIF:** a section for each account. A linked transfer is one entry in the account that the money leaves, with the other account in square brackets instead of a category. A category or other account with a square bracket in its name is refused.

## 8. Budget programs

What their documentation says they read. This decides the order of work; it is not a promise of support.

| Program | Reads | Categories | Duplicates | Phase |
|---|---|---|---|---|
| Money Manager Ex | QIF, CSV, OFX | QIF, CSV | By number with QIF | **P0** |
| HomeBank | OFX, QFX, QIF, its own CSV | QIF, CSV | By ID with OFX, otherwise by content | P1 |
| GnuCash | OFX, QFX, QIF, CSV and others | QIF, CSV | By ID with OFX, otherwise by comparison | P1 |
| Actual Budget | OFX, QFX, QIF, CAMT, CSV | To be tested | By ID with OFX, then by comparison | P1 |
| Firefly III | CSV, CAMT.053 | CSV | By an ID column or by content | P1 |
| KMyMoney | OFX, QIF, CSV | To be tested | To be tested | On request |
| YNAB | CSV, OFX, QFX, QIF | To be tested | To be tested | On request |
| Quicken | CSV in a fixed layout, QFX | CSV | To be tested | On request |

**What this shows:**

- The transaction number is useful far beyond MMEX: OFX has a field for it, and several programs compare it.
- No single format does everything. OFX is best against duplicates but loses categories. QIF and CSV keep them. The page shows this choice for programs where it matters.

Sources, read on 2026-12-16: [Actual Budget](https://actualbudget.org/docs/transactions/importing), [HomeBank import](https://gethomebank.org/help/use-import.html), [GnuCash manual](https://code.gnucash.org/docs/C/gnucash-manual/trans-import.html), [Firefly III duplicates](https://docs.firefly-iii.org/references/data-importer/duplicate-detection/), [YNAB](https://support.ynab.com/en_us/file-based-import-a-guide-Bkj4Sszyo), [Quicken CSV](https://info.quicken.com/win/import-transactions-from-csv-file). MMEX was checked in its source code and by a test. The rest has not been tried.

## 9. Adding a program

1. Find out what it reads, and how it treats categories, transfers and duplicates.
2. Copy the closest target profile and adjust it.
3. Write the import steps for the user, as `import_steps` in the profile.
4. Import an invented test file into a fresh copy of the program, then an overlapping one.
5. Record version, counts, balances and anything unusual. Only then is the version listed in `tested_versions`.

Contributors can do this without writing code, unless the program needs a new format.

## 10. Tests

| ID | Phase | Check |
|---|---|---|
| TGT-01 | P0 | No budget program is named in the core, services or writers |
| TGT-02 | P0 | An invented second program with another date format, separator, column order and no linked transfers works with a profile only |
| TGT-03 | P0 | A profile with unknown fields, code or a missing writer is refused |
| TGT-04 | P0 | The same session exported to two targets has the same transactions, amounts and numbers, except for linked transfers: a target that links them gets one entry with a `TC1-transfer` number, one that does not gets two ordinary entries with their own numbers (§4) |
| TGT-05 | P0 | The page warns when the target loses categories, transfers or duplicate protection |
| TGT-06 | P1 | Numbers read from an earlier export leave out exactly those rows |
| TGT-07 | P1 | OFX: valid file, number in `FITID`, right account and currency |
