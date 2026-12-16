# ADR-015: Clean the data, do not store it

- **Status:** Accepted by the owner, 2026-12-16
- **Date:** 2026-12-16
- **Supersedes:** ADR-003, ADR-008 (with ADR-016), and the import and export history in earlier designs
- **Open decisions:** OD-11, closed

## Context

Until v0.7.1 the design stored every transaction: bank rows, decisions, imports, exports. That needed a database server, background jobs, reversal of imports, retention rules, backups and a login. MMEX already stores the transactions. The owner decided that this program should only clean the data.

## Alternatives considered

- **Keep storing.** Gives undo across months, export tracking and learning from the program's own history. Costs most of the planned work and creates a second place with sensitive data.
- **Store for a limited time,** for example 90 days. Less data, but nearly all of the same machinery.
- **Store nothing but settings.** Chosen.

## Decision

Transactions exist only in memory while a session is open. The program writes no bank row, decision or export to disk by itself. It saves only what the user teaches it: categories, payees and their texts, "always" choices, rules, bank layouts and accounts.

## Consequences

Good: far less to build and to protect; no sensitive archive; simple installation; a clear promise to users.

Accepted:

- An unfinished review is lost when the program closes. "Always" choices are saved at once.
- The program cannot know what was exported before. MMEX has to recognize duplicates (ADR-017).
- Learning from past choices needs an MMEX export that the user opens.
- Sharing one set of transactions between people is not possible.
- Memory can still reach the disk through the operating system's page file. This is documented.

## Verification

The marker test (Testing Strategy §6) finds no transaction data in any program folder after a session, an error or a forced stop.
