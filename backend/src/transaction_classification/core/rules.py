"""Which rule of the user decides the category of a row (Engine Design, section 7).

A rule is data and never code. It chooses only a category, never the type of a row.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import (
    SHORTEST_PART,
    TextMatch,
    contains_words,
    starts_with,
)
from transaction_classification.core.review import PossibleCategory, suits
from transaction_classification.core.types import Direction, TransactionType

MOST_CONDITIONS = 20
# In one condition.
MOST_VALUES = 100

# A rule never applies to the other types: a transfer must not become spending because of it.
RULE_TYPES = frozenset(
    {
        TransactionType.EXPENSE,
        TransactionType.FEE,
        TransactionType.REFUND,
        TransactionType.INCOME,
    }
)

_CURRENCY = re.compile(r"[A-Z]{3}")


class RuleProblem(StrEnum):
    """Why a rule is refused. A code never changes its meaning."""

    NO_CONDITIONS = "no_conditions"
    TOO_MANY_CONDITIONS = "too_many_conditions"
    NO_VALUES = "no_values"
    TOO_MANY_VALUES = "too_many_values"
    UNKNOWN_VALUE = "unknown_value"
    TEXT_TOO_SHORT = "text_too_short"
    WRONG_CURRENCY = "wrong_currency"
    WRONG_AMOUNT = "wrong_amount"
    # Only "between" has a second value, and it is not below the first.
    WRONG_RANGE = "wrong_range"
    # The category suits none of the types that the rule is for.
    UNSUITABLE_CATEGORY = "unsuitable_category"


class WrongRuleError(ValueError):
    """The rule cannot be used. The message has no text or amount of it, both can be private."""

    def __init__(self, problem: RuleProblem) -> None:
        """Keep the reason."""
        super().__init__(problem.value)
        self.problem = problem
        # The place of the wrong condition in the list, from 0. None: it is not about a single one.
        self.place: int | None = None


@dataclass(frozen=True)
class RuleRow:
    """What a rule can know about a row. None: it is missing, and no condition about it is met."""

    account_id: str
    # What the layout of the bank found, not what an "always" choice would make of it.
    type: TransactionType
    currency: str
    amount: Decimal = field(repr=False)
    day: date = field(repr=False)
    original_text: str = field(repr=False)
    cleaned_text: str = field(repr=False)
    payee_id: str | None = None
    # Optional for a payee.
    merchant_type: MerchantType | None = None
    asks_each_time: bool = False


class ValueField(StrEnum):
    """What can be one of several values."""

    PAYEE = "payee"
    MERCHANT_TYPE = "merchant_type"
    ACCOUNT = "account"
    TRANSACTION_TYPE = "transaction_type"
    CURRENCY = "currency"


@dataclass(frozen=True)
class OneOf:
    """The row has one of these values. Payees and accounts are given by their IDs."""

    about: ValueField
    values: tuple[str, ...]

    def __post_init__(self) -> None:
        """Check the values."""
        _check_number(self.values)
        if self.about is ValueField.MERCHANT_TYPE:
            allowed = all(one in set(MerchantType) for one in self.values)
        elif self.about is ValueField.TRANSACTION_TYPE:
            allowed = all(one in RULE_TYPES for one in self.values)
        elif self.about is ValueField.CURRENCY:
            _check_currency(*self.values)
            return
        else:
            allowed = all(self.values)
        if not allowed:
            raise WrongRuleError(RuleProblem.UNKNOWN_VALUE)

    def fits(self, row: RuleRow) -> bool:
        """Say whether the row has one of the values."""
        value = {
            ValueField.PAYEE: row.payee_id,
            ValueField.MERCHANT_TYPE: row.merchant_type,
            ValueField.ACCOUNT: row.account_id,
            ValueField.TRANSACTION_TYPE: row.type,
            ValueField.CURRENCY: row.currency,
        }[self.about]
        return value is not None and value in self.values


class TextField(StrEnum):
    """A text of a row."""

    ORIGINAL_TEXT = "original_text"
    CLEANED_TEXT = "cleaned_text"


@dataclass(frozen=True)
class TextIs:
    """A text of the row fits one of these, compared exactly as for payees."""

    about: TextField
    match: TextMatch
    values: tuple[str, ...] = field(repr=False)

    def __post_init__(self) -> None:
        """Simplify the texts, so that case and extra spaces do not count, and check them."""
        texts = tuple(simple_text(one) for one in self.values)
        _check_number(texts)
        shortest = 1 if self.match is TextMatch.EXACT else SHORTEST_PART
        if any(len(one) < shortest for one in texts):
            raise WrongRuleError(RuleProblem.TEXT_TOO_SHORT)
        object.__setattr__(self, "values", texts)

    def fits(self, row: RuleRow) -> bool:
        """Say whether the text of the row fits one of the texts."""
        is_original = self.about is TextField.ORIGINAL_TEXT
        text = simple_text(row.original_text if is_original else row.cleaned_text)
        if self.match is TextMatch.PREFIX:
            return any(starts_with(text, one) for one in self.values)
        if self.match is TextMatch.CONTAINS:
            return any(contains_words(text, one) for one in self.values)
        return text in self.values


class AmountField(StrEnum):
    """An amount of a row."""

    # With its sign: money out is negative.
    AMOUNT = "amount"
    # Without a sign, and only for spending. Missing for every other type, also for a refund.
    EXPENSE_AMOUNT = "expense_amount"


class AmountTest(StrEnum):
    """How an amount is compared. The names say whether the number itself is included."""

    EQUALS = "eq"
    LESS_THAN = "lt"
    AT_MOST = "lte"
    MORE_THAN = "gt"
    AT_LEAST = "gte"
    # Both ends are included.
    BETWEEN = "between"


@dataclass(frozen=True)
class AmountIs:
    """The amount of the row is within a limit, which counts only in its own currency."""

    about: AmountField
    test: AmountTest
    currency: str
    value: Decimal = field(repr=False)
    # Only for "between".
    upper: Decimal | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """Check the currency and the numbers."""
        _check_currency(self.currency)
        if not all(one.is_finite() for one in (self.value, self.upper) if one is not None):
            raise WrongRuleError(RuleProblem.WRONG_AMOUNT)
        if self.about is AmountField.EXPENSE_AMOUNT:
            # Without a sign. A limit that no purchase can meet is a mistake.
            has_top = self.test in (AmountTest.EQUALS, AmountTest.LESS_THAN, AmountTest.AT_MOST)
            if self.value < 0 or (has_top and self.value == 0) or self.upper == 0:
                raise WrongRuleError(RuleProblem.WRONG_AMOUNT)
        _check_range(self.value, self.upper, is_between=self.test is AmountTest.BETWEEN)

    def fits(self, row: RuleRow) -> bool:
        """Say whether the row has this currency and an amount within the limit."""
        amount = row.amount
        if self.about is AmountField.EXPENSE_AMOUNT:
            if row.type is not TransactionType.EXPENSE:
                return False
            amount = abs(amount)
        if row.currency != self.currency:
            return False
        return {
            AmountTest.EQUALS: amount == self.value,
            AmountTest.LESS_THAN: amount < self.value,
            AmountTest.AT_MOST: amount <= self.value,
            AmountTest.MORE_THAN: amount > self.value,
            AmountTest.AT_LEAST: amount >= self.value,
            AmountTest.BETWEEN: self.upper is not None and self.value <= amount <= self.upper,
        }[self.test]


class DateTest(StrEnum):
    """How the date is compared."""

    EQUALS = "eq"
    # The day itself is not included.
    BEFORE = "before"
    AFTER = "after"
    # Both days are included.
    BETWEEN = "between"


@dataclass(frozen=True)
class DateIs:
    """The date of the row."""

    test: DateTest
    value: date
    # Only for "between".
    upper: date | None = None

    def __post_init__(self) -> None:
        """Check the days."""
        _check_range(self.value, self.upper, is_between=self.test is DateTest.BETWEEN)

    def fits(self, row: RuleRow) -> bool:
        """Say whether the row is of such a day."""
        return {
            DateTest.EQUALS: row.day == self.value,
            DateTest.BEFORE: row.day < self.value,
            DateTest.AFTER: row.day > self.value,
            DateTest.BETWEEN: self.upper is not None and self.value <= row.day <= self.upper,
        }[self.test]


type Condition = OneOf | TextIs | AmountIs | DateIs


class RulePriority(StrEnum):
    """Which rule comes first among those for one account, or among the general ones."""

    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class RuleMode(StrEnum):
    """What a rule does with a row."""

    # Only fills in the category.
    SUGGEST = "suggest"
    # Makes the row ready.
    AUTOMATIC = "automatic"


@dataclass(frozen=True)
class Rule:
    """A category for rows that meet all conditions. Raises WrongRuleError."""

    id: str
    conditions: tuple[Condition, ...]
    category: PossibleCategory
    # None: a general rule.
    account_id: str | None = None
    priority: RulePriority = RulePriority.NORMAL
    mode: RuleMode = RuleMode.SUGGEST
    is_active: bool = True

    def __post_init__(self) -> None:
        """Check the number of conditions and the category."""
        if not self.conditions:
            raise WrongRuleError(RuleProblem.NO_CONDITIONS)
        if len(self.conditions) > MOST_CONDITIONS:
            raise WrongRuleError(RuleProblem.TOO_MANY_CONDITIONS)
        types = set(RULE_TYPES)
        for one in self.conditions:
            if isinstance(one, OneOf) and one.about is ValueField.TRANSACTION_TYPE:
                types.intersection_update(TransactionType(value) for value in one.values)
        if not any(suits(one, self.category.kind, None) for one in types):
            raise WrongRuleError(RuleProblem.UNSUITABLE_CATEGORY)

    @property
    def rank(self) -> tuple[bool, int]:
        """Return the place in the order, the lowest first: one account, then the priority."""
        return self.account_id is None, list(RulePriority).index(self.priority)

    def applies_to(self, row: RuleRow) -> bool:
        """Say whether the rule is switched on, its category suits the type and all is met."""
        return (
            self.is_active
            and self.account_id in (None, row.account_id)
            and _suits_row(self.category.kind, row)
            and all(one.fits(row) for one in self.conditions)
        )


class RuleEffect(StrEnum):
    """What the rules do to a row. A code never changes its meaning."""

    READY = "ready"
    # The row stays in review with all others:
    SUGGESTED = "suggested"
    # The rule is automatic, but the user wants to be asked about the payee each time.
    ASKS_EACH_TIME = "asks_each_time"
    # Rules of the same rank give different categories. The user chooses.
    DISAGREE = "disagree"
    # What a refund pays back comes first (core/review.py), and the rules say something else.
    OTHER_PURCHASE = "other_purchase"
    # The category of the rule was archived. Nothing after the rules may replace it.
    ARCHIVED = "archived"


@dataclass(frozen=True)
class RuleResult:
    """What the rules say about a row, and which ones."""

    effect: RuleEffect
    # All of the winning rank, by their IDs, so that the order of saving does not matter.
    rules: tuple[Rule, ...]

    @property
    def category_ids(self) -> tuple[str, ...]:
        """Return the categories of the rules, each once. Several: they disagree."""
        return tuple(dict.fromkeys(one.category.id for one in self.rules))


def apply_rules(rules: Iterable[Rule], row: RuleRow) -> RuleResult | None:
    """Return what the rules of the highest rank say. None: no rule applies to the row.

    A lower rule is never tried, also if the highest ones disagree or their category is archived.
    """
    found = sorted((one for one in rules if one.applies_to(row)), key=lambda one: one.id)
    if not found:
        return None
    first = min(one.rank for one in found)
    winners = tuple(one for one in found if one.rank == first)
    return RuleResult(_effect_of(winners, row), winners)


def _effect_of(winners: tuple[Rule, ...], row: RuleRow) -> RuleEffect:
    if len({one.category.id for one in winners}) > 1:
        return RuleEffect.DISAGREE
    if not winners[0].category.is_active:
        return RuleEffect.ARCHIVED
    if any(one.mode is RuleMode.SUGGEST for one in winners):
        return RuleEffect.SUGGESTED
    return RuleEffect.ASKS_EACH_TIME if row.asks_each_time else RuleEffect.READY


def _suits_row(kind: CategoryKind, row: RuleRow) -> bool:
    direction = Direction.MONEY_OUT if row.amount < 0 else Direction.MONEY_IN
    return row.type in RULE_TYPES and suits(row.type, kind, direction)


def _check_number(values: tuple[str, ...]) -> None:
    if not values:
        raise WrongRuleError(RuleProblem.NO_VALUES)
    if len(values) > MOST_VALUES:
        raise WrongRuleError(RuleProblem.TOO_MANY_VALUES)


def _check_currency(*codes: str) -> None:
    if not all(_CURRENCY.fullmatch(one) for one in codes):
        raise WrongRuleError(RuleProblem.WRONG_CURRENCY)


def _check_range[T: (Decimal, date)](value: T, upper: T | None, *, is_between: bool) -> None:
    if is_between != (upper is not None) or (upper is not None and upper < value):
        raise WrongRuleError(RuleProblem.WRONG_RANGE)
