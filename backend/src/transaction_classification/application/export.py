"""Decides which entries an export would write, and what stops it (Export Design, section 2.2).

It writes nothing. What the budget program can do comes only from its target profile.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from transaction_classification.application.bank_rows import Totals, add_amounts
from transaction_classification.application.export_file import Entry, FileWriter
from transaction_classification.application.export_names import (
    BudgetExport,
    NameCheck,
    check_names,
)
from transaction_classification.application.review import Review, ReviewRow
from transaction_classification.application.saved_rows import RowsNow, Saved, SavedRows
from transaction_classification.application.settings import (
    Account,
    AccountNotFoundError,
    Currency,
)
from transaction_classification.application.targets import (
    Duplicates,
    LinkedTransfers,
    TargetProfile,
)
from transaction_classification.application.transfers import NumberedTransfer
from transaction_classification.core.numbers import shared_numbers
from transaction_classification.core.review import RowState
from transaction_classification.core.transfers import TransferState


class StopReason(StrEnum):
    """Why nothing can be written. A code never changes its meaning."""

    UNDECIDED = "undecided"
    SAME_NUMBER = "same_number"
    # An open file without an account or a layout: nobody knows what it contains.
    FILE_NOT_READY = "file_not_ready"
    # The program reads only one account from each file.
    SEVERAL_ACCOUNTS = "several_accounts"
    NOTHING_TO_EXPORT = "nothing_to_export"
    # Two categories would become one in the budget program.
    SAME_CATEGORY = "same_category"
    # Two accounts would become one in the budget program.
    SAME_ACCOUNT = "same_account"
    # The file cannot say which account gets the money.
    ACCOUNT_NAME = "account_name"


class ExportStoppedError(Exception):
    """Something stops the export, so there is no file."""

    def __init__(self, row_ids: tuple[str, ...]) -> None:
        super().__init__()
        self.row_ids = row_ids


class UndecidedReason(StrEnum):
    """What the user has not decided yet. A code never changes its meaning."""

    NEEDS_REVIEW = "needs_review"
    MARKED_UNKNOWN = "marked_unknown"
    # It waits for its other side, or a possible one is open.
    TRANSFER = "transfer"


class Loss(StrEnum):
    """What the budget program does not keep. A code never changes its meaning."""

    CATEGORIES = "categories"
    LINKED_TRANSFERS = "linked_transfers"
    # It does not notice entries that it has already.
    DUPLICATE_CHECK = "duplicate_check"


class _Part(StrEnum):
    """Every open row is in exactly one part, so that none is left out without a word."""

    WRITTEN = "written"
    UNDECIDED = "undecided"
    LEFT_OUT = "left_out"
    BEFORE_CHANGEOVER = "before_changeover"
    NOT_CHOSEN = "not_chosen"


@dataclass(frozen=True)
class ExportChoice:
    """What the user wants to export."""

    target: TargetProfile
    # None: all accounts with open rows.
    account_ids: frozenset[str] | None = None
    # Both days are included.
    first_date: date | None = None
    last_date: date | None = None
    leave_out_undecided: bool = False


@dataclass(frozen=True)
class FileInExport:
    """An open file, as far as the export has to know it."""

    id: str
    account_id: str | None
    is_ready: bool
    pending: int = 0
    invalid: int = 0


@dataclass(frozen=True)
class AccountExport:
    """What happens to the rows of one account. The totals never mix two currencies."""

    account_id: str
    # Otherwise only a linked transfer with a chosen account changes it.
    is_chosen: bool
    # What changes in the budget. A linked transfer counts in both of its accounts.
    written: Totals
    # By this, the balance in the budget differs from the bank until the rows are exported.
    undecided: Totals
    left_out: Totals
    before_changeover: Totals


@dataclass(frozen=True)
class RowCounts:
    """How far the user is with all open rows. A transfer between own accounts is two rows."""

    # They stop the export.
    undecided_ids: frozenset[str]
    # They would be written.
    decided: int
    # Those of them that were never in a saved file, by account. Only accounts with some.
    not_saved: Mapping[str, int] = field(default_factory=dict[str, int])
    # Those that a saved file has, but not as they are now.
    changed: Mapping[str, int] = field(default_factory=dict[str, int])
    # Rows that would not be written any more, although a saved file has them.
    left_out: Mapping[str, int] = field(default_factory=dict[str, int])
    marked_unknown: Mapping[str, int] = field(default_factory=dict[str, int])

    @property
    def undecided(self) -> int:
        """Return how many rows stop the export."""
        return len(self.undecided_ids)


@dataclass(frozen=True)
class ExportCheck:
    """What would be written at one moment, and why it cannot be."""

    revision: int
    stopped_by: tuple[StopReason, ...]
    entries: tuple[Entry, ...] = field(repr=False)
    accounts: tuple[AccountExport, ...]
    undecided: Mapping[UndecidedReason, tuple[str, ...]]
    # Entries with the same number, although they are different.
    same_numbers: tuple[tuple[Entry, ...], ...]
    files_not_ready: tuple[str, ...]
    # Files of the chosen accounts with rows that nobody can export.
    files_with_unread_rows: tuple[FileInExport, ...]
    # All rows that wait for the other side of a transfer, whatever the user chose.
    waiting_ids: tuple[str, ...]
    waiting: tuple[Totals, ...]
    # Rows of the chosen accounts and days, also those that are not written.
    chosen_ids: tuple[str, ...]
    # Rows of other accounts or days.
    not_chosen: int
    losses: tuple[Loss, ...]
    # Rows that are written without a category, although the program reads categories.
    without_category: tuple[str, ...]
    # Entries that a program which compares the content could take for one.
    entries_alike: int
    names: NameCheck

    def stopping_rows(self) -> tuple[str, ...]:
        """Return the rows that are the reason, if it is about certain rows."""
        rows_of = {
            StopReason.UNDECIDED: [one for ids in self.undecided.values() for one in ids],
            StopReason.SAME_NUMBER: [
                row_id for group in self.same_numbers for one in group for row_id in one.row_ids
            ],
            StopReason.SAME_CATEGORY: [
                row_id for one in self.names.same_categories for row_id in one.row_ids
            ],
            StopReason.ACCOUNT_NAME: self.names.rows_to_them,
        }
        found = (row_id for reason in self.stopped_by for row_id in rows_of.get(reason, ()))
        return tuple(dict.fromkeys(found))


def check_export(
    review: Review,
    numbers: Mapping[str, str],
    transfers: Iterable[NumberedTransfer],
    accounts: Sequence[Account],
    files: Sequence[FileInExport],
    wanted: ExportChoice,
    writer: FileWriter,
    budget: BudgetExport | None = None,
) -> ExportCheck:
    """Return what the export would write. numbers has the number of each open row, by its ID.

    The writer is the one for the format of the target. It only says what it makes of the names.
    budget is the open export of the budget program, if there is one.
    Raise AccountNotFoundError if a chosen account does not exist.
    """
    return _Check(review, numbers, transfers, accounts, files, wanted, writer, budget).result()


def count_rows(review: Review, now: RowsNow, saved: SavedRows) -> RowCounts:
    """Count the rows as an export of all accounts and days would, for any budget program.

    saved has the rows of the files that were written so far.
    """
    parts: defaultdict[_Part, list[ReviewRow]] = defaultdict(list)
    for row in review.rows:
        parts[_part(row)].append(row)
    written = parts[_Part.WRITTEN]
    by_saved = Counter((saved.of(now, one.id), one.account_id) for one in written)
    too_much = Counter(
        (one.state, one.account_id)
        for one in (*parts[_Part.LEFT_OUT], *parts[_Part.UNDECIDED])
        if saved.is_too_much(now, one.id)
    )
    return RowCounts(
        undecided_ids=frozenset(one.id for one in parts[_Part.UNDECIDED]),
        decided=len(written),
        not_saved=_accounts_with(Saved.NEVER, by_saved),
        changed=_accounts_with(Saved.CHANGED, by_saved),
        left_out=_accounts_with(RowState.LEFT_OUT, too_much),
        marked_unknown=_accounts_with(RowState.MARKED_UNKNOWN, too_much),
    )


def _accounts_with[Kind](kind: Kind, counts: Mapping[tuple[Kind, str], int]) -> dict[str, int]:
    return {account_id: rows for (one, account_id), rows in counts.items() if one is kind}


class _Check:
    def __init__(
        self,
        review: Review,
        numbers: Mapping[str, str],
        transfers: Iterable[NumberedTransfer],
        accounts: Sequence[Account],
        files: Sequence[FileInExport],
        wanted: ExportChoice,
        writer: FileWriter,
        budget: BudgetExport | None,
    ) -> None:
        self._review = review
        self._numbers = numbers
        self._accounts = {one.id: one for one in accounts}
        self._files = files
        self._wanted = wanted
        self._writer = writer
        self._budget = budget
        can = wanted.target.capabilities
        self._links = can.linked_transfers is LinkedTransfers.SAME_CURRENCY
        self._transfers = {row_id: one for one in transfers for row_id in one.row_ids}
        chosen = wanted.account_ids
        self._chosen = {one.account_id for one in review.rows} if chosen is None else chosen
        if not self._chosen <= self._accounts.keys():
            raise AccountNotFoundError

    def result(self) -> ExportCheck:
        rows: defaultdict[_Part, list[ReviewRow]] = defaultdict(list)
        for row in self._review.rows:
            rows[_part(row) if self._is_chosen(row) else _Part.NOT_CHOSEN].append(row)
        entries = self._entries(rows[_Part.WRITTEN])
        names = check_names(
            entries,
            {one.id: one.name for one in self._accounts.values()},
            self._review.categories,
            self._wanted.target,
            self._writer,
            self._budget,
        )
        undecided: defaultdict[UndecidedReason, list[str]] = defaultdict(list)
        for row in rows[_Part.UNDECIDED]:
            if reason := _undecided(row):
                undecided[reason].append(row.id)
        shared = shared_numbers(one.number for one in entries)
        same = tuple(tuple(one for one in entries if one.number == number) for number in shared)
        # Rows from before the changeover never wait.
        waiting = [
            one for one in self._review.rows if _transfer_state(one) is TransferState.WAITING
        ]
        not_ready = tuple(one.id for one in self._files if not one.is_ready)
        can = self._wanted.target.capabilities
        ordinary = [one for one in entries if one.to_account_id is None]
        return ExportCheck(
            revision=self._review.revision,
            stopped_by=self._stopped_by(
                has_undecided=bool(undecided),
                has_same_numbers=bool(same),
                has_files_not_ready=bool(not_ready),
                has_entries=bool(entries),
                names=names,
            ),
            entries=entries,
            accounts=self._account_totals(entries, rows),
            undecided={one: tuple(undecided[one]) for one in UndecidedReason if undecided[one]},
            same_numbers=same,
            files_not_ready=not_ready,
            files_with_unread_rows=tuple(
                one
                for one in self._files
                if one.account_id in self._chosen and (one.pending or one.invalid)
            ),
            waiting_ids=tuple(one.id for one in waiting),
            waiting=_by_currency(waiting),
            chosen_ids=tuple(
                one.id
                for part, found in rows.items()
                if part is not _Part.NOT_CHOSEN
                for one in found
            ),
            not_chosen=len(rows[_Part.NOT_CHOSEN]),
            losses=self._losses(entries),
            without_category=tuple(
                one.row_ids[0] for one in ordinary if can.categories and one.category_id is None
            ),
            entries_alike=_alike(entries) if can.duplicates is Duplicates.BY_CONTENT else 0,
            names=names,
        )

    # --- Which part a row belongs to

    def _is_chosen(self, row: ReviewRow) -> bool:
        """Say whether the row is in the chosen accounts and days, like the other side of a pair."""
        other = self._review.other_side(row)
        # The day on which the money left decides for both sides.
        day = min((row, other or row), key=lambda one: one.transaction.amount).transaction.date
        first, last = self._wanted.first_date, self._wanted.last_date
        if (first is not None and day < first) or (last is not None and day > last):
            return False
        accounts = {row.account_id}
        if self._links and row.transfer is not None:
            if other is not None:
                accounts.add(other.account_id)
            elif row.transfer.state is TransferState.WRITTEN and row.transfer.other_account_id:
                accounts.add(row.transfer.other_account_id)
        return not accounts.isdisjoint(self._chosen)

    # --- What is written

    def _entries(self, rows: Iterable[ReviewRow]) -> tuple[Entry, ...]:
        found = []
        for row in rows:
            transfer = self._transfers.get(row.id)
            if transfer is None or not self._links:
                found.append(self._ordinary(row, transfer))
            elif transfer.row_ids[0] == row.id:  # the other side is the same entry
                found.append(self._linked(row, transfer))
        return tuple(found)

    def _ordinary(self, row: ReviewRow, transfer: NumberedTransfer | None) -> Entry:
        bank = row.transaction
        return Entry(
            row_ids=(row.id,),
            account_id=row.account_id,
            date=bank.date,
            amount=bank.amount,
            currency_code=bank.currency_code,
            number=self._numbers[row.id],
            payee=self._payee(row, transfer),
            category_id=row.category_id,
            original_text=bank.original_text,
            payee_is_account=not row.has_payee,
        )

    def _linked(self, row: ReviewRow, transfer: NumberedTransfer) -> Entry:
        bank = row.transaction
        return Entry(
            row_ids=transfer.row_ids,
            account_id=transfer.from_account_id,
            date=bank.date,
            amount=-abs(bank.amount),
            currency_code=bank.currency_code,
            number=transfer.number,
            payee=self._payee(row, transfer),
            category_id=row.category_id,
            original_text=bank.original_text,
            to_account_id=transfer.to_account_id,
            payee_is_account=not row.has_payee,
        )

    def _payee(self, row: ReviewRow, transfer: NumberedTransfer | None) -> str:
        if row.payee_name is not None:
            return row.payee_name
        if row.payee_id is not None:
            return self._review.payees.names[row.payee_id]
        if transfer is None:  # only a transfer can be confirmed without a payee
            raise AssertionError
        both = (transfer.from_account_id, transfer.to_account_id)
        (other,) = (one for one in both if one != row.account_id)
        return self._accounts[other].name

    # --- What the user has to know

    def _stopped_by(
        self,
        *,
        has_undecided: bool,
        has_same_numbers: bool,
        has_files_not_ready: bool,
        has_entries: bool,
        names: NameCheck,
    ) -> tuple[StopReason, ...]:
        undecided_stop = has_undecided and not self._wanted.leave_out_undecided
        one_account = self._wanted.target.options.accounts_per_file == "one"
        applies = {
            StopReason.UNDECIDED: undecided_stop,
            StopReason.SAME_NUMBER: has_same_numbers,
            StopReason.FILE_NOT_READY: has_files_not_ready,
            StopReason.SEVERAL_ACCOUNTS: one_account and len(self._chosen) > 1,
            # Undecided rows say more about the reason.
            StopReason.NOTHING_TO_EXPORT: not has_entries and not undecided_stop,
            StopReason.SAME_CATEGORY: bool(names.same_categories),
            StopReason.SAME_ACCOUNT: bool(names.same_accounts),
            StopReason.ACCOUNT_NAME: bool(names.accounts_not_writable),
        }
        return tuple(reason for reason, stops in applies.items() if stops)

    def _losses(self, entries: Sequence[Entry]) -> tuple[Loss, ...]:
        can = self._wanted.target.capabilities
        has_transfers = any(row_id in self._transfers for one in entries for row_id in one.row_ids)
        applies = {
            Loss.CATEGORIES: not can.categories,
            Loss.LINKED_TRANSFERS: has_transfers and not self._links,
            Loss.DUPLICATE_CHECK: can.duplicates is Duplicates.NONE,
        }
        return tuple(loss for loss, is_lost in applies.items() if is_lost)

    def _account_totals(
        self, entries: Iterable[Entry], rows: Mapping[_Part, Sequence[ReviewRow]]
    ) -> tuple[AccountExport, ...]:
        amounts: defaultdict[tuple[str, _Part], list[Decimal]] = defaultdict(list)
        for entry in entries:
            amounts[entry.account_id, _Part.WRITTEN].append(entry.amount)
            if entry.to_account_id is not None:
                amounts[entry.to_account_id, _Part.WRITTEN].append(-entry.amount)
        for part in (_Part.UNDECIDED, _Part.LEFT_OUT, _Part.BEFORE_CHANGEOVER):
            for row in rows.get(part, ()):
                amounts[row.account_id, part].append(row.transaction.amount)
        touched = self._chosen | {account_id for account_id, _ in amounts}

        def total(account: Account, part: _Part) -> Totals:
            return add_amounts(amounts.get((account.id, part), ()), Currency(account.currency_code))

        return tuple(
            AccountExport(
                account_id=one.id,
                is_chosen=one.id in self._chosen,
                written=total(one, _Part.WRITTEN),
                undecided=total(one, _Part.UNDECIDED),
                left_out=total(one, _Part.LEFT_OUT),
                before_changeover=total(one, _Part.BEFORE_CHANGEOVER),
            )
            for one in self._accounts.values()
            if one.id in touched
        )


def _part(row: ReviewRow) -> _Part:
    """Return the part of a chosen row."""
    if row.is_before_changeover:
        return _Part.BEFORE_CHANGEOVER
    if row.state is RowState.LEFT_OUT:
        return _Part.LEFT_OUT
    return _Part.UNDECIDED if _undecided(row) else _Part.WRITTEN


def _transfer_state(row: ReviewRow) -> TransferState | None:
    return row.transfer.state if row.transfer else None


def _undecided(row: ReviewRow) -> UndecidedReason | None:
    """Return what is open about the row. None: it can be written.

    A possible other side counts also for a row that the user confirmed or wrote alone. Otherwise
    the pair could be found later, get another number, and be in the budget twice.
    """
    if row.state is RowState.MARKED_UNKNOWN:
        return UndecidedReason.MARKED_UNKNOWN
    if row.transfer is not None and (
        row.transfer.state is TransferState.WAITING
        or (row.transfer.other_row_ids and row.transfer.state is not TransferState.PAIRED)
    ):
        return UndecidedReason.TRANSFER
    if row.state in (RowState.CONFIRMED, RowState.READY):
        return None
    return UndecidedReason.NEEDS_REVIEW


def _by_currency(rows: Iterable[ReviewRow]) -> tuple[Totals, ...]:
    amounts: dict[str, list[Decimal]] = {}
    for row in rows:
        amounts.setdefault(row.transaction.currency_code, []).append(row.transaction.amount)
    return tuple(add_amounts(amounts[code], Currency(code)) for code in sorted(amounts))


def _alike(entries: Iterable[Entry]) -> int:
    """Count the entries that have the same account, day, amount and payee as another one."""
    times: defaultdict[tuple[str, date, Decimal, str], int] = defaultdict(int)
    for one in entries:
        times[one.account_id, one.date, one.amount, one.payee] += 1
    return sum(count for count in times.values() if count > 1)
