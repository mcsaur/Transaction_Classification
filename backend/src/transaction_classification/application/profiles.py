"""Describes how a bank lays out its files (Import Profiles, section 7)."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from transaction_classification.core.values import DateFormat

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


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

    money_out: Literal["negative"]


class CategoryColumn(Column):
    """The bank's own category."""

    # What the bank writes if it has no category.
    empty_values: tuple[Name, ...] = ()


class StatusColumn(Column):
    """Separates posted from pending rows. Any other value is an error that the user sees."""

    use: Annotated[tuple[Name, ...], Field(alias="import", min_length=1)]
    skip: tuple[Name, ...] = ()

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


class ImportProfile(_Strict):
    """The layout of one kind of bank file."""

    # The version of this description. It grows when an existing field changes its meaning.
    schema_version: Literal[1]
    key: Annotated[str, StringConstraints(max_length=60, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
    format_key: Literal["csv"]
    header: Annotated[tuple[Name, ...], Field(min_length=1)]
    columns: Columns

    @model_validator(mode="after")
    def _columns_are_clear(self) -> Self:
        header = [comparable(name) for name in self.header]
        used = [comparable(name) for name in self.columns.names()]
        if len(set(header)) < len(header):
            raise ValueError("two columns in the header have the same name")
        if len(set(used)) < len(used):
            raise ValueError("a column is used twice")
        if not set(used) <= set(header):
            raise ValueError("a used column is not in the header")
        return self

    def matches(self, header: tuple[str, ...]) -> bool:
        """Say whether a file has exactly this header: same names, same order, nothing extra."""
        return [comparable(name) for name in header] == [comparable(name) for name in self.header]

    def position(self, column: Column) -> int:
        """Return where the column is in a row."""
        return [comparable(name) for name in self.header].index(comparable(column.name))


def comparable(name: str) -> str:
    """Return the name of a column without differences in case and spaces at the ends."""
    return name.strip().casefold()


def matching_profiles(
    header: tuple[str, ...], profiles: tuple[ImportProfile, ...]
) -> tuple[ImportProfile, ...]:
    """Return the profiles for this header. Without exactly one, the user has to decide."""
    return tuple(profile for profile in profiles if profile.matches(header))
