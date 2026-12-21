"""Tries a layout that the user is still describing on a file. Nothing is saved or changed."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from pydantic import ValidationError

from transaction_classification.application.bank_rows import (
    BankFile,
    Totals,
    add_up,
    to_transactions,
)
from transaction_classification.application.profiles import (
    ImportProfile,
    comparable,
    looks_like_a_row,
)
from transaction_classification.application.reading import (
    FileProblem,
    FileReader,
    FileRefusedError,
    ReadOptions,
    SourceRow,
)
from transaction_classification.application.settings import Currency
from transaction_classification.core.values import (
    DateFormat,
    DecimalCharacter,
    WrongValueError,
    parse_date,
)

ROWS_SHOWN = 20
# Different values of a status or category column that are offered to choose from. A layout
# can hold at most 10 of them, each with at most 40 characters.
VALUES_SHOWN = 50
LONGEST_VALUE = 40
VALUE_ROLES = ("status", "bank_category")

# Common English names of columns, the most precise first. A suggestion only: the user decides.
_ROLE_NAMES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("transaction_date", ("transaction date", "date", "posted date", "posting date", "trans date")),
    ("original_description", ("original description",)),
    ("money_out", ("funds out", "money out", "debit", "debits", "withdrawal", "withdrawals")),
    ("money_in", ("funds in", "money in", "credit", "credits", "deposit", "deposits")),
    ("amount", ("amount", "transaction amount")),
    ("status", ("status",)),
    ("bank_category", ("category",)),
    (
        "original_description",
        ("transaction details", "description", "details", "memo", "narrative"),
    ),
    ("bank_payee", ("description", "payee", "merchant", "name")),
)


@dataclass(frozen=True)
class Draft:
    """A layout as far as the user has described it."""

    options: ReadOptions
    decimal_character: DecimalCharacter = "."
    # As in a profile (Import Profiles, section 7). None while no column has a role.
    columns: Mapping[str, object] | None = None


@dataclass(frozen=True)
class LayoutProblem:
    """Why the draft is not a usable layout yet. Never contains a value from the file."""

    field: str
    code: str
    message: str


@dataclass(frozen=True)
class Preview:
    """What the draft makes of the file."""

    # Why the file cannot be read like this at all.
    problem: FileProblem | None = None
    header: tuple[str, ...] = field(default=(), repr=False)
    first_rows: tuple[SourceRow, ...] = field(default=(), repr=False)
    rows: int = 0
    # Lines that cannot be split into the columns of the header.
    unreadable: int = 0
    empty_lines: int = 0
    # Column names by role.
    suggested: dict[str, str] = field(default_factory=dict, repr=False)
    # The formats in which every date of the date column is valid. Several: the user chooses.
    date_formats: tuple[DateFormat, ...] = ()
    # The first line looks like a transaction, so the file probably has no header.
    no_header: bool = False
    # The different values of the status and category columns, in the order they first appear.
    values: dict[str, tuple[str, ...]] = field(default_factory=dict, repr=False)
    layout_problems: tuple[LayoutProblem, ...] = ()
    # Only for a usable layout and a file with an account.
    content: BankFile | None = field(default=None, repr=False)
    totals: Totals | None = None


def preview(reader: FileReader, content: bytes, draft: Draft, currency: Currency | None) -> Preview:
    """Read the file as the draft says, and convert its rows if the draft is complete."""
    try:
        source = reader.read(content, draft.options)
    except FileRefusedError as error:
        return Preview(problem=error.problem)
    suggested = suggest_roles(source.header)
    date_column = _named(draft.columns, "transaction_date") or suggested.get("transaction_date")
    layout_problems: tuple[LayoutProblem, ...] = ()
    result, totals = None, None
    if draft.columns is not None:
        try:
            profile = _profile(source.header, draft)
        except ValidationError as error:
            layout_problems = tuple(
                LayoutProblem(".".join(map(str, one["loc"])), one["type"], one["msg"])
                for one in error.errors()
            )
        else:
            if currency is not None:
                result = to_transactions(source, profile, currency)
                totals = add_up(result.transactions, currency)
    return Preview(
        header=source.header,
        first_rows=source.rows[:ROWS_SHOWN],
        rows=len(source.rows),
        unreadable=len(source.invalid),
        empty_lines=source.empty_lines,
        suggested=suggested,
        date_formats=_date_formats(source.header, source.rows, date_column),
        no_header=any(looks_like_a_row(name) for name in source.header),
        values={
            role: _values(source.header, source.rows, column)
            for role in VALUE_ROLES
            if (column := _named(draft.columns, role) or suggested.get(role))
        },
        layout_problems=layout_problems,
        content=result,
        totals=totals,
    )


def suggest_roles(header: tuple[str, ...]) -> dict[str, str]:
    """Return a column for each role whose usual name is in the header. Each column once."""
    names = {comparable(name): name for name in reversed(header) if name.strip()}
    found: dict[str, str] = {}
    for role, usual in _ROLE_NAMES:
        for name in usual:
            if role not in found and name in names and names[name] not in found.values():
                found[role] = names[name]
    if ("amount" in found and ("money_out" in found or "money_in" in found)) or (
        "money_out" in found
    ) != ("money_in" in found):
        found.pop("money_out", None)
        found.pop("money_in", None)
    return found


def _profile(header: tuple[str, ...], draft: Draft) -> ImportProfile:
    options = draft.options
    return ImportProfile.model_validate(
        {
            "schema_version": 1,
            "key": "draft",
            "name": "Draft",
            "format_key": "csv",
            "encoding": options.encoding,
            "delimiter": options.delimiter,
            "decimal_character": draft.decimal_character,
            "lines_before_header": options.lines_before_header,
            "header": header,
            "columns": draft.columns,
        }
    )


def _named(columns: Mapping[str, object] | None, role: str) -> str | None:
    column = (columns or {}).get(role)
    name = column.get("name") if isinstance(column, Mapping) else None
    return name if isinstance(name, str) else None


def _date_formats(
    header: tuple[str, ...], rows: tuple[SourceRow, ...], column: str | None
) -> tuple[DateFormat, ...]:
    position = _position(header, column)
    if position is None:
        return ()
    values = [row.values[position].strip() for row in rows]
    values = [value for value in values if value]
    return tuple(one for one in DateFormat if values and all(_is_date(v, one) for v in values))


def _values(header: tuple[str, ...], rows: tuple[SourceRow, ...], column: str) -> tuple[str, ...]:
    """Return the values that a layout could name. Too long ones are left out."""
    position = _position(header, column)
    if position is None:
        return ()
    found: dict[str, None] = {}  # a dict keeps the order
    for row in rows:
        value = row.values[position].strip()
        if value and len(value) <= LONGEST_VALUE:
            found[value] = None
            if len(found) == VALUES_SHOWN:
                break
    return tuple(found)


def _position(header: tuple[str, ...], column: str | None) -> int | None:
    """Return where the column is. None if it is missing or its name is not unique."""
    positions = [
        n for n, name in enumerate(header) if column and comparable(name) == comparable(column)
    ]
    return positions[0] if len(positions) == 1 else None


def _is_date(text: str, date_format: DateFormat) -> bool:
    try:
        parse_date(text, date_format)
    except WrongValueError:
        return False
    return True
