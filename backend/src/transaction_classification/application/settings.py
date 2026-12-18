"""What the program remembers for a user."""

from dataclasses import dataclass
from datetime import date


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
