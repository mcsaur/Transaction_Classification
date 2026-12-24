"""The user's own categories for the categories that a bank sends (FR-037). Only suggestions."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from transaction_classification.core.cleanup import simple_text

if TYPE_CHECKING:
    from transaction_classification.application.settings import Account
    from transaction_classification.core.transactions import BankTransaction

# A wrong column can have another value in every row.
BANK_CATEGORIES_SHOWN = 200


@dataclass(frozen=True)
class BankCategoryMapping:
    """One of the user's categories for a category of a bank.

    Both texts are saved as they are compared: in lower case and with single spaces.
    """

    institution: str = field(repr=False)
    bank_category: str = field(repr=False)
    category_id: str

    @property
    def key(self) -> BankCategoryKey:
        """Return what it is found by."""
        return self.institution, self.bank_category


type BankCategoryKey = tuple[str, str]


@dataclass(frozen=True)
class BankCategoryMappings:
    """All of them, sorted by bank and category. They are changed together."""

    revision: int
    mappings: tuple[BankCategoryMapping, ...]


@dataclass(frozen=True)
class OpenBankCategory:
    """A category that a bank sent in the open files, as written in the first row that has it."""

    # Empty: the account has no bank, so nothing can be saved for it.
    institution: str = field(repr=False)
    bank_category: str = field(repr=False)
    rows: int


@dataclass(frozen=True)
class OpenBankCategories:
    """The categories that the banks sent in the open files."""

    # By bank, the most frequent first.
    found: tuple[OpenBankCategory, ...]
    not_shown: int
    # Files without an account or a layout.
    files_not_counted: int


class WrongBankCategoryError(Exception):
    """A mapping needs a bank and one of its categories, and each category only once."""


def count_bank_categories(
    rows: Iterable[tuple[str, BankTransaction]],
    accounts: Sequence[Account],
    files_not_counted: int,
) -> OpenBankCategories:
    """Count the rows with each category of a bank. The rows come with the ID of their account."""
    bank_of = {one.id: one.institution for one in accounts}
    # The same writing appears in many rows, so each is simplified only once.
    counts = Counter(
        (bank_of[account_id], row.bank_category) for account_id, row in rows if row.bank_category
    )
    written: dict[BankCategoryKey, tuple[str, str]] = {}
    found: Counter[BankCategoryKey] = Counter()
    for (bank, category), number in counts.items():
        key = simple_text(bank), simple_text(category)
        written.setdefault(key, (bank, category))
        found[key] += number
    # Those that are left out are the rarest ones, whatever their bank.
    shown = sorted(found, key=lambda key: (-found[key], key))[:BANK_CATEGORIES_SHOWN]
    shown.sort(key=lambda key: (key[0], -found[key], key[1]))
    return OpenBankCategories(
        tuple(OpenBankCategory(*written[key], found[key]) for key in shown),
        len(found) - len(shown),
        files_not_counted,
    )


class BankCategoriesInUse:
    """Finds the user's category for a category of a bank."""

    def __init__(
        self, mappings: Iterable[BankCategoryMapping], accounts: Sequence[Account]
    ) -> None:
        self._category_ids: Mapping[BankCategoryKey, str] = {
            one.key: one.category_id for one in mappings
        }
        self._bank_of = {one.id: simple_text(one.institution) for one in accounts}
        self._simple: dict[str, str] = {}

    def of(self, account_id: str, transaction: BankTransaction) -> str | None:
        """Return the ID of the user's category, or None."""
        written = transaction.bank_category
        if not written or not self._category_ids:
            return None
        if written not in self._simple:
            self._simple[written] = simple_text(written)
        return self._category_ids.get((self._bank_of[account_id], self._simple[written]))
