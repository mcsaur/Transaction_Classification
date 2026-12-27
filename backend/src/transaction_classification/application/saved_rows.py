"""Remembers which rows the saved files have, and as what. Only in memory, as long as they are open.

What the bank wrote about a row never changes, so only the rest is compared.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum, auto

from transaction_classification.application.export_file import Entry
from transaction_classification.application.review import Review, ReviewRow
from transaction_classification.application.transfers import NumberedTransfer
from transaction_classification.core.transfers import TransferState


class Saved(Enum):
    """Whether the saved files have a decided row."""

    NEVER = auto()
    CHANGED = auto()
    AS_IT_IS = auto()


@dataclass(frozen=True)
class _OwnEntry:
    """What a file says about a row with an entry of its own.

    It is the same for every budget program, also for one that keeps less.
    """

    payee: str | None = field(repr=False)
    # The category and the one above it.
    category: tuple[str, ...] = field(repr=False)
    # Not which row: the entry is the same before and after the file of the other side is open.
    other_account_id: str | None


@dataclass(frozen=True)
class _LinkedEntry:
    """What a file says about both sides of a transfer. Such an entry has no category."""

    # It stands for both accounts, the day and the amount.
    number: str = field(repr=False)
    # Without a payee, the ID of the account whose name is written instead.
    payee: str = field(repr=False)


class SavedRows:
    """The rows of the saved files, by ID."""

    def __init__(self) -> None:
        """Start without any file."""
        # What the last file with this row says.
        self._entries: dict[str, _OwnEntry | _LinkedEntry] = {}
        # The same for the last file of a program that links transfers. The other side can be
        # opened later, and also after a file for another program.
        self._linked: dict[str, _LinkedEntry] = {}

    def __len__(self) -> int:
        """Count the rows."""
        return len(self._entries)

    def add(
        self, now: RowsNow, entries: Iterable[Entry], chosen: Collection[str], *, links: bool
    ) -> None:
        """Remember a file. Of the chosen rows, it has only those of its entries.

        links says whether the budget program keeps a transfer as one entry.
        """
        for row_id in chosen:
            self._entries.pop(row_id, None)
            if links:
                self._linked.pop(row_id, None)
        for entry in entries:
            for row_id in entry.row_ids:
                linked = now.linked(row_id) if links else None
                self._entries[row_id] = linked or now.own(row_id)
                if linked:
                    self._linked[row_id] = linked

    def keep_only(self, row_ids: Collection[str]) -> None:
        """Forget the rows that are not open any more."""
        self._entries = {key: one for key, one in self._entries.items() if key in row_ids}
        self._linked = {key: one for key, one in self._linked.items() if key in row_ids}

    def of(self, now: RowsNow, row_id: str) -> Saved:
        """Say whether the files have a decided row as it is now."""
        saved = self._entries.get(row_id)
        if isinstance(saved, _OwnEntry):
            is_same = saved == now.own(row_id)
        else:
            if saved is None:
                # A file with the other side has this one too, if it links transfers.
                sides = now.sides(row_id)
                saved = next((self._linked[one] for one in sides if one in self._linked), None)
            if saved is None:
                return Saved.NEVER
            is_same = saved == now.linked(row_id)
        return Saved.AS_IT_IS if is_same else Saved.CHANGED

    def is_too_much(self, now: RowsNow, row_id: str) -> bool:
        """Say whether a file has an entry of a row that would not be written any more.

        A linked entry can still be right for the other side.
        """
        saved = self._entries.get(row_id)
        return saved is not None and saved not in now.all_linked


class RowsNow:
    """What a file that is written now would say about the decided rows."""

    def __init__(self, review: Review, transfers: Iterable[NumberedTransfer]) -> None:
        """Keep what the rows are now."""
        self._review = review
        self._transfers: Mapping[str, NumberedTransfer] = {
            row_id: one for one in transfers for row_id in one.row_ids
        }
        self.all_linked = {self._as_linked(one) for one in self._transfers.values()}

    def sides(self, row_id: str) -> tuple[str, ...]:
        """Return the open rows of the settled transfer that the row belongs to."""
        transfer = self._transfers.get(row_id)
        return transfer.row_ids if transfer else ()

    def linked(self, row_id: str) -> _LinkedEntry | None:
        """Return the entry for both sides, if the row is one of them."""
        transfer = self._transfers.get(row_id)
        return self._as_linked(transfer) if transfer else None

    def _as_linked(self, transfer: NumberedTransfer) -> _LinkedEntry:
        # The first row gives the entry its payee.
        row = self._review.row(transfer.row_ids[0])
        is_from = row.account_id == transfer.from_account_id
        other = transfer.to_account_id if is_from else transfer.from_account_id
        return _LinkedEntry(transfer.number, self._payee(row) or other)

    def own(self, row_id: str) -> _OwnEntry:
        """Return the entry for this row alone."""
        row, categories = self._review.row(row_id), self._review.categories
        names = []
        category_id = row.category_id
        while category_id is not None:
            names.append(categories[category_id].name)
            category_id = categories[category_id].parent_id
        return _OwnEntry(self._payee(row), tuple(names), self._other_account(row))

    def _payee(self, row: ReviewRow) -> str | None:
        if row.payee_name is None and row.payee_id is not None:
            return self._review.payees.names[row.payee_id]
        return row.payee_name

    def _other_account(self, row: ReviewRow) -> str | None:
        """Return the account of the other side. An ordinary row has none."""
        other = self._review.other_side(row)
        if other is not None:
            return other.account_id
        is_side = row.transfer is not None and row.transfer.state is TransferState.WRITTEN
        return row.transfer.other_account_id if row.transfer and is_side else None
