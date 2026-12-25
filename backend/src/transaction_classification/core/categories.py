"""The kinds of categories, and rules for their names."""

from enum import StrEnum

# A colon separates the two levels. In a QIF file, a category in square brackets is a transfer to
# the account with that name, and an import can create that account (Export Design, section 7.1).
FORBIDDEN_IN_NAMES = ":[]"
LONGEST_NAME = 80


def has_forbidden_character(name: str) -> bool:
    """Say whether a budget program could take the name for something else."""
    return any(character in name for character in FORBIDDEN_IN_NAMES)


class CategoryKind(StrEnum):
    """What a category means in a budget, in the order of the page. A code never changes."""

    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"
    NEUTRAL = "neutral"
