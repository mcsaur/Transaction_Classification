"""Turns the checked entries into what a writer needs (Export Design, section 7.2).

Names and categories are texts here, so a writer knows no settings and no budget program.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from transaction_classification.application.categories import Category
from transaction_classification.application.export import Entry
from transaction_classification.application.settings import Account
from transaction_classification.application.targets import (
    CategoryStyle,
    FileFormat,
    TargetOptions,
    TargetProfile,
)


@dataclass(frozen=True)
class FileEntry:
    """An entry as the file shows it. repr() shows nothing of its content."""

    account: str = field(repr=False)
    currency_code: str
    date: date = field(repr=False)
    # Money out is negative, whatever the file says.
    amount: Decimal = field(repr=False)
    payee: str = field(repr=False)
    number: str = field(repr=False)
    category: str | None = field(default=None, repr=False)
    note: str | None = field(default=None, repr=False)
    # Only for a linked transfer: the account that gets the money.
    to_account: str | None = field(default=None, repr=False)


class FileWriter(Protocol):
    """Writes one format. It makes every text safe for this format itself."""

    def write(self, entries: Iterable[FileEntry], options: TargetOptions) -> bytes:
        """Return the content of the file."""
        ...


def write_file(
    entries: Iterable[Entry],
    accounts: Iterable[Account],
    categories: Iterable[Category],
    target: TargetProfile,
    writers: Mapping[FileFormat, FileWriter],
) -> bytes:
    """Return the file for the budget program. The entries are those of the export check."""
    names = {one.id: one.name for one in accounts}
    known = {one.id: one for one in categories}
    options = target.options

    def category(entry: Entry) -> str | None:
        if options.category_style is None or entry.category_id is None:
            return None
        return category_text(known[entry.category_id], known, options.category_style)

    return writers[target.format].write(
        (
            FileEntry(
                account=names[one.account_id],
                currency_code=one.currency_code,
                date=one.date,
                amount=one.amount,
                payee=one.payee,
                number=one.number,
                category=category(one),
                note=one.original_text if options.note == "original_text" else None,
                to_account=names[one.to_account_id] if one.to_account_id else None,
            )
            for one in entries
        ),
        options,
    )


def category_text(category: Category, known: Mapping[str, Category], style: CategoryStyle) -> str:
    """Write a category with its parent, for example Food:Groceries."""
    levels = [category.name]
    if category.parent_id is not None:
        levels.insert(0, known[category.parent_id].name)
    replaced = str.maketrans(style.replace)
    return style.separator.join(one.translate(replaced) for one in levels)
