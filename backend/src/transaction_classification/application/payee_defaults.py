"""What the user chose with "always for this payee" (Engine Design, section 8.1).

For a payee that is asked about each time, the same choice is only filled in.
"""

from dataclasses import dataclass
from datetime import date
from typing import TypedDict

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


class PayeeDefaultChange(TypedDict, total=False):
    """What to change in a choice. For another direction or account, there is another one."""

    type: TransactionType
    category_id: str
    is_active: bool


class PayeeDefaultNotFoundError(Exception):
    """The user has no such choice."""
