"""The type of a transaction from patterns and fallback: FIN-16 and CE-04 (Engine Design 4.1).

Runs without files, database or network. All texts are invented.
"""

from decimal import Decimal

import pytest

from transaction_classification.core.types import (
    Direction,
    PatternField,
    PatternTest,
    TransactionType,
    TypeDecision,
    TypeFallback,
    TypePattern,
    TypeSource,
    decide_type,
)

TEXT, CATEGORY = PatternField.ORIGINAL_DESCRIPTION, PatternField.BANK_CATEGORY
STARTS, EQUALS = PatternTest.STARTS_WITH, PatternTest.EQUALS
OUT, IN = Direction.MONEY_OUT, Direction.MONEY_IN
T = TransactionType

REFUND = TypePattern(TEXT, STARTS, "SHOP REFUND", T.REFUND)
SHOP = TypePattern(TEXT, STARTS, "SHOP", T.FEE)
CASH = TypePattern(CATEGORY, EQUALS, "Cash", T.TRANSFER_CANDIDATE)
SALARY = TypePattern(CATEGORY, EQUALS, "Salary", T.INCOME, IN)
DEFAULT = TypeFallback()


def decide(
    amount: str,
    text: str = "EXAMPLE STORE",
    category: str | None = None,
    patterns: tuple[TypePattern, ...] = (REFUND, SHOP, CASH, SALARY),
    fallback: TypeFallback = DEFAULT,
) -> TypeDecision:
    return decide_type(Decimal(amount), text, category, patterns, fallback)


# --- FIN-16: the order, shown on the row


def test_the_first_pattern_that_fits_decides() -> None:
    decision = decide("5.00", "SHOP REFUND EXAMPLE")

    assert decision == TypeDecision(T.REFUND, TypeSource.PROFILE_PATTERN, IN, REFUND)
    assert not decision.is_assumed
    assert decide("5.00", "SHOP REFUND EXAMPLE", patterns=(SHOP, REFUND)).pattern == SHOP


def test_a_pattern_comes_before_the_fallback() -> None:
    fallback = TypeFallback(T.EXPENSE, T.INCOME)

    assert decide("-5.00", "SHOP EXAMPLE", fallback=fallback).type is T.FEE
    assert decide("5.00", "OTHER", "Cash", fallback=fallback).type is T.TRANSFER_CANDIDATE


@pytest.mark.parametrize(
    ("amount", "fallback", "expected", "direction"),
    [
        ("-0.01", TypeFallback(), T.EXPENSE, OUT),
        ("0.01", TypeFallback(), T.UNKNOWN, IN),
        ("-12.00", TypeFallback(T.EXPENSE, T.INCOME), T.EXPENSE, OUT),
        ("12.00", TypeFallback(T.EXPENSE, T.INCOME), T.INCOME, IN),
        ("-12.00", TypeFallback(T.UNKNOWN, T.UNKNOWN), T.UNKNOWN, OUT),
    ],
)
def test_without_a_pattern_the_fallback_follows_the_direction_and_is_assumed(
    amount: str, fallback: TypeFallback, expected: T, direction: Direction
) -> None:
    decision = decide(amount, fallback=fallback)

    assert decision == TypeDecision(expected, TypeSource.FALLBACK, direction)
    assert decision.is_assumed


@pytest.mark.parametrize("amount", ["0", "0.00", "-0.00"])
def test_a_zero_amount_is_always_unknown(amount: str) -> None:
    decision = decide(amount, "SHOP REFUND", "Cash", fallback=TypeFallback(T.EXPENSE, T.INCOME))

    assert decision == TypeDecision(T.UNKNOWN, TypeSource.ZERO_AMOUNT, None)
    assert not decision.is_assumed


# --- How a pattern compares


@pytest.mark.parametrize(
    "text", ["SHOP REFUND", " shop refund 12", "Shop Refund\t", "SHOP REFUNDS"]
)
def test_starts_with_ignores_case_and_the_ends(text: str) -> None:
    assert decide("1.00", text).type is T.REFUND


@pytest.mark.parametrize("text", ["SHOP  REFUND", "XSHOP REFUND", "REFUND SHOP"])
def test_starts_with_keeps_inner_spaces_and_the_start(text: str) -> None:
    assert decide("1.00", text, patterns=(REFUND,)).source is TypeSource.FALLBACK


def test_the_same_letters_in_another_unicode_form_fit() -> None:
    pattern = TypePattern(TEXT, STARTS, "CAF\u00c9", T.EXPENSE)  # É as one character

    assert decide("1.00", "CAFE\u0301 EXAMPLE", patterns=(pattern,)).pattern == pattern


@pytest.mark.parametrize(
    ("category", "fits"), [("Cash", True), (" cash ", True), ("Cashback", False)]
)
def test_equals_needs_the_whole_text(category: str, fits: bool) -> None:
    assert (decide("-1.00", "OTHER", category).pattern == CASH) is fits


def test_a_missing_category_is_not_a_match() -> None:
    empty = TypePattern(CATEGORY, EQUALS, "", T.INCOME)

    assert decide("1.00", "", None, patterns=(empty, CASH)).source is TypeSource.FALLBACK


def test_a_pattern_looks_only_at_its_own_field() -> None:
    assert decide("1.00", "Cash", None).source is TypeSource.FALLBACK
    assert decide("1.00", "OTHER", "SHOP REFUND").source is TypeSource.FALLBACK


def test_a_pattern_for_one_direction_does_not_fit_the_other() -> None:
    assert decide("100.00", "PAY", "Salary").type is T.INCOME
    assert decide("-100.00", "PAY", "Salary") == TypeDecision(T.EXPENSE, TypeSource.FALLBACK, OUT)


# --- CE-04: transfers and refunds are not spending by mistake


@pytest.mark.parametrize(
    ("pattern", "amount"),
    [
        (TypePattern(TEXT, STARTS, "MOVE TO SAVINGS", T.TRANSFER_CANDIDATE), "-50.00"),
        (TypePattern(TEXT, STARTS, "MOVE TO SAVINGS", T.TRANSFER_CANDIDATE), "50.00"),
        (TypePattern(TEXT, STARTS, "MOVE TO SAVINGS", T.REFUND), "50.00"),
    ],
)
def test_a_matched_transfer_or_refund_is_never_spending_or_income(
    pattern: TypePattern, amount: str
) -> None:
    decision = decide(
        amount, "MOVE TO SAVINGS 1", patterns=(pattern,), fallback=TypeFallback(T.EXPENSE, T.INCOME)
    )

    assert decision.type is pattern.type
    assert decision.type not in {T.EXPENSE, T.INCOME}
