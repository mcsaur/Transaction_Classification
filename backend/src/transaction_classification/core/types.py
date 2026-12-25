"""Decides what kind of money movement a transaction is (Engine Design, section 4.1).

The order is: the user's choice, an "always" choice, the first matching pattern of the bank's
layout, then the layout's fallback. Only the last two are here.
"""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


class TransactionType(StrEnum):
    """What kind of money movement a row is. A code never changes its meaning."""

    EXPENSE = "expense"
    FEE = "fee"
    REFUND = "refund"
    INCOME = "income"
    # Never becomes spending or income by itself.
    TRANSFER_CANDIDATE = "transfer_candidate"
    UNKNOWN = "unknown"


class Direction(StrEnum):
    """Which way the money moved. Money out is negative."""

    MONEY_OUT = "money_out"
    MONEY_IN = "money_in"


class SuggestedKind(StrEnum):
    """What a layout can suggest as the kind of a new payee. It never chooses a payee."""

    PERSON = "person"


class PatternField(StrEnum):
    """The text of a row that a pattern looks at."""

    ORIGINAL_DESCRIPTION = "original_description"
    BANK_CATEGORY = "bank_category"


class PatternTest(StrEnum):
    """How a pattern compares. Plain text only: no code and no regular expressions."""

    STARTS_WITH = "starts_with"
    EQUALS = "eq"


class TypeSource(StrEnum):
    """Which step decided the type. Shown on the row."""

    PROFILE_PATTERN = "profile_pattern"
    FALLBACK = "fallback"
    ZERO_AMOUNT = "zero_amount"


@dataclass(frozen=True)
class TypePattern:
    """If the text of a row fits, the row has this type."""

    field: PatternField
    test: PatternTest
    value: str
    type: TransactionType
    # Only for money in this direction. None: both.
    direction: Direction | None = None
    # Whether a row that this pattern decides is about cash. Its payee is then found by its kind.
    is_cash: bool = False
    # Whether a new payee of such a row starts as one that is asked about each time.
    asks_each_time: bool = False
    # What a new payee of such a row starts as in the form. It says nothing about saved ones.
    suggested_kind: SuggestedKind | None = None

    def fits(self, direction: Direction, original_text: str, bank_category: str | None) -> bool:
        """Say whether a row with these texts fits. Ends and upper or lower case do not count."""
        if self.direction not in (None, direction):
            return False
        text = original_text if self.field is PatternField.ORIGINAL_DESCRIPTION else bank_category
        if text is None:  # unknown is not a match
            return False
        if self.test is PatternTest.STARTS_WITH:
            return _comparable(text).startswith(_comparable(self.value))
        return _comparable(text) == _comparable(self.value)


@dataclass(frozen=True)
class TypeFallback:
    """The type when no pattern fits. Shown as assumed."""

    money_out: TransactionType = TransactionType.EXPENSE
    money_in: TransactionType = TransactionType.UNKNOWN


@dataclass(frozen=True)
class TypeDecision:
    """The type of a row and why. Never contains a text of the row."""

    type: TransactionType
    source: TypeSource
    direction: Direction | None
    # The pattern that fitted, for the reason. It comes from the layout, not from the row.
    pattern: TypePattern | None = None

    @property
    def is_assumed(self) -> bool:
        """Say whether nothing in the row says so: the fallback only follows the direction."""
        return self.source is TypeSource.FALLBACK

    @property
    def asks_each_time(self) -> bool:
        """Say whether the layout suggests to ask about the payee of such a row each time."""
        return self.pattern is not None and self.pattern.asks_each_time

    @property
    def is_cash(self) -> bool:
        """Say whether the layout says that the row is about cash, such as a rebate for a fee."""
        return self.pattern is not None and self.pattern.is_cash

    @property
    def suggested_kind(self) -> SuggestedKind | None:
        """Return the kind that the layout suggests for a new payee of such a row."""
        return self.pattern.suggested_kind if self.pattern else None


def decide_type(
    amount: Decimal,
    original_text: str,
    bank_category: str | None,
    patterns: Sequence[TypePattern],
    fallback: TypeFallback,
) -> TypeDecision:
    """Return the type from the first pattern that fits, otherwise from the fallback."""
    if amount == 0:
        return TypeDecision(TransactionType.UNKNOWN, TypeSource.ZERO_AMOUNT, None)
    direction = Direction.MONEY_OUT if amount < 0 else Direction.MONEY_IN
    for pattern in patterns:
        if pattern.fits(direction, original_text, bank_category):
            return TypeDecision(pattern.type, TypeSource.PROFILE_PATTERN, direction, pattern)
    assumed = fallback.money_out if direction is Direction.MONEY_OUT else fallback.money_in
    return TypeDecision(assumed, TypeSource.FALLBACK, direction)


def _comparable(text: str) -> str:
    """Return the text as patterns compare it: the same Unicode form, no ends, no case."""
    return unicodedata.normalize("NFC", text).strip().casefold()
