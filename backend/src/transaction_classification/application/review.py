"""The open rows as the user reviews them: with state, payee, category and reasons."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from transaction_classification.application.categories import Category
from transaction_classification.application.payees import Payee
from transaction_classification.application.row_payees import PayeesInUse, RowGroup
from transaction_classification.application.settings import Account
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.payees import RowPayee
from transaction_classification.core.review import (
    PossibleCategory,
    RowCategory,
    RowState,
    suggest_category,
)
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import TransactionType


@dataclass(frozen=True)
class OpenRow:
    """A transaction of the open files. The number is only for this session and says nothing."""

    id: str
    # The first open file that contains it.
    file_id: str
    account_id: str
    transaction: BankTransaction


@dataclass(frozen=True)
class ReviewRow(OpenRow):
    """An open row with what the program found out about it."""

    state: RowState
    payee: RowPayee = field(repr=False)
    category: RowCategory
    # Never confirmed together with others unless the user selected it.
    asks_each_time: bool


@dataclass(frozen=True)
class RowFilter:
    """Which rows to show. None: this does not matter."""

    state: RowState | None = None
    account_id: str | None = None
    # Both days are included.
    first_date: date | None = None
    last_date: date | None = None
    type: TransactionType | None = None
    # Whether the row has a payee, or a suggested category.
    has_payee: bool | None = None
    has_category: bool | None = None
    payee_id: str | None = None
    category_id: str | None = None
    # As the bank writes it. Capitals and extra spaces do not matter.
    bank_category: str | None = field(default=None, repr=False)
    # Part of a text from the bank or of the name of the payee.
    text: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Review:
    """All open rows at one moment, by date."""

    revision: int
    rows: tuple[ReviewRow, ...]
    payees: PayeesInUse = field(repr=False)
    categories: Mapping[str, Category] = field(repr=False)

    def states(self) -> Counter[RowState]:
        """Count the rows by state."""
        return Counter(one.state for one in self.rows)

    def find(self, wanted: RowFilter) -> list[ReviewRow]:
        """Return the rows that the filter describes, in the same order."""
        text = simple_text(wanted.text or "")
        bank_category = simple_text(wanted.bank_category or "")
        return [
            one
            for one in self.rows
            if wanted.state in (None, one.state)
            and wanted.account_id in (None, one.account_id)
            and (wanted.first_date is None or wanted.first_date <= one.transaction.date)
            and (wanted.last_date is None or one.transaction.date <= wanted.last_date)
            and wanted.type in (None, one.transaction.type_decision.type)
            and wanted.has_payee in (None, one.payee.payee_id is not None)
            and wanted.has_category in (None, one.category.category_id is not None)
            and wanted.payee_id in (None, one.payee.payee_id)
            and wanted.category_id in (None, one.category.category_id)
            and bank_category in ("", simple_text(one.transaction.bank_category or ""))
            and (not text or self._contains(one, text))
        ]

    def _contains(self, row: ReviewRow, text: str) -> bool:
        transaction = row.transaction
        texts = (
            transaction.original_text,
            transaction.cleaned_text,
            transaction.bank_payee,
            self.payees.names.get(row.payee.payee_id or ""),
        )
        return any(text in simple_text(one) for one in texts if one)


def review(
    revision: int,
    rows: Iterable[OpenRow],
    payees: Sequence[Payee],
    accounts: Sequence[Account],
    categories: Sequence[Category],
) -> Review:
    """Find out everything about the rows. The same rows and settings give the same result."""
    in_use = PayeesInUse(payees, accounts)
    category_of = {one.id: one for one in categories}
    # An unknown one was deleted a moment ago.
    possible = {
        payee.id: tuple(
            PossibleCategory(one, category_of[one].kind, category_of[one].is_active)
            for one in payee.category_ids
            if one in category_of
        )
        for payee in payees
    }
    asks = {one.id for one in payees if one.ask_each_time}
    changeover = {one.id: one.changeover_date for one in accounts}
    # Many rows have the same payee, so each question is answered once.
    payee_of: dict[RowGroup, RowPayee] = {}
    found = []
    for row in rows:
        transaction = row.transaction
        group = RowGroup.of(row.account_id, transaction)
        if group not in payee_of:
            payee_of[group] = in_use.of(group)
        payee = payee_of[group]
        start = changeover[row.account_id]
        found.append(
            ReviewRow(
                row.id,
                row.file_id,
                row.account_id,
                transaction,
                state=RowState.BEFORE_CHANGEOVER
                if start is not None and transaction.date < start
                else RowState.NEEDS_REVIEW,
                payee=payee,
                category=suggest_category(
                    transaction.type_decision.type,
                    None if payee.payee_id is None else possible[payee.payee_id],
                ),
                asks_each_time=payee.payee_id in asks,
            )
        )
    # Rows of one day stay in the order of the files.
    found.sort(key=lambda one: one.transaction.date)
    return Review(revision, tuple(found), in_use, category_of)
