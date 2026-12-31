"""The rules that the user saved, and how their conditions are written (Engine Design, section 7).

Conditions have the same form in the settings file and in the API. Which rule wins is decided in
core/rules.py.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self, TypedDict

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
)
from pydantic_core import PydanticCustomError

from transaction_classification.application.payees import Payee
from transaction_classification.core.payees import TextMatch
from transaction_classification.core.review import CategoryReason, PossibleCategory, RowCategory
from transaction_classification.core.rules import (
    AmountField,
    AmountIs,
    AmountTest,
    Condition,
    DateIs,
    DateTest,
    OneOf,
    Rule,
    RuleEffect,
    RuleMode,
    RulePriority,
    RuleRow,
    TextField,
    TextIs,
    ValueField,
    WrongRuleError,
    apply_rules,
)
from transaction_classification.core.transactions import BankTransaction


def _only_a_day(value: object) -> object:
    # Pydantic would also take a number of seconds or a date with a time.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise PydanticCustomError("not_a_date", "A date looks like 2026-12-01.")
    return value


# Never a number in JSON: that would be a floating-point number.
AmountText = Annotated[str, StringConstraints(pattern=r"^-?[0-9]{1,15}(\.[0-9]{1,4})?$")]
Day = Annotated[date, BeforeValidator(_only_a_day)]
OneValue = Annotated[str, StringConstraints(max_length=200)]


class _Written(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ValuesCondition(_Written):
    """The row has one of these values. Payees and accounts are given by their IDs."""

    field: Literal[
        ValueField.PAYEE,
        ValueField.MERCHANT_TYPE,
        ValueField.ACCOUNT,
        ValueField.TRANSACTION_TYPE,
        ValueField.CURRENCY,
    ]
    values: list[OneValue]

    def read(self) -> Condition:
        """Return the condition. Raise WrongRuleError."""
        return OneOf(self.field, tuple(self.values))

    @classmethod
    def write(cls, condition: OneOf) -> Self:
        """Return the form of a condition."""
        return cls(field=condition.about, values=list(condition.values))


class TextCondition(_Written):
    """A text of the row fits one of these, compared as for payees."""

    field: Literal[TextField.ORIGINAL_TEXT, TextField.CLEANED_TEXT]
    op: TextMatch
    values: list[OneValue]

    def read(self) -> Condition:
        """Return the condition. Raise WrongRuleError."""
        return TextIs(self.field, self.op, tuple(self.values))

    @classmethod
    def write(cls, condition: TextIs) -> Self:
        """Return the form of a condition."""
        return cls(field=condition.about, op=condition.match, values=list(condition.values))


class AmountCondition(_Written):
    """The amount of the row is within a limit, which counts only in its own currency."""

    field: Literal[AmountField.AMOUNT, AmountField.EXPENSE_AMOUNT]
    op: AmountTest
    currency: OneValue
    value: AmountText
    # Only for "between".
    upper: AmountText | None = None

    def read(self) -> Condition:
        """Return the condition. Raise WrongRuleError."""
        upper = None if self.upper is None else Decimal(self.upper)
        return AmountIs(self.field, self.op, self.currency, Decimal(self.value), upper)

    @classmethod
    def write(cls, condition: AmountIs) -> Self:
        """Return the form of a condition."""
        return cls(
            field=condition.about,
            op=condition.test,
            currency=condition.currency,
            value=str(condition.value),
            upper=None if condition.upper is None else str(condition.upper),
        )


class DateCondition(_Written):
    """The date of the row."""

    field: Literal["date"]
    op: DateTest
    value: Day
    # Only for "between".
    upper: Day | None = None

    def read(self) -> Condition:
        """Return the condition. Raise WrongRuleError."""
        return DateIs(self.op, self.value, self.upper)

    @classmethod
    def write(cls, condition: DateIs) -> Self:
        """Return the form of a condition."""
        # As texts, because only those are accepted.
        upper = None if condition.upper is None else condition.upper.isoformat()
        return cls.model_validate(
            {
                "field": "date",
                "op": condition.test,
                "value": condition.value.isoformat(),
                "upper": upper,
            }
        )


type WrittenCondition = Annotated[
    ValuesCondition | TextCondition | AmountCondition | DateCondition,
    Field(discriminator="field"),
]

_JSON: TypeAdapter[list[WrittenCondition]] = TypeAdapter(list[WrittenCondition])


def read_conditions(written: Iterable[WrittenCondition]) -> tuple[Condition, ...]:
    """Return the conditions. Raise WrongRuleError with the place of the wrong one."""
    conditions = []
    for place, one in enumerate(written):
        try:
            conditions.append(one.read())
        except WrongRuleError as error:
            error.place = place
            raise
    return tuple(conditions)


def write_conditions(conditions: Iterable[Condition]) -> list[WrittenCondition]:
    """Return the form of the conditions in the API."""
    return [_write(one) for one in conditions]


def conditions_from_json(text: str) -> tuple[Condition, ...]:
    """Return the conditions as they were saved."""
    return read_conditions(_JSON.validate_json(text))


def conditions_as_json(conditions: Iterable[Condition]) -> str:
    """Return the conditions as they are saved."""
    written = _JSON.dump_json(write_conditions(conditions), exclude_none=True)
    return written.decode()


def _write(condition: Condition) -> WrittenCondition:
    match condition:
        case OneOf():
            return ValuesCondition.write(condition)
        case TextIs():
            return TextCondition.write(condition)
        case AmountIs():
            return AmountCondition.write(condition)
        case DateIs():
            return DateCondition.write(condition)


@dataclass(frozen=True)
class NewRule:
    """A rule as the user enters it."""

    name: str = field(repr=False)
    # None: a general rule.
    account_id: str | None
    conditions: tuple[Condition, ...]
    category_id: str
    priority: RulePriority = RulePriority.NORMAL
    mode: RuleMode = RuleMode.SUGGEST
    is_active: bool = True

    def ids_of(self, about: ValueField) -> set[str]:
        """Return the values of all conditions about payees, or about accounts."""
        return {
            value
            for one in self.conditions
            if isinstance(one, OneOf) and one.about is about
            for value in one.values
        }

    def checked(self, category: PossibleCategory, rule_id: str = "") -> Rule:
        """Return the rule for the calculation. Raise WrongRuleError."""
        return Rule(
            id=rule_id,
            conditions=self.conditions,
            category=category,
            account_id=self.account_id,
            priority=self.priority,
            mode=self.mode,
            is_active=self.is_active,
        )


@dataclass(frozen=True)
class SavedRule(NewRule):
    """A saved rule."""

    id: str = ""
    # Grows with every change, so that an outdated page cannot overwrite a newer change.
    revision: int = 1


@dataclass(frozen=True)
class RowRules:
    """The rules that win for a row, and what they do to it."""

    # Several of the same rank can agree or disagree. By name.
    rules: tuple[SavedRule, ...]
    effect: RuleEffect

    @property
    def category(self) -> RowCategory:
        """Return the category that they give the row, if a purchase does not come first."""
        ids = tuple(dict.fromkeys(one.category_id for one in self.rules))
        if self.effect is RuleEffect.ARCHIVED:
            return RowCategory(CategoryReason.RULE_ARCHIVED)
        if len(ids) > 1:
            return RowCategory(CategoryReason.SEVERAL_RULES, ids)
        return RowCategory(CategoryReason.RULE, ids)


class RulesInUse:
    """Finds the rules for a row."""

    def __init__(
        self,
        rules: Iterable[SavedRule],
        categories: Mapping[str, PossibleCategory],
        payees: Mapping[str, Payee],
    ) -> None:
        """Ignore a rule whose category was deleted a moment ago.

        payees are those that the rules know, by the ID that the rows have for them.
        """
        self._saved = {one.id: one for one in rules}
        self._rules = [
            one.checked(categories[one.category_id], one.id)
            for one in self._saved.values()
            if one.category_id in categories
        ]
        self._payees = payees

    def of(
        self,
        account_id: str,
        transaction: BankTransaction,
        payee_id: str | None,
        *,
        asks_each_time: bool,
    ) -> RowRules | None:
        """Return the rules for a row, or None."""
        if not self._rules:
            return None
        payee = self._payees.get(payee_id or "")
        row = RuleRow(
            account_id=account_id,
            type=transaction.type_decision.type,
            currency=transaction.currency_code,
            amount=transaction.amount,
            day=transaction.date,
            original_text=transaction.original_text,
            cleaned_text=transaction.cleaned_text,
            payee_id=payee.id if payee else None,
            merchant_type=payee.merchant_type if payee else None,
            asks_each_time=asks_each_time,
        )
        if (found := apply_rules(self._rules, row)) is None:
            return None
        winners = sorted((self._saved[one.id] for one in found.rules), key=lambda one: one.name)
        return RowRules(tuple(winners), found.effect)


class RuleChange(TypedDict, total=False):
    """What to change in a rule."""

    name: str
    account_id: str | None
    conditions: tuple[Condition, ...]
    category_id: str
    priority: RulePriority
    mode: RuleMode
    is_active: bool


class RuleNotFoundError(Exception):
    """The user has no such rule."""


class RuleNameTakenError(Exception):
    """Another rule has this name already, perhaps written with other capitals."""


class PayeeUsedByRuleError(Exception):
    """A rule has a condition about the payee, so the payee cannot be deleted."""

    def __init__(self, names: Sequence[str]) -> None:
        """Keep the names of the rules. They are not in the message, which can be logged."""
        super().__init__()
        self.names = tuple(names)
