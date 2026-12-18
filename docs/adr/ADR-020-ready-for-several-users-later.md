# ADR-020: Ready for several users later

- **Status:** Accepted by the owner, 2026-12-18. Hosting itself is not decided (OD-39)
- **Date:** 2026-12-18
- **Changes:** parts of ADR-016 and ADR-018, see "What changed with this decision"
- **Open decisions:** OD-39 (whether to host at all)

## Context

The program is for one person on their own computer. There is no login and there are no users (ADR-018, OD-05). The owner wants to keep the option of a hosted mode, in which several people use one installation, without building it now.

The first settings tables are written in M1-02. Who a setting belongs to is part of almost every key and every query. This is cheap to decide before the first table exists, and expensive once payees, choices and rules are stored and used everywhere.

## Alternatives considered

- **Nothing now, add users when needed.** The simplest for today. Later, every table, unique rule, query and test changes at once, and one forgotten filter shows one person's payees to another.
- **One settings file per user.** Strong separation and no extra column. But a server would have to open and upgrade many files, and this does not lead to PostgreSQL.
- **Build login and hosting now.** Delays the first useful version for something that nobody has asked for yet.
- **A user for every setting, but only one local user.** Chosen.

## Decision

**Built now, with the settings file (M1-02):**

1. A table `users` with one entry, the local user. It is created together with the settings file. It has an ID and no name, address or password.
2. Every other settings table has a `user_id`. Unique rules apply per user, for example one account name per user.
3. A link between two settings includes the `user_id`, so that the database refuses a payee of one user with a category of another.
4. The code reads and writes settings only through an object that belongs to one user. There is no way to ask for settings without saying whose. A test checks this with two users.

**The local program stays as it is:** no login, one SQLite file, `127.0.0.1` only, one program at a time. The user never notices the user ID. It is not part of transaction numbers, exported files or exported settings, so nothing changes for a budget program.

**Not built:** login, PostgreSQL, hosting, roles, shared settings, or a page to manage users.

## What a hosted mode would need

None of this follows from the decision above. Each part needs its own design, and OD-39 decides whether it starts.

| Part | Why | What makes it hard |
|---|---|---|
| Login through an identity provider (OpenID Connect) | The start key proves only that someone uses the same computer | No passwords of our own. Sign-out, lost access and deleted accounts need rules |
| PostgreSQL | Many people write at the same time, and several processes use the same data | Tests must run on both databases. SQLite stays for the local program. A second lock against mistakes, such as row-level security, is worth checking |
| HTTPS | Bank rows would cross the internet | Certificates, `Secure` cookies, and new rules for Host and Origin. The listening address is fixed today on purpose |
| Privacy duties | Payees, names and bank rows of other people would be processed by whoever runs the server | Which laws apply (for example PIPEDA in Canada, the GDPR in the EU) needs legal advice. At least: a privacy notice, export and deletion of all data, a plan for a data leak, the location of the data, and contracts with the hosting company |
| Sessions across several processes | Open bank files live in the memory of one process | See below |
| Operation | Someone has to run it | Updates, backups, limits against abuse, monitoring without private content, and cost |

**Sessions and "clean, do not store".** With several processes, a user's next request can reach a process that does not have the open files. Keeping the files in a shared store would break ADR-015, even for a short time. The way that fits is to send each user to the same process every time. The price: a restart of that process ends the open reviews on it.

**The promise changes.** Today, no financial data leaves the computer (NFR-02). In a hosted mode it does, even if nothing is stored. The local program must remain available, and the page must say clearly which of the two someone is using.

## Public demo

A demo with invented data and no login is much smaller than a hosted mode and does not depend on it. It would show the program to people who do not want to install it.

- It opens only the invented files that come with it. **Opening other files is switched off in the program, not only hidden on the page.** Otherwise, sooner or later, someone uploads a real bank file.
- Every visitor gets a separate session in memory, which ends after a short time. No settings are kept.
- It needs HTTPS and limits for visitors and memory, but no accounts and no PostgreSQL.

It is still a public service and needs the owner's decision (OD-39).

## Consequences

Good: a hosted mode would not start with a risky change of every table and query. The separation is tested from the first table on. It also shows how to prepare for something without building it.

Accepted:

- Every table, key and test is a little larger, for a use that may never come. The local user gains nothing from it.
- This prepares the settings only. Login, sessions and operation would still be most of the work.
- The separation is as good as its tests. Before a hosted mode, it needs a security review of its own.

## What changed with this decision

These documents said the opposite. They were changed together with the first code (M1-02).

| Document | Said before | Says now |
|---|---|---|
| AGENTS.md, Scope | Not wanted: login, users or workspaces, a database server, cloud services | The same, except for one local user; hosting only after OD-39 |
| ADR-018, OD-05 | No accounts, roles or workspaces | Still no login; one local user without a name exists in the settings |
| Settings Storage §2, §3 | Tables without an owner | `users`, `user_id` in every table, keys per user |
| System Architecture §9 | No workspaces or isolation; one settings file per person | One settings file with one local user |
| Security §4, §11 | Login, other devices and hosting are not covered | Still not covered; points here |
| Requirements | User accounts and a hosted service are not in scope; FR-022, NFR-09 and NFR-12 are withdrawn | Not in scope before OD-39. The withdrawn numbers stay withdrawn; a hosted mode gets new ones |

## Verification

- Every settings table except `users` has a `user_id`, checked against the real schema.
- With two users in one file, each sees and changes only their own settings, and links between them are refused.
- Transaction numbers are the same whatever the user ID is.
