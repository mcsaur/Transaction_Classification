# Transaction Classification

[![Checks](https://github.com/mcsaur/Transaction_Classification/actions/workflows/checks.yml/badge.svg)](https://github.com/mcsaur/Transaction_Classification/actions/workflows/checks.yml)

**Turn raw bank files into clean, categorized transactions that are ready for your budgeting app.**

> **Status: in development, not released yet.** It opens bank files, recognizes payees, suggests categories, lets you review every row and writes a file for your budget program. Real bank files were imported into a copy of a Money Manager Ex 1.9.5 database (QIF). There is no installer yet. The text below describes the first release; the [table of milestones](#roadmap) shows what is done.

## Why this exists

Every bank exports transactions differently. One gives separate columns for money in and money out, another gives a single signed amount. Store names arrive like this:

```text
10/02/2026, POS MERCHANDISE EXAMPLE GROCER #0421,41.23,
```

I use [Money Manager Ex](https://www.moneymanagerex.org/) for my budget, so that is the first program it supports. It is built to work with others too: what a budget program expects is described in a small file, not in the code. Importing a bank file is easy. The work comes afterwards: fixing the payee names and choosing a category for each transaction, one by one, every month. Banks do offer categories, but they are often too general, and some banks give none at all.

This program takes over that manual step. It reads the raw files from different banks and writes one clean file with the missing information filled in:

| Date | Payee | Amount | Category |
|---|---|---|---|
| 2026-10-02 | Example Grocer | -41.23 | Food:Groceries |

**The goal: after importing the clean file, there is nothing left to fix by hand.**

It is not another budgeting app. It sits between your bank and the app you already use.

## How it works

```mermaid
flowchart LR
    A[Bank files<br/>CSV, any layout] --> B[Read and clean up]
    B --> C[Recognize the payee]
    C --> D[Choose a category]
    D --> E[You check only<br/>what is uncertain]
    E --> F[Clean file<br/>for your program]
    F --> G[Your budget program]
    E -. remembers your choices .-> C
```

1. **Open** the files from your banks. Known banks are recognized. For a new bank, you match the columns once on a mapping screen and save the result.
2. **Clean up** names, so that `EXAMPLE GROCER #0421` and `EXAMPLE GROCER 17 ANYTOWN` become one payee.
3. **Categorize** using your own rules and earlier choices. Every result shows its reason.
4. **Review** the uncertain ones. Say "just this one" or "always for this payee", and the program remembers.
5. **Save** one clean file and import it into your budget program.

Downloads may overlap. Every transaction gets a number computed from its own content, so the same bank row always has the same number. Programs that compare these numbers can skip what they already have.

## Planned for the first release

- CSV files from Simplii Financial (Canada) and USAA (US), and a mapping screen for other banks
- Payee cleanup and your own categories, with a starter list
- Remembered corrections, and rules such as "a small purchase at a gas station is probably a snack"
- A button to look up a store you do not recognize
- Learning from transactions you already categorized in your budget program
- Transfers, cash withdrawals and refunds handled correctly, so they do not distort income or spending
- Output for Money Manager Ex (QIF with linked transfers, or CSV), and a general CSV that you can adjust for other programs
- Canadian and US dollars, never mixed or converted silently

**Next after the first release:** OFX, QFX and QIF files, and a second budget program, such as HomeBank, GnuCash or Actual Budget.

**Later:** better suggestions, shared bank layouts, and optional AI that runs on your own computer. AI is added only if it measurably beats the simple methods.

## It does not keep your transactions

- Transactions are only in memory while you work. When you finish, they are gone.
- It saves what you taught it: categories, payees, rules and bank layouts, in one small file on your computer.
- It works offline. No bank login, account, cloud service or tracking. Only when you press "Look up" does a store name go to your browser's web search.
- No real financial data belongs in this repository. Examples and tests use invented transactions only.

## Project goals

1. **Solve my own problem.** I built the plan around my own monthly routine, and I will be its first user.
2. **Be useful to others.** The project is open source, so that anyone can use it, add their bank or improve it.
3. **Show how I work.** This is also a portfolio project. It shows how I take a real problem from requirements through design to tested software.

For readers interested in the third goal, good places to start:

| Topic | Where to look |
|---|---|
| Turning a need into requirements | [Requirements](docs/Transaction_Classification_Requirements.md) |
| Architecture and trade-offs | [System Architecture](docs/Transaction_Classification_System_Architecture.md), [decision records](docs/adr/README.md) |
| Simplifying a design | [Why it stores nothing](docs/adr/ADR-015-clean-do-not-store.md), [why SQLite instead of PostgreSQL](docs/adr/ADR-016-sqlite-settings-file.md) |
| Solving one problem in detail | [Transaction numbers](docs/Transaction_Classification_Export_Design.md#3-transaction-numbers) |
| API design | [API Specification](docs/Transaction_Classification_API_Specification.md) |
| Testing an idea before building it | [Test against real history](docs/Transaction_Classification_MMEX_Integration.md#6-test-against-a-real-history) |
| Security and privacy | [Security and Privacy Design](docs/Transaction_Classification_Security_and_Privacy_Design.md) |
| Planning | [Roadmap](docs/Transaction_Classification_Development_Roadmap.md) |

## Technology

Python 3.14, FastAPI and Pydantic for the program; SQLite for the settings; React, TypeScript, Tailwind CSS and shadcn/ui for the page; pytest, Vitest and GitHub Actions to test it. No Docker and no database server. The reasons are in [Technology and Standards](docs/Transaction_Classification_Technology_and_Standards.md).

## Getting started

There is no installer yet. To start the program from the source code and run the checks, follow [CONTRIBUTING](CONTRIBUTING.md). To read the design, open the [documentation index](docs/README.md), which lists every document and what it covers.

## Roadmap

| Milestone | Result | Status |
|---|---|---|
| M0 | Open questions answered, project set up | Done |
| M1 | Program starts and saves settings | Done |
| M2 | Open bank files | Done |
| M3 | Payees and categories | Done |
| M4 | Review and remembered corrections | In progress |
| M5 | Export: **first useful version** | Done |
| M6 | Rules based on amount, account and more | Planned |
| M7 | First public release | Planned |
| M8 | More formats and a second budget program | Planned |

Details are in the [Roadmap](docs/Transaction_Classification_Development_Roadmap.md), and changes are in the [Changelog](docs/CHANGELOG.md).

## Contributing

Questions and ideas are welcome as GitHub issues; [CONTRIBUTING](CONTRIBUTING.md) explains the setup. Please never post real bank statements or transactions, not even a single row or a screenshot. Invent an example instead.

## License

Copyright 2026 Mark Saur. Licensed under the [Apache License 2.0](LICENSE): you may use, change and share this work, including commercially, if you keep the license and copyright notices and say what you changed.

The list of known brands in `packs/brands/` is made from the [Name Suggestion Index](https://github.com/osmlab/name-suggestion-index) and has its own license, [BSD 3-Clause](packs/brands/LICENSE.name-suggestion-index.md). Brand names belong to their owners, who have nothing to do with this project.

## Author

Mark Saur ([@mcsaur](https://github.com/mcsaur)). The design documents and the code are written with the help of AI tools; the requirements and decisions are mine.

Money Manager Ex, Simplii Financial and USAA are not affiliated with this project.
