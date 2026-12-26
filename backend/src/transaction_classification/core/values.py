"""Turns the texts of a bank file into exact amounts and dates, or says why that is not possible."""

import re
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal


class ValueProblem(StrEnum):
    """Why a text is not a usable value. A code never changes its meaning."""

    NOT_AN_AMOUNT = "not_an_amount"
    TOO_MANY_DECIMALS = "too_many_decimals"
    AMOUNT_TOO_LARGE = "amount_too_large"
    NOT_A_DATE = "not_a_date"


class WrongValueError(Exception):
    """A text is not a usable value. Contains only the reason, never the text."""

    def __init__(self, problem: ValueProblem) -> None:
        """Keep the reason."""
        super().__init__(problem.value)
        self.problem = problem


class DateFormat(StrEnum):
    """How a bank writes dates. Always chosen by a profile or the user, never guessed."""

    YEAR_MONTH_DAY = "YYYY-MM-DD"
    MONTH_DAY_YEAR = "MM/DD/YYYY"
    DAY_MONTH_YEAR = "DD/MM/YYYY"
    DAY_MONTH_YEAR_DOTS = "DD.MM.YYYY"


# With at most this many digits, all sums of one session stay exact (Decimal keeps 28 digits).
MAX_DIGITS_BEFORE_POINT = 12
EARLIEST_YEAR = 1970  # finds a year such as 0026

# Always chosen by a profile or the user, never guessed.
DecimalCharacter = Literal[".", ","]

# Decimal itself would also accept "1e5", "NaN", "1_000" and digits of other scripts.
_AMOUNT: dict[DecimalCharacter, re.Pattern[str]] = {
    ".": re.compile(r"([+-]?)([0-9]*)(?:\.([0-9]+))?"),
    ",": re.compile(r"([+-]?)([0-9]*)(?:,([0-9]+))?"),
}


def parse_amount(text: str, decimals: int, decimal_character: DecimalCharacter = ".") -> Decimal:
    """Return the exact amount with this number of decimals. Nothing is ever rounded.

    Thousands separators are refused: in "1,234" the comma could also be a decimal character.
    """
    found = _AMOUNT[decimal_character].fullmatch(text.strip())
    if not found or not (found[2] or found[3]):
        raise WrongValueError(ValueProblem.NOT_AN_AMOUNT)
    sign, whole, part = found[1], found[2].lstrip("0"), found[3] or ""
    if len(part) > decimals:
        raise WrongValueError(ValueProblem.TOO_MANY_DECIMALS)
    if len(whole) > MAX_DIGITS_BEFORE_POINT:
        raise WrongValueError(ValueProblem.AMOUNT_TOO_LARGE)
    # 5 and 5.00 become the same, because the amount is part of the transaction number.
    amount = Decimal(f"{whole or '0'}.{part.ljust(decimals, '0')}")
    return -amount if sign == "-" else amount  # -0.00 becomes 0.00


def parse_date(text: str, date_format: DateFormat) -> date:
    """Return the date. Days and months need two digits, years four."""
    pattern = re.escape(date_format.value)
    for letters, name in (("YYYY", "year"), ("MM", "month"), ("DD", "day")):
        pattern = pattern.replace(letters, f"(?P<{name}>[0-9]{{{len(letters)}}})")
    found = re.fullmatch(pattern, text.strip())
    if found and int(found["year"]) >= EARLIEST_YEAR:
        try:
            return date(int(found["year"]), int(found["month"]), int(found["day"]))
        except ValueError:
            pass  # for example February 30
    raise WrongValueError(ValueProblem.NOT_A_DATE)


def write_amount(amount: Decimal, decimal_character: DecimalCharacter = ".") -> str:
    """Write the exact amount, for example -1234.50. Zero has no sign."""
    return f"{abs(amount) if amount.is_zero() else amount:f}".replace(".", decimal_character)


def write_date(day: date, date_format: DateFormat) -> str:
    """Write the date in this format, for example 02.10.2026."""
    text = date_format.value.replace("YYYY", f"{day.year:04}")
    return text.replace("MM", f"{day.month:02}").replace("DD", f"{day.day:02}")
