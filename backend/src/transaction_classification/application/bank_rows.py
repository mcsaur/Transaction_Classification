"""Turns the rows of a bank file into transactions, as the profile of the bank says."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from transaction_classification.application.profiles import Column, ImportProfile
from transaction_classification.application.reading import (
    InvalidRow,
    RowProblem,
    SourceFile,
    SourceRow,
)
from transaction_classification.application.settings import Currency
from transaction_classification.core.cleanup import TextCleanup, clean_text, without_city
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import (
    SuggestedKind,
    TypeFallback,
    TypePattern,
    decide_type,
)
from transaction_classification.core.values import (
    ValueProblem,
    WrongValueError,
    parse_amount,
    parse_date,
)


@dataclass(frozen=True)
class BankFile:
    """Every row of a file is in exactly one of the three lists."""

    transactions: tuple[BankTransaction, ...]
    # Lines of rows that are still pending at the bank.
    skipped: tuple[int, ...]
    invalid: tuple[InvalidRow, ...]


@dataclass(frozen=True)
class Totals:
    """What some transactions of one account add up to."""

    currency_code: str
    transactions: int
    money_in: Decimal = field(repr=False)
    # Negative, like every amount that leaves the account.
    money_out: Decimal = field(repr=False)


class ProfileDoesNotFitError(Exception):
    """The header of the file is not the one of the profile."""


def to_transactions(file: SourceFile, profile: ImportProfile, currency: Currency) -> BankFile:
    """Convert all rows. The currency is the one of the account, because files do not name it."""
    if not profile.matches(file.header):
        raise ProfileDoesNotFitError
    transactions: list[BankTransaction] = []
    skipped: list[int] = []
    invalid = list(file.invalid)
    patterns, fallback, cleanup = profile.patterns, profile.fallback, profile.cleanup
    for source in file.rows:
        row = _Row(source, profile, currency, patterns, fallback, cleanup)
        try:
            # First, because a pending row can be incomplete.
            if row.is_pending():
                skipped.append(source.line)
            else:
                transactions.append(row.transaction())
        except _InvalidError as error:
            invalid.append(InvalidRow(source.line, error.problem, error.column))
    invalid.sort(key=lambda row: row.line)
    return BankFile(tuple(transactions), tuple(skipped), tuple(invalid))


class _InvalidError(Exception):
    def __init__(self, problem: RowProblem | ValueProblem, column: Column) -> None:
        super().__init__(problem.value)
        self.problem = problem
        self.column = column.name


class _Row:
    def __init__(
        self,
        source: SourceRow,
        profile: ImportProfile,
        currency: Currency,
        patterns: tuple[TypePattern, ...],
        fallback: TypeFallback,
        cleanup: TextCleanup,
    ) -> None:
        self._source = source
        self._patterns = patterns
        self._fallback = fallback
        self._cleanup = cleanup
        self._profile = profile
        self._columns = profile.columns
        self._currency = currency

    def is_pending(self) -> bool:
        status = self._columns.status
        if status is None:
            return False
        value = self._value(status)
        if value not in (*status.use, *status.skip):
            raise _InvalidError(RowProblem.UNKNOWN_STATUS, status)
        return value in status.skip

    def transaction(self) -> BankTransaction:
        columns = self._columns
        try:
            day = parse_date(self._value(columns.transaction_date), columns.transaction_date.format)
        except WrongValueError as error:
            raise _InvalidError(error.problem, columns.transaction_date) from None
        if not self._value(columns.original_description):
            raise _InvalidError(RowProblem.NO_TEXT, columns.original_description)
        category = self._optional(columns.bank_category)
        if columns.bank_category and category in columns.bank_category.empty_values:
            category = None
        amount = self._amount()
        original_text = self._source.values[self._profile.position(columns.original_description)]
        decided = decide_type(amount, original_text, category, self._patterns, self._fallback)
        bank_payee = self._optional(columns.bank_payee)
        is_person = decided.suggested_kind is SuggestedKind.PERSON
        return BankTransaction(
            line=self._source.line,
            date=day,
            amount=amount,
            currency_code=self._currency.value,
            original_text=original_text,
            cleaned_text=clean_text(original_text, self._cleanup),
            bank_payee=bank_payee,
            suggested_payee=without_city(bank_payee, original_text, self._cleanup)
            if bank_payee and not is_person
            else None,
            bank_category=category,
            type_decision=decided,
        )

    def _amount(self) -> Decimal:
        columns = self._columns
        if columns.amount:
            amount = self._parse_amount(columns.amount)
            return -amount if columns.amount.money_out == "positive" else amount
        if not columns.money_out or not columns.money_in:  # the profile has checked this
            raise AssertionError
        out, into = self._value(columns.money_out), self._value(columns.money_in)
        if bool(out) == bool(into):
            raise _InvalidError(RowProblem.NOT_ONE_AMOUNT, columns.money_out)
        column = columns.money_out if out else columns.money_in
        # The column gives the direction. With a sign as well, it could mean two things.
        if self._value(column).startswith(("+", "-")):
            raise _InvalidError(RowProblem.UNEXPECTED_SIGN, column)
        amount = self._parse_amount(column)
        return -amount if out else amount

    def _parse_amount(self, column: Column) -> Decimal:
        try:
            return parse_amount(
                self._value(column), self._currency.decimals, self._profile.decimal_character
            )
        except WrongValueError as error:
            raise _InvalidError(error.problem, column) from None

    def _value(self, column: Column) -> str:
        return self._source.values[self._profile.position(column)].strip()

    def _optional(self, column: Column | None) -> str | None:
        return (self._value(column) or None) if column else None


def add_up(transactions: Sequence[BankTransaction], currency: Currency) -> Totals:
    """Return what the transactions add up to, money in and out apart."""
    return add_amounts([one.amount for one in transactions], currency)


def add_amounts(amounts: Sequence[Decimal], currency: Currency) -> Totals:
    """Return what amounts in one currency add up to, money in and out apart."""
    zero = Decimal(0).scaleb(-currency.decimals)  # so that "nothing" is written as 0.00
    return Totals(
        currency.value,
        len(amounts),
        sum((amount for amount in amounts if amount > 0), zero),
        sum((amount for amount in amounts if amount < 0), zero),
    )
