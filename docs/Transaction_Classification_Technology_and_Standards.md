# Transaction Classification — Technology and Engineering Standards

**Draft v0.9.2 | 2026-12-16 | SQLite is an owner decision; all Python packages were found for Python 3.14 on Windows, macOS and Linux**

## 1. Principles

- Works offline on one ordinary computer, for free.
- The simplest thing that does the job. New technology needs a need.
- Clear rules first; learning later; AI only if it measurably helps.
- Exact money, no silent changes, no stored transactions.
- Anyone can build it, test it and read why it is the way it is.

MUST, SHOULD and MAY have their usual meaning. P0, P1 and P2 follow the [Requirements](Transaction_Classification_Requirements.md).

## 2. Stack

| Area | Choice | Phase | Why |
|---|---|---|---|
| Program | Python 3.14, uv with a lock file | P0 | Exact decimals and CSV in the standard library; strong for later data work |
| API | FastAPI, Pydantic v2, Uvicorn | P0 | Checked input and a generated contract |
| Settings storage | SQLite, SQLAlchemy 2, Alembic | P0 | No server; safe upgrades (ADR-016) |
| Settings folder | platformdirs | P0 | The right folder on each system |
| Page | React, strict TypeScript 6, Vite; Node.js 26 to build it | P0 | Typed and widely known. TypeScript 7 follows when typescript-eslint supports it |
| Page data and forms | TanStack Query, React Hook Form | P0 | Less code for lists and the review form |
| Components and styling | shadcn/ui on Base UI, Tailwind CSS 4, TanStack Table, Lucide icons. | P0 | Accessible parts whose code lives in this repository; colors are plain CSS variables (OD-36) |
| Fonts | IBM Plex Sans and IBM Plex Mono, included in the program | P0 | Even-width numbers; works offline |
| File reading | Python `csv` and `decimal` | P0 | No table library needed |
| Tests | pytest, pytest-xdist, Hypothesis, HTTPX2, Vitest, Testing Library, Playwright, axe-core | P0 | From single functions to the whole month |
| Quality | Ruff, mypy, ESLint, Prettier | P0 | Same style everywhere |
| Contract | OpenAPI 3.1, openapi-typescript, the rules of Redocly (`redocly.yaml`) | P0 | Page and program cannot drift apart, and the contract follows the standard |
| CI | GitHub Actions, Gitleaks, pip-audit, npm audit, Dependabot | P0 | Every change is checked |
| Similar spelling | RapidFuzz, to be compared | P1 | In memory, no database extension |
| Conventional classifier | scikit-learn | P2 | A fair comparison for AI |
| Local model | Ollama | P2 | No cloud |

Removed in v0.8: PostgreSQL, psycopg, pg_trgm, pgvector, Docker, Testcontainers, Argon2, OpenTelemetry, the job worker.

**Checked on 2026-12-16:** for every Python package above that is used in P0, and for RapidFuzz, a ready-made version for Python 3.14 exists on Windows, macOS and Linux. They can be installed together, and a small test shows that FastAPI, Pydantic and SQLAlchemy work together. `google-re2` was planned for M6 and is not needed: rules have no text patterns (OD-09). Exact versions are in the lock files.

## 3. Structure

```text
backend/
  pyproject.toml  uv.lock
  src/transaction_classification/
    core/          money, numbers, text, payees, engine, pairing
    application/   session, settings, learning, export
    adapters/      csv_reader, csv_writer, qif_writer, settings file, migrations
    api/           routes, schemas, access control
    main.py        start, port, browser, shutdown
  tests/
frontend/
  package.json  package-lock.json  src/  tests/
packs/
  import-profiles/   history-layouts/   target-profiles/   starter-categories/
  brands/
contracts/openapi.json
scripts/check.py     all checks with one command
scripts/make_brand_list.py   makes the list of known brands, by hand
fixtures/synthetic/  invented files and expected results
docs/
```

`core` MUST NOT import from the other packages or from FastAPI, SQLAlchemy or Pydantic. A test enforces this. Another test makes sure that no budget program or bank is named in `core`, `application` or `adapters`; those names belong in `packs`.

## 4. Money, dates and text

| Topic | Rule |
|---|---|
| Amounts | `Decimal` in the program, text in JSON and SQLite. Never a floating-point number |
| Sign | Money out is negative, money in is positive |
| Precision | More decimals than the currency allows is an error, never rounded |
| Currency | ISO 4217 code beside every amount; taken from the account; no conversion |
| Dates | ISO 8601 dates without a time zone; the format is set per profile, never guessed |
| Text | The original is kept; cleanup uses a copy with Unicode NFKC |
| Identifiers | UUIDs, except transaction numbers (Export Design §3) |
| CSV | RFC 4180 as a base; bank differences are profile settings |

## 5. API rules

REST style, RFC 9110 status codes, RFC 9457 errors, OpenAPI 3.1 ([API Specification](Transaction_Classification_API_Specification.md)). The contract is generated, committed and compared in CI. No GraphQL, gRPC or WebSockets.

## 6. Twelve-Factor, where it applies

The [Twelve-Factor App](https://12factor.net/) method is written for services. For a program on one computer, these parts are used: one repository, declared and locked dependencies, separate build and run, logs as a stream, the same code in test and use, and quick, clean shutdown. Two points are different on purpose: the working session is state inside the process, and settings are a file, not environment variables.

## 7. Code

- PEP 8 through Ruff; type hints everywhere; mypy strict for `core` and `application`.
- TypeScript strict; no `any` except at documented edges.
- Small functions and names from the domain: payee, changeover date, "always" choice.
- No layer or interface for a case that does not exist yet.
- Comments explain why. Public functions say what they promise.
- Code written with AI help follows the same review and tests.

## 8. Tests

See [Testing Strategy](Transaction_Classification_Testing_Strategy.md). Proposed minimum: 80% line coverage for the program, 95% for `core`. Coverage does not replace the named scenarios.

## 9. Accessibility and appearance

WCAG 2.2 AA is the target. The review must work without a mouse, show the focus, and announce changes. Color is never the only signal.

### 9.1 Color themes

The user picks one of three themes (FR-045): **Harbor** (blue, the default), **Evergreen** (green) or **Plum** (purple). Separately, they pick light, dark or "same as the computer", which is the default.

| Use | Harbor light | Harbor dark | Evergreen light | Evergreen dark | Plum light | Plum dark |
|---|---|---|---|---|---|---|
| Page background | `#F5F8FA` | `#0E161C` | `#F5F8F5` | `#0F1612` | `#F9F7F9` | `#161117` |
| Table, cards | `#FFFFFF` | `#16212A` | `#FFFFFF` | `#17211B` | `#FFFFFF` | `#201922` |
| Text | `#14212B` | `#E6EDF2` | `#17231C` | `#E5EDE7` | `#241A27` | `#EEE6F0` |
| Secondary text | `#536270` | `#9FB0BD` | `#54645A` | `#9FB1A5` | `#665A6A` | `#B1A3B5` |
| Dividing lines | `#D7DFE6` | `#2B3A46` | `#D6E0D9` | `#2B3A31` | `#E2DAE4` | `#3A2E3E` |
| Borders of fields and buttons | `#7C8B98` | `#6F8291` | `#7B8C81` | `#70857A` | `#8D7F91` | `#85768A` |
| Main button, links, focus | `#0B5A82` | `#74BDE4` | `#1F6B45` | `#78CB9E` | `#74356F` | `#DBA0D5` |
| Text on the main button | `#FFFFFF` | `#08202E` | `#FFFFFF` | `#0B2417` | `#FFFFFF` | `#2F0F2C` |
| Selected row, hints | `#E1EFF7` | `#17394D` | `#E1F1E7` | `#1B3D2B` | `#F4E6F2` | `#472845` |

Status colors are the same in every theme, so that a status always looks the same:

| Status | Light: text, background | Dark: text, background | Always with |
|---|---|---|---|
| Ready, money in | `#1B6A3B`, `#E2F3E7` | `#86D6A3`, `#17382A` | Check mark and the word; money in has a plus sign |
| Needs review | `#7A4B00`, `#FCEFD0` | `#F2C465`, `#40300F` | Exclamation mark and the word |
| Cannot be read | `#A3261B`, `#FBE6E3` | `#F4A297`, `#4A201C` | Cross and the word |

Rules:

- Components use the names of these colors, never a color value. All values are in one file, `frontend/src/theme.css`; once it exists, that file counts and not this table.
- A theme changes colors only, never layout, wording or behavior.
- The program puts the chosen theme into the page before sending it, so the page does not flash in another theme at the start.
- A choice takes effect at once and is saved right away. If saving fails, the page shows the saved colors again and says why. Another open tab follows when the user returns to it.
- A new theme is a new set of values that passes UI-01. Users cannot enter their own colors; this would break the contrast that the tests guarantee.

The values above were checked by calculation on 2026-12-16: text reaches at least 5.2:1 on every background it is used on (4.5:1 is required), borders of fields and buttons at least 3.2:1 (3:1 is required).

### 9.2 Pages and menus

- Addresses look like `/#/settings`. The part after `#` never reaches the program, so it does not have to know the pages, and no extra package is needed.
- The page is up to 1200 px wide; paragraphs, forms and single fields up to 672 px. Both values are in `frontend/src/index.css` (M5-06).
- Two menus (M5-06): "Steps" (Start, Review, Export) says what each step still needs, and "Setup" has the pages for what is saved. The counts come only from `GET /session`. After every change, the page asks for it again (`frontend/src/lib/query-client.ts`), because a changed setting can also concern open rows.
- Two kinds of bars stay visible: the one of the page Review at the top, and the Save bar of long forms at the bottom. `frontend/src/lib/keep-visible.ts` keeps their space free, so that they never cover what has the keyboard focus (M5-06).
- Files are only taken by the page Start. Everywhere else, `frontend/src/lib/file-drop.ts` keeps the browser from leaving the program to show a dropped file (M5-06).
- Tooltips come from one component, `frontend/src/components/ui/tooltip.tsx`. They only add to what a button says; what the user needs before a click is on the page (M5-06).
- After a change of page, the heading of the new page gets the focus, and the title of the tab names the page.
- The page asks the program even if the computer has no internet connection, and it does not repeat a request by itself.

## 10. Git, CI and releases

- Short branches and pull requests into `main`; Conventional Commits (`feat:`, `fix:`, `docs:`).
- Checks on every pull request: format, lint, types, tests, contract (also with the Redocly rules), build, secret scan, dependency scan. `uv run scripts/check.py` runs the same checks locally, except for the two scans. `--fix` also renews the contract and the page's types (`frontend/src/lib/contract.ts`); both are generated and never edited by hand.
- Actions are pinned to an exact commit. Dependabot proposes updates once a month, for versions that are at least seven days old. The same wait counts for packages that are added by hand, because bad releases are usually found within days (owner decision, 2026-12-24).
- Semantic versions, starting with 0.1.0. The version of the documents is separate.
- A release contains the program with the built page, checksums, a component list and notes.
- **Installing:** the first releases use `uv tool install`, which brings its own Python. A single Windows `.exe` is evaluated in M7, including how Windows reacts to an unsigned program.

## 11. Definition of done

Linked to an issue; tested, including the failure cases; documented; contract and types updated; no real data in code, tests or logs; CI is green. Exceptions need a reason and a date.

## 12. References

- Python support dates: <https://devguide.python.org/versions/>
- OpenAPI 3.1: <https://spec.openapis.org/oas/v3.1.2.html>, HTTP: <https://www.rfc-editor.org/rfc/rfc9110>, errors: <https://www.rfc-editor.org/rfc/rfc9457>, CSV: <https://www.rfc-editor.org/rfc/rfc4180>
- SQLite: <https://www.sqlite.org/stricttables.html>, <https://www.sqlite.org/foreignkeys.html>
- OWASP ASVS: <https://owasp.org/projects/ASVS/>
- WCAG 2.2: <https://www.w3.org/TR/WCAG22/>
- Semantic Versioning: <https://semver.org/>, Conventional Commits: <https://www.conventionalcommits.org/>
