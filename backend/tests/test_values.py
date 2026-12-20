"""Exact amounts and dates: FIN-02, and the dates of FIN-04."""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.core.values import (
    DateFormat,
    ValueProblem,
    WrongValueError,
    parse_amount,
    parse_date,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("41.23", "41.23"),
        ("-41.23", "-41.23"),
        ("+41.23", "41.23"),
        (" 12.60 ", "12.60"),
        ("1234.56", "1234.56"),
        ("5", "5.00"),
        ("5.1", "5.10"),
        (".50", "0.50"),
        ("007.00", "7.00"),
        ("0.00", "0.00"),
        ("-0.00", "0.00"),
        ("0.01", "0.01"),
        ("999999999999.99", "999999999999.99"),
        ("-999999999999.99", "-999999999999.99"),
    ],
)
def test_an_amount_is_exact(text: str, expected: str) -> None:
    # As text, because Decimal("5") == Decimal("5.00") and the number needs the decimals.
    assert str(parse_amount(text, 2)) == expected


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        *((text, ValueProblem.NOT_AN_AMOUNT) for text in ("", " ", "-", ".", "5.", "abc")),
        *((text, ValueProblem.NOT_AN_AMOUNT) for text in ("1,234.56", "1.234,56", "41,23")),
        *((text, ValueProblem.NOT_AN_AMOUNT) for text in ("1e5", "NaN", "Infinity", "1_000")),
        *((text, ValueProblem.NOT_AN_AMOUNT) for text in ("$5.00", "(5.00)", "5.00-", "- 5.00")),
        *((text, ValueProblem.NOT_AN_AMOUNT) for text in ("--5.00", "1 000.00", "\u0661\u0662")),
        *((text, ValueProblem.TOO_MANY_DECIMALS) for text in ("1.234", "1.000", "0.001")),
        ("1000000000000.00", ValueProblem.AMOUNT_TOO_LARGE),
    ],
)
def test_anything_else_is_refused_and_not_repeated(text: str, problem: ValueProblem) -> None:
    with pytest.raises(WrongValueError) as error:
        parse_amount(text, 2)

    assert error.value.problem is problem
    assert str(error.value) == problem.value


@pytest.mark.parametrize(
    ("text", "expected"),
    [("41,23", "41.23"), ("-1234,5", "-1234.50"), ("5", "5.00"), (",50", "0.50")],
)
def test_the_decimal_character_is_given(text: str, expected: str) -> None:
    assert str(parse_amount(text, 2, ",")) == expected


@pytest.mark.parametrize("text", ["41.23", "1.234", "1.234,56", "1,234.56", "1,2,3", "5,"])
def test_the_other_decimal_character_is_never_accepted(text: str) -> None:
    with pytest.raises(WrongValueError) as error:
        parse_amount(text, 2, ",")

    assert error.value.problem is ValueProblem.NOT_AN_AMOUNT


def test_the_number_of_decimals_depends_on_the_currency() -> None:
    assert str(parse_amount("500", 0)) == "500"
    assert str(parse_amount("1.234", 3)) == "1.234"
    with pytest.raises(WrongValueError):
        parse_amount("500.0", 0)


@given(st.integers(-(10**14) + 1, 10**14 - 1))
def test_every_number_of_cents_stays_the_same(cents: int) -> None:
    amount = Decimal(cents).scaleb(-2)

    assert str(parse_amount(f"{amount:.2f}", 2)) == f"{amount:.2f}"


@given(st.text(alphabet="0123456789.,+-eE_ ", max_size=12))
def test_a_text_is_read_exactly_or_refused(text: str) -> None:
    try:
        amount = parse_amount(text, 2)
    except WrongValueError:
        return
    assert amount == Decimal(text.strip())


@pytest.mark.parametrize(
    ("text", "date_format", "expected"),
    [
        ("2026-12-01", "YYYY-MM-DD", date(2026, 12, 1)),
        ("10/02/2026", "MM/DD/YYYY", date(2026, 10, 2)),
        ("10/02/2026", "DD/MM/YYYY", date(2026, 2, 10)),
        ("10.02.2026", "DD.MM.YYYY", date(2026, 2, 10)),
        (" 2028-02-29 ", "YYYY-MM-DD", date(2028, 2, 29)),
    ],
)
def test_a_date_is_read_in_the_given_format(text: str, date_format: str, expected: date) -> None:
    assert parse_date(text, DateFormat(date_format)) == expected


@pytest.mark.parametrize(
    ("text", "date_format"),
    [
        ("", "YYYY-MM-DD"),
        ("2026-02-30", "YYYY-MM-DD"),
        ("2026-12-1", "YYYY-MM-DD"),
        ("2026/12/01", "YYYY-MM-DD"),
        ("2026-12-01T10:00", "YYYY-MM-DD"),
        ("0026-12-01", "YYYY-MM-DD"),
        ("12/01/26", "MM/DD/YYYY"),
        ("13/01/2026", "MM/DD/YYYY"),  # never tried the other way round
        ("01/13/2026", "DD/MM/YYYY"),
        ("10x02x2026", "DD.MM.YYYY"),
        ("\u0662\u0660\u0662\u0666-12-01", "YYYY-MM-DD"),
    ],
)
def test_a_wrong_date_is_refused_and_not_repeated(text: str, date_format: str) -> None:
    with pytest.raises(WrongValueError) as error:
        parse_date(text, DateFormat(date_format))

    assert error.value.problem is ValueProblem.NOT_A_DATE
    assert str(error.value) == "not_a_date"
