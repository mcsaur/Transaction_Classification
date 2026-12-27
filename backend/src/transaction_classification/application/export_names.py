"""Finds the names that a budget program would get in another way (Export Design, section 2.2)."""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from string import ascii_lowercase, ascii_uppercase

from transaction_classification.application.categories import Category
from transaction_classification.application.export_file import (
    Entry,
    FileWriter,
    category_text,
)
from transaction_classification.application.history import account_key
from transaction_classification.application.targets import (
    AccountNames,
    Content,
    FileFormat,
    TargetOptions,
    TargetProfile,
)
from transaction_classification.core.cleanup import simple_text

_LOWER_A_TO_Z = str.maketrans(ascii_uppercase, ascii_lowercase)


class NameKind(StrEnum):
    """What has the name, in the order of the page. A code never changes its meaning."""

    ACCOUNT = "account"
    PAYEE = "payee"
    CATEGORY = "category"


@dataclass(frozen=True)
class ChangedName:
    """A name that is written differently. The budget program could add it as a new one."""

    kind: NameKind
    name: str = field(repr=False)
    written: str = field(repr=False)
    # For a category: how many others in the file are below it. They change with it.
    below: int = 0


@dataclass(frozen=True)
class SameCategory:
    """Different categories that would become one in the budget program."""

    written: str = field(repr=False)
    names: tuple[str, ...] = field(repr=False)
    row_ids: tuple[str, ...]


@dataclass(frozen=True)
class BudgetExport:
    """The open export of a budget program, as far as the names need it."""

    layout_name: str = field(repr=False)
    accounts: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class MissingAccount:
    """An account in the file that is not in the open export of the budget program."""

    # As the file has it.
    written: str = field(repr=False)
    # The name there, if only case or spaces are different.
    similar: str | None = field(repr=False)


@dataclass(frozen=True)
class MissingAccounts:
    """The accounts that are not in the open export. Empty: every account is there."""

    # The layout of that export, to say what was compared.
    layout_name: str = field(repr=False)
    accounts: tuple[MissingAccount, ...]


@dataclass(frozen=True)
class NameCheck:
    """What the file does to the names in it."""

    # Each name once. Of the categories only those to rename.
    changed: tuple[ChangedName, ...]
    # Entries whose note is not exactly the text of the bank.
    changed_notes: int
    same_categories: tuple[SameCategory, ...]
    # Accounts that the program would take for one, as groups of IDs.
    same_accounts: tuple[tuple[str, ...], ...]
    # Accounts that get a linked transfer, although the file cannot name them.
    accounts_not_writable: tuple[str, ...]
    rows_to_them: tuple[str, ...]
    # Does not stop the export: an account without entries can be missing there. None: nothing
    # to compare, because no such export is open or the file names no accounts.
    accounts_not_in_budget: MissingAccounts | None


def check_names(
    entries: Sequence[Entry],
    accounts: Mapping[str, str],
    categories: Mapping[str, Category],
    target: TargetProfile,
    writer: FileWriter,
    budget: BudgetExport | None = None,
) -> NameCheck:
    """Compare every name with what the writer makes of it. accounts has the names by ID.

    budget is the open export of the budget program, if there is one.
    """
    options = target.options
    in_file = _Categories(entries, categories, options, writer)
    names = {
        (kind, name): writer.as_written(name, options)
        for kind, name in _names(entries, accounts, target)
    }
    found = [ChangedName(kind, name, new) for (kind, name), new in names.items() if new != name]
    order = list(NameKind)
    changed = sorted(
        (*found, *in_file.changed()),
        key=lambda one: (order.index(one.kind), simple_text(one.name)),
    )
    has_notes = options.note is not None
    to_them = [
        one
        for one in entries
        if one.to_account_id is not None and not writer.can_link_to(accounts[one.to_account_id])
    ]
    return NameCheck(
        changed=tuple(changed),
        changed_notes=sum(
            has_notes and writer.as_written(one.original_text, options) != one.original_text
            for one in entries
        ),
        same_categories=in_file.same(),
        same_accounts=_same_accounts(entries, accounts, target, writer),
        accounts_not_writable=tuple(dict.fromkeys(str(one.to_account_id) for one in to_them)),
        rows_to_them=tuple(row_id for one in to_them for row_id in one.row_ids),
        accounts_not_in_budget=(
            MissingAccounts(
                budget.layout_name,
                _not_in_budget(
                    {
                        writer.as_written(accounts[one_id], options)
                        for one_id in _account_ids(entries)
                    },
                    budget.accounts,
                    target.capabilities.account_names,
                ),
            )
            if budget is not None and _names_accounts(target)
            else None
        ),
    )


def _not_in_budget(
    written: Collection[str], budget_accounts: Collection[str], names: AccountNames
) -> tuple[MissingAccount, ...]:
    there = {_as_program_sees(name, names) for name in budget_accounts}
    similar = {account_key(name): name for name in budget_accounts}
    missing = sorted(
        (name for name in written if _as_program_sees(name, names) not in there), key=simple_text
    )
    return tuple(MissingAccount(name, similar.get(account_key(name))) for name in missing)


def _same_accounts(
    entries: Iterable[Entry], accounts: Mapping[str, str], target: TargetProfile, writer: FileWriter
) -> tuple[tuple[str, ...], ...]:
    """Return the groups of accounts that would become one in the budget program."""
    if not _names_accounts(target):
        return ()
    groups: defaultdict[str, list[str]] = defaultdict(list)
    for one_id in sorted(set(_account_ids(entries)), key=lambda one_id: accounts[one_id]):
        written = writer.as_written(accounts[one_id], target.options)
        groups[_as_program_sees(written, target.capabilities.account_names)].append(one_id)
    return tuple(tuple(ids) for ids in groups.values() if len(ids) > 1)


def _as_program_sees(name: str, names: AccountNames) -> str:
    """Return the same text for all names that are one account for the program."""
    return name.translate(_LOWER_A_TO_Z) if names is AccountNames.ANY_CASE_A_TO_Z else name


def _names_accounts(target: TargetProfile) -> bool:
    """Say whether the file says which account an entry is in."""
    columns = target.options.columns or ()
    return target.format is FileFormat.QIF or any(one.content is Content.ACCOUNT for one in columns)


def _account_ids(entries: Iterable[Entry]) -> Iterable[str]:
    """Return every account that such a file names, also the other side of a transfer."""
    for one in entries:
        yield one.account_id
        if one.to_account_id is not None:
            yield one.to_account_id


def _names(
    entries: Iterable[Entry], accounts: Mapping[str, str], target: TargetProfile
) -> Iterable[tuple[NameKind, str]]:
    for one in entries:
        yield NameKind.ACCOUNT if one.payee_is_account else NameKind.PAYEE, one.payee
    if _names_accounts(target):
        for one_id in _account_ids(entries):
            yield NameKind.ACCOUNT, accounts[one_id]


class _Categories:
    """The categories in the file, also those that are only above another one."""

    def __init__(
        self,
        entries: Iterable[Entry],
        categories: Mapping[str, Category],
        options: TargetOptions,
        writer: FileWriter,
    ) -> None:
        style = options.category_style
        self._categories = categories
        self._separator = style.separator if style else ""
        # The rows of each one, with those of the categories below it.
        self._rows: defaultdict[str, list[str]] = defaultdict(list)
        self._below: Counter[str] = Counter()
        self._original: dict[str, str] = {}
        self._written: dict[str, str] = {}
        if style is None:
            return
        for one in entries:
            # A linked transfer names an account instead.
            if one.to_account_id is not None or one.category_id is None:
                continue
            parent_id = categories[one.category_id].parent_id
            if parent_id is not None:
                self._below[parent_id] += one.category_id not in self._rows
                self._rows[parent_id] += one.row_ids
            self._rows[one.category_id] += one.row_ids
        plain = style.model_copy(update={"replace": {}})
        for one_id in self._rows:
            category = categories[one_id]
            self._original[one_id] = category_text(category, categories, plain)
            self._written[one_id] = writer.as_written(
                category_text(category, categories, style), options
            )

    def changed(self) -> Iterable[ChangedName]:
        """Return the categories to rename. Others change only because of the one above."""
        for one_id, written in self._written.items():
            category = self._categories[one_id]
            expected = self._original[one_id]
            if category.parent_id is not None:
                expected = f"{self._written[category.parent_id]}{self._separator}{category.name}"
            if written != expected:
                yield ChangedName(
                    NameKind.CATEGORY, self._original[one_id], written, self._below[one_id]
                )

    def same(self) -> tuple[SameCategory, ...]:
        """Return the groups that would become one category."""
        # Capitals do not count, because a budget program can ignore them.
        groups: defaultdict[str, list[str]] = defaultdict(list)
        for one_id, written in self._written.items():
            groups[simple_text(written)].append(one_id)
        return tuple(
            SameCategory(
                self._written[ids[0]],
                tuple(sorted(self._original[one] for one in ids)),
                tuple(dict.fromkeys(row_id for one in ids for row_id in self._rows[one])),
            )
            for _, ids in sorted(groups.items())
            if len(ids) > 1 and not self._are_below_such_a_group(ids)
        )

    def _are_below_such_a_group(self, ids: Iterable[str]) -> bool:
        """Say whether it is enough to rename the categories above."""
        parents = {self._categories[one].parent_id for one in ids}
        written = {simple_text(self._written[one]) for one in parents if one is not None}
        return None not in parents and len(parents) > len(written) == 1
