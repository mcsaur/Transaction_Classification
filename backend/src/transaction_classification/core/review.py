"""Decides which category an open row could have, and why (Engine Design, sections 4.1 and 8.2).

Nothing here makes a row ready: a possible category is only suggested. Rules and "always" choices
follow (M4-02, M6).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.types import TransactionType

# The only kinds that the program may suggest for a type. So a transfer never becomes spending by
# itself, and a refund never becomes income. A person can choose more.
KINDS_TO_SUGGEST = {
    TransactionType.EXPENSE: frozenset({CategoryKind.EXPENSE, CategoryKind.NEUTRAL}),
    TransactionType.FEE: frozenset({CategoryKind.EXPENSE}),
    TransactionType.REFUND: frozenset({CategoryKind.EXPENSE}),
    TransactionType.INCOME: frozenset({CategoryKind.INCOME}),
    TransactionType.TRANSFER_CANDIDATE: frozenset({CategoryKind.TRANSFER, CategoryKind.NEUTRAL}),
    TransactionType.UNKNOWN: frozenset[CategoryKind](),
}


class RowState(StrEnum):
    """What happens to a row next. A code never changes its meaning."""

    NEEDS_REVIEW = "needs_review"
    # Older than the changeover date of its account: shown, but never exported.
    BEFORE_CHANGEOVER = "before_changeover"


class CategoryReason(StrEnum):
    """Why a row has a suggested category, or why it has none. A code never changes its meaning."""

    ONE_POSSIBLE = "one_possible"
    # The rows with these reasons have no suggested category.
    SEVERAL_POSSIBLE = "several_possible"
    NO_PAYEE = "no_payee"
    TYPE_UNKNOWN = "type_unknown"
    # The payee has no possible categories at all.
    NONE_CHOSEN = "none_chosen"
    # It has some, but they are archived or do not suit the type of the row.
    NONE_SUITABLE = "none_suitable"


@dataclass(frozen=True)
class PossibleCategory:
    """A category that the user chose for a payee."""

    id: str
    kind: CategoryKind
    is_active: bool


@dataclass(frozen=True)
class RowCategory:
    """The category that a row could have and why."""

    reason: CategoryReason
    # The categories that suit the row. A single one is suggested. Of several, the user chooses.
    candidates: tuple[str, ...] = ()

    @property
    def category_id(self) -> str | None:
        """Return the suggested category, but only if there is exactly one."""
        return self.candidates[0] if len(self.candidates) == 1 else None


def suggest_category(
    row_type: TransactionType, possible: Sequence[PossibleCategory] | None
) -> RowCategory:
    """Return the category for a row of this type. None: the payee is not known."""
    if possible is None:
        return RowCategory(CategoryReason.NO_PAYEE)
    if row_type is TransactionType.UNKNOWN:
        return RowCategory(CategoryReason.TYPE_UNKNOWN)
    if not possible:
        return RowCategory(CategoryReason.NONE_CHOSEN)
    kinds = KINDS_TO_SUGGEST[row_type]
    suitable = tuple(one.id for one in possible if one.is_active and one.kind in kinds)
    if not suitable:
        return RowCategory(CategoryReason.NONE_SUITABLE)
    one = len(suitable) == 1
    return RowCategory(
        CategoryReason.ONE_POSSIBLE if one else CategoryReason.SEVERAL_POSSIBLE, suitable
    )
