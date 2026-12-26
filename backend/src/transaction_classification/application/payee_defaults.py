"""What the user chose with "always for this payee" (Engine Design, section 8.1).

For a payee that is asked about each time, the same choice is only filled in.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import TypedDict

from transaction_classification.application.payees import NewAlias, NewPayee
from transaction_classification.core.choices import ChoiceEffect
from transaction_classification.core.types import Direction, TransactionType


@dataclass(frozen=True)
class NewPayeeDefault:
    """A type and category for money in one direction. It replaces one for the same place."""

    payee_id: str
    direction: Direction
    # Only for this account. None: for all.
    account_id: str | None
    type: TransactionType
    category_id: str
    # The type that the bank's layout gave the row for which the user chose this. A row with
    # another one can be something else, so it stays in review.
    layout_type: TransactionType


@dataclass(frozen=True)
class PayeeDefault(NewPayeeDefault):
    """A saved choice."""

    id: str
    is_active: bool
    # The day on which the user chose it, for the reason.
    created_on: date
    # Its changes count as changes of the payee, like those of a text.
    payee_revision: int


@dataclass(frozen=True)
class ChoiceToSave:
    """A choice with everything that is needed to recognize its payee next time."""

    choice: NewPayeeDefault
    # If the payee is not saved yet. Its ID in the choice does not count then.
    new_payee: NewPayee | None
    # Otherwise the revision of the payee, and perhaps another text for it.
    payee_revision: int
    text: NewAlias | None


@dataclass(frozen=True)
class LearnedPayee:
    """What the user approved for one payee of a budget."""

    # If the payee is not saved yet, with its texts. Its ID in the choices does not count then.
    new_payee: NewPayee | None
    # Otherwise the payee and its revision, and more texts for it.
    payee_id: str
    payee_revision: int
    texts: tuple[NewAlias, ...] = ()
    choices: tuple[NewPayeeDefault, ...] = ()
    # Possible categories for a saved payee, next to those that it has.
    category_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class SavedChoice:
    """What was saved together, and what it replaced. Undoing can bring that back."""

    choice: PayeeDefault
    # The former choice for the same place, exactly as it was, perhaps switched off.
    replaced: PayeeDefault | None
    is_new_payee: bool
    has_new_text: bool


class PayeeDefaultChange(TypedDict, total=False):
    """What to change in a choice. For another direction or account, there is another one."""

    type: TransactionType
    category_id: str
    is_active: bool


@dataclass(frozen=True)
class RowChanges:
    """How many open rows were ready and are not any more, and the other way round."""

    rows_back_to_review: int
    became_ready: int
    # What a choice does now to the rows that went back. Empty: none is left for them. READY: the
    # choice would make the row ready, but the other side of the transfer needs the user.
    back_because: tuple[ChoiceEffect, ...] = ()


class PayeeDefaultsInUse:
    """Finds the choice for a row. One for its account is stronger than one for all."""

    def __init__(self, defaults: Iterable[PayeeDefault]) -> None:
        """Ignore choices that are switched off."""
        self._of = {
            (one.payee_id, one.direction, one.account_id): one for one in defaults if one.is_active
        }

    def of(
        self, payee_id: str | None, direction: Direction | None, account_id: str
    ) -> PayeeDefault | None:
        """Return the choice. A row without a payee or without money has none."""
        if payee_id is None or direction is None:
            return None
        return self._of.get((payee_id, direction, account_id)) or self._of.get(
            (payee_id, direction, None)
        )


class PayeeDefaultExistsError(Exception):
    """There is a choice for the same payee, direction and account. It is not overwritten."""


class PayeeDefaultNotFoundError(Exception):
    """The user has no such choice."""
