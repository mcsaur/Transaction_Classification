"""Tries a layout for the export of a budget program. Nothing is saved or changed."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal

from pydantic import ValidationError

from transaction_classification.application.bank_rows import Totals, add_amounts
from transaction_classification.application.history import (
    History,
    HistoryLayout,
    read_history,
    whole_name,
)
from transaction_classification.application.mapping import (
    FirstLook,
    RoleNames,
    column_named,
    first_look,
    nameable,
    position_of,
    problems_of,
    suggest_roles,
    values_of,
)
from transaction_classification.application.reading import (
    FileReader,
    FileRefusedError,
    ReadOptions,
    SourceFile,
)
from transaction_classification.application.settings import Account, Currency
from transaction_classification.core.values import DecimalCharacter

# Common English names of columns, the most precise first. A suggestion only: the user decides.
_ROLE_NAMES: RoleNames = (
    ("transaction_date", ("date", "transaction date")),
    ("account", ("account", "account name")),
    ("payee", ("payee", "merchant", "description", "name")),
    ("main_category", ("category group", "category_group", "main category", "parent category")),
    ("category", ("category", "category name")),
    ("money_out", ("outflow", "money out", "debit", "withdrawal")),
    ("money_in", ("inflow", "money in", "credit", "deposit")),
    ("amount", ("amount",)),
    ("entry_id", ("id", "transaction id")),
    ("entry_type", ("type", "transaction type")),
)


@dataclass(frozen=True)
class HistoryDraft:
    """A layout for an export, as far as the user has described it."""

    options: ReadOptions
    decimal_character: DecimalCharacter = "."
    # As in a layout (Import Profiles, section 7.1). None while no column has a role.
    columns: Mapping[str, object] | None = None


@dataclass(frozen=True)
class HistoryPreview(FirstLook):
    """What the draft makes of the export."""

    # Only for a usable layout.
    content: History | None = field(default=None, repr=False)
    # Of all entries, by account. Only for accounts that are known here, each in its currency.
    totals: Mapping[str, Totals] = field(default_factory=dict, repr=False)


def preview_history(
    reader: FileReader, content: bytes, draft: HistoryDraft, accounts: Sequence[Account]
) -> HistoryPreview:
    """Read the export as the draft says, and its entries if the draft is complete."""
    try:
        source = reader.read(content, draft.options)
    except FileRefusedError as error:
        return HistoryPreview(problem=error.problem)
    suggested = suggest_roles(source.header, _ROLE_NAMES)
    first = first_look(source, draft.columns, suggested, _words(source, draft.columns, suggested))
    if draft.columns is None:
        return HistoryPreview(**vars(first))
    try:
        layout = _layout(source.header, draft)
    except ValidationError as error:
        return HistoryPreview(**vars(replace(first, layout_problems=problems_of(error))))
    found = read_history(source, layout, accounts)
    return HistoryPreview(**vars(first), content=found, totals=_add_up(found, accounts))


def _layout(header: tuple[str, ...], draft: HistoryDraft) -> HistoryLayout:
    options = draft.options
    return HistoryLayout.model_validate(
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


def _words(
    source: SourceFile, columns: Mapping[str, object] | None, suggested: Mapping[str, str]
) -> dict[str, tuple[str, ...]]:
    """Return the types of the entries and the whole category names, to choose from.

    Never the payees: they can be names of people.
    """

    def column(role: str) -> str | None:
        return suggested.get(role) if columns is None else column_named(columns, role)

    found: dict[str, tuple[str, ...]] = {}
    if kind := column("entry_type"):
        found["entry_type"] = values_of(source.header, source.rows, kind)
    category = position_of(source.header, column("category"))
    if category is not None:
        main = position_of(source.header, column("main_category"))
        found["category"] = nameable(
            whole_name(
                "" if main is None else row.values[main].strip(), row.values[category].strip()
            )
            for row in source.rows
        )
    return found


def _add_up(history: History, accounts: Sequence[Account]) -> dict[str, Totals]:
    amounts: dict[str, list[Decimal]] = {}
    for one in history.entries:
        amounts.setdefault(one.account_id, []).append(one.amount)
    return {
        account.id: add_amounts(amounts[account.id], Currency(account.currency_code))
        for account in accounts
        if account.id in amounts
    }
