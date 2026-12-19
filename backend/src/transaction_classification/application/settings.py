"""What the program remembers for a user."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol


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


class Settings(Protocol):
    """The settings of one user, however they are stored."""

    def preferences(self) -> Preferences:
        """Return the preferences of the user."""

    def change_preferences(
        self, revision: int, *, theme: Theme | None = None, color_mode: ColorMode | None = None
    ) -> Preferences:
        """Save what is not None. Raise OldRevisionError if revision is not the current one."""
