"""Compares the export of a budget program with the open bank files (Export Design, section 6)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from transaction_classification.application.history import HistoryEntry
from transaction_classification.application.review import OpenRow
from transaction_classification.core.matching import matched_by_count


@dataclass(frozen=True)
class Match:
    """A bank row and what the budget says about it."""

    row: OpenRow = field(repr=False)
    entry: HistoryEntry = field(repr=False)


@dataclass(frozen=True)
class NotClear:
    """Equal rows and entries of one day. Nobody can tell which belongs to which."""

    rows: tuple[OpenRow, ...] = field(repr=False)
    entries: tuple[HistoryEntry, ...] = field(repr=False)


@dataclass(frozen=True)
class AccountMatches:
    """What was found for one account. Every row and every entry is in exactly one place."""

    account_id: str
    matches: tuple[Match, ...]
    not_clear: tuple[NotClear, ...]
    # Without a match, although both files cover their day.
    rows: tuple[OpenRow, ...]
    entries: tuple[HistoryEntry, ...]
    # From days that the other side does not cover, so that nothing could match.
    rows_outside: int
    entries_outside: int


def match_history(
    rows: Iterable[OpenRow], entries: Iterable[HistoryEntry]
) -> tuple[AccountMatches, ...]:
    """Match by account, date and amount, the accounts in the order in which they first appear."""
    rows_of: dict[str, list[OpenRow]] = {}
    entries_of: dict[str, list[HistoryEntry]] = {}
    for row in rows:
        rows_of.setdefault(row.account_id, []).append(row)
    for entry in entries:
        entries_of.setdefault(entry.account_id, []).append(entry)
    return tuple(
        _match_account(account_id, rows_of.get(account_id, []), entries_of.get(account_id, []))
        for account_id in dict.fromkeys((*rows_of, *entries_of))
    )


def _match_account(
    account_id: str, rows: Sequence[OpenRow], entries: Sequence[HistoryEntry]
) -> AccountMatches:
    equal: dict[tuple[date, Decimal], tuple[list[OpenRow], list[HistoryEntry]]] = {}
    for row in rows:
        place = (row.transaction.date, row.transaction.amount)
        equal.setdefault(place, ([], []))[0].append(row)
    for entry in entries:
        equal.setdefault((entry.date, entry.amount), ([], []))[1].append(entry)

    matches: list[Match] = []
    not_clear: list[NotClear] = []
    rows_left: list[OpenRow] = []
    entries_left: list[HistoryEntry] = []
    for _, (some_rows, some_entries) in sorted(equal.items()):
        matched = matched_by_count(
            [one.transaction.cleaned_text for one in some_rows],
            [(one.kind, one.payee, one.category) for one in some_entries],
        )
        if matched is None:
            not_clear.append(NotClear(tuple(some_rows), tuple(some_entries)))
            continue
        pairs = zip(some_rows[:matched], some_entries[:matched], strict=True)
        matches += [Match(row, entry) for row, entry in pairs]
        rows_left += some_rows[matched:]
        entries_left += some_entries[matched:]

    days_of_rows = _Days(one.transaction.date for one in rows)
    days_of_entries = _Days(one.date for one in entries)
    rows_inside = tuple(one for one in rows_left if one.transaction.date in days_of_entries)
    entries_inside = tuple(one for one in entries_left if one.date in days_of_rows)
    return AccountMatches(
        account_id,
        tuple(matches),
        tuple(not_clear),
        rows_inside,
        entries_inside,
        rows_outside=len(rows_left) - len(rows_inside),
        entries_outside=len(entries_left) - len(entries_inside),
    )


class _Days:
    """The days from the first to the last one of a file. Without any, it covers no day."""

    def __init__(self, days: Iterable[date]) -> None:
        known = sorted(days)
        self._first_and_last = (known[0], known[-1]) if known else None

    def __contains__(self, day: date) -> bool:
        if self._first_and_last is None:
            return False
        first, last = self._first_and_last
        return first <= day <= last
