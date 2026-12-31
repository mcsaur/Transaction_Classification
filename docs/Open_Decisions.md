# Open decisions — v0.9.4

Updated 2026-12-31. Numbers are permanent. Nothing is open for M6.

## 1. Before transaction numbers were coded (M2-05, done)

Nothing is open. Both banks repeat their texts exactly (OD-31), and the owner approved on 2026-12-22 that accents are written as they are (Export Design §3).

## 2. Soon after

Nothing is open. OD-09 was decided on 2026-12-31 (§5).

## 3. Before the first release

| ID | What is open | Working answer |
|---|---|---|
| OD-13 | Target for automatic results | At least 95% right, always reported with the share of automatic rows |
| OD-19 | Speed target, test coverage, accessibility check | As in Technology and Standards §8 and §9, and NFR-07 |
| OD-22 | Name of the project and form of installation | Keep the working name; `uv tool install` first, `.exe` evaluated in M7 |

## 4. Later

| ID | What is open | Phase |
|---|---|---|
| OD-12 | Rules for shared files: source, license, review | P1 |
| OD-15, OD-16 | Merchant and bank codes, and which lists may be used | P1 |
| OD-17 | Which formats and which second budget program come first in M8 | P1. Working answer: OFX, then one free program by demand. Simplii offers OFX files for Quicken and Sage 50 (Import Profiles §4) |
| OD-21 | Starter list for other countries and languages | P1 |
| OD-39 | Whether to host the program for several people (M14), and whether to offer a public demo with invented data (M13). Two separate answers; what each needs is in [ADR-020](adr/ADR-020-ready-for-several-users-later.md) | P2. Working answer: neither before the first release. The demo can be decided first, because it needs no accounts |

## 5. Closed

| ID | Decision | By, when |
|---|---|---|
| OD-01 | One program with a separate core (ADR-001) | Owner, 2026-12-16 |
| OD-02, OD-14 | SQLite settings file; no PostgreSQL, no Docker (ADR-016) | Owner, 2026-12-16 |
| OD-03 | No background jobs (ADR-015) | Follows from no storage |
| OD-04, OD-05 | No login, no users or workspaces (ADR-018). Changed on 2026-12-18: one local user without a name exists in the settings, to be ready for several users later ([ADR-020](adr/ADR-020-ready-for-several-users-later.md)) | Owner, 2026-12-16 |
| OD-32 | Protection of the local page without a login: one-time start key, cookie, and checks of Host, Origin and change header, as in ADR-018 and [Security](Transaction_Classification_Security_and_Privacy_Design.md) §4 | Owner, 2026-12-17 |
| OD-34 | Not tied to one budget program; target profiles and an invented second program from the start (ADR-019) | Owner, 2026-12-16 |
| OD-35 | Three color themes to choose from, Harbor first ([Technology and Standards](Transaction_Classification_Technology_and_Standards.md) §9.1) | Owner, 2026-12-16 |
| OD-36 | shadcn/ui on Base UI with Tailwind CSS for the page. The component code is in this repository, so it can be read and changed, but the project also maintains it. The alternative was Mantine, a ready-made package | Owner, 2026-12-16 |
| OD-07 | Amounts with too many decimals make the row invalid; they are never rounded | Owner, 2026-12-19 |
| OD-20 | Limits: 20 MiB per file, 50,000 rows per session | Owner, 2026-12-19 |
| OD-31 | Both banks repeat the text of posted rows exactly: 98 of 98 USAA rows and 143 of 143 Simplii rows had the same number in a second download | Checked, 2026-12-17 |
| OD-37 | Checks deposited by phone: ask each time. Lately they repay expenses, but that can change | Owner, 2026-12-17 |
| OD-38 | Purchases through PayPal and similar services: ask each time, with a default that can be accepted or changed | Owner, 2026-12-17 |
| OD-06 | The budget program skips duplicates by transaction number (ADR-017) | Owner, 2026-12-16 |
| OD-10 | REST with OpenAPI (ADR-007) | Owner, 2026-12-16 |
| OD-11 | Transactions are not stored (ADR-015) | Owner, 2026-12-16 |
| OD-12 | License: Apache-2.0 | Owner, 2026-12-16 |
| OD-18 | MMEX skips known transaction numbers: tested with two invented QIF files. The second import added only the 2 new entries, also with the other side of a transfer ([MMEX Integration](Transaction_Classification_MMEX_Integration.md) §7) | Test by the owner, 2026-12-16 |
| OD-25 | Cash moved between own accounts is a transfer, never income or spending | Owner, 2026-12-15 |
| OD-26 | Pending rows are skipped | Design, 2026-12-15 |
| OD-27 | QIF and CSV output in the first version | Owner, 2026-12-15 |
| OD-08 | A confirmed row never changes by itself. The only exception is a merge of categories, which the user started. Undo covers the decisions of the open session ([ADR-006](adr/ADR-006-classification-precedence-acceptance-policies.md)) | Owner, 2026-12-23 |
| OD-24 | Wording: "Just this one", or "Just these" for several rows; "Always for this payee"; "Use as default" for a payee that is asked about each time (Engine Design §8.1) | Owner, 2026-12-23 |
| OD-28 | Money between friends: ask each time; repayments return to the purchase category, the rest is `Transfer:Friends` | Owner, 2026-12-16 |
| OD-29 | The category list is accepted as a starting point. It can change when there is more data | Owner, 2026-12-16 |
| OD-30 | Refunds return to the original category | Owner, 2026-12-16 |
| OD-23 | Type when no pattern fits: money out is spending for both banks. Money in is income for Simplii and stays unknown for USAA. In six months of real rows the patterns covered all USAA money in except checks deposited by phone, which are asked about anyway (OD-37) | Owner, 2026-12-21 |
| OD-33 | Looking up an unknown store: a button opens a web search with only the store name, and nothing is ever looked up automatically. The user sees the search words first and can change them. No button for people, for payees that are asked about each time, or for rows whose layout suggests a person. The search opens in a new tab without a referrer, and the program itself sends nothing to the internet (Engine Design §8.3, [Security](Transaction_Classification_Security_and_Privacy_Design.md) §5.1). An offline list of known brands stays planned for P1, and a choice of the search engine for P2 | Owner, 2026-12-25 |
| OD-40 | Undecided rows are never written. They are rows that need review, rows marked as unknown, and transfers that wait or are only proposed. The user decides them, or exports without them after seeing their number and total per account, and that the balance in the budget differs from the bank until they are exported. Otherwise a program that skips known numbers would never take the category later, and a waiting transfer could arrive twice. A row that the user wants in the budget anyway gets a category, for example one under Unallocated. FR-015 changed with it; before, the user could also have such rows written | Owner, 2026-12-25 |
| OD-09 | Rules (Engine Design §7, [ADR-006](adr/ADR-006-classification-precedence-acceptance-policies.md)). **Order:** a rule for one account first, then the priority; different categories at equal rank go to review. An automatic rule never makes a row ready for a payee that is asked about each time. The purchase that a refund pays back comes before a rule. An archived category stops at review. **Conditions, simpler than the first design:** one list of which all must be true, each with one or several values, instead of nested groups; "is", "starts with" and "contains", compared as for payees, instead of text patterns; an amount limit always has its currency | Owner, 2026-12-31 |

## 6. Final design review, 2026-12-16

**Result: ready for M0 and M1.** The design fits the goal, and nothing found requires another large change. OD-31 can change the number recipe, so it had to be answered before M2-05. It was, on 2026-12-17.

| Found | Fixed in |
|---|---|
| Too many parts knew only MMEX | Target profiles, Export Design, ADR-019 |
| After closing the whole browser there was no way back to an open review | System Architecture §7, SEC-14 |
| The CSV advice said "set the dates", but no date choice existed | FR-015, API §3.2 |
| Programs that do not recognize duplicates had no solution | Choice of dates in P0, FR-044 in P1 |
| Transfers at the changeover date, or exported last month, were unclear | Export Design §4 |
| Changing a file's mapping during the review could lose decisions silently | System Architecture §4 |
| Unreadable rows could be forgotten | Listed again before the export |
| Support for Python 3.14 was assumed | Checked for all Python packages |

Not checked: a working installation, the page tools, speed, and every budget program except MMEX.

## 7. Never traded away

Exact amounts, no lost or doubled rows, no stored transactions, no real data in public, and no claim that something works before it has been tested. MMEX compatibility is claimed only for a version with a recorded test of the real output.
