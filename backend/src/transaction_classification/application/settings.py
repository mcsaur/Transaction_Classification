"""What the program remembers for a user."""

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol, TypedDict


@dataclass(frozen=True)
class NewAccount:
    """A bank account as the user enters it."""

    # Part of every transaction number, so it can never be changed (Export Design, section 3).
    reference_key: str
    name: str
    institution: str
    currency_code: str
    changeover_date: date | None = None
    # False for an account that exists only in the budget program.
    is_imported: bool = True


@dataclass(frozen=True)
class Account(NewAccount):
    """A saved account."""

    id: str = ""
    is_active: bool = True
    # Grows with every change, so that an outdated page cannot overwrite a newer change.
    revision: int = 1


class AccountChange(TypedDict, total=False):
    """What to change in an account. The reference key and the currency stay as they are."""

    name: str
    institution: str
    changeover_date: date | None
    is_imported: bool
    is_active: bool


class Currency(StrEnum):
    """The currencies that an account can have. All of them have two decimals."""

    CAD = "CAD"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"

    @property
    def decimals(self) -> int:
        """Return how many decimals an amount has."""
        return 2


def contains_long_number(reference_key: str) -> bool:
    """Say whether the key has five or more digits in a row, as a real account number would.

    Hyphens between the digits do not count, because card numbers are written that way.
    """
    return re.search(r"[0-9](-?[0-9]){4}", reference_key) is not None


class Theme(StrEnum):
    """The colors of the page (FR-045)."""

    HARBOR = "harbor"
    EVERGREEN = "evergreen"
    PLUM = "plum"


class ColorMode(StrEnum):
    """Light, dark or the same as the computer."""

    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True)
class Preferences:
    """What the user chose, or the defaults."""

    theme: Theme = Theme.HARBOR
    color_mode: ColorMode = ColorMode.SYSTEM
    # One for all preferences together.
    revision: int = 1


class OldRevisionError(Exception):
    """The settings were changed in the meantime. Nothing was saved."""


class NameTakenError(Exception):
    """Another account has this name already. Nothing was saved."""


class ReferenceKeyTakenError(Exception):
    """Another account has this reference key already. Nothing was saved."""


class AccountNotFoundError(Exception):
    """The user has no such account."""


class Settings(Protocol):
    """The settings of one user, however they are stored."""

    def accounts(self) -> list[Account]:
        """Return all accounts, sorted by name."""

    def add_account(self, new: NewAccount) -> Account:
        """Save a new account. Raise NameTakenError or ReferenceKeyTakenError."""

    def change_account(self, account_id: str, revision: int, change: AccountChange) -> Account:
        """Save what is in the change.

        Raise AccountNotFoundError, NameTakenError, or OldRevisionError if revision is not the
        current one.
        """

    def preferences(self) -> Preferences:
        """Return the preferences of the user."""

    def change_preferences(
        self, revision: int, *, theme: Theme | None = None, color_mode: ColorMode | None = None
    ) -> Preferences:
        """Save what is not None. Raise OldRevisionError if revision is not the current one."""
