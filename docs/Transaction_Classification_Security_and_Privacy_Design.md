# Transaction Classification — Security and Privacy Design

**Draft v0.9.4 | 2026-12-17 | §4 approved by the owner (OD-32), the rest proposed; no audit or certification is claimed**

## 1. The main protection

**What is not stored cannot leak.** Transactions live in memory while a session is open and are gone afterwards. There is no account to steal, no server to attack and no archive to lose. What remains is protecting the open session, the settings file and the files the user saves.

## 2. What there is to protect

| Data | Where | Sensitivity | Protection |
|---|---|---|---|
| Open bank rows and decisions | Memory of the program and the open page | High | Reachable only from this computer with the session cookie; discarded at the end |
| Settings: payees, categories, rules, account names | One file in the user's data folder | Private; may name people and show habits | The computer account; optional disk encryption |
| Bank files and exported files | Wherever the user saves them | High | Outside the program's control; the page reminds the user to delete them |
| Start key and session cookie | Memory | Secret | Random, short-lived, never logged |
| Port and secret of the running program | One file in the program's private folder | Secret | Readable only by this user and administrators; worthless after the program stops |
| Logs | Terminal or a small local file | Low | No financial content by design |
| Repository, tests, issues | Public | Public | Invented data only |

**Limits, said plainly.** The operating system can move memory to its page file or into a crash report. Someone who controls the computer or the user's account can read everything. Deleting a file does not always erase it from the disk. Disk encryption is recommended for these cases.

Two limits of the start key and the cookie:

- Browsers share cookies between all ports of `127.0.0.1`. If the user opens a page of another local program in the same browser, that program receives the cookie too. The Origin check stops its page, but not the program itself.
- On some systems, other users can see the address with which a browser was started, and with it the start key. It works once and for one minute, so they would have to be faster than the browser.

## 3. Trust boundaries

```mermaid
flowchart LR
    X[Other websites] -. blocked .-> A
    O[Other computers] -. blocked .-> A
    L[Other users and programs<br/>on this computer] -. no key .-> A
    B[The page opened<br/>by the program] -->|cookie| A[Program<br/>127.0.0.1]
    F[Bank file<br/>untrusted content] --> A
    A --> S[(Settings file)]
    A --> E[Export file]
```

## 4. Access without a login

There is no password. One person uses the program on their own computer, and nothing remains to be read later. A web page on the same computer still needs protection, because any website the user visits can try to send requests to local addresses.

| Control | Stops |
|---|---|
| Listen on `127.0.0.1` only; refuse to start with any other address | Other computers |
| One-time start key: 256 random bits in the address that the program opens, valid once and for one minute, then replaced by a cookie and removed from the address | Other users and programs that guess the port |
| Cookie: `HttpOnly`, `SameSite=Strict`, host only, the port in its name, valid until the program stops | Scripts and cross-site requests |
| Host must be the exact local address and port | DNS rebinding |
| Origin must match, and every change needs the header `X-TC-Request` | Cross-site requests |
| No CORS permissions | Other sites reading answers |
| Content Security Policy that allows only the program's own files; no framing | Injected scripts, clickjacking |

The cookie cannot carry `Secure`, because the connection is plain HTTP inside the computer. If the page is opened without a valid cookie, it says to start the program again. The second start asks the running program for a new start key, using a secret from a file that only this user can read. The file holds the port and the secret, no financial data, and is deleted at the end. A request for a key with an Origin is refused, so no web page can make one.

**The private folder.** The program creates its folder in the user's application data so that only this user and administrators can read it. The folder must not take over the permissions of its parent: other programs can have given other users access there. The program corrects the permissions at every start, also for a folder that already exists. If that fails, it does not start.

A login, encryption of the settings file and access from other devices are not planned. Each would need a new decision record. The settings belong to a local user, but this is a preparation and not a protection ([ADR-020](adr/ADR-020-ready-for-several-users-later.md)).

## 5. Untrusted content

Everything in a bank file, a shared profile or a shared rule file is data, never an instruction.

| Risk | Control |
|---|---|
| Very large or broken file | 20 MiB and 50,000 rows at most; limits for columns and field length; clear errors |
| Text that looks like HTML | Shown as plain text; never inserted as markup |
| Text that starts a spreadsheet formula | Neutralized in every CSV file, without an exception for a budget program (owner, 2026-12-25). The export check names every name that this changes |
| Text that breaks a QIF entry | Line breaks and control characters are removed from every field |
| Text pattern that runs forever | No pattern support: rules compare plain texts only (OD-09) |
| SQL injection | Bound parameters only |
| File names | Shown as text, never used as a path |
| Shared bank layouts, target profiles and rules | Checked against a schema, previewed, cannot contain code |

### 5.1 Looking up a store

The button "Look up" (M4-05, done) is the only place where something from a bank row can reach the internet, and only through the user's browser (OD-33, owner decision, 2026-12-25).

- **Nothing is looked up automatically.** The program itself sends nothing to the internet. The browser opens the search only when the user asks for it.
- **The user sees the search words first,** in a field, and can change them. They start as the cleaned name. The program never adds the amount, date, account, bank or original text of the bank. Numbers with four or more digits, such as a reference or the end of a card number, and anything that looks like an amount are left out at the start; the user can type them (owner, 2026-12-30).
- **No button** for people, for payees that are asked about each time, or for rows whose layout suggests a person. Also none for cash and possible transfers, which are often people or own accounts, for a row that has a payee or the name of a saved one, and for several rows with different names (owner, 2026-12-30).
- **The search opens in a new tab without a referrer,** so the search engine does not learn where it came from, and its page cannot reach the program's page. It is a button and not a link, because a browser may contact the server of a link before a click.
- **The address of the search engine is in one place** in the code. It is DuckDuckGo, which says that it does not track searches (owner, 2026-12-30). Choosing another one can follow in P2.

The search engine still learns the search words and the internet address of the user, and the browser can keep the search in its history. The page says this about the words and the history before the search.

**Two known limits.** In both cases the user sees the words before anything is sent:

- If a layout does not recognize a payment to a person, the button is there too.
- If a layout cleans nothing from a text, the cleaned name is the text of the bank, without the numbers above.

## 6. Threats

| ID | Threat | Main control |
|---|---|---|
| T01 | A website sends requests to the program | §4: Host, Origin, cookie, change header |
| T02 | Another user or program on the computer reads the session | Start key and cookie |
| T03 | Another computer connects | Loopback only |
| T04 | Transactions end up on disk | Memory-only session, no temporary files, no table for them, tests SEC-04 and DB-01 |
| T05 | Transactions end up in logs, errors or bug reports | Allowed fields only; marker test SEC-05 |
| T06 | A crafted file harms the program, the page, the budget program or a spreadsheet | §5 |
| T07 | Wrong output changes someone's budget | Exact amounts, checks before export, totals shown; Testing Strategy §4 |
| T08 | Real data reaches the public repository | Invented data only, `.gitignore`, secret and marker scan in CI, review |
| T09 | A dependency or release is compromised | Lock files, scans, pinned CI actions, checksums for releases |
| T10 | An AI experiment sends data away or follows text in a bank row (P2) | Local only, no tools, checked output, off by default |
| T11 | Shared settings reveal private payees | Safe selection by default and a preview of every field |
| T12 | Looking up a store tells a search engine where someone shops | §5.1: only on request, one name at a time, shown before it is sent and can be changed; no referrer; not offered for people |

## 7. Settings file and copies

- Created with access for the current user only, in the private folder (§4).
- Not placed in a synchronized folder. The documentation explains the choice to the user.
- Copies made before an upgrade stay in the same folder; the last three are kept.
- **Deleting a payee really removes its name and texts from the settings file.** SQLite normally leaves deleted values readable in the free space of the file, so `secure_delete` is switched on for every connection. A test searches the bytes of the file.
- The copies made before upgrades can still contain a deleted name. The question before deleting says so and offers to delete those copies too, as a separate choice that is not selected at first. Deleting a payee alone never deletes them. The payee is deleted first; if that fails, the copies stay. While there are copies, the Payees page lists them in a section of its own, where they can be deleted after a question. Both questions say that there is no way back to the settings from before an upgrade afterwards. If another program is using a copy, the page names it, says to close that program, and offers to try again, also after a reload.
- What the program cannot promise: while it saves, SQLite keeps the old values in a journal file next to the settings and deletes it afterwards. Like any deleted file, it can stay on the disk until its place is used again. Backups that the user made are not touched either.
- "Delete all settings" removes the file and these copies after a clear question.

## 8. Development and releases

- Invented data only, also in issues, screenshots and AI coding tools. See [AGENTS.md](../AGENTS.md).
- CI: secret scan, dependency check, least permissions, actions pinned to a commit, no secrets for outside pull requests.
- Releases: built in CI from a tag, with checksums and a list of components (SBOM).
- [SECURITY.md](../SECURITY.md) explains how to report a problem privately.
- OWASP ASVS 5.0 is used as a checklist for the parts that apply. No certification is claimed.

## 9. AI experiments (P2)

Off unless the user installs a local model. The program sends only the cleaned payee text, amount, currency, type and allowed categories, to an address on the same computer. The answer must be one of the allowed categories or "don't know" and is only a suggestion. Nothing is kept for training without a separate decision.

## 10. Tests

| ID | Scenario | Expected |
|---|---|---|
| SEC-01 | Start the program and look at open ports | Only the loopback address is used; another address is refused |
| SEC-02 | Use the start key twice, late, or a wrong one | Refused; the key is never logged |
| SEC-03 | Requests from another website: simple form, script, changed Host | Refused; nothing changes |
| SEC-04 | Full session with marker texts, then search the data, temporary and log folders | No marker found, also after an error and after a forced stop |
| SEC-05 | Markers in text, amounts and file names; look at logs and errors | No marker in any log |
| SEC-06 | Oversized, malformed and wrongly encoded files | Clear refusal, no crash, limited memory |
| SEC-07 | HTML, formula and QIF control text in a row | Shown and exported safely; amounts unchanged |
| SEC-08 | Slow text patterns and invalid rules | Refused or finished within the limit. There are no text patterns (OD-09), so a text that looks like one is only text |
| SEC-09 | Network switched off and outgoing traffic watched | Everything works; no request leaves the computer |
| SEC-10 | Shared profile with unknown fields or code | Refused |
| SEC-11 | Export settings for sharing | No payee or account unless chosen |
| SEC-12 | Model answers with an unknown category or follows text in a row (P2) | Ignored; the row goes to review |
| SEC-13 | Look up a store with a name, city and amount in the row; try it on a payment to a person | The search words start as the cleaned store name only and can be changed; nothing is sent before the user starts the search; no referrer; no button for people, for payees that are asked about each time, or for rows whose layout suggests a person |
| SEC-14 | Read the file with the port and secret as another user; use an old secret after a restart | Refused |

**How SEC-01 and SEC-09 are tested.** The real program runs through two months with invented files. A watch inside its Python process writes down every opened port, every search for a computer and every started program, and refuses everything but `127.0.0.1`. **One command is allowed** (owner, 2026-12-31): `cmd.exe /c "ver"` from the Windows system folder. Python runs it to find out the Windows version if Windows does not answer in another way, for example on a busy computer. It only prints the version. The watch does not see network traffic of code outside Python. That, and the browser, are what the session with the network switched off is for ([checklist A4](First_Import_Checklists.md), done by the owner on 2026-12-26). It shows that nothing needs a network. Whether the page tries to use one shows in the network list of the browser's developer tools, in the same session with the network on: every address must start with `http://127.0.0.1` (step A6, optional). Requests of the browser itself and of its extensions are not covered.

SEC-01 to SEC-07 and SEC-09 must pass before the owner uses real bank files (Roadmap, end of M5).

## 11. Not covered

Shared use by several people, access over a network and a hosted service. The earlier design for these is in Git under v0.7.1. What a hosted mode would need is in [ADR-020](adr/ADR-020-ready-for-several-users-later.md); whether it is built is open (OD-39).
