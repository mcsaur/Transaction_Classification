# ADR-017: Stable transaction numbers, duplicates skipped by MMEX

- **Status:** Accepted by the owner in principle, 2026-12-16. The MMEX import test (M0-02) passed the same day. The comparison of real downloads (M0-03, OD-31) passed for both banks on 2026-12-17
- **Date:** 2026-12-16
- **Supersedes:** ADR-005
- **Open decisions:** OD-06, OD-31, closed

## Context

Bank downloads overlap. Neither checked bank supplies a transaction ID. The program no longer remembers what it exported (ADR-015). MMEX can skip a QIF entry whose transaction number it already has.

## Alternatives considered

- **MMEX compares amount and date.** In 1.9.5 this ignores the account and the direction. In real files 68 of 621 rows shared day and amount with another row.
- **Remember a list of exported numbers.** Works without MMEX, but is a trace of every transaction and can disagree with MMEX after an entry is deleted or a backup restored.
- **The user chooses exact dates for every download.** Error-prone.
- **Compute the number from the row.** Chosen.

## Decision

The number is a hash of account reference key, date, amount, original bank text and a counter for identical rows; transfers use both accounts and the direction. The exact recipe and test values are in Export Design §3. The recipe is frozen after first real use. Entries made before the program was used are handled by a changeover date per account.

## Consequences

Good: works with every program that compares numbers, not only MMEX: QIF has a number field, OFX has `FITID`, and CSV can have a column. No memory needed; the same file can be exported again at any time; identical purchases stay separate.

Accepted:

- The user must tick Duplicates in MMEX at every import.
- If a bank changes the text of a posted transaction, its number changes and MMEX adds it again.
- Programs that do not compare numbers need another way (Export Design §5).
- An entry deleted in MMEX returns when its period is imported again.

## Verification

FIN-07, FIN-18, FIN-29 to FIN-31, FIN-33, the generated overlap test, and a recorded MMEX import.
