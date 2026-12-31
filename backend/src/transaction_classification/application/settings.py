"""What the program remembers for a user."""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Protocol, TypedDict

from transaction_classification.application.bank_categories import (
    BankCategoryMapping,
    BankCategoryMappings,
)
from transaction_classification.application.bank_names import BankRename
from transaction_classification.application.categories import (
    Category,
    CategoryChange,
    Merged,
    NewCategory,
    NewPath,
    StarterCategory,
)
from transaction_classification.application.payee_defaults import (
    ChoiceToSave,
    LearnedPayee,
    NewPayeeDefault,
    PayeeDefault,
    PayeeDefaultChange,
    SavedChoice,
)
from transaction_classification.application.payees import (
    AliasChange,
    NewAlias,
    NewPayee,
    Payee,
    PayeeChange,
)
from transaction_classification.application.rules import (
    NewRule,
    RuleChange,
    SavedRule,
)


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
    # The key of the target profile that an export starts with. It can be switched off by now.
    preferred_target: str | None = None


class LayoutKind(StrEnum):
    """What a layout is for. It never changes."""

    BANK = "bank"
    # The export of a budget program.
    HISTORY = "history"


@dataclass(frozen=True)
class SavedLayout:
    """A layout of the user, in its newest version."""

    key: str
    name: str
    version: int
    # The checked JSON document of the layout (Import Profiles, section 7).
    definition: str = field(repr=False)
    is_active: bool = True
    # Grows with every change. A new version is one kind of change.
    revision: int = 1
    kind: LayoutKind = LayoutKind.BANK


@dataclass(frozen=True)
class SavedTarget:
    """A target profile of the user, in its newest version."""

    key: str
    program: str
    # Never changes, like the key.
    format: str
    version: int
    # The checked JSON document of the profile (Export Design, section 2).
    definition: str = field(repr=False)
    is_active: bool = True
    # Grows with every change. A new version is one kind of change.
    revision: int = 1


class LayoutNameTakenError(Exception):
    """Another layout has this name already. Nothing was saved."""


class LayoutKeyTakenError(Exception):
    """Another layout has this key already. Nothing was saved."""


class LayoutNotFoundError(Exception):
    """The user has no such layout."""


class TargetNameTakenError(Exception):
    """Another target profile of this format has this name already. Nothing was saved."""


class TargetNameTakenBySwitchedOffError(Exception):
    """A target profile that is switched off has this name already. Nothing was saved."""


class TargetKeyTakenError(Exception):
    """Another target profile has this key already. Nothing was saved."""


class TargetNotFoundError(Exception):
    """There is no target profile with this key, or it cannot be used."""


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

    def set_changeover_date(self, day: date, revisions: Mapping[str, int]) -> list[Account]:
        """Save one changeover date for several accounts, each with its revision: all or nothing.

        Raise AccountNotFoundError, or OldRevisionError if a revision is not the current one.
        """

    def try_bank(self, account_id: str, institution: str) -> BankRename:
        """Say what another bank name of an account means for the texts. Saves nothing.

        Raise AccountNotFoundError.
        """

    def change_account_with_texts(
        self, account_id: str, revision: int, change: AccountChange
    ) -> tuple[Account, BankRename]:
        """Save the change, and take the texts of the old bank along: all or nothing.

        A text that another payee has at the new bank stays where it is. That is no error. Raise
        the same errors as change_account.
        """

    def layouts(self) -> list[SavedLayout]:
        """Return the newest version of every layout of the user, sorted by name."""

    def add_layout(
        self, key: str, name: str, definition: str, kind: LayoutKind = LayoutKind.BANK
    ) -> SavedLayout:
        """Save a new layout. Keys and names are used once, whatever the kind.

        Raise LayoutKeyTakenError or LayoutNameTakenError.
        """

    def change_layout(
        self,
        key: str,
        revision: int,
        *,
        new_version: tuple[str, str] | None = None,
        is_active: bool | None = None,
    ) -> SavedLayout:
        """Save a new version, as name and definition, or switch the layout on or off.

        Raise LayoutNotFoundError, LayoutNameTakenError, or OldRevisionError if revision is not
        the current one.
        """

    def targets(self) -> list[SavedTarget]:
        """Return the newest version of every target profile of the user, sorted by name."""

    def add_target(self, key: str, program: str, file_format: str, definition: str) -> SavedTarget:
        """Save a new target profile. A name is used once for each format.

        Raise TargetKeyTakenError or TargetNameTakenError.
        """

    def change_target(
        self,
        key: str,
        revision: int,
        *,
        new_version: tuple[str, str] | None = None,
        is_active: bool | None = None,
    ) -> SavedTarget:
        """Save a new version, as name and definition, or switch the profile on or off.

        Raise TargetNotFoundError, TargetNameTakenError, or OldRevisionError if revision is not
        the current one.
        """

    def payees(self) -> list[Payee]:
        """Return all payees with their texts, sorted by name."""

    def add_payee(self, new: NewPayee) -> Payee:
        """Save a new payee with its texts, all or nothing.

        Raise PayeeNameTakenError, AliasTakenError, WrongIdentifyingTextError, UnknownCategoryError
        or ArchivedCategoryError.
        """

    def change_payee(self, payee_id: str, revision: int, change: PayeeChange) -> Payee:
        """Save what is in the change.

        Raise PayeeNotFoundError, PayeeNameTakenError, UnknownCategoryError, ArchivedCategoryError,
        or OldRevisionError if revision is not the current one.
        """

    def delete_payee(self, payee_id: str, revision: int) -> None:
        """Remove a payee with its texts and choices completely.

        Raise PayeeNotFoundError, OldRevisionError or PayeeUsedByRuleError.
        """

    def add_alias(self, payee_id: str, revision: int, new: NewAlias) -> Payee:
        """Save another text of a payee.

        Raise PayeeNotFoundError, AliasTakenError, WrongIdentifyingTextError or OldRevisionError.
        """

    def change_alias(
        self, payee_id: str, revision: int, alias_id: str, change: AliasChange
    ) -> Payee:
        """Save what is in the change of a text. Raise the same errors as add_alias."""

    def delete_alias(self, payee_id: str, revision: int, alias_id: str) -> Payee:
        """Remove a text of a payee. Raise PayeeNotFoundError or OldRevisionError."""

    def payee_defaults(self) -> list[PayeeDefault]:
        """Return the "always" choices by payee, those for all accounts first."""

    def save_payee_default(self, payee_revision: int, new: NewPayeeDefault) -> PayeeDefault:
        """Save a choice instead of the one for the same payee, direction and account.

        Raise PayeeNotFoundError, AccountCannotBeUsedError, UnknownCategoryError,
        ArchivedCategoryError, CategoryDoesNotSuitError, or OldRevisionError if payee_revision is
        not the current one.
        """

    def remember(self, new: ChoiceToSave) -> SavedChoice:
        """Save a choice together with its payee or a text: all or nothing (DB-05).

        Raise the errors of add_payee, add_alias and save_payee_default.
        """

    def save_learned(self, learned: Sequence[LearnedPayee]) -> list[str]:
        """Save payees, texts and choices together: all or nothing. Return the IDs of the payees.

        Raise the errors of add_payee, add_alias and save_payee_default.
        """

    def take_back(self, choice_id: str, replaced: PayeeDefault | None) -> None:
        """Remove a choice, and bring back the one that it replaced exactly as it was.

        Raise PayeeDefaultNotFoundError.
        """

    def change_payee_default(
        self, default_id: str, payee_revision: int, change: PayeeDefaultChange
    ) -> PayeeDefault:
        """Save what is in the change.

        Raise PayeeDefaultNotFoundError, or the same errors as save_payee_default.
        """

    def delete_payee_default(self, default_id: str, payee_revision: int) -> None:
        """Remove a choice. Raise PayeeDefaultNotFoundError or OldRevisionError."""

    def bring_back_payee_default(self, deleted: PayeeDefault) -> PayeeDefault:
        """Save a deleted choice again exactly as it was.

        Raise PayeeNotFoundError, UnknownCategoryError or PayeeDefaultExistsError.
        """

    def rules(self) -> list[SavedRule]:
        """Return the rules in the order in which they win, those of the same rank by name."""

    def add_rule(self, new: NewRule) -> SavedRule:
        """Save a new rule.

        Raise RuleNameTakenError, WrongRuleError, AccountCannotBeUsedError, UnknownCategoryError
        or ArchivedCategoryError.
        """

    def change_rule(self, rule_id: str, revision: int, change: RuleChange) -> SavedRule:
        """Save what is in the change.

        Raise RuleNotFoundError, OldRevisionError, or the same errors as add_rule.
        """

    def delete_rule(self, rule_id: str, revision: int) -> None:
        """Remove a rule. Raise RuleNotFoundError or OldRevisionError."""

    def categories(self) -> list[Category]:
        """Return all categories by kind and name, each main one followed by those below it."""

    def add_category(self, new: NewCategory) -> Category:
        """Save a new category.

        Raise CategoryNameTakenError, WrongParentError or ArchivedParentError.
        """

    def add_category_paths(self, new: Sequence[NewPath], used: Collection[str]) -> list[Category]:
        """Save new categories, all or nothing, and return them in the same order.

        used are IDs of categories that have to be there and in use at the same moment. Raise
        UnknownCategoryError, ArchivedCategoryError, or the same errors as add_category.
        """

    def add_starter_categories(self, starter: Sequence[StarterCategory]) -> list[Category]:
        """Save the starter list, all or nothing. Raise CategoriesExistError if there are any."""

    def change_category(self, category_id: str, revision: int, change: CategoryChange) -> Category:
        """Save what is in the change. Archiving also archives the categories below.

        Raise CategoryNotFoundError, OldRevisionError, or the same errors as add_category.
        """

    def delete_category(self, category_id: str, revision: int) -> None:
        """Remove a category that nothing uses.

        Raise CategoryNotFoundError, CategoryInUseError or OldRevisionError.
        """

    def merge_category(self, category_id: str, revision: int, into_id: str) -> Merged:
        """Give everything that uses a category another one, and delete it: all or nothing.

        Raise CategoryNotFoundError, CannotMergeError,
        ArchivedCategoryError or OldRevisionError.
        """

    def bank_categories(self) -> BankCategoryMappings:
        """Return the user's categories for the categories of the banks."""

    def save_bank_categories(
        self, revision: int, wanted: Sequence[BankCategoryMapping]
    ) -> BankCategoryMappings:
        """Save these instead of all others: all or nothing.

        Raise WrongBankCategoryError, UnknownCategoryError, ArchivedCategoryError, or
        OldRevisionError if revision is not the current one.
        """

    def row_changes(self) -> int:
        """Return a number that grows with each saved change that can concern open rows.

        These are changes of accounts, payees, rules, categories and those of the banks. It starts
        again with the program.
        """

    def copies(self) -> list[str]:
        """Return the names of the copies from before upgrades.

        They can still contain what was deleted since then.
        """

    def delete_copies(self) -> list[str]:
        """Delete these copies. Return the names of those that another program is using."""

    def preferences(self) -> Preferences:
        """Return the preferences of the user."""

    def change_preferences(
        self,
        revision: int,
        *,
        theme: Theme | None = None,
        color_mode: ColorMode | None = None,
        preferred_target: str | None = None,
    ) -> Preferences:
        """Save what is not None. An empty preferred_target means none from now on.

        Raise OldRevisionError if revision is not the current one.
        """
