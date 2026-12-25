"""What the user decides about the category names of a budget (Export Design, section 6).

The choices exist only in memory, like the export. Only new categories are saved.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from transaction_classification.application.categories import Category, NewPath
from transaction_classification.application.history import CategoryUse, NameKey, name_key
from transaction_classification.application.history_matches import Match
from transaction_classification.core.categories import (
    LONGEST_NAME,
    CategoryKind,
    has_forbidden_character,
)
from transaction_classification.core.types import TransactionType

# In percent: from how many rows in one direction a category is probably income or spending.
CLEAR_DIRECTION = 70


class NameAction(StrEnum):
    """What a category name of the budget becomes. A code never changes its meaning."""

    USE = "use"  # one of the user's categories
    ADD = "add"  # a new category with this name; afterwards it is used
    IGNORE = "ignore"  # its rows teach no category, but still the payee
    PER_PAYEE = "per_payee"  # too vague: the user decides for each payee


class CannotAdd(StrEnum):
    """Why a name cannot become a new category. A code never changes its meaning."""

    EXISTS = "exists"
    ARCHIVED = "archived"  # it exists, or the one above it, but it is not in use
    MISPLACED_COLON = "misplaced_colon"
    TOO_MANY_LEVELS = "too_many_levels"
    FORBIDDEN_CHARACTER = "forbidden_character"
    TOO_LONG = "too_long"


class WrongCategoryNameError(Exception):
    """A name is not in the export, is there twice, or its choice is not complete."""


class NameCannotBeAddedError(Exception):
    """The name cannot become a new category as it is."""


@dataclass(frozen=True)
class NameChoice:
    """What the user decided. A new category is saved at once, so it is one to use."""

    action: NameAction
    # Only for USE.
    category_id: str | None = None


@dataclass(frozen=True)
class WantedChoice:
    """A choice as the user sends it."""

    name: str = field(repr=False)
    action: NameAction
    # Only for USE.
    category_id: str | None = None
    # Only for ADD.
    kind: CategoryKind | None = None


@dataclass(frozen=True)
class NameInBudget:
    """A category name with everything that helps to decide about it."""

    name: str = field(repr=False)
    rows: int
    # None: the user has not decided yet.
    choice: NameChoice | None
    # Only a suggestion. Nothing happens until the user agrees.
    suggested: NameChoice | None
    # None: it can be added.
    cannot_add: CannotAdd | None
    # The kind that a new one probably has, or has to have, because the one above it exists.
    # None: its rows do not say it.
    kind: CategoryKind | None
    kind_is_fixed: bool
    # The category above it that would be added too.
    also_adds: str | None = field(repr=False)


def names_in_budget(
    uses: Sequence[CategoryUse],
    matches: Iterable[Match],
    categories: Sequence[Category],
    choices: Mapping[NameKey, NameChoice],
    placeholders: Sequence[str],
) -> tuple[NameInBudget, ...]:
    """Return the names of the export, the most frequent first."""
    saved = _by_key(categories)
    ignored = {name_key(one) for one in placeholders}
    kinds = _probable_kinds(uses, matches)
    found = []
    for use in uses:
        same = saved.get(use.key)
        above = saved.get(use.key[:1]) if len(use.key) > 1 else None
        suggested = None
        if use.key in ignored:
            suggested = NameChoice(NameAction.IGNORE)
        elif same is not None and same.is_active:
            suggested = NameChoice(NameAction.USE, same.id)
        cannot_add = _why_not(use.name, same, above)
        is_below_new = len(use.key) > 1 and above is None and cannot_add is None
        found.append(
            NameInBudget(
                use.name,
                use.rows,
                choices.get(use.key),
                suggested,
                cannot_add,
                kind=above.kind if above else kinds[use.key[0]],
                kind_is_fixed=above is not None,
                also_adds=_levels(use.name)[0] if is_below_new else None,
            )
        )
    return tuple(sorted(found, key=lambda one: (-one.rows, name_key(one.name))))


def check_choices(
    wanted: Sequence[WantedChoice], names: Sequence[NameInBudget]
) -> dict[NameKey, NewPath]:
    """Return the new categories that these choices need, by name.

    Raise WrongCategoryNameError or NameCannotBeAddedError. Whether the categories to use exist is
    checked when everything is saved.
    """
    known = {name_key(one.name): one for one in names}
    keys = [name_key(one.name) for one in wanted]
    if len(set(keys)) < len(keys) or not set(keys) <= set(known):
        raise WrongCategoryNameError
    new: dict[NameKey, NewPath] = {}
    for key, one in zip(keys, wanted, strict=True):
        if (one.category_id is not None) != (one.action is NameAction.USE) or (
            one.kind is not None
        ) != (one.action is NameAction.ADD):
            raise WrongCategoryNameError
        if one.kind is not None:
            if known[key].cannot_add is not None:
                raise NameCannotBeAddedError
            new[key] = NewPath(_levels(known[key].name), one.kind)
    return new


def _by_key(categories: Sequence[Category]) -> dict[NameKey, Category]:
    names = {one.id: one.name for one in categories}
    return {
        tuple(
            level
            for name in ([names[one.parent_id]] if one.parent_id else []) + [one.name]
            for level in name_key(name)
        ): one
        for one in categories
    }


def _levels(name: str) -> tuple[str, ...]:
    return tuple(level.strip() for level in name.split(":"))


def _why_not(name: str, same: Category | None, above: Category | None) -> CannotAdd | None:
    levels = _levels(name)
    if same is not None:
        return CannotAdd.EXISTS if same.is_active else CannotAdd.ARCHIVED
    if not all(levels):
        return CannotAdd.MISPLACED_COLON
    if len(levels) > 2:
        return CannotAdd.TOO_MANY_LEVELS
    if any(has_forbidden_character(level) or not level.isprintable() for level in levels):
        return CannotAdd.FORBIDDEN_CHARACTER
    if any(len(level) > LONGEST_NAME for level in levels):
        return CannotAdd.TOO_LONG
    return CannotAdd.ARCHIVED if above is not None and not above.is_active else None


def _probable_kinds(
    uses: Sequence[CategoryUse], matches: Iterable[Match]
) -> dict[str, CategoryKind | None]:
    """Return a kind for each main category, because those below it have the same one.

    None: the rows do not say it. The words of a name are not used: it can be in any language.
    """
    of_bank: dict[str, Counter[bool]] = {}
    for one in matches:
        if one.entry.category is not None:
            is_transfer = (
                one.row.transaction.type_decision.type is TransactionType.TRANSFER_CANDIDATE
            )
            of_bank.setdefault(name_key(one.entry.category)[0], Counter())[is_transfer] += 1
    by_main: dict[str, list[CategoryUse]] = {}
    for use in uses:
        by_main.setdefault(use.key[0], []).append(use)
    return {
        main: _probable_kind(some, of_bank.get(main, Counter())) for main, some in by_main.items()
    }


def _probable_kind(uses: Sequence[CategoryUse], of_bank: Counter[bool]) -> CategoryKind | None:
    rows = sum(use.rows for use in uses)
    # Not everyone enters transfers as such, so the bank rows count too.
    if of_bank[True] > of_bank[False] or sum(use.transfers for use in uses) * 2 > rows:
        return CategoryKind.TRANSFER
    if sum(use.money_in for use in uses) * 100 >= rows * CLEAR_DIRECTION:
        return CategoryKind.INCOME
    if sum(use.money_out for use in uses) * 100 >= rows * CLEAR_DIRECTION:
        return CategoryKind.EXPENSE
    return None
