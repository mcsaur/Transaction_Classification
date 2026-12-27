"""Describes how a bank lays out its files (Import Profiles, section 7)."""

import re
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from transaction_classification.application.reading import Delimiter, Encoding, ReadOptions
from transaction_classification.core.cleanup import (
    EndWords,
    FixedPositions,
    Reference,
    TextCleanup,
)
from transaction_classification.core.types import (
    Direction,
    PatternField,
    PatternTest,
    SuggestedKind,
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


class Strict(BaseModel):
    """Refuses unknown fields: an older program must not silently ignore a newer one."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Column(Strict):
    """A column of the file, by its name in the header."""

    name: Name


class DateColumn(Column):
    """The column with the date of the transaction."""

    format: DateFormat


class SignedColumn(Column):
    """One column with the sign in the amount."""

    # Which amounts leave the account. In the files of some credit cards, the positive ones.
    money_out: Literal["negative", "positive"]


def check_amount_columns(
    amount: SignedColumn | None, money_out: Column | None, money_in: Column | None
) -> None:
    """Check that there is one signed column, or one for each direction. Raise ValueError."""
    given = tuple(one is not None for one in (amount, money_out, money_in))
    if given not in {(True, False, False), (False, True, True)}:
        raise ValueError("needs either amount, or both money_out and money_in")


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


class Columns(Strict):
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
        check_amount_columns(self.amount, self.money_out, self.money_in)
        return self

    def names(self) -> list[str]:
        """Return the names of all used columns."""
        columns = (getattr(self, role) for role in type(self).model_fields)
        return [column.name for column in columns if column is not None]


def _no_private_text(value: str) -> str:
    # A layout is saved and shared. The fixed words of a bank are needed, account numbers not.
    if looks_like_a_row(value) or _LONG_NUMBER.search(value):
        raise ValueError("the value looks like part of a transaction or an account number")
    return value


class TypePatternEntry(Strict):
    """A text pattern of the layout: if a row fits, it has this type (Engine Design 4.1)."""

    field: PatternField
    op: PatternTest
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    type: TransactionType
    direction: Direction | None = None
    # Decides the payee: found by this kind if no text of the user fits. Others had no use yet.
    payee_kind: Literal["cash"] | None = None
    # Suggested when the payee of such a row is first saved. Saved payees do not change.
    ask_each_time: Annotated[bool, Field(strict=True)] | None = None
    # Only fills in the form for a new payee. It never decides a payee, unlike payee_kind.
    suggested_kind: SuggestedKind | None = None

    @model_validator(mode="after")
    def _is_no_private_text(self) -> Self:
        _no_private_text(self.value)
        return self

    @model_validator(mode="after")
    def _has_one_kind(self) -> Self:
        if self.payee_kind is not None and self.suggested_kind is not None:
            message = (
                "a pattern cannot have both payee_kind, which decides the payee, "
                "and suggested_kind, which only fills in the form"
            )
            raise ValueError(message)
        return self

    def to_pattern(self) -> TypePattern:
        """Return the pattern as the core uses it."""
        return TypePattern(
            self.field,
            self.op,
            self.value,
            self.type,
            self.direction,
            is_cash=self.payee_kind is not None,
            asks_each_time=self.ask_each_time is True,
            suggested_kind=self.suggested_kind,
        )


class TypeFallbackEntry(Strict):
    """The type when no pattern fits, for each direction. Shown as assumed."""

    money_out: TransactionType = TransactionType.EXPENSE
    money_in: TransactionType = TransactionType.UNKNOWN


BankWords = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(_no_private_text),
]

# Few and short ones, as Words, and none that looks like a part of a row.
FixedWords = Annotated[
    tuple[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=40),
            AfterValidator(_no_private_text),
        ],
        ...,
    ],
    Field(max_length=10),
]


class MarkerEntry(Strict):
    """A text that always stands at the same place, counted from 1."""

    position: Annotated[int, Field(ge=1, le=2000)]
    text: BankWords


class CityEntry(Strict):
    """Where the city of the store is, counted from 1. A phone number can be there instead."""

    position: Annotated[int, Field(ge=1, le=2000)]
    length: Annotated[int, Field(ge=1, le=100)]


class FixedPositionsEntry(Strict):
    """Rows with a fixed place for each part. The name of the payee is the first part."""

    name_length: Annotated[int, Field(ge=1, le=2000)]
    length: Annotated[int | None, Field(ge=1, le=2000)] = None
    capitals_at_end: Annotated[int | None, Field(ge=1, le=10)] = None
    marker: MarkerEntry | None = None
    # Removed from the end of the bank's own name for the payee.
    city: CityEntry | None = None

    @model_validator(mode="after")
    def _says_which_rows(self) -> Self:
        # Otherwise every text would be cut.
        if self.length is None and self.marker is None:
            raise ValueError("needs a length or a marker, to say which rows are written like this")
        if self.length is not None and self.length <= self.name_length:
            raise ValueError("the name is as long as the whole text")
        if self.marker is not None and self.marker.position <= self.name_length:
            raise ValueError("the marker is inside the name")
        if self.city is not None:
            if self.city.position <= self.name_length:
                raise ValueError("the city is inside the name")
            if self.length is not None and self.city.position + self.city.length > self.length + 1:
                raise ValueError("the city is longer than the text")
        return self


class EndWordsEntry(Strict):
    """Words to remove at the end of texts with one of these beginnings."""

    words: BankWords
    after: Annotated[tuple[BankWords, ...], Field(min_length=1, max_length=100)]


class TextCleanupEntry(Strict):
    """What the bank adds to the name of a payee (Engine Design 4)."""

    # The first one that fits is used.
    fixed_positions: Annotated[tuple[FixedPositionsEntry, ...], Field(max_length=10)] = ()
    # The longest one that fits is removed.
    remove_at_start: Annotated[tuple[BankWords, ...], Field(max_length=100)] = ()
    remove_at_end: Annotated[tuple[EndWordsEntry, ...], Field(max_length=100)] = ()
    references: Annotated[tuple[Reference, ...], Field(max_length=len(Reference))] = ()


class PackFile(Strict):
    """What every description in packs/ starts with."""

    # The version of this description. It grows when an existing field changes its meaning.
    schema_version: Literal[1]
    key: Annotated[str, StringConstraints(max_length=60, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]


class FileLayout(PackFile):
    """How any file is laid out that the program reads: a bank file or a budget export."""

    # What the user sees.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    format_key: Literal["csv"]
    encoding: Encoding = "utf-8"
    delimiter: Delimiter = ","
    decimal_character: DecimalCharacter = "."
    lines_before_header: Annotated[int, Field(ge=0, le=50)] = 0
    header: Annotated[tuple[HeaderName, ...], Field(min_length=1)]

    def check_columns(self, names: list[str]) -> None:
        """Check the names of the used columns. Raise ValueError."""
        if any(looks_like_a_row(name) for name in self.header):
            raise ValueError("the header looks like a transaction, not like names of columns")
        header = [comparable(name) for name in self.header]
        used = [comparable(name) for name in names]
        if len(set(used)) < len(used):
            raise ValueError("a column is used twice")
        if not set(used) <= set(header):
            raise ValueError("a used column is not in the header")
        if any(header.count(name) > 1 for name in used):
            raise ValueError("another column in the header has the same name as a used one")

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


class ImportProfile(FileLayout):
    """The layout of one kind of bank file."""

    columns: Columns
    # The first one that fits decides the type.
    type_patterns: Annotated[tuple[TypePatternEntry, ...], Field(max_length=100)] = ()
    type_fallback: TypeFallbackEntry = TypeFallbackEntry()
    text_cleanup: TextCleanupEntry = TextCleanupEntry()

    @model_validator(mode="after")
    def _columns_are_clear(self) -> Self:
        self.check_columns(self.columns.names())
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
    def cleanup(self) -> TextCleanup:
        """Return the text cleanup as the core uses it."""
        given = self.text_cleanup
        return TextCleanup(
            tuple(
                FixedPositions(
                    one.name_length,
                    one.length,
                    one.capitals_at_end,
                    one.marker.text if one.marker else None,
                    one.marker.position if one.marker else 1,
                    one.city.position if one.city else None,
                    one.city.length if one.city else 0,
                )
                for one in given.fixed_positions
            ),
            given.remove_at_start,
            tuple(EndWords(one.words, one.after) for one in given.remove_at_end),
            frozenset(given.references),
        )


def looks_like_a_row(name: str) -> bool:
    """Say whether this is a value. A profile is saved, and must not contain a transaction."""
    has_digit = any(character.isdigit() for character in name)
    has_letter = any(character.isalpha() for character in name)
    return (has_digit and not has_letter) or _FROM_A_ROW.search(name) is not None


def comparable(name: str) -> str:
    """Return the name of a column without differences in case and spaces at the ends."""
    return name.strip().casefold()


def matching_profiles[Layout: FileLayout](
    header: tuple[str, ...], profiles: tuple[Layout, ...]
) -> tuple[Layout, ...]:
    """Return the profiles for this header. Without exactly one, the user has to decide."""
    return tuple(profile for profile in profiles if profile.matches(header))
