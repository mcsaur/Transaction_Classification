# Transaction Classification — Requirements

**Draft v0.9.4 | 2026-12-17 | Stores no transactions and works with any budget program (owner decisions). Requirements describe intended behavior, not finished software.**

## 1. Purpose

Read the raw files from different banks and write one clean file with everything that would otherwise be typed into a budget program by hand: a proper payee, a category and the right type. After importing the clean file, nothing should need editing.

The first supported program is Money Manager Ex (MMEX), because the owner uses it. **The design must not depend on it.** Other programs are added with a data file, not with changes to the core ([Export Design](Transaction_Classification_Export_Design.md)).

**In one sentence:** files in, clean file out, and only what was learned is kept.

**Goals, in order:**

1. **Personal tool.** The owner uses it every month for their own budget. If it does not save time there, it has failed.
2. **Open source.** Other people can use it, add their bank and improve it.
3. **Portfolio.** It demonstrates the owner's skills to potential employers: requirements, data engineering, software architecture, testing, security and, later, applied AI.

When the goals conflict, the first one decides. Do not add technology only because it looks good in a portfolio.

## 2. What it keeps and what it does not

| Kept on the computer | Never stored |
|---|---|
| Categories | Bank files |
| Payees, and the texts that identify them | Transactions: dates, amounts, descriptions |
| "Always for this payee" choices and rules | Review decisions for single transactions |
| Bank layouts and account names | Exported files (the user saves those) |

Transactions exist only in the program's memory while a session is open. Closing the program discards them. If it closes in the middle of a review, the files are opened again; everything chosen with "always" is still there.

It is not a budgeting application or an archive. The budget program keeps the transactions, the balances and the history.

## 3. Who it is for

- People who import bank files into a budgeting program and fix them by hand.
- People who prefer a program on their own computer to linking bank accounts to an online service.
- Developers who want to add a bank layout, an export format or a better way to classify.

Similar tools exist (§11). What is different here: it works between any bank and the budgeting program someone already uses, explains every result, learns from corrections, and keeps no financial data.

## 4. Priorities and scope

**P0:** first release. **P1:** later improvements. **P2:** experiments.

**Not in scope:** budgets and balances, storing transactions, connecting to banks, bank credentials, PDF statements or receipts, tax or investment advice, user accounts, and a hosted service. The settings are prepared for several users ([ADR-020](adr/ADR-020-ready-for-several-users-later.md)), but hosting is not decided (OD-39).

## 5. Functional requirements

IDs are permanent. Withdrawn requirements stay listed in §5.2, so that a number never gets a second meaning.

### 5.1 Active

| ID | Priority | Requirement |
|---|---|---|
| FR-001 | P0 | Open bank files as CSV through one CSV reader and a profile per bank layout. Ship Simplii and USAA profiles, and a mapping screen that saves a profile for any other layout ([Import Profiles](Transaction_Classification_Import_Profiles.md) §8). Show the rows before anything else happens. |
| FR-002 | P0 | Read date, description, signed amount or separate out and in columns, and optionally status, cleaned payee name, bank category, transaction ID and currency. Date format, delimiter, encoding and decimal character are profile settings. |
| FR-003 | P0 | Account for every row of every file: ready, needs review, left out, skipped or invalid, with the reason. Never drop a row silently. Keep the bank's original text with the row during the session and write it to the output as a note. |
| FR-004 | P0 | Importing overlapping downloads must not create duplicates. Give every transaction a number computed from its own content, so that a budget program can recognize and skip what it already has (FR-040). Tell the user when their program cannot do this, and offer to choose the dates. If files opened together overlap, keep each transaction once. Do not merge identical purchases that are both real. |
| FR-005 | P0 | Support several accounts and currencies, CAD and USD first. Amounts are exact decimals. Never convert a currency or add different ones together. |
| FR-006 | P0 | Determine the type separately from the category: expense, income, transfer candidate, refund, fee or unknown, in the order of Engine Design §4.1. Transfers and card payments are not spending. A refund returns to the category of the original purchase, never to income (Taxonomy Design §6.2). |
| FR-007 | P0 | Clean up descriptions without changing the original. Recognize a payee by the whole text or by its start, because banks cut names short or append changing references. |
| FR-008 | P0 | Manage payees, the texts that identify them, a merchant type, and possible categories. A payee can also be a person, a bank or an employer. |
| FR-009 | P0 | Manage the user's own categories in up to two levels, with stable IDs. Renaming a category keeps all rules and choices that use it. Start from a template (FR-030) or from an existing budget (FR-038). |
| FR-010 | P0 | Rules with a name, priority, on/off switch, optional account, conditions and one action. Conditions can use payee, merchant type, text, type, account, amount, currency and date. |
| FR-011 | P0 | Conditions support exact, start, contains and range tests. All conditions of a rule must be true, and one condition can have several values (OD-09). Check rules when they are saved. Let the user try a rule on the open files before switching it on. Rules are data and never run code. |
| FR-012 | P0 | Apply rules the same way every time. Conflicting rules of equal rank go to review. Nothing automatic overwrites the user's own choice. |
| FR-013 | P0 | A review list with original and cleaned text, amount, suggested category and reason. Confirm one or many, correct, leave out, or mark as unknown. Each correction offers "just this one" or "always for this payee" (FR-033). |
| FR-014 | P0 | Show for every row which method chose the category and why. Undo the latest changes during the session. Recalculate open rows when a rule or choice changes, without touching confirmed ones. |
| FR-015 | P0 | Write files for a chosen budget program: QIF (recommended) and CSV for MMEX, and a general CSV with a configurable layout. Link transfers between own accounts where the program supports it. Show what will be written, with counts and totals per account and a choice of dates, and never write undecided rows: the user decides them, or exports without them after seeing their number and their total per account (OD-40). Declare support for a program only after a real import. |
| FR-016 | P1 | Suggest categories from past choices by reading an export of the user's budget program again when they open it. Read it, use it, do not keep it. |
| FR-017 | P1 | Suggest payees by similar spelling. A person decides; nothing is merged automatically. |
| FR-018 | P1 | Find recurring payments, refunds and transfers across currencies in the open files. Summarize cash withdrawn and deposited per currency. Show a running balance per person from such an export. **P0 part:** pair same-currency transfers between own accounts ([Export Design](Transaction_Classification_Export_Design.md) §4). |
| FR-019 | P1 | Suggest a rule or an identifying text after repeated corrections in a session. The user approves. |
| FR-020 | P1 | Point out overlapping categories, conflicting rules and payees that are corrected often. |
| FR-021 | P1 | Support the other common formats and programs, one at a time. Read OFX, QFX, QBO, QIF and Excel; write OFX. CAMT.053, MT940 and plain-text accounting follow in P2. Then profiles for other budget programs (Export Design §7 and §8). |
| FR-023 | P1 | Share bank layouts, public payee lists and rule templates as files, with a preview before they are used. |
| FR-024 | P2 | Experiment: find similar payees with embeddings; compare with spelling similarity. |
| FR-025 | P2 | Experiment: a small model on the user's own computer suggests one of the allowed categories or abstains. |
| FR-026 | P2 | Experiment: compare a conventional classifier with rules, embeddings and a language model. Keep only what measurably helps. |
| FR-027 | P2 | Let the user split a transaction into amounts that add up exactly. |
| FR-028 | P2 | A command line for repeated use, with the same engine. |
| FR-029 | P1 | Use merchant and bank transaction codes (MCC, ISO 20022) as evidence where a bank supplies them. |
| FR-030 | P0 | Ship an original, editable list of starter categories as a file in the repository (Taxonomy Design §6). |
| FR-031 | P1 | Optional reference from the user's categories to COICOP and similar lists. |
| FR-032 | P2 | Optional industry codes (NAICS, ISIC). |
| FR-033 | P0 | "Always for this payee" saves a type and category for money out or money in, optionally for one account. Confirm the payee and the identifying text first. Later matching transactions are ready without review, show the reason and can be changed. Rules outrank these choices. Nothing is remembered unless the user asks. Payments to and from people, payment services such as PayPal, and checks deposited by phone ask each time, with an optional default that is filled in and can be accepted or changed. The user can turn the question off for a payee (Engine Design §8.1). |
| FR-036 | P0 | Skip rows the bank marks as pending, and show how many. |
| FR-037 | P0 | Use the bank's cleaned payee name and category as suggestions. The user can map each bank category to one of their own. A bank category is never accepted automatically. |
| FR-038 | P0 | Learn from an existing budget: read a CSV export of the budget program together with the matching bank files, take over the category names after offering to merge or rename them, and propose payees, identifying texts and "always" choices for approval. Nothing from the export is kept except what the user approves. |
| FR-039 | P0 | Keep transactions in memory only. The program writes no bank file, transaction, review decision or export to disk by itself, and says so in plain words. One action ends the session and discards everything. |
| FR-040 | P0 | Give each exported transaction a number that is always the same for the same bank row, in any later download, and different for every other row, including identical purchases on one day ([Export Design](Transaction_Classification_Export_Design.md) §3). |
| FR-041 | P0 | Set a changeover date per account. Rows before it are shown but not exported, because they were entered in the budget program without these numbers. Any single row can also be left out by hand. |
| FR-042 | P0 | Look up an unknown store: a button on the row opens a web search in the browser. The search words start as the cleaned store name, and the user sees them first and can change them. Only when the user presses it; never with an amount, date, account, bank, original text or a person's name. **P1 part:** suggest a merchant type from an offline list of known brands. |
| FR-043 | P0 | Describe each budget program in a target profile: format, columns, date and category style, how it treats transfers and duplicates, and the import steps. No budget program is named in the core code. Users can copy and change a profile. |
| FR-044 | P1 | For programs that do not recognize duplicates: open an earlier exported file, read its numbers and leave those rows out. Nothing is stored. |
| FR-045 | P0 | Choose the appearance: one of three color themes (Harbor, Evergreen, Plum) and light, dark or the same as the computer. The choice is saved and takes effect at once. |

### 5.2 Withdrawn in v0.8

| ID | Was | Why |
|---|---|---|
| FR-022 | Households, members and permissions | There is no shared data to protect. Settings can be shared as a file |
| FR-034 | Reverse an import | Nothing is imported into this program. Close the file and open it again |
| FR-035 | Track what was exported | The budget program skips what it already has, using FR-040. For others see FR-044 |

## 6. Non-functional requirements

| ID | Priority | Requirement |
|---|---|---|
| NFR-01 | P0 | Works offline (except looking up a store), without AI, accounts, paid services or a graphics card. |
| NFR-02 | P0 | No telemetry. No financial data leaves the computer. The only exception is a store name that the user looks up on purpose (FR-042). Logs contain no descriptions, amounts, payees or file names. |
| NFR-03 | P0 | Reachable only from the same computer, and protected against other websites and other programs without a login ([Security](Transaction_Classification_Security_and_Privacy_Design.md) §4). Limit file size, treat file content as untrusted, and make CSV output safe to open in a spreadsheet. |
| NFR-04 | P0 | The settings are one file. Document how to copy, restore and delete it; make a copy automatically before an upgrade changes it. |
| NFR-05 | P0 | Installs and runs on Windows without Docker or a database server. Also runs on macOS and Linux. Include invented demo files. |
| NFR-06 | P0 | Automated tests for reading, amounts, numbers, rules, review and output. Never use real bank data in tests or CI. |
| NFR-07 | P0 | Proposed target: open and classify 10,000 rows within 10 seconds on a documented ordinary laptop, using less than 500 MB of memory. Measure before claiming it. |
| NFR-08 | P0 | Review works with the keyboard, has proper labels and explains itself in plain language. Target WCAG 2.2 AA. |
| NFR-10 | P1 | Timing and error counts that help with bug reports and contain no financial data. |
| NFR-11 | P1 | Regional date and number formats, and translated labels. |

NFR-09 (multi-user isolation) and NFR-12 (hosted service) are withdrawn with FR-022. They stay withdrawn; a hosted mode would get new numbers.

## 7. How a month looks

```mermaid
flowchart LR
    A[Download files<br/>from the banks] --> B[Open them<br/>in the program]
    B --> C[Review the<br/>uncertain ones]
    C --> D[Save one<br/>clean file]
    D --> E[Import in your<br/>budget program]
    C -. always choices .-> S[(Settings)]
    S -. used next month .-> B
```

Downloads may overlap. There is no need to pick exact dates.

## 8. Accepting the first release

1. Open an invented Simplii file and an invented USAA file with pending and malformed rows. Every row is accounted for.
2. Open a file with an unknown layout, map it once, and open the next file of that bank without mapping.
3. Choose "always" for a payee, close the program, open the next invented statement: its transactions are ready, with the reason shown.
4. A rule for small purchases wins over an "always" choice for the same payee; exactly at the limit it does not apply.
5. Export QIF for two accounts with a transfer between them, import it in MMEX: one linked transfer, right balances, no new accounts by mistake.
6. Open an overlapping download, export and import again: only the new transactions are added.
7. A refund lowers its original category. Cash and card payments are neither income nor spending. A payment from a friend asks what it was for.
8. Learn from an invented export of a budget program; renamed categories are used everywhere.
9. Search the computer's program folders after a session: no transaction data is found.
10. Disconnect the network: everything still works.
11. Export the same session for an invented second program that exists only as a profile: correct file, no code change.

## 9. Quality of the results

Measure automatic results and suggestions separately. Proposed target: at least 95% of automatically chosen categories are right, with the share of automatic rows reported next to it. In a small test on real history, 156 of 264 rows (59%) were automatic and 96% of those were right ([MMEX Integration](Transaction_Classification_MMEX_Integration.md) §6). That test used a script, not this program, and a single household.

Public tests use invented data only. Real data may be used for a private test on the owner's computer; publish totals only.

## 10. Risks

| Risk | Handling |
|---|---|
| A bank changes the text of a transaction between downloads, so its number changes and it is added twice | Skip pending rows; use only the bank's original text; two real downloads of each bank were compared and matched (OD-31) |
| The user forgets the duplicate setting at the import | Show the import steps after every export; recommend a backup first |
| Two different transactions get the same number, so a real one is skipped | 80-bit numbers and a counter for identical rows; the program refuses to export if two rows share a number |
| A crash loses an unfinished review | Accepted. "Always" choices are saved at once, so a second pass is shorter |
| A merchant sells many kinds of things | Suggest, do not decide; amount rules help |
| Real data in a public repository | Invented examples only, `.gitignore`, secret scan, review before publishing |
| The program becomes usable with MMEX only | Target profiles from the start, an invented second program in the tests (TGT-01, TGT-02) |
| Too much design before code | Build the shortest useful path first (Roadmap M1–M5) |

## 11. Related projects

- Firefly III Data Importer: <https://github.com/firefly-iii/data-importer>
- Actual Budget CSV Categorizer: <https://github.com/Koushik0901/Actual-Budget-CSV-Categorizer>
- Money Manager Ex manual: <https://moneymanagerex.org/moneymanagerex/en_US/index.html>

These show that others have the same need. They are not a complete comparison.
