"""The categories that the program remembers for a user (Taxonomy Design)."""

from dataclasses import dataclass
from typing import TypedDict

from transaction_classification.core.categories import CategoryKind


@dataclass(frozen=True)
class NewCategory:
    """A category as the user enters it: a kind for a main one, otherwise its parent."""

    name: str
    # Tells similar categories apart. Can be empty.
    description: str = ""
    kind: CategoryKind | None = None
    parent_id: str | None = None


@dataclass(frozen=True)
class NewPath:
    """A category to add by its whole name. The one above it is added too if it is missing."""

    # One or two.
    levels: tuple[str, ...]
    kind: CategoryKind


@dataclass(frozen=True)
class Category:
    """A saved category."""

    id: str
    name: str
    description: str
    # The same as the kind of the parent. It never changes.
    kind: CategoryKind
    parent_id: str | None
    # Only for a category of the starter list. It never changes, also with another name.
    template_key: str | None
    # An archived category is not offered any more.
    is_active: bool
    revision: int


class CategoryChange(TypedDict, total=False):
    """What to change in a category. The kind stays as it is."""

    name: str
    description: str
    parent_id: str | None
    is_active: bool


@dataclass(frozen=True)
class StarterCategory:
    """A category of the list that comes with the program."""

    key: str
    name: str
    description: str
    kind: CategoryKind
    children: tuple[StarterCategory, ...] = ()


@dataclass(frozen=True)
class Merged:
    """How much a merge changed."""

    # Payees that had it as a possible category.
    payees: int
    bank_categories: int
    payee_defaults: int
    rules: int


class CategoryNotFoundError(Exception):
    """The user has no such category."""


class CategoryNameTakenError(Exception):
    """A category beside it has this name already, perhaps written with other capitals."""


class CategoryNameTakenByArchivedError(CategoryNameTakenError):
    """The category with this name is archived, so the user may not expect it."""


class WrongParentError(Exception):
    """This cannot be the parent: unknown, of another kind, or there would be three levels."""


class ArchivedParentError(Exception):
    """A category in use cannot be below an archived one."""


class CategoryInUseError(Exception):
    """Something still uses the category, so it cannot be deleted."""


class CategoriesExistError(Exception):
    """The starter list is only for a user without categories."""


class UnknownCategoryError(Exception):
    """A payee cannot get this category, because it does not exist (any more)."""


class ArchivedCategoryError(Exception):
    """An archived category cannot be chosen again. Whoever has it already keeps it."""


class CannotMergeError(Exception):
    """The categories do not fit: another kind, others below it, the same one, or unknown."""
