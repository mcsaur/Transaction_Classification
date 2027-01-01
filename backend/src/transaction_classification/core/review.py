"""Which category an open row could have, and what choosing one means (Engine Design, 4.1, 8.2).

Nothing here makes a row ready: a possible category is only suggested. For "always" choices see
core/choices.py, for rules core/rules.py.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum

from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.types import Direction, TransactionType

# The kinds that suit a type, for suggestions and for the choice of the user. So a transfer never
# becomes spending by itself, and a refund never becomes income.
SUITABLE_KINDS = {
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
    # Complete without a question, because of an automatic rule or an "always" choice.
    READY = "ready"
    # Older than the changeover date of its account: shown, but never exported.
    BEFORE_CHANGEOVER = "before_changeover"
    # The user decided these. Nothing automatic changes them.
    CONFIRMED = "confirmed"
    MARKED_UNKNOWN = "marked_unknown"
    LEFT_OUT = "left_out"


class CategoryReason(StrEnum):
    """Why a row has a suggested category, or why it has none. A code never changes its meaning."""

    # A rule of the user gives it.
    RULE = "rule"
    # The user chose it for this payee, so it is filled in.
    PAYEE_DEFAULT = "payee_default"
    ONE_POSSIBLE = "one_possible"
    # The payee gives no category, but the user chose one for the category of the bank.
    BANK_CATEGORY = "bank_category"
    # For a refund: what the user bought from this payee for the same amount.
    SAME_PURCHASE = "same_purchase"
    # For a refund: what the user chose for purchases from this payee.
    PURCHASE_CHOICE = "purchase_choice"
    # The other side of the row is in another own account.
    OWN_TRANSFER = "own_transfer"
    # The rows with these reasons have no suggested category.
    SEVERAL_RULES = "several_rules"
    RULE_ARCHIVED = "rule_archived"
    SEVERAL_PURCHASES = "several_purchases"
    SEVERAL_POSSIBLE = "several_possible"
    NO_PAYEE = "no_payee"
    TYPE_UNKNOWN = "type_unknown"
    # The payee has no possible categories at all.
    NONE_CHOSEN = "none_chosen"
    # It has some, but they are archived or do not suit the type of the row.
    NONE_SUITABLE = "none_suitable"


@dataclass(frozen=True)
class PossibleCategory:
    """A category that the user chose for a payee or for a category of a bank."""

    id: str
    kind: CategoryKind
    is_active: bool


@dataclass(frozen=True)
class RowCategory:
    """The category that a row could have and why."""

    reason: CategoryReason
    # The categories that suit the row. A single one is suggested. Of several, the user chooses.
    candidates: tuple[str, ...] = ()
    # The user chose this one for the category of the bank, but archived it. So it is not suggested.
    archived_match: str | None = None
    # When the user bought something, or chose the category for purchases. Only for a refund.
    day: date | None = None

    @property
    def category_id(self) -> str | None:
        """Return the suggested category, but only if there is exactly one."""
        return self.candidates[0] if len(self.candidates) == 1 else None


def suggest_category(
    row_type: TransactionType,
    possible: Sequence[PossibleCategory] | None,
    from_bank: PossibleCategory | None = None,
) -> RowCategory:
    """Return the category for a row of this type. None: the payee is not known.

    The category from the bank only counts if the payee gives none. Several possible ones of the
    payee are stronger too, because banks are sometimes wrong.
    """
    found = _of_payee(row_type, possible)
    if from_bank is None or from_bank.kind not in SUITABLE_KINDS[row_type]:
        return found
    if not from_bank.is_active:
        return replace(found, archived_match=from_bank.id)
    if found.candidates:
        return found
    return RowCategory(CategoryReason.BANK_CATEGORY, (from_bank.id,))


@dataclass(frozen=True)
class Purchase:
    """The category of a purchase and its day."""

    category_id: str
    day: date


def purchase_paid_back(day: date, same_amount: Iterable[Purchase]) -> RowCategory | None:
    """Return the category of what a refund of this day pays back. None: no purchase fits.

    same_amount are the purchases from the payee for the same amount. Another amount says nothing,
    because a store can sell everything.
    """
    before = sorted((one for one in same_amount if one.day <= day), key=lambda one: one.day)
    if not before:
        return None
    ids = tuple(dict.fromkeys(one.category_id for one in before))
    if len(ids) > 1:
        return RowCategory(CategoryReason.SEVERAL_PURCHASES, ids)
    return RowCategory(CategoryReason.SAME_PURCHASE, ids, day=before[-1].day)


def _is_suitable(category: PossibleCategory, row_type: TransactionType) -> bool:
    return category.is_active and category.kind in SUITABLE_KINDS[row_type]


def _of_payee(
    row_type: TransactionType, possible: Sequence[PossibleCategory] | None
) -> RowCategory:
    if possible is None:
        return RowCategory(CategoryReason.NO_PAYEE)
    if row_type is TransactionType.UNKNOWN:
        return RowCategory(CategoryReason.TYPE_UNKNOWN)
    if not possible:
        return RowCategory(CategoryReason.NONE_CHOSEN)
    suitable = tuple(one.id for one in possible if _is_suitable(one, row_type))
    if not suitable:
        return RowCategory(CategoryReason.NONE_SUITABLE)
    one = len(suitable) == 1
    return RowCategory(
        CategoryReason.ONE_POSSIBLE if one else CategoryReason.SEVERAL_POSSIBLE, suitable
    )


def type_with_category(
    row_type: TransactionType, kind: CategoryKind, direction: Direction | None
) -> TransactionType | None:
    """Return the type of a row once it has a category of this kind. None: it does not suit.

    Only a possible transfer and an unknown type follow the category. So the repayment of a friend
    becomes a refund if the user chooses the category of the purchase. All others stay as they are.
    """
    if row_type in (TransactionType.TRANSFER_CANDIDATE, TransactionType.UNKNOWN):
        row_type = _type_that_follows(row_type, kind, direction)
        if row_type is TransactionType.UNKNOWN:
            return row_type  # the user has to choose it
    return row_type if suits(row_type, kind, direction) else None


def suits(row_type: TransactionType, kind: CategoryKind, direction: Direction | None) -> bool:
    """Say whether a row of this type can have a category of this kind."""
    if row_type is TransactionType.INCOME and direction is Direction.MONEY_OUT:
        return False
    return kind in SUITABLE_KINDS[row_type]


def suitable_types(direction: Direction | None) -> dict[CategoryKind, list[TransactionType]]:
    """Return the types that the user can choose with a category of each kind."""
    return {
        kind: [one for one in TransactionType if suits(one, kind, direction)]
        for kind in CategoryKind
    }


def fitting_type(kind: CategoryKind, direction: Direction | None) -> TransactionType | None:
    """Return the type to offer if a category of this kind does not suit, or None.

    Only offered: the type of the row changes when the user agrees.
    """
    followed = type_with_category(TransactionType.UNKNOWN, kind, direction)
    return None if followed is TransactionType.UNKNOWN else followed


def _type_that_follows(
    row_type: TransactionType, kind: CategoryKind, direction: Direction | None
) -> TransactionType:
    if kind is CategoryKind.TRANSFER:
        return TransactionType.TRANSFER_CANDIDATE
    if kind is CategoryKind.NEUTRAL or direction is None:
        return row_type
    if kind is CategoryKind.INCOME:
        return TransactionType.INCOME
    money_in = direction is Direction.MONEY_IN
    return TransactionType.REFUND if money_in else TransactionType.EXPENSE
