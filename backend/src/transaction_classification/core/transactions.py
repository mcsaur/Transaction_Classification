"""A transaction as the bank wrote it."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from transaction_classification.core.types import TypeDecision


@dataclass(frozen=True)
class BankTransaction:
    """One posted row of a bank file.

    repr() shows only the line, so that an error message cannot contain a bank row.
    """

    line: int
    date: date = field(repr=False)
    # Money out is negative, money in is positive.
    amount: Decimal = field(repr=False)
    currency_code: str = field(repr=False)
    # Exactly as in the file, also with spaces at the ends.
    original_text: str = field(repr=False)
    # What payees are recognized by. Never part of the transaction number.
    cleaned_text: str = field(kw_only=True, repr=False)
    # The bank's own ideas. They can change between two downloads.
    bank_payee: str | None = field(default=None, repr=False)
    bank_category: str | None = field(default=None, repr=False)
    # The bank's name for the payee as a new payee could be called. None for people.
    suggested_payee: str | None = field(default=None, repr=False)
    # Never part of the transaction number: it depends on the layout, not on the bank.
    type_decision: TypeDecision = field(kw_only=True, repr=False)
