"""Rules: conditions, limits and which rule wins (Engine Design, section 7). Invented names."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from itertools import permutations

import pytest

from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import TextMatch
from transaction_classification.core.review import PossibleCategory
from transaction_classification.core.rules import (
    MOST_CONDITIONS,
    MOST_VALUES,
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
    RuleProblem,
    RuleRow,
    TextField,
    TextIs,
    ValueField,
    WrongRuleError,
    apply_rules,
)
from transaction_classification.core.types import TransactionType

SNACKS = PossibleCategory("snacks", CategoryKind.EXPENSE, is_active=True)
BEAUTY = PossibleCategory("beauty", CategoryKind.EXPENSE, is_active=True)
PAY = PossibleCategory("pay", CategoryKind.INCOME, is_active=True)
OWN = PossibleCategory("own", CategoryKind.TRANSFER, is_active=True)

GAS_STATION = OneOf(ValueField.MERCHANT_TYPE, ("gas_station",))
SPENDING = OneOf(ValueField.TRANSACTION_TYPE, ("expense",))


def expense(test: AmountTest, value: str, upper: str | None = None) -> AmountIs:
    """Return a limit in CAD for spending."""
    top = None if upper is None else Decimal(upper)
    return AmountIs(AmountField.EXPENSE_AMOUNT, test, "CAD", Decimal(value), top)


UNDER_15 = expense(AmountTest.LESS_THAN, "15.00")

ROW = RuleRow(
    account_id="card",
    type=TransactionType.EXPENSE,
    currency="CAD",
    amount=Decimal("-8.75"),
    day=date(2026, 12, 9),
    original_text="POS MERCHANDISE  Example Gas #1234",
    cleaned_text="example gas",
    payee_id="payee-gas",
    merchant_type=MerchantType.GAS_STATION,
)


def rule(
    rule_id: str = "a",
    *conditions: Condition,
    category: PossibleCategory = SNACKS,
    account_id: str | None = None,
    priority: RulePriority = RulePriority.NORMAL,
    mode: RuleMode = RuleMode.SUGGEST,
) -> Rule:
    """Return a rule that fits the row, unless other conditions are given."""
    return Rule(rule_id, conditions or (GAS_STATION,), category, account_id, priority, mode)


def fits(condition: Condition, row: RuleRow = ROW) -> bool:
    """Say whether the condition is met."""
    return condition.fits(row)


def effect(*rules: Rule, row: RuleRow = ROW) -> RuleEffect | None:
    """Return what the rules do to the row, in every order of the rules."""
    results = [apply_rules(one, row) for one in permutations(rules)]
    assert all(one == results[0] for one in results)
    return None if results[0] is None else results[0].effect


def winners(*rules: Rule, row: RuleRow = ROW) -> list[str]:
    """Return the IDs of the rules that decide."""
    result = apply_rules(rules, row)
    return [] if result is None else [one.id for one in result.rules]


def problem_of(make: object) -> RuleProblem:
    """Return why something cannot be made."""
    assert callable(make)
    with pytest.raises(WrongRuleError) as caught:
        make()
    assert str(caught.value) == caught.value.problem.value  # no text and no amount of the rule
    return caught.value.problem


# CE-03 and TAX-05: the gas station.


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        ("-8.75", "CAD", ["a"]),
        ("-14.99", "CAD", ["a"]),
        ("-15.00", "CAD", []),
        ("-15", "CAD", []),
        ("-60.00", "CAD", []),
        ("-8.75", "USD", []),
    ],
)
def test_ce03_a_small_purchase_at_a_gas_station(
    amount: str, currency: str, expected: list[str]
) -> None:
    """The limit itself is not included in "less than", and it counts only in its currency."""
    row = replace(ROW, amount=Decimal(amount), currency=currency)
    assert winners(rule("a", GAS_STATION, SPENDING, UNDER_15), row=row) == expected


@pytest.mark.parametrize(
    ("test", "met"),
    [
        (AmountTest.EQUALS, [False, True, False]),
        (AmountTest.LESS_THAN, [True, False, False]),
        (AmountTest.AT_MOST, [True, True, False]),
        (AmountTest.MORE_THAN, [False, False, True]),
        (AmountTest.AT_LEAST, [False, True, True]),
    ],
)
def test_tax05_exactly_at_a_limit(test: AmountTest, met: list[bool]) -> None:
    """Every limit just below, exactly at and just above its number."""
    rows = [replace(ROW, amount=Decimal(one)) for one in ("-49.99", "-50.00", "-50.01")]
    assert [fits(expense(test, "50.00"), one) for one in rows] == met
    dollars = [replace(one, currency="USD") for one in rows]
    assert not any(fits(expense(test, "50.00"), one) for one in dollars)


def test_between_includes_both_ends() -> None:
    """From 10.00 to 20.00."""
    amounts = ("-9.99", "-10.00", "-20.00", "-20.01")
    rows = [replace(ROW, amount=Decimal(one)) for one in amounts]
    between = expense(AmountTest.BETWEEN, "10.00", "20.00")
    assert [fits(between, one) for one in rows] == [False, True, True, False]


def test_two_rules_for_a_drugstore_leave_no_gap() -> None:
    """Less than 50.00 and 50.00 or more: exactly one rule applies to every purchase."""
    small = rule("small", expense(AmountTest.LESS_THAN, "50.00"))
    large = rule("large", expense(AmountTest.AT_LEAST, "50.00"), category=BEAUTY)
    found = [
        winners(small, large, row=replace(ROW, amount=Decimal(one)))
        for one in ("-0.01", "-49.99", "-50.00", "-250.00")
    ]
    assert found == [["small"], ["small"], ["large"], ["large"]]


def test_the_signed_amount_counts_for_every_type() -> None:
    """Money out is negative, so "less than -100" is a large payment."""
    limit = AmountIs(AmountField.AMOUNT, AmountTest.LESS_THAN, "CAD", Decimal(-100))
    rows = [replace(ROW, amount=Decimal(one)) for one in ("-100.01", "-100", "100.01")]
    assert [fits(limit, one) for one in rows] == [True, False, False]


# CE-04 and decision 7: types.


@pytest.mark.parametrize("row_type", [one for one in TransactionType if one != "expense"])
def test_ce04_no_other_type_matches_a_limit_for_spending(row_type: TransactionType) -> None:
    """Also a refund and a transfer of the same amount have none."""
    assert not fits(UNDER_15, replace(ROW, type=row_type))
    assert not fits(UNDER_15, replace(ROW, type=row_type, amount=Decimal("8.75")))


@pytest.mark.parametrize("kind", list(CategoryKind))
@pytest.mark.parametrize("row_type", [TransactionType.TRANSFER_CANDIDATE, TransactionType.UNKNOWN])
def test_no_rule_applies_to_a_possible_transfer(
    kind: CategoryKind, row_type: TransactionType
) -> None:
    """So a transfer never becomes spending because of a rule."""
    category = PossibleCategory("any", kind, is_active=True)
    if kind is CategoryKind.TRANSFER:
        assert problem_of(lambda: rule(category=category)) is RuleProblem.UNSUITABLE_CATEGORY
        return
    row = replace(ROW, type=row_type)
    assert effect(rule(category=category, mode=RuleMode.AUTOMATIC), row=row) is None


def test_a_rule_applies_only_if_its_category_suits_the_type() -> None:
    """Income gets no category for spending, and a refund never one for income."""
    income = replace(ROW, type=TransactionType.INCOME, amount=Decimal("8.75"))
    refund = replace(income, type=TransactionType.REFUND)
    assert [winners(rule(category=PAY), row=one) for one in (income, refund, ROW)] == [
        ["a"],
        [],
        [],
    ]
    assert [winners(rule(), row=one) for one in (income, refund, ROW)] == [[], ["a"], ["a"]]
    # Income is money in. A layout that says otherwise gets no category.
    assert winners(rule(category=PAY), row=replace(income, amount=Decimal("-8.75"))) == []


# CE-05 and CE-06: which rule wins.


def test_ce05_a_rule_for_the_account_comes_first() -> None:
    """Also with a lower priority than the general one."""
    general = rule("general", priority=RulePriority.HIGH)
    of_card = rule("card", category=BEAUTY, account_id="card", priority=RulePriority.LOW)
    of_other = rule("other", account_id="savings", priority=RulePriority.HIGH)
    assert winners(general, of_card, of_other) == ["card"]
    assert winners(general, of_other) == ["general"]


def test_ce05_then_the_priority_decides() -> None:
    """High, normal, low."""
    rules = [rule(one.value, priority=one) for one in RulePriority]
    assert winners(*reversed(rules)) == ["high"]
    assert winners(*rules[1:]) == ["normal"]
    assert winners(*rules[2:]) == ["low"]


def test_ce06_equal_rank_with_different_categories() -> None:
    """The row goes to review with both, and no lower rule is tried."""
    rules = [
        rule("b", category=BEAUTY, mode=RuleMode.AUTOMATIC),
        rule("a", mode=RuleMode.AUTOMATIC),
        rule("low", priority=RulePriority.LOW, mode=RuleMode.AUTOMATIC),
    ]
    assert effect(*rules) is RuleEffect.DISAGREE
    result = apply_rules(rules, ROW)
    assert result is not None
    assert result.category_ids == ("snacks", "beauty")


def test_ce06_equal_rank_with_the_same_category() -> None:
    """Ready only if all of them are automatic."""
    first, second = (rule(one, mode=RuleMode.AUTOMATIC) for one in "ab")
    assert effect(first, second) is RuleEffect.READY
    assert effect(first, replace(second, mode=RuleMode.SUGGEST)) is RuleEffect.SUGGESTED
    result = apply_rules([second, first], ROW)
    assert result is not None
    assert (result.category_ids, [one.id for one in result.rules]) == (("snacks",), ["a", "b"])


# CE-07: missing values and broken rules.


@pytest.mark.parametrize(
    ("condition", "row"),
    [
        (OneOf(ValueField.PAYEE, ("payee-gas",)), replace(ROW, payee_id=None)),
        (GAS_STATION, replace(ROW, merchant_type=None)),
    ],
)
def test_ce07_a_missing_value_meets_no_condition(condition: OneOf, row: RuleRow) -> None:
    """A payee needs no merchant type, and then no condition about it is met."""
    assert fits(condition)
    assert not fits(condition, row)
    assert effect(rule("a", condition, SPENDING), row=row) is None


@pytest.mark.parametrize(
    ("make", "problem"),
    [
        (lambda: Rule("a", (), SNACKS), RuleProblem.NO_CONDITIONS),
        (
            lambda: rule("a", *[SPENDING] * (MOST_CONDITIONS + 1)),
            RuleProblem.TOO_MANY_CONDITIONS,
        ),
        (lambda: OneOf(ValueField.PAYEE, ()), RuleProblem.NO_VALUES),
        (lambda: OneOf(ValueField.PAYEE, ("",)), RuleProblem.UNKNOWN_VALUE),
        (
            lambda: OneOf(ValueField.PAYEE, tuple(map(str, range(MOST_VALUES + 1)))),
            RuleProblem.TOO_MANY_VALUES,
        ),
        (lambda: OneOf(ValueField.MERCHANT_TYPE, ("gas",)), RuleProblem.UNKNOWN_VALUE),
        (lambda: OneOf(ValueField.TRANSACTION_TYPE, ("unknown",)), RuleProblem.UNKNOWN_VALUE),
        (
            lambda: OneOf(ValueField.TRANSACTION_TYPE, ("expense", "transfer_candidate")),
            RuleProblem.UNKNOWN_VALUE,
        ),
        (lambda: OneOf(ValueField.CURRENCY, ("cad",)), RuleProblem.WRONG_CURRENCY),
        (
            lambda: AmountIs(AmountField.AMOUNT, AmountTest.EQUALS, "", Decimal(5)),
            RuleProblem.WRONG_CURRENCY,
        ),
        (lambda: expense(AmountTest.LESS_THAN, "NaN"), RuleProblem.WRONG_AMOUNT),
        (lambda: expense(AmountTest.LESS_THAN, "Infinity"), RuleProblem.WRONG_AMOUNT),
        (lambda: expense(AmountTest.MORE_THAN, "-5"), RuleProblem.WRONG_AMOUNT),
        (lambda: expense(AmountTest.LESS_THAN, "0"), RuleProblem.WRONG_AMOUNT),
        (lambda: expense(AmountTest.BETWEEN, "0", "0"), RuleProblem.WRONG_AMOUNT),
        (lambda: expense(AmountTest.BETWEEN, "5"), RuleProblem.WRONG_RANGE),
        (lambda: expense(AmountTest.BETWEEN, "5", "4"), RuleProblem.WRONG_RANGE),
        (lambda: expense(AmountTest.LESS_THAN, "5", "6"), RuleProblem.WRONG_RANGE),
        (
            lambda: DateIs(DateTest.BETWEEN, date(2026, 12, 9), date(2026, 12, 8)),
            RuleProblem.WRONG_RANGE,
        ),
        (
            lambda: TextIs(TextField.CLEANED_TEXT, TextMatch.EXACT, ("  ",)),
            RuleProblem.TEXT_TOO_SHORT,
        ),
        (
            lambda: TextIs(TextField.CLEANED_TEXT, TextMatch.CONTAINS, ("gas", "x")),
            RuleProblem.TEXT_TOO_SHORT,
        ),
        (lambda: rule("a", SPENDING, category=PAY), RuleProblem.UNSUITABLE_CATEGORY),
        (lambda: rule(category=OWN), RuleProblem.UNSUITABLE_CATEGORY),
    ],
)
def test_ce07_a_broken_rule_is_refused(make: object, problem: RuleProblem) -> None:
    """With a reason that has nothing from the rule in it."""
    assert problem_of(make) is problem


def test_the_most_conditions_and_values_are_allowed() -> None:
    """The limits themselves are included."""
    many = OneOf(ValueField.PAYEE, ("payee-gas", *map(str, range(MOST_VALUES - 1))))
    assert winners(rule("a", *[many] * MOST_CONDITIONS)) == ["a"]


def test_a_limit_can_start_at_zero() -> None:
    """From 0.00 to 10.00 is a range that a user would write."""
    assert fits(expense(AmountTest.BETWEEN, "0", "10.00"))


# CE-10 and the decisions about what makes a row ready.


def test_ce10_only_an_automatic_rule_makes_a_row_ready() -> None:
    """A new rule only suggests."""
    assert Rule("a", (GAS_STATION,), SNACKS).mode is RuleMode.SUGGEST
    assert effect(rule()) is RuleEffect.SUGGESTED
    assert effect(rule(mode=RuleMode.AUTOMATIC)) is RuleEffect.READY


def test_a_payee_that_is_asked_about_each_time_is_never_ready() -> None:
    """The rule still fills in the category."""
    row = replace(ROW, asks_each_time=True)
    assert effect(rule(mode=RuleMode.AUTOMATIC), row=row) is RuleEffect.ASKS_EACH_TIME
    assert effect(rule(), row=row) is RuleEffect.SUGGESTED


def test_an_archived_category_lets_no_lower_rule_decide() -> None:
    """The row stays in review and can say why."""
    archived = rule("a", category=replace(SNACKS, is_active=False), priority=RulePriority.HIGH)
    lower = rule("b", category=BEAUTY, mode=RuleMode.AUTOMATIC)
    assert effect(archived, lower) is RuleEffect.ARCHIVED
    assert effect(replace(archived, mode=RuleMode.AUTOMATIC), lower) is RuleEffect.ARCHIVED
    # Of the same rank, the user chooses between them.
    assert effect(replace(archived, priority=lower.priority), lower) is RuleEffect.DISAGREE


def test_a_rule_that_is_switched_off_does_nothing() -> None:
    """Then the next one counts."""
    off = replace(rule("a", priority=RulePriority.HIGH), is_enabled=False)
    assert effect(off) is None
    assert winners(off, rule("b")) == ["b"]


# Conditions.


def test_all_conditions_must_be_met() -> None:
    """One that is not met is enough to leave the rule out."""
    other = OneOf(ValueField.PAYEE, ("payee-other",))
    assert winners(rule("a", GAS_STATION, SPENDING)) == ["a"]
    assert winners(rule("a", GAS_STATION, other)) == []
    assert winners(rule("a", other, GAS_STATION)) == []


@pytest.mark.parametrize(
    ("name", "value", "other"),
    [
        (ValueField.PAYEE, "payee-gas", "payee-other"),
        (ValueField.MERCHANT_TYPE, "gas_station", "drugstore"),
        (ValueField.ACCOUNT, "card", "savings"),
        (ValueField.TRANSACTION_TYPE, "expense", "refund"),
        (ValueField.CURRENCY, "CAD", "USD"),
    ],
)
def test_one_of_several_values_is_enough(name: ValueField, value: str, other: str) -> None:
    """For example payee A or B."""
    assert fits(OneOf(name, (other, value)))
    assert not fits(OneOf(name, (other,)))


@pytest.mark.parametrize(
    ("match", "text", "expected"),
    [
        (TextMatch.EXACT, " Example  GAS ", True),
        (TextMatch.EXACT, "example", False),
        (TextMatch.PREFIX, "examp", True),  # five characters can end inside a word
        (TextMatch.PREFIX, "exam", False),
        (TextMatch.PREFIX, "gas", False),
        (TextMatch.CONTAINS, "gas", True),
        (TextMatch.CONTAINS, "xample", False),
    ],
)
def test_texts_are_compared_as_for_payees(match: TextMatch, text: str, *, expected: bool) -> None:
    """Whole words for "contains" and for starts of 2 to 4 characters."""
    assert fits(TextIs(TextField.CLEANED_TEXT, match, ("other store", text))) is expected


def test_a_short_start_can_be_a_whole_word() -> None:
    """As for payees, a space or the end must follow."""
    short = TextIs(TextField.CLEANED_TEXT, TextMatch.PREFIX, ("mac",))
    texts = ("mac", "mac store", "macys")
    assert [fits(short, replace(ROW, cleaned_text=one)) for one in texts] == [True, True, False]


def test_the_original_text_has_what_was_cleaned_away() -> None:
    """The bank's words and numbers. Case and extra spaces do not count here either."""
    words = ("pos merchandise example",)
    assert fits(TextIs(TextField.ORIGINAL_TEXT, TextMatch.PREFIX, words))
    assert not fits(TextIs(TextField.CLEANED_TEXT, TextMatch.PREFIX, words))


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        (DateIs(DateTest.EQUALS, date(2026, 12, 9)), [False, True, False]),
        (DateIs(DateTest.BEFORE, date(2026, 12, 9)), [True, False, False]),
        (DateIs(DateTest.AFTER, date(2026, 12, 9)), [False, False, True]),
        (DateIs(DateTest.BETWEEN, date(2026, 12, 8), date(2026, 12, 9)), [True, True, False]),
    ],
)
def test_dates(condition: DateIs, expected: list[bool]) -> None:
    """The day itself is not before or after."""
    rows = [replace(ROW, day=date(2026, 12, one)) for one in (8, 9, 10)]
    assert [fits(condition, one) for one in rows] == expected


def test_no_text_or_amount_is_shown_in_a_message() -> None:
    """They can name a person or show a habit (Security Design, section 4)."""
    text = TextIs(TextField.ORIGINAL_TEXT, TextMatch.EXACT, ("invented person",))
    shown = repr(rule("a", text, UNDER_15)) + repr(ROW)
    assert not any(one in shown for one in ("invented", "15.00", "8.75", "xample"))


def test_merchant_type_keys_never_change() -> None:
    """They are saved with payees and rules, so this list may only grow."""
    keys = (
        "groceries convenience_store restaurant fast_food cafe liquor_store cannabis_store "
        "gas_station car_service parking_and_tolls public_transport drugstore "
        "health_care beauty_supplies personal_care clothing "
        "hardware_store furniture electronics books_and_hobbies sports pet_store "
        "department_store online_store travel entertainment subscriptions utilities "
        "insurance_and_finance"
    )
    assert [one.value for one in MerchantType] == keys.split()
