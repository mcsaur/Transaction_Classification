"""Tries a layout that the user is still describing on a file. Nothing is saved or changed."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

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
    SourceFile,
    SourceRow,
)
from transaction_classification.application.settings import Currency
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import TransactionType, TypePattern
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
type RoleNames = tuple[tuple[str, tuple[str, ...]], ...]
_ROLE_NAMES: RoleNames = (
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
    type_patterns: Sequence[Mapping[str, object]] = ()
    # None: the fallback of a layout that does not name one.
    type_fallback: Mapping[str, object] | None = None


@dataclass(frozen=True)
class PatternUse:
    """What a type pattern does in the file. An earlier pattern can decide rows that fit it."""

    # Transactions that fit, whichever pattern decides them. A zero amount never fits, because
    # its type is unknown before any pattern is tried.
    fits: int
    # Those that it decides, because no earlier pattern fits.
    decides: int


@dataclass(frozen=True)
class LayoutProblem:
    """Why the draft is not a usable layout yet. Never contains a value from the file."""

    field: str
    code: str
    message: str


@dataclass(frozen=True)
class FirstLook:
    """What a file looks like when it is read as a draft says, whatever its columns mean."""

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
    # The different values of columns with fixed words, by role, in the order they first appear.
    values: dict[str, tuple[str, ...]] = field(default_factory=dict, repr=False)
    layout_problems: tuple[LayoutProblem, ...] = ()


@dataclass(frozen=True)
class Preview(FirstLook):
    """What the draft makes of a bank file."""

    # Only for a usable layout and a file with an account.
    content: BankFile | None = field(default=None, repr=False)
    totals: Totals | None = None
    # How many transactions have each type. Only the types that occur, in their usual order.
    types: dict[TransactionType, int] = field(default_factory=dict)
    # One for each pattern of the draft, in its order.
    pattern_uses: tuple[PatternUse, ...] = ()


def preview(reader: FileReader, content: bytes, draft: Draft, currency: Currency | None) -> Preview:
    """Read the file as the draft says, and convert its rows if the draft is complete."""
    try:
        source = reader.read(content, draft.options)
    except FileRefusedError as error:
        return Preview(problem=error.problem)
    suggested = suggest_roles(source.header)
    values = {
        role: values_of(source.header, source.rows, column)
        for role in VALUE_ROLES
        if (column := column_named(draft.columns, role) or suggested.get(role))
    }
    first = first_look(source, draft.columns, suggested, values)
    if draft.columns is None:
        return Preview(**vars(first))
    try:
        profile = _profile(source.header, draft)
    except ValidationError as error:
        return Preview(**vars(replace(first, layout_problems=problems_of(error))))
    if currency is None:
        return Preview(**vars(first))
    result = to_transactions(source, profile, currency)
    return Preview(
        **vars(first),
        content=result,
        totals=add_up(result.transactions, currency),
        types=_count_types(result.transactions),
        pattern_uses=_count_uses(result.transactions, profile.patterns),
    )


def first_look(
    source: SourceFile,
    columns: Mapping[str, object] | None,
    suggested: dict[str, str],
    values: dict[str, tuple[str, ...]],
) -> FirstLook:
    """Return what can be said about a file before its layout is complete."""
    date_column = column_named(columns, "transaction_date") or suggested.get("transaction_date")
    return FirstLook(
        header=source.header,
        first_rows=source.rows[:ROWS_SHOWN],
        rows=len(source.rows),
        unreadable=len(source.invalid),
        empty_lines=source.empty_lines,
        suggested=suggested,
        date_formats=date_formats_of(source.header, source.rows, date_column),
        no_header=any(looks_like_a_row(name) for name in source.header),
        values=values,
    )


def problems_of(error: ValidationError) -> tuple[LayoutProblem, ...]:
    """Return why a draft is not a usable layout yet."""
    return tuple(
        LayoutProblem(".".join(map(str, one["loc"])), one["type"], one["msg"])
        for one in error.errors()
    )


def suggest_roles(header: tuple[str, ...], usual_names: RoleNames = _ROLE_NAMES) -> dict[str, str]:
    """Return a column for each role whose usual name is in the header. Each column once."""
    names = {comparable(name): name for name in reversed(header) if name.strip()}
    found: dict[str, str] = {}
    for role, usual in usual_names:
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
    fallback = {} if draft.type_fallback is None else {"type_fallback": draft.type_fallback}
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
            "type_patterns": draft.type_patterns,
            **fallback,
        }
    )


def _count_types(transactions: Sequence[BankTransaction]) -> dict[TransactionType, int]:
    found = Counter(one.type_decision.type for one in transactions)
    return {one: found[one] for one in TransactionType if found[one]}


def _count_uses(
    transactions: Sequence[BankTransaction], patterns: tuple[TypePattern, ...]
) -> tuple[PatternUse, ...]:
    fits, decides = [0] * len(patterns), [0] * len(patterns)
    for one in transactions:
        decision = one.type_decision
        if decision.direction is None:
            continue
        if decision.pattern is not None:
            # The first of two equal patterns is the one that decided.
            decides[patterns.index(decision.pattern)] += 1
        for position, pattern in enumerate(patterns):
            if pattern.fits(decision.direction, one.original_text, one.bank_category):
                fits[position] += 1
    return tuple(PatternUse(*both) for both in zip(fits, decides, strict=True))


def column_named(columns: Mapping[str, object] | None, role: str) -> str | None:
    """Return the column that a draft gives a role."""
    column = (columns or {}).get(role)
    name = column.get("name") if isinstance(column, Mapping) else None
    return name if isinstance(name, str) else None


def date_formats_of(
    header: tuple[str, ...], rows: tuple[SourceRow, ...], column: str | None
) -> tuple[DateFormat, ...]:
    """Return the formats in which every date of the column is valid."""
    position = position_of(header, column)
    if position is None:
        return ()
    values = [row.values[position].strip() for row in rows]
    values = [value for value in values if value]
    return tuple(one for one in DateFormat if values and all(_is_date(v, one) for v in values))


def values_of(header: tuple[str, ...], rows: tuple[SourceRow, ...], column: str) -> tuple[str, ...]:
    """Return the values of a column that a layout could name."""
    position = position_of(header, column)
    return () if position is None else nameable(row.values[position] for row in rows)


def nameable(values: Iterable[str]) -> tuple[str, ...]:
    """Return the different values that a layout could name. Too long ones are left out."""
    found: dict[str, None] = {}  # a dict keeps the order
    for value in map(str.strip, values):
        if value and len(value) <= LONGEST_VALUE:
            found[value] = None
            if len(found) == VALUES_SHOWN:
                break
    return tuple(found)


def position_of(header: tuple[str, ...], column: str | None) -> int | None:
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
