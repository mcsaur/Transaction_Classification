"""Reads the export of a budget program, to learn from it (Export Design, section 6).

It is kept only in memory. Nothing in it is changed, and nothing from it is saved.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, model_validator

from transaction_classification.application.profiles import (
    Column,
    DateColumn,
    FileLayout,
    FixedWords,
    SignedColumn,
    Strict,
    check_amount_columns,
    comparable,
)
from transaction_classification.application.reading import RowProblem, SourceFile, SourceRow
from transaction_classification.application.settings import Account, Currency
from transaction_classification.core.cleanup import simple_text, starts_with_words
from transaction_classification.core.values import (
    ValueProblem,
    WrongValueError,
    parse_amount,
    parse_date,
)

# A category name as it is compared: its levels, without differences in case and spaces.
type NameKey = tuple[str, ...]


class HistoryAlreadyOpenError(Exception):
    """An export is open. It is closed first, so that nothing chosen for it is lost."""


class HistoryWithoutLayoutError(Exception):
    """The export is open, but nobody has said yet what its columns mean."""


class EntryTypeColumn(Column):
    """Says which entries move money between the user's own accounts."""

    transfer: Annotated[FixedWords, Field(min_length=1)]


class PayeeColumn(Column):
    """The payee of an entry."""

    # Fixed words before the name of the other account. Only for exports without an entry type.
    transfer_starts: FixedWords = ()


class CategoryNameColumn(Column):
    """The category of an entry, with a colon between its levels."""

    # What the budget program writes if it has no real category. With a column for the main
    # category, the whole name.
    placeholders: FixedWords = ()


class HistoryColumns(Strict):
    """What each column of an export means. All other columns are ignored."""

    transaction_date: DateColumn
    account: Column
    payee: PayeeColumn
    category: CategoryNameColumn
    # If the export has the main category in a column of its own.
    main_category: Column | None = None
    # Either one signed column, or one column for each direction.
    amount: SignedColumn | None = None
    money_out: Column | None = None
    money_in: Column | None = None
    # An entry with several categories has one row for each, all with the same ID.
    entry_id: Column | None = None
    entry_type: EntryTypeColumn | None = None

    @model_validator(mode="after")
    def _is_clear(self) -> Self:
        check_amount_columns(self.amount, self.money_out, self.money_in)
        if self.entry_type is not None and self.payee.transfer_starts:
            raise ValueError("transfer_starts has no effect, because entry_type decides")
        return self

    def names(self) -> list[str]:
        """Return the names of all used columns."""
        columns = (getattr(self, role) for role in type(self).model_fields)
        return [column.name for column in columns if column is not None]


class HistoryLayout(FileLayout):
    """How a budget program lays out its export. It has all accounts in one file."""

    columns: HistoryColumns

    @model_validator(mode="after")
    def _columns_are_clear(self) -> Self:
        self.check_columns(self.columns.names())
        return self


class HistoryProblem(StrEnum):
    """Why a row of an export cannot be used, besides the reasons that bank files have too."""

    NO_ACCOUNT = "no_account"
    # Another part of the same split entry cannot be read, so its total is not known.
    INCOMPLETE_ENTRY = "incomplete_entry"


@dataclass(frozen=True)
class InvalidHistoryRow:
    """A row that cannot be used. The user finds it by its line."""

    line: int
    problem: RowProblem | ValueProblem | HistoryProblem
    # The name in the layout, if one column is the reason.
    column: str | None = None


class EntryKind(StrEnum):
    """Which entries the program can learn from. A code never changes its meaning."""

    ORDINARY = "ordinary"
    # The program learns nothing from these two:
    TRANSFER = "transfer"  # its payee is the name of the other account
    SPLIT = "split"  # it has several categories


@dataclass(frozen=True)
class HistoryEntry:
    """One entry of the budget in one account. repr() shows nothing that comes from the file."""

    # The first one, if the entry has several rows.
    line: int
    account_id: str
    date: date = field(repr=False)
    # Of the whole entry. Money out is negative, money in is positive.
    amount: Decimal = field(repr=False)
    kind: EntryKind
    payee: str | None = field(repr=False)
    # None also for a split entry.
    category: str | None = field(repr=False)


@dataclass(frozen=True)
class CategoryUse:
    """A category name of the export, and in which rows it is."""

    key: NameKey = field(repr=False)
    # In its first spelling.
    name: str = field(repr=False)
    rows: int
    # Parts of the rows. They say what kind of category it probably is.
    transfers: int
    money_in: int
    money_out: int


@dataclass(frozen=True)
class AccountInHistory:
    """An account that the export names."""

    name: str = field(repr=False)
    # None if no account here has this name, or several do with other capitals. Its rows are
    # not used.
    account_id: str | None
    rows: int


@dataclass(frozen=True)
class History:
    """What an export contains, for the accounts that the user has now.

    Every row is in an entry, is invalid, or belongs to an account that is not known here.
    """

    # One for each account of an entry, so a transfer is there twice.
    entries: tuple[HistoryEntry, ...]
    invalid: tuple[InvalidHistoryRow, ...]
    accounts: tuple[AccountInHistory, ...]
    # Of all rows of the entries, also of transfers and of each part of a split entry.
    categories: tuple[CategoryUse, ...]


def name_key(name: str) -> NameKey:
    """Return the name as it is compared."""
    return tuple(simple_text(level) for level in name.split(":"))


def whole_name(main_category: str, category: str) -> str:
    """Join the names of two columns. If one is empty, the other one is the whole name."""
    return ":".join(one for one in (main_category, category) if one)


def read_history(file: SourceFile, layout: HistoryLayout, accounts: Sequence[Account]) -> History:
    """Convert the rows. An account is found by its name.

    Differences in case and spaces do not matter, unless several accounts here differ only in
    that. Then the name has to be exactly the same.

    The currency comes from the account here, because it says how many decimals an amount has.
    """
    known = _Accounts(accounts)
    reader = _RowReader(layout, file.rows)
    invalid = [InvalidHistoryRow(one.line, one.problem, one.column) for one in file.invalid]
    counted = Counter[str]()
    # The rows of each entry, by account and ID. A row without an ID is an entry of its own.
    parts: dict[tuple[str, str | int], list[_Part | SourceRow]] = {}
    for source in file.rows:
        name = reader.account(source)
        if not name:
            column = layout.columns.account.name
            invalid.append(InvalidHistoryRow(source.line, HistoryProblem.NO_ACCOUNT, column))
            continue
        counted[name] += 1
        account = known.find(name)
        if account is None:
            continue
        entry = parts.setdefault((account.id, reader.entry_id(source) or source.line), [])
        try:
            entry.append(reader.part(source, account))
        except _InvalidError as error:
            invalid.append(InvalidHistoryRow(source.line, error.problem, error.column))
            entry.append(source)
    entries: list[HistoryEntry] = []
    used: list[_Part] = []
    for (account_id, _), rows in parts.items():
        read = [one for one in rows if isinstance(one, _Part)]
        if len(read) == len(rows):
            entries.append(_entry(account_id, read))
            used += read
        else:
            problem = HistoryProblem.INCOMPLETE_ENTRY
            invalid += [InvalidHistoryRow(one.line, problem) for one in read]
    return History(
        tuple(entries),
        tuple(sorted(invalid, key=lambda row: row.line)),
        tuple(
            AccountInHistory(name, account.id if (account := known.find(name)) else None, rows)
            for name, rows in counted.items()
        ),
        _categories(used),
    )


def account_names(file: SourceFile, layout: HistoryLayout) -> tuple[str, ...]:
    """Return the name of every account with a row, also of those that are not known here."""
    reader = _RowReader(layout, file.rows)
    return tuple(dict.fromkeys(name for one in file.rows if (name := reader.account(one))))


def account_key(name: str) -> str:
    """Return the name without differences in case and spaces."""
    return " ".join(comparable(name).split())


class _Accounts:
    def __init__(self, accounts: Sequence[Account]) -> None:
        usable = [one for one in accounts if one.currency_code in Currency]
        self._exact = {one.name: one for one in usable}
        self._similar: dict[str, list[Account]] = {}
        for one in usable:
            self._similar.setdefault(account_key(one.name), []).append(one)

    def find(self, name: str) -> Account | None:
        similar = self._similar.get(account_key(name), [])
        return self._exact.get(name) or (similar[0] if len(similar) == 1 else None)


@dataclass(frozen=True)
class _Part:
    line: int
    date: date = field(repr=False)
    amount: Decimal = field(repr=False)
    is_transfer: bool
    payee: str | None = field(repr=False)
    category: str | None = field(repr=False)


class _InvalidError(Exception):
    def __init__(self, problem: RowProblem | ValueProblem, column: Column) -> None:
        super().__init__(problem.value)
        self.problem = problem
        self.column = column.name


class _RowReader:
    """Knows the places of the columns, so that they are looked up only once."""

    def __init__(self, layout: HistoryLayout, rows: Sequence[SourceRow]) -> None:
        self._columns = columns = layout.columns
        self._decimal_character = layout.decimal_character
        self._places = {name: layout.position(Column(name=name)) for name in columns.names()}
        # Also accounts that are not known here: the other side of a transfer can be one.
        self._account_keys = {account_key(name) for one in rows if (name := self.account(one))}
        self._transfer_starts = [simple_text(one) for one in columns.payee.transfer_starts]

    def account(self, source: SourceRow) -> str:
        return self._value(source, self._columns.account)

    def entry_id(self, source: SourceRow) -> str:
        column = self._columns.entry_id
        return self._value(source, column) if column else ""

    def part(self, source: SourceRow, account: Account) -> _Part:
        columns = self._columns
        try:
            day = parse_date(
                self._value(source, columns.transaction_date), columns.transaction_date.format
            )
        except WrongValueError as error:
            raise _InvalidError(error.problem, columns.transaction_date) from None
        payee = self._value(source, columns.payee)
        return _Part(
            source.line,
            day,
            self._amount(source, Currency(account.currency_code).decimals),
            self._is_transfer(source, payee),
            payee or None,
            self._category(source) or None,
        )

    def _amount(self, source: SourceRow, decimals: int) -> Decimal:
        columns = self._columns
        if columns.amount:
            amount = self._parse_amount(source, columns.amount, decimals)
            return -amount if columns.amount.money_out == "positive" else amount
        if not columns.money_out or not columns.money_in:  # the layout has checked this
            raise AssertionError
        given = [
            (column, self._parse_amount(source, column, decimals))
            for column in (columns.money_out, columns.money_in)
            if self._value(source, column)
        ]
        for column, _ in given:
            # The column gives the direction. With a sign as well, it could mean two things.
            if self._value(source, column).startswith(("+", "-")):
                raise _InvalidError(RowProblem.UNEXPECTED_SIGN, column)
        # Some programs write a zero in the column that is not used.
        used = [one for one in given if one[1]]
        if not given or len(used) > 1:
            raise _InvalidError(RowProblem.NOT_ONE_AMOUNT, columns.money_out)
        column, amount = (used or given)[0]
        return -amount if used and column is columns.money_out else amount

    def _parse_amount(self, source: SourceRow, column: Column, decimals: int) -> Decimal:
        try:
            return parse_amount(self._value(source, column), decimals, self._decimal_character)
        except WrongValueError as error:
            raise _InvalidError(error.problem, column) from None

    def _is_transfer(self, source: SourceRow, payee: str) -> bool:
        kind = self._columns.entry_type
        if kind is not None:
            return self._value(source, kind) in kind.transfer
        if account_key(payee) in self._account_keys:
            return True
        name = simple_text(payee)
        return any(starts_with_words(name, one) for one in self._transfer_starts)

    def _category(self, source: SourceRow) -> str:
        main = self._columns.main_category
        category = self._value(source, self._columns.category)
        return whole_name(self._value(source, main), category) if main else category

    def _value(self, source: SourceRow, column: Column) -> str:
        return source.values[self._places[column.name]].strip()


def _categories(parts: Sequence[_Part]) -> tuple[CategoryUse, ...]:
    by_key: dict[NameKey, list[_Part]] = {}
    for one in sorted(parts, key=lambda one: one.line):
        if one.category is not None:
            by_key.setdefault(name_key(one.category), []).append(one)
    return tuple(
        CategoryUse(
            key,
            rows[0].category or "",
            len(rows),
            transfers=sum(one.is_transfer for one in rows),
            money_in=sum(one.amount > 0 for one in rows),
            money_out=sum(one.amount < 0 for one in rows),
        )
        for key, rows in by_key.items()
    )


def _entry(account_id: str, parts: Sequence[_Part]) -> HistoryEntry:
    first = parts[0]
    kind = EntryKind.ORDINARY
    if any(one.is_transfer for one in parts):
        kind = EntryKind.TRANSFER
    elif len(parts) > 1:
        kind = EntryKind.SPLIT
    return HistoryEntry(
        line=first.line,
        account_id=account_id,
        date=first.date,
        amount=sum((one.amount for one in parts[1:]), first.amount),
        kind=kind,
        payee=first.payee,
        category=first.category if len(parts) == 1 else None,
    )
