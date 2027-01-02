# Contributing

Questions and ideas are welcome as GitHub issues. **Never post real bank data**, not even a single row or a screenshot. Invent an example instead.

## What you need

| Tool | Version | Windows |
|---|---|---|
| [Git](https://git-scm.com) | Any current one | `winget install Git.Git` |
| [uv](https://docs.astral.sh/uv/) | Any current one; it also installs Python 3.14 | `winget install astral-sh.uv` |
| [Node.js](https://nodejs.org) | 26; 24.15 or newer also works | `winget install OpenJS.NodeJS.LTS` |

Open a new terminal after installing, so that it finds the programs.

## First time

```bash
git clone https://github.com/mcsaur/Transaction_Classification.git
cd Transaction_Classification/frontend
npm ci
cd ..
uv run scripts/check.py
```

The last line should end with "All checks passed".

## Every day

| What | Command | Folder |
|---|---|---|
| Run all checks, the same as on GitHub | `uv run scripts/check.py` | Main folder |
| Correct the format, renew the contract and the page's types, then run all checks | `uv run scripts/check.py --fix` | Main folder |
| Build the page, after each change to it | `npm run build` | `frontend` |
| Start the program; Ctrl+C stops it | `uv run --project backend transaction-classification` | Main folder |
| Try the program with invented files and settings of its own; `--new` begins again | `uv run --project backend scripts/try_program.py` | Main folder |
| See the page while working on it | `npm run dev` | `frontend` |
| Run only the Python tests | `uv run pytest -n 4 --dist loadfile` (four at a time) or `uv run pytest` | `backend` |
| Run only the page tests | `npm run test` | `frontend` |
| Renew the list of known brands, by hand before a release; needs the internet | `uv run --locked python ../scripts/make_brand_list.py` | `backend` |
| Add a ready-made page component | `npx shadcn@latest add dialog` | `frontend` |

After adding a component, read it and remove what is not needed. It is now part of this project.

## A change, step by step

1. Create a branch: `git switch -c feat/short-name`.
2. Make the change together with its tests. The [Roadmap](docs/Transaction_Classification_Development_Roadmap.md) names the tests of each issue.
3. If the design changes, change the document too and note it in the [changelog](docs/CHANGELOG.md).
4. Run all checks.
5. Look at the diff for real data and secrets.
6. Commit in the [Conventional Commits](https://www.conventionalcommits.org/) style, for example `feat: read dates in day-month order`, and open a pull request.

The rules for code are in [Technology and Standards](docs/Transaction_Classification_Technology_and_Standards.md) §7. The rules for coding agents are in [AGENTS.md](AGENTS.md).
