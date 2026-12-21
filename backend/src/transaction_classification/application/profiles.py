"""Describes how a bank lays out its files (Import Profiles, section 7)."""

import re
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from transaction_classification.application.reading import Delimiter, Encoding, ReadOptions
from transaction_classification.core.types import (
    Direction,
    PatternField,
    PatternTest,
    TransactionType,
    TypeFallback,
    TypePattern,
)
from transaction_classification.core.values import DateFormat, DecimalCharacter

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# A column that no role uses may have no name, or the name of another one.
HeaderName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
# These words come from the rows of a file. With few and short ones, a profile cannot contain the
# texts of transactions, even if somebody picks the wrong column.
Words = Annotated[
    tuple[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)], ...
    ],
    Field(max_length=10),
]

# Five or more digits in a row can be an account number, as for the reference key of an account.
_LONG_NUMBER = re.compile(r"\d(-?\d){4,}")
# A date such as 12/31/2026, or an amount such as 5.00. Column names do not contain them.
_FROM_A_ROW = re.compile(r"\d{1,4}([-/.])\d{1,2}\1\d{1,4}|\d[.,]\d{2}(?!\d)")


class _Strict(BaseModel):
    """Refuses unknown fields: an older program must not silently ignore a newer one."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Column(_Strict):
    """A column of the file, by its name in the header."""

    name: Name


class DateColumn(Column):
    """The column with the date of the transaction."""

    format: DateFormat


class SignedColumn(Column):
    """One column with the sign in the amount."""

    # Which amounts leave the account. In the files of some credit cards, the positive ones.
    money_out: Literal["negative", "positive"]


class CategoryColumn(Column):
    """The bank's own category."""

    # What the bank writes if it has no category.
    empty_values: Words = ()


class StatusColumn(Column):
    """Separates posted from pending rows. Any other value is an error that the user sees."""

    use: Annotated[Words, Field(alias="import", min_length=1)]
    skip: Words = ()

    @model_validator(mode="after")
    def _is_clear(self) -> Self:
        if set(self.use) & set(self.skip):
            raise ValueError("the same status is imported and skipped")
        return self


class Columns(_Strict):
    """What each column means. All other columns are ignored."""

    transaction_date: DateColumn
    original_description: Column
    # Either one signed column, or one column for each direction.
    amount: SignedColumn | None = None
    money_out: Column | None = None
    money_in: Column | None = None
    bank_payee: Column | None = None
    bank_category: CategoryColumn | None = None
    status: StatusColumn | None = None

    @model_validator(mode="after")
    def _has_one_amount_layout(self) -> Self:
        given = tuple(one is not None for one in (self.amount, self.money_out, self.money_in))
        if given not in {(True, False, False), (False, True, True)}:
            raise ValueError("needs either amount, or both money_out and money_in")
        return self

    def names(self) -> list[str]:
        """Return the names of all used columns."""
        columns = (getattr(self, role) for role in type(self).model_fields)
        return [column.name for column in columns if column is not None]


class TypePatternEntry(_Strict):
    """A text pattern of the layout: if a row fits, it has this type (Engine Design 4.1)."""

    field: PatternField
    op: PatternTest
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    type: TransactionType
    direction: Direction | None = None

    @model_validator(mode="after")
    def _is_no_private_text(self) -> Self:
        # A layout is saved and shared. Words such as "INTEREST" are needed, account numbers not.
        if looks_like_a_row(self.value) or _LONG_NUMBER.search(self.value):
            raise ValueError("the value looks like part of a transaction or an account number")
        return self

    def to_pattern(self) -> TypePattern:
        """Return the pattern as the core uses it."""
        return TypePattern(self.field, self.op, self.value, self.type, self.direction)


class TypeFallbackEntry(_Strict):
    """The type when no pattern fits, for each direction. Shown as assumed."""

    money_out: TransactionType = TransactionType.EXPENSE
    money_in: TransactionType = TransactionType.UNKNOWN


class ImportProfile(_Strict):
    """The layout of one kind of bank file."""

    # The version of this description. It grows when an existing field changes its meaning.
    schema_version: Literal[1]
    key: Annotated[str, StringConstraints(max_length=60, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
    # What the user sees.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    format_key: Literal["csv"]
    encoding: Encoding = "utf-8"
    delimiter: Delimiter = ","
    decimal_character: DecimalCharacter = "."
    lines_before_header: Annotated[int, Field(ge=0, le=50)] = 0
    header: Annotated[tuple[HeaderName, ...], Field(min_length=1)]
    columns: Columns
    # The first one that fits decides the type.
    type_patterns: Annotated[tuple[TypePatternEntry, ...], Field(max_length=100)] = ()
    type_fallback: TypeFallbackEntry = TypeFallbackEntry()

    @model_validator(mode="after")
    def _columns_are_clear(self) -> Self:
        if any(looks_like_a_row(name) for name in self.header):
            raise ValueError("the header looks like a transaction, not like names of columns")
        header = [comparable(name) for name in self.header]
        used = [comparable(name) for name in self.columns.names()]
        if len(set(used)) < len(used):
            raise ValueError("a column is used twice")
        if not set(used) <= set(header):
            raise ValueError("a used column is not in the header")
        if any(header.count(name) > 1 for name in used):
            raise ValueError("another column in the header has the same name as a used one")
        if self.columns.bank_category is None and any(
            one.field is PatternField.BANK_CATEGORY for one in self.type_patterns
        ):
            raise ValueError("a type pattern looks at the bank's category, but no column has it")
        return self

    @property
    def patterns(self) -> tuple[TypePattern, ...]:
        """Return the type patterns as the core uses them, in their order."""
        return tuple(one.to_pattern() for one in self.type_patterns)

    @property
    def fallback(self) -> TypeFallback:
        """Return the fallback as the core uses it."""
        return TypeFallback(self.type_fallback.money_out, self.type_fallback.money_in)

    @property
    def read_options(self) -> ReadOptions:
        """Return what the reader needs to know."""
        return ReadOptions(self.delimiter, self.encoding, self.lines_before_header)

    def matches(self, header: tuple[str, ...]) -> bool:
        """Say whether a file has exactly this header: same names, same order, nothing extra."""
        return [comparable(name) for name in header] == [comparable(name) for name in self.header]

    def position(self, column: Column) -> int:
        """Return where the column is in a row."""
        return [comparable(name) for name in self.header].index(comparable(column.name))


def looks_like_a_row(name: str) -> bool:
    """Say whether this is a value. A profile is saved, and must not contain a transaction."""
    has_digit = any(character.isdigit() for character in name)
    has_letter = any(character.isalpha() for character in name)
    return (has_digit and not has_letter) or _FROM_A_ROW.search(name) is not None


def comparable(name: str) -> str:
    """Return the name of a column without differences in case and spaces at the ends."""
    return name.strip().casefold()


def matching_profiles(
    header: tuple[str, ...], profiles: tuple[ImportProfile, ...]
) -> tuple[ImportProfile, ...]:
    """Return the profiles for this header. Without exactly one, the user has to decide."""
    return tuple(profile for profile in profiles if profile.matches(header))
