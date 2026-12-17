# Open decisions — v0.9.3

Updated 2026-12-17. Numbers are permanent. M0 and M1 can start now; §1 must be done before transaction numbers are coded.

## 1. Before transaction numbers are coded (M2-05)

| ID | What is open | Who | Why it matters |
|---|---|---|---|
| OD-31 | Download the same period twice from each bank, some days apart, and compare the posted rows. **USAA passed on 2026-12-17:** 98 of 98 rows identical. Simplii is open | Owner | If a bank changes its texts, the transaction numbers change and the budget program would add those rows again |

## 2. Soon after

| ID | What is open | Needed at | Working answer |
|---|---|---|---|
| OD-33 | Looking up an unknown store | M4 for the button, P1 for the rest | Proposed: a button opens a web search for the store name only. Later an offline list of known brands. Nothing is looked up automatically (Engine Design §8.3) |
| OD-08 | Undo, and what "confirmed" means | M4 | Confirmed rows never change by themselves; undo covers the open session |
| OD-09 | Order of rules and limits for conditions | M6 | Account before general, then priority; a tie goes to review |
| OD-23 | Type when nothing else matches | M2 | Simplii: money in is income, money out is spending (owner decision). USAA: money in stays unknown; owner to confirm. In six months of real rows the patterns covered all money in, so this is only a safety net |
| OD-37 | Checks deposited by phone | M2 | Proposed: ask each time. The bank calls them income, but they can also be a refund, a gift or a repayment |
| OD-38 | Purchases through PayPal and similar services | M3 | Proposed: ask each time, because the bank text does not name the store |
| OD-24 | Wording of "just this one" and "always for this payee" | M4 | As written |
| OD-07 | Amounts with too many decimals | M2 | Reported as an error, never rounded |
| OD-20 | Limits: 20 MiB per file, 50,000 rows per session | M2 | Proposed |
| OD-32 | Protection of the local page without a login | M1 | One-time start key, see ADR-018 |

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
| OD-17 | Which formats and which second budget program come first in M8 | P1. Working answer: OFX, then one free program by demand |
| OD-21 | Starter list for other countries and languages | P1 |

## 5. Closed

| ID | Decision | By, when |
|---|---|---|
| OD-01 | One program with a separate core (ADR-001) | Owner, 2026-12-16 |
| OD-02, OD-14 | SQLite settings file; no PostgreSQL, no Docker (ADR-016) | Owner, 2026-12-16 |
| OD-03 | No background jobs (ADR-015) | Follows from no storage |
| OD-04, OD-05 | No login, no users or workspaces (ADR-018) | Owner, 2026-12-16 |
| OD-34 | Not tied to one budget program; target profiles and an invented second program from the start (ADR-019) | Owner, 2026-12-16 |
| OD-35 | Three color themes to choose from, Harbor first ([Technology and Standards](Transaction_Classification_Technology_and_Standards.md) §9.1) | Owner, 2026-12-16 |
| OD-36 | shadcn/ui on Base UI with Tailwind CSS for the page. The component code is in this repository, so it can be read and changed, but the project also maintains it. The alternative was Mantine, a ready-made package | Owner, 2026-12-16 |
| OD-06 | The budget program skips duplicates by transaction number (ADR-017) | Owner, 2026-12-16, subject to §1 |
| OD-10 | REST with OpenAPI (ADR-007) | Owner, 2026-12-16 |
| OD-11 | Transactions are not stored (ADR-015) | Owner, 2026-12-16 |
| OD-12 | License: Apache-2.0 | Owner, 2026-12-16 |
| OD-18 | MMEX skips known transaction numbers: tested with two invented QIF files. The second import added only the 2 new entries, also with the other side of a transfer ([MMEX Integration](Transaction_Classification_MMEX_Integration.md) §7) | Test by the owner, 2026-12-16 |
| OD-25 | Cash moved between own accounts is a transfer, never income or spending | Owner, 2026-12-15 |
| OD-26 | Pending rows are skipped | Design, 2026-12-15 |
| OD-27 | QIF and CSV output in the first version | Owner, 2026-12-15 |
| OD-28 | Money between friends: ask each time; repayments return to the purchase category, the rest is `Transfer:Friends` | Owner, 2026-12-16 |
| OD-29 | The category list is accepted as a starting point. It can change when there is more data | Owner, 2026-12-16 |
| OD-30 | Refunds return to the original category | Owner, 2026-12-16 |

## 6. Final design review, 2026-12-16

**Result: ready for M0 and M1.** The design fits the goal, and nothing found requires another large change. OD-31 can change the number recipe, so it must be answered before M2-05, not before the first code.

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
