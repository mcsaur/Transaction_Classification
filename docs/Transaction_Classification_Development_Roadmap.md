# Transaction Classification — Development Roadmap

**Draft v0.8 | 2026-12-16 | Issue numbers are new in v0.8; none has been created on GitHub yet**

## 1. The plan in one picture

```mermaid
flowchart LR
    M0[M0<br/>Check facts,<br/>set up] --> M1[M1<br/>Program that<br/>starts and saves settings]
    M1 --> M2[M2<br/>Open files]
    M2 --> M3[M3<br/>Payees and<br/>categories]
    M3 --> M4[M4<br/>Review and<br/>remember]
    M4 --> M5[M5<br/>Export to MMEX]
    M5 --> U([First useful version])
    U --> M6[M6<br/>Rules]
    M6 --> M7[M7<br/>First release]
    M7 -.-> L[M8+<br/>Later ideas]
```

M0 to M5 are the shortest way to something the owner can use every month. Milestones have an order, not dates. After M5, use it for a month or two and let that decide what comes next.

| Size | v0.7 | v0.8 |
|---|---|---|
| Issues for the first release (M0–M7) | 37 | 30 |

## 2. M0 — Check the facts and set up

| Issue | What | Done when |
|---|---|---|
| M0-01 | Repository with README, license, CONTRIBUTING, SECURITY and `.gitignore` for private files | Present; secret scan of the history is clean. **Mostly done** |
| M0-02 | MMEX test with two invented QIF files | Balances match and the second import adds only the new entries. **Passed;** balances still to be recorded |
| M0-03 | Compare two real downloads of the same period from each bank (OD-31) | The owner compares them locally and reports only whether the texts are identical. If not, the number scheme changes before any code |
| M0-04 | Tools: Python 3.14 and uv, Node LTS, lint, types, tests, secret scan and CI | A clean checkout passes on Windows and in CI; every dependency supports Python 3.14 |

Optional: see whether the banks offer QFX files with transaction IDs. It decides how soon M8 reads them.

## 3. M1 — A program that starts

| Issue | What | Done when |
|---|---|---|
| M1-01 | Start, free local port, open the browser with a start key, quit, one instance only | SEC-01 to 03; a closed tab keeps the session, quitting ends it |
| M1-02 | Settings file with first tables, upgrades and automatic copy | DB-02, 03, 07 |
| M1-03 | API skeleton, errors, contract and generated types | API-01, 02, 06 |
| M1-04 | Page skeleton with accounts, including reference key and changeover date | Keyboard use; accounts survive a restart |

## 4. M2 — Open files

| Issue | What | Done when |
|---|---|---|
| M2-01 | CSV reader and profiles for Simplii and USAA | FIN-01 to 05, 17, 20 |
| M2-02 | Working session in memory: open, close, list, finish | FIN-06; SEC-04 to 06 |
| M2-03 | Mapping screen | An unknown file can be mapped once and is recognized the next time |
| M2-04 | Type from patterns and fallback | CE-04, FIN-10, FIN-16 |
| M2-05 | Transaction numbers | FIN-07, 18, 29 to 31, 33 and the generated overlap test |

## 5. M3 — Payees and categories

| Issue | What | Done when |
|---|---|---|
| M3-01 | Text cleanup and identifying texts | CE-01, 02, 24 |
| M3-02 | Payees, including people, with possible categories | Managed on one page |
| M3-03 | Categories: starter list, edit, archive, merge | DB-04, TAX-07, TAX-08. The list is approved as a starting point (OD-29) |

## 6. M4 — Review and remember

| Issue | What | Done when |
|---|---|---|
| M4-01 | Review list with filters, reasons, confirm many, leave out, undo | CE-12, 14, 25; API-03, 04; usable with the keyboard only |
| M4-02 | "Always for this payee" | CE-23, DB-05: next month's rows are ready |
| M4-03 | People and refunds | FIN-27, FIN-28 |
| M4-04 | Learn from an MMEX export | CE-26, 27; FIN-22 |
| M4-05 | Look up a store: a button that opens a web search | SEC-13 |

## 7. M5 — Export to MMEX: first useful version

| Issue | What | Done when |
|---|---|---|
| M5-01 | Transfers between own accounts | FIN-21, FIN-24 |
| M5-02 | Export check and QIF | FIN-12, 25, 32; API-07 |
| M5-03 | CSV for MMEX and general CSV | FIN-23; SEC-07 |
| M5-04 | Import steps in the page, and a recorded MMEX test of the real output | Testing Strategy §8 |

**Before real bank files are used:** SEC-01 to 07 and SEC-09 pass, and the first import goes into a copy of the database.

## 8. M6 — Rules

| Issue | What | Done when |
|---|---|---|
| M6-01 | Rule conditions, checks and order | CE-03, 05 to 07, 10; SEC-08 |
| M6-02 | Rule editor with trial run and warning for gaps and overlaps | CE-11; drugstore example |

## 9. M7 — First release

| Issue | What | Done when |
|---|---|---|
| M7-01 | Installation for Windows, with notes for macOS and Linux | Someone else installs it from the instructions and runs the demo |
| M7-02 | Full test run, accessibility, speed and offline check | Testing Strategy §11; results published |
| M7-03 | User guide, demo files, screenshots, release notes | Uses invented data only |

## 10. Later

| Idea | Phase | Requirements |
|---|---|---|
| M8: read QFX/OFX; suggestions from an MMEX export; similar spelling; recurring payments; balance per person; offline list of known brands | P1 | FR-016 to 021, 042 |
| M9: share bank layouts and rule files; other budgeting programs; merchant codes; more languages | P1 | FR-021, 023, 029, 031; NFR-10, 11 |
| M10: compare a conventional classifier, embeddings and a small local model with the simple methods | P2 | FR-024 to 026 |
| M11: splits, command line, industry codes | P2 | FR-027, 028, 032 |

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
| FR-015, 018 (P0 part), 041 | M5 |
| NFR-01–03, 06, 08 | All, from the start |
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
| A bank does not repeat its texts exactly | M0-03 checks this first. Other ways exist: ignore the changing part in the profile, or a changeover date per download |
| MMEX behaves differently from its source code | M0-02 now, M5-04 with real output |
| Design without end | Coding starts when the items in [Open Decisions](Open_Decisions.md) are settled, not when everything is |
| One person, limited time | M5 is useful on its own |

## 14. Next

1. Owner: compare two downloads of the same period from each bank (M0-03).
2. Then M0-04, the tools.
