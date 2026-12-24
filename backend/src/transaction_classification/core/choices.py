"""What an "always" choice does to a row (Engine Design, section 8.1)."""

from enum import StrEnum

from transaction_classification.core.types import TransactionType, TypeDecision


class ChoiceEffect(StrEnum):
    """What the choice for a payee does to a row. A code never changes its meaning."""

    READY = "ready"
    # Only filled in, and the user still has to agree:
    OTHER_TYPE = "other_type"  # the bank's layout says that the row is something else
    ASKS_EACH_TIME = "asks_each_time"
    # What a refund pays back has another category (core/review.py). That one is filled in.
    OTHER_PURCHASE = "other_purchase"
    # Its category was archived since then, so the choice does nothing.
    ARCHIVED = "archived"


def effect_of_choice(
    found: TypeDecision,
    chosen: TransactionType,
    layout_type: TransactionType,
    *,
    is_archived: bool,
    asks_each_time: bool,
) -> ChoiceEffect:
    """Return what a choice of this type does to a row for which the layout found a type.

    layout_type is what the layout gave the row for which the user made the choice. Another type
    can mean something else, for example a transfer, and an older choice must not hide that.
    """
    if is_archived:
        return ChoiceEffect.ARCHIVED
    says_nothing = found.is_assumed or found.type is TransactionType.UNKNOWN
    if not says_nothing and found.type not in (chosen, layout_type):
        return ChoiceEffect.OTHER_TYPE
    return ChoiceEffect.ASKS_EACH_TIME if asks_each_time else ChoiceEffect.READY
