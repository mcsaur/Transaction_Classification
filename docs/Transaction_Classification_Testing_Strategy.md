# Transaction Classification — Testing Strategy

**Draft v0.9.4 | 2026-12-31 | Written so far: CE-03, CE-05, CE-06, CE-07, CE-10 and TAX-05 (the calculation of rules and saving them; the review follows), TGT-01, TGT-03, TGT-05, TGT-02 and TGT-04 (also for the written files), FIN-23, FIN-25, SEC-07 (for the written files), API-07 (for the export check and the file), FIN-12, FIN-32, FIN-33, FIN-21, FIN-24 and FIN-34 (the rules, the decisions, the page and the export check), CE-26, CE-27 (with invented data; the replay with real files follows), FIN-22, API-01, API-03 (for the preferences, accounts, payees, categories, "always" choices and session, also after changed settings), API-04, CE-12, CE-14, DB-05, FIN-27, FIN-28, DB-02, DB-03 (for the first tables, layouts, target profiles, payees, categories and "always" choices), DB-04 and TAX-07 (for payees, bank categories and "always" choices; rules follow with their table), CE-23 (the rule follows in M6-01), CE-28, TAX-08, DB-07, DB-08, SEC-02, SEC-03, SEC-14 (by permissions, not with a second user), API-02 (for the first errors; bank rows follow in M2), API-06, API-08, SEC-01, SEC-13, SEC-09 (the program, with a watch inside Python; by hand with the network switched off on 2026-12-26), UI-01, UI-02 (for the review; the tests leave out contrast, because axe-core needs a real browser for it; UI-01 calculates it, and a check by hand in a real browser on 2026-12-23 found no problem), UI-03, UI-04, FIN-01 to 03, FIN-05, FIN-06, FIN-08, FIN-10, FIN-16 (the steps of the layout and the choices of the user), FIN-20, SEC-04 to SEC-06 (for opening files; review and export follow), API-05 (for the session), FIN-07, FIN-18, FIN-29, CE-01, CE-02 (finding the payee; the review follows in M4), CE-24, CE-25, FIN-30 (cleanup, payee, account name and order of rows; category follows in M4), FIN-31 (the numbers; the warning follows in M8), the generated overlap test (up to the numbers; the written files follow in M5), FIN-04 (dates, decimal characters and signs are never guessed; every date format that fits is offered, and the user chooses), FIN-17 (pending rows are skipped; exporting them once follows in M5) and the rules between the parts of the program**

## 1. What must never go wrong

1. A transaction is lost, doubled or changed on its way from the bank file to the output.
2. A number is different for the same bank row, or the same for two rows.
3. Transaction data remains on the computer after a session, or leaves it.
4. Something automatic overrides the user.

These four come before everything else. A failure in one of them stops a release.

## 2. Levels and tools

| Level | Tools | Covers |
|---|---|---|
| Core | pytest, Hypothesis | Money, dates, cleanup, payees, rules, pairing, numbers |
| Settings | pytest with real SQLite files | Constraints, upgrades, export and import |
| API | HTTPX | Session, decisions, errors, access control |
| Contract | OpenAPI comparison, generated types | Page and program agree |
| Page | Vitest, Testing Library, axe-core | Mapping, review, rule editor, messages |
| Whole month | Playwright | Open, review, export, restart, next month |
| Budget programs | Written steps, by hand, on a copy of the data | Real imports of the tested version |
| Speed | A script with 10,000 invented rows | NFR-07 |

Core tests run without files, network or database. Clock, random values and folders are passed in, so that results repeat.

**If a page test gives up waiting** (owner, 2026-12-31), here or in GitHub Actions: write down which test it was, and find the cause before a waiting time is raised. Check whether it waits for something that should be faster. If it is only the load, run fewer tests at the same time. There are no automatic retries, because they would hide the problem.

**Found on 2026-12-31:** several page tests gave up on the owner's laptop, most of them the first in their file, for example in `accounts`, `budget` and `review-next`. The page was not slow. In the run that was measured, the processor had dropped to about a third of its speed, and seven tests ran at a time. Four or fewer passed every time, and seven were hardly faster. `look-up` also had a cause of its own: a whole accessibility check had to finish within one second. Therefore at most four page tests and at most four Python tests run at a time, and never both together.

## 3. Test data

**Everything in the repository is invented.** Not copied, not shortened, not "anonymized" from real files. Well-known store names may appear in invented rows.

| Set | Contents |
|---|---|
| `simplii_style` | Separate out and in columns, spaces in header names, names cut at 15 characters, exchange-rate text, broken rows, accents |
| `usaa_style` | Signed amounts, two descriptions, bank categories, both fixed-width texts, pay, a mobile deposit, a payment service, pending rows; a second file in which they have posted with another text, amount and date |
| `usaa_second_account` | Same layout with the other side of the transfers |
| `unknown_layout` | Other columns and order for the mapping screen |
| `three_months` | Overlapping downloads with repeated payees, salary, card payments, friends and refunds |
| `same_day` | Identical purchases, and a download that ends between them |
| `rule_cases` | Gas station and drugstore amounts at and around the limits |
| `budget_history` | An invented export of a budget program that matches part of the bank files (`fixtures/synthetic/history-files`) |
| `first-import` | Three invented accounts in two currencies and two overlapping months, with the counts and balances after each import (`fixtures/synthetic/first-import`) |
| `second_target` | A target profile for an invented program that differs from MMEX in every option |
| `hostile` | HTML, formulas, QIF control lines, strange encodings, slow patterns |
| `ten_thousand` | Generated with a fixed seed |

Expected results are written by hand and stored separately. The program must not produce its own expected values. A changed expected file is reviewed like code.

Real files may be used only by the owner on their own computer, outside the project folder. Only totals may be published.

## 4. Money and files

| ID | Scenario | Result |
|---|---|---|
| FIN-01 | Two-column and signed files | Money out negative, money in positive |
| FIN-02 | Amounts at the limits, too many decimals, not a number | Exact or refused, never rounded |
| FIN-03 | CAD and USD accounts | Never converted or added together |
| FIN-04 | Ambiguous dates or decimal characters | Ask; never guess silently |
| FIN-05 | Broken, empty and quoted rows | Every row is listed with a reason; counts add up |
| FIN-06 | Same file opened twice; two overlapping files of one account | Each transaction once |
| FIN-07 | Identical purchases on one day, and a download that ends between them | Both kept; the later download adds only the second |
| FIN-08 | Same file opened for two accounts | Warning |
| FIN-10 | Transfer, card payment, refund, fee | Right type; none becomes spending or income by mistake |
| FIN-12 | Missing category, unknown currency | Blocks or warns before the export |
| FIN-16 | Order of type detection | As in Engine Design §4.1, shown on the row |
| FIN-17 | Pending rows, later posted | Skipped first, exported once later |
| FIN-18 | Bank changes its cleaned name or category | Same transaction number |
| FIN-20 | Known, unknown and changed headers | Right profile, or the mapping screen; a layout saved there recognizes the next file |
| FIN-21 | Cash withdrawn in USD with rebates, part of it deposited in CAD later | All under payee Cash, nothing counted as income or spending |
| FIN-22 | Learning from a budget export with equal and missing rows | Matched by count; the rest listed, or counted if only one side covers the day; nothing kept but approved settings |
| FIN-23 | MMEX CSV | One file per account, right columns, signs and quoting |
| FIN-24 | Transfers: same day, two equal ones, three days apart, other currency, one side missing | As in Export Design §4; no amount twice |
| FIN-25 | QIF with two accounts, a transfer, a slash in a category and line breaks in a text | Valid entries, one line per field, totals agree |
| FIN-27 | A friend repays a purchase, sends help and gets help back | Each is asked about; only the repayment lowers a spending category |
| FIN-28 | Refund from a known and from a general store | Suggest the original category, or ask; never income |
| FIN-29 | Number test values in Export Design §3, also with an accent written in both ways | Exactly these numbers |
| FIN-30 | Change cleanup, payee, category, account name or order of rows | Numbers stay the same |
| FIN-31 | Change the profile's text column or a date | Numbers change. The warning comes with editing a saved layout (M8) |
| FIN-32 | Changeover date and rows left out by hand | Not exported, but listed and counted |
| FIN-33 | Two rows with the same number (forced in the test) | Export stops and names them |
| FIN-34 | A transfer across the changeover date, and one whose other side was exported last time | Money-out date decides, compared with the changeover dates of both accounts; between the two dates, the program asks. The second is marked and suggested to be left out |
| FIN-35 | Edit the patterns or the fallback of a saved layout: exported rows move to or from `transfer_candidate`, also only by a new order; other types change | Warning before saving in the first case, because a linked transfer has another number; none in the second, where all numbers stay the same |

FIN-09, FIN-11, FIN-13, FIN-14, FIN-15, FIN-19 and FIN-26 were withdrawn with stored imports and exports.

**Generated tests (Hypothesis):** for any list of rows, the sum per account and currency is the same in the file, the session and the output. Splitting a list into two overlapping downloads, of which the first ends at any point and the later one starts with a whole day (Export Design §3), and exporting both gives exactly the original transactions after skipping known numbers.

## 5. Classification

CE-01 to CE-28 in [Engine Design](Transaction_Classification_Engine_Design.md) §14 and TAX tests in [Categories and Standards](Transaction_Classification_Standards_and_Taxonomy_Design.md) §9. Limits used in these tests:

| Input | Expected with the example rules |
|---|---|
| Gas station, CAD -8.75 and -14.99 | Suggest Food:Snacks |
| Gas station, CAD -15.00 and -15.01 | Rule does not apply |
| Gas station, USD -8.75; refund CAD 8.75 | Rule does not apply |
| Mobil with "always" Automobile:Gas, CAD -60.00 | Ready as Automobile:Gas |
| Same, CAD -8.75 | Suggest Food:Snacks; the rule wins |
| Drugstore rules at CAD 50: -49.99, -50.00, -50.01 | Snacks, beauty, beauty |
| Two rules of equal rank that disagree | Review, both shown |

## 6. Settings, API and security

DB-01 to DB-08 in [Settings Storage](Transaction_Classification_Database_Design.md) §6, API-01 to API-08 in [API](Transaction_Classification_API_Specification.md) §7, SEC-01 to SEC-14 in [Security](Transaction_Classification_Security_and_Privacy_Design.md) §10, TGT-01 to TGT-07 in [Export Design](Transaction_Classification_Export_Design.md) §10.

**The marker test** (SEC-04, SEC-05, DB-01) is the most important one for privacy. Invented files contain unique marker words and amounts. After a full session, an error and a forced stop, the test searches the settings file, temporary folders, logs and console output. Finding one marker fails the build.

## 7. A whole month in the browser

```mermaid
flowchart LR
    A[Start] --> B[Open two files]
    B --> C[Review, choose always,<br/>add a rule]
    C --> D[Export QIF]
    D --> E[Close the program]
    E --> F[Start, open the<br/>overlapping next files]
    F --> G[Fewer rows to review]
    G --> H[Export: old numbers equal,<br/>new rows new]
```

Also: unknown layout, broken file, conflict between rules, undo, friends, refund, waiting transfer, learning from an existing budget, two tabs, closing and reopening the browser, finishing a session. Everything once with the keyboard only.

### Appearance

| ID | Check |
|---|---|
| UI-01 | In every theme, light and dark, each pair of text and background reaches 4.5:1, also the color of "needs review" on the page, on cards and under the mouse, and borders of fields and buttons reach 3:1. Calculated from the theme file |
| UI-02 | axe-core finds no problem on Start (without and with files), Review and Export. The page tests check everything but colors; in a browser, by hand, also the colors in all six combinations |
| UI-03 | No component contains a color value; only the theme file does |
| UI-04 | The chosen theme survives a restart, and an unknown saved value falls back to Harbor |
| UI-05 | No page scrolls sideways in a window of 320 px, which is the same as 400% zoom. By hand in a browser, with open files, because the page tests have no layout. A table that is too wide scrolls by itself, also with the keyboard, and screen readers say its name and that it can be scrolled (page test). Its focus ring has the main color, whose contrast UI-01 checks |
| UI-06 | On the page Review, what has the keyboard focus is never behind the bar, also after the bar grew, and the bar is not frozen in a window under 1024 px width or 600 px height. The page tests use given sizes; the real sizes are checked by hand in a browser, with Tab in both directions |
| UI-07 | Each tooltip opens with the mouse and with the keyboard, also on a greyed-out button, and closes with Escape, which does nothing else. Screen readers get its text with the button, also while it is closed. The position, the colors and the rules for the page's content are checked by hand in a browser |

## 8. Budget programs by hand

For each supported program and version, starting with MMEX, on a copy of its data: accounts, dates, signs, payees, categories, notes, one linked transfer, second import adds only new entries, the other side of a transfer in a later file, accents and special characters. Record the version, the file, the expected and actual balances, and a screenshot without real data. Support is claimed only for versions with such a record. The steps for MMEX are in the [checklists](First_Import_Checklists.md).

## 9. Speed

Measure opening, classifying, one "always" choice and exporting with 100, 1,000 and 10,000 rows, and the memory used. Record the computer. The target in NFR-07 is a proposal; a miss leads to a decision, not to a changed number.

## 10. Which test covers what

| Requirements | Tests |
|---|---|
| FR-001–003 | FIN-01 to 05, FIN-20 |
| FR-004, FR-040 | FIN-06, 07, 18, 29 to 31, 33, 35; generated overlap test; Budget programs by hand |
| FR-005, FR-006 | FIN-02, 03, 10, 16, 28; CE-04 |
| FR-007, FR-008 | CE-01, 02, 24 |
| FR-009, FR-030 | DB-04, TAX-07, TAX-08 |
| FR-010–012 | CE-03, 05 to 07, 10 to 12; TAX-05; SEC-08 |
| FR-013, FR-014 | CE-12, CE-14; API-03, API-04; whole month |
| FR-015 | FIN-12, 23, 25; TGT-04, 05; API-07; Budget programs by hand |
| FR-018 (P0 part) | FIN-21, FIN-24 |
| FR-033 | CE-23, CE-28; DB-05; FIN-27 |
| FR-036, FR-037 | FIN-17; CE-25 |
| FR-038 | CE-26, CE-27; FIN-22 |
| FR-039 | SEC-04, SEC-05; DB-01 |
| FR-041 | FIN-32 |
| FR-042 | SEC-13 |
| FR-043 | TGT-01 to TGT-05 |
| FR-044 (P1) | TGT-06 |
| FR-045 | UI-01 to UI-04 |
| NFR-01–08 | SEC-01 to 11; DB-02, 06, 07; speed; axe-core and keyboard run |
| P1 and P2 | CE-17 to 20, 22; TAX-02 to 04, 09, 10, 12, 13; SEC-12 |

## 11. In CI

Every pull request runs everything except Budget programs by hand and the speed test. The whole-month test also runs on Windows. A release needs all of it, the record of the hand test and the speed result. A test that fails now and then is fixed or removed, not repeated until it passes.
