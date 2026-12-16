# Open decisions — v0.8

Updated 2026-12-16. Numbers are permanent. Coding starts when §1 is done, not when everything is.

## 1. Before coding

| ID | What is open | Who | Why it matters |
|---|---|---|---|
| OD-18 | Import two invented QIF files into a copy of the MMEX database and compare the balances | Owner, **under way** | The design relies on MMEX skipping known numbers and linking transfers |
| OD-31 | Download the same period twice from each bank, some days apart, and compare the posted rows. Report only whether the texts are identical | Owner | If a bank changes its texts, the transaction numbers change and MMEX would add those rows again |

## 2. Soon after

| ID | What is open | Needed at | Working answer |
|---|---|---|---|
| OD-29 | The category list | M3 | Proposed in [Categories and Standards](Transaction_Classification_Standards_and_Taxonomy_Design.md) §6; the owner is reviewing it |
| OD-08 | Undo, and what "confirmed" means | M4 | Confirmed rows never change by themselves; undo covers the open session |
| OD-09 | Order of rules and limits for conditions | M6 | Account before general, then priority; a tie goes to review |
| OD-23 | Type when nothing else matches | M2 | Simplii: money in is income, money out is spending (owner decision). USAA: money in stays unknown; owner to confirm |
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
| OD-17 | Second file format; QFX/OFX preferred | P1 |
| OD-21 | Starter list for other countries and languages | P1 |

## 5. Closed

| ID | Decision | By, when |
|---|---|---|
| OD-01 | One program with a separate core (ADR-001) | Owner, 2026-12-16 |
| OD-02, OD-14 | SQLite settings file; no PostgreSQL, no Docker (ADR-016) | Owner, 2026-12-16 |
| OD-03 | No background jobs (ADR-015) | Follows from no storage |
| OD-04, OD-05 | No login, no users or workspaces (ADR-018) | Owner, 2026-12-16 |
| OD-06 | MMEX skips duplicates by transaction number (ADR-017) | Owner, 2026-12-16, subject to §1 |
| OD-10 | REST with OpenAPI (ADR-007) | Owner, 2026-12-16 |
| OD-11 | Transactions are not stored (ADR-015) | Owner, 2026-12-16 |
| OD-12 | License: Apache-2.0 | Owner, 2026-12-16 |
| OD-25 | Cash moved between own accounts is a transfer, never income or spending | Owner, 2026-12-15 |
| OD-26 | Pending rows are skipped | Design, 2026-12-15 |
| OD-27 | QIF and CSV output in the first version | Owner, 2026-12-15 |
| OD-28 | Money between friends: ask each time; repayments return to the purchase category, the rest is `Transfer:Friends` | Owner, 2026-12-16 |
| OD-30 | Refunds return to the original category | Owner, 2026-12-16 |

## 6. Never traded away

Exact amounts, no lost or doubled rows, no stored transactions, no real data in public, and no claim that something works before it has been tested. MMEX compatibility is not claimed yet.
