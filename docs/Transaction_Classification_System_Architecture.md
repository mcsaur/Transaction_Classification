# Transaction Classification — System Architecture

**Draft v0.9.2 | 2026-12-16 | Starting, coming back and stopping work (§7), the settings file with accounts and colors, the CSV reader, the bank layouts and opening files exist; the rest does not exist yet**

## 1. The shape

One program on the user's computer. It opens a page in the browser, holds the open bank files in memory, and keeps one small settings file.

```mermaid
flowchart LR
    U[User] --> W[Web page<br/>React]
    W <-->|same computer only| A[Program<br/>Python, FastAPI]
    A --> M[Working session<br/>in memory]
    A <--> S[(Settings file<br/>SQLite)]
    F[Bank files] -->|opened by the user| W
    W -->|saved by the user| Q[Clean file]
    Q --> X[Budget program]
```

There is no database server, container, login, background service or internet connection.

## 2. What drives the design

| Need | Consequence |
|---|---|
| Transactions are not stored (FR-039) | The session lives in memory; the settings file has no table for transactions |
| The budget program recognizes duplicates (FR-004, FR-040) | Transaction numbers must be the same in every download |
| Used once a month by one person | One process, one session, simple start and stop |
| More banks, formats and budget programs (FR-021, FR-043) | Reading, classifying and writing are separate parts; banks and programs are described in data files |
| The result must be explainable (FR-014) | Every choice carries its method and reason |
| Can be tested without a browser or files | The core has no knowledge of HTTP, SQLite or CSV |

## 3. Parts

```mermaid
flowchart TB
    subgraph Outside
      API[HTTP API]
      CSVR[CSV reader]
      WR[QIF and CSV writers]
      DB[SQLite settings]
    end
    subgraph Application
      SES[Session service]
      SET[Settings service]
      LEA[Learning service]
      EXP[Export service]
    end
    subgraph Core
      TX[Transactions, money, numbers]
      NORM[Text cleanup and payees]
      CLS[Type and category engine]
      PAIR[Transfer pairing]
    end
    API --> SES & SET & LEA & EXP
    SES --> CSVR
    SES --> TX & NORM & CLS & PAIR
    LEA --> NORM & CLS
    EXP --> WR
    SET --> DB
```

| Part | Responsibility | Must not |
|---|---|---|
| Core | Pure rules of the domain: exact money, text cleanup, payee matching, type, category, pairing, transaction numbers | Import FastAPI, SQLAlchemy or file handling |
| Session service | Open files, hold rows, apply decisions, undo, discard | Write rows to disk or to the log |
| Settings service | Categories, payees, choices, rules, profiles, accounts | Accept or keep a transaction |
| Learning service | Compare an export of a budget program with open bank files and propose settings | Save anything without approval |
| Export service | Check that the result is complete, pair transfers, apply the target profile, hand over to a writer | Change rows, or contain a rule for one budget program |
| Readers and writers | One per format, behind a small interface | Know a bank, a budget program or a category |

This is a modular monolith with ports and adapters (ADR-001). Interfaces exist only where a second implementation is expected: file reader, file writer, settings storage and classification step.

```python
class FileReader(Protocol):
    def read(self, content: bytes, options: ReadOptions) -> SourceFile: ...

class FileWriter(Protocol):
    def write(self, entries: Iterable[FileEntry], options: TargetOptions) -> bytes: ...
```

Two kinds of data files keep the code general: **bank layouts** say how to read a bank's file ([Import Profiles](Transaction_Classification_Import_Profiles.md)), **target profiles** say what a budget program expects (Export Design §2).

## 4. The working session

One running program has one session.

| Contents | Life |
|---|---|
| Opened files: name, account, profile, rows as read | Until the file is closed or the session ends |
| Transactions with cleaned text, payee, type, category, reason, state and number | Same |
| Decisions of this session and the undo list | Same |
| An opened export of a budget program, if any | Until learning is finished or the session ends |

A row is in one of these states:

```mermaid
stateDiagram-v2
    [*] --> Skipped: pending at the bank
    [*] --> Invalid: cannot be read
    [*] --> BeforeChangeover: older than the changeover date
    [*] --> Ready: rule or always choice
    [*] --> NeedsReview: suggestion, conflict or unknown
    NeedsReview --> Confirmed: user decides
    Ready --> Confirmed: user changes it
    Ready --> LeftOut
    Ready --> MarkedUnknown
    NeedsReview --> LeftOut
    Confirmed --> LeftOut
    LeftOut --> NeedsReview: put back
    NeedsReview --> MarkedUnknown: user does not know
    Confirmed --> MarkedUnknown
    MarkedUnknown --> Confirmed
    MarkedUnknown --> LeftOut
```

Ready and Confirmed rows are exported. When a setting changes, all rows except Confirmed, LeftOut and MarkedUnknown are classified again at once; with a few thousand rows this takes moments and needs no background job.

**Decisions** belong to the account and the transaction. They last while an open file contains the row. Undo takes back up to 100 steps; it never brings back a payee or category that was deleted.

**Changing the mapping of an open file** reads it again. Decisions stay with rows whose transaction number is unchanged; the page says how many could not be kept.

**Changes from two browser tabs.** The session has a revision number. A change based on an old revision is refused and the page reloads its data.

**Ending.** "Finish" discards the session. Closing the program does the same. After an export, the session stays open so that the user can check the import first.

**What memory-only does and does not mean.** The program never writes transactions to disk. The operating system may still move memory to its page file, and the browser holds the visible rows while the page is open. The page uses no browser storage, and answers are marked as not to be cached.

## 5. From file to file

1. The page sends the file's bytes to the program. They stay in memory; no temporary file is written.
2. The header is compared with the known profiles. Without exactly one match, the file stays open without a layout until the user gives it one on the mapping screen.
3. The user confirms the account. Neither Simplii nor USAA names it in the file.
4. Each row is read and checked. Pending rows are skipped. An amount with more decimals than its currency allows is invalid, never rounded.
5. Each transaction gets its number (Export Design §3). If two open files contain the same transaction, it is kept once.
6. Text is cleaned and the payee recognized.
7. Type, then category, with method and reason (Engine Design).
8. Transfers between own accounts are paired across the open files.
9. The user reviews. "Always" and rules are saved to the settings as they are made.
10. The user chooses the target and the dates. Checks: no undecided row, no repeated number, all transfers settled. The user can export without the undecided rows, but never write them (OD-40). Invalid rows do not block, but are listed again, because the user has to enter them by hand. Totals per account and everything the target cannot keep are shown.
11. The browser saves the file where the user chooses. The page shows the import steps of that program.

Open the files of all accounts together when possible. Transfers can then be paired by the program.

## 6. Classification

The order is fixed: the user's choice, rules, "always" choices, then suggestions (merchant hints, the bank's category). Only rules marked as automatic and "always" choices skip the review. [Engine Design](Transaction_Classification_Engine_Design.md) has the details.

Later steps plug in at the suggestion stage and are off unless installed: past choices from an export of the budget program (P1), similar spelling (P1), and AI experiments on the user's own computer (P2).

## 7. Starting and stopping

- The program listens on `127.0.0.1` with a free port, then opens the browser with a one-time start key. The key becomes a session cookie and cannot be used again ([Security](Transaction_Classification_Security_and_Privacy_Design.md) §4). The user never sees a login.
- **Coming back.** The cookie disappears when the whole browser is closed. Starting the program again finds the running one and opens the page again with a new start key. The open review is still there. To do this safely, the running program keeps a small file with its port and a random secret that only this user can read; it is deleted at the end.
- **Only one at a time.** The running program also holds a lock, which the system ends even after a crash. It decides whether the program is running, so a file left by a crash does no harm and two quick starts do not both run.
- Settings live in the user's own application data folder, not in the project folder and not in a synchronized folder.
- Stopping: a "Quit" button in the page, Ctrl+C in the program window, or closing that window. Closing only the browser tab keeps the session, so an accidental close loses nothing.

## 8. Logs and errors

Logs hold event names, counts, durations and error codes. They never hold text, amounts, payees, account names or file names. An unexpected error appears in the program's window only with its kind and its place in the code, because its text could contain a part of a bank row. Errors shown in the page may mention the row and column of the user's own file, because they stay on the computer.

## 9. What was removed in v0.8

| Earlier design | Now | Why |
|---|---|---|
| PostgreSQL, Docker Compose | One SQLite file, normal installation | Only settings are stored (ADR-016) |
| Login, sessions, password hashing | One-time start key | One user on one computer, no stored transactions (ADR-018) |
| Import batches, overlap check, reversal | Open and close files | The budget program skips duplicates (ADR-015, ADR-017) |
| Export history | Stable numbers | Same |
| Job table and worker | Direct calls | A month of rows is processed at once |
| Workspaces, members, tenant isolation | One local user without a name in the settings file | Ready for several users later, without building it ([ADR-020](adr/ADR-020-ready-for-several-users-later.md)) |

The earlier design is in Git under v0.7.1. If one of these is ever needed again, start from a new decision record.

## 10. Related documents

[Requirements](Transaction_Classification_Requirements.md), [Engine Design](Transaction_Classification_Engine_Design.md), [Settings Storage](Transaction_Classification_Database_Design.md), [API](Transaction_Classification_API_Specification.md), [Security](Transaction_Classification_Security_and_Privacy_Design.md), [decision records](adr/README.md).
