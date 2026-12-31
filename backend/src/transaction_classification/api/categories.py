"""Reads, adds, changes and deletes the categories of the user."""

from collections.abc import Sequence
from typing import Annotated, Self, TypedDict, cast

from fastapi import APIRouter, Header, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from pydantic import StringConstraints as Text
from pydantic_core import PydanticCustomError

from transaction_classification.api.accounts import ONE_LINE, Name
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.categories import (
    Category,
    CategoryChange,
    NewCategory,
    StarterCategory,
)
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings
from transaction_classification.core.categories import CategoryKind, has_forbidden_character


def _no_forbidden_character(name: str) -> str:
    if has_forbidden_character(name):
        raise PydanticCustomError(
            "forbidden_character", "A category has no colon and no square brackets."
        )
    return name


CategoryName = Annotated[Name, AfterValidator(_no_forbidden_character)]
Description = Annotated[str, Text(strip_whitespace=True, max_length=200, pattern=ONE_LINE)]
type Revision = Annotated[str, Header()]


class CategoryAnswer(BaseModel):
    """A saved category."""

    id: str
    name: str
    description: str
    kind: CategoryKind
    parent_id: str | None
    template_key: str | None
    is_active: bool
    revision: int


class MergeAnswer(BaseModel):
    """What a merge did."""

    payees: int
    # Categories of a bank that have the other category now.
    bank_categories: int
    # "Always" choices that have the other category now.
    payee_defaults: int
    rules: int


class StarterCategoryAnswer(BaseModel):
    """A category of the starter list, with those below it."""

    name: str
    description: str
    kind: CategoryKind
    children: list[StarterCategoryAnswer]


class CategoryToAdd(BaseModel):
    """A new category. Either a kind, or the parent, which has a kind already."""

    model_config = ConfigDict(extra="forbid")

    name: CategoryName
    description: Description = ""
    kind: CategoryKind | None = None
    parent_id: str | None = None

    @model_validator(mode="after")
    def _check_place(self) -> Self:
        if (self.kind is None) == (self.parent_id is None):
            raise PydanticCustomError("kind_or_parent", "Send either a kind or a parent.")
        return self


class CategoryToChange(TypedDict, total=False):
    """What to change. Whatever is left out stays as it is. The kind never changes."""

    __pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[misc]

    name: CategoryName
    description: Description
    # null: a main category.
    parent_id: str | None
    is_active: Annotated[bool, Field(strict=True)]


class MergeInto(BaseModel):
    """The category that stays."""

    model_config = ConfigDict(extra="forbid")

    into_id: str


def categories_routes(
    settings: Settings, session: Session, starter: Sequence[StarterCategory]
) -> APIRouter:
    """Return the addresses for the categories of one user."""
    routes = APIRouter()

    # No "async": reading the file would stop all other requests for that time.
    @routes.get("/categories")
    def get_categories() -> list[CategoryAnswer]:
        return [_plain(category) for category in settings.categories()]

    @routes.post("/categories", status_code=201)
    def add_category(category: CategoryToAdd, response: Response) -> CategoryAnswer:
        new = NewCategory(category.name, category.description, category.kind, category.parent_id)
        return _answer(settings.add_category(new), response)

    @routes.patch("/categories/{category_id}")
    def change_category(
        category_id: str, change: CategoryToChange, if_match: Revision, response: Response
    ) -> CategoryAnswer:
        """Archiving a category also archives those below it."""
        saved = settings.change_category(
            category_id, revision_in(if_match), cast("CategoryChange", change)
        )
        return _answer(saved, response)

    @routes.delete("/categories/{category_id}", status_code=204)
    def delete_category(category_id: str, if_match: Revision) -> None:
        """Remove a category that nothing uses, also no confirmed row."""
        session.delete_category(category_id, revision_in(if_match))

    @routes.post("/categories/{category_id}/merge")
    def merge_category(category_id: str, target: MergeInto, if_match: Revision) -> MergeAnswer:
        """Give everything that uses this category the other one, and delete it."""
        changed = session.merge_category(category_id, revision_in(if_match), target.into_id)
        return MergeAnswer.model_validate(changed, from_attributes=True)

    @routes.get("/starter-categories")
    def get_starter_categories() -> list[StarterCategoryAnswer]:
        """Return the list that comes with the program. Nothing is saved."""
        return [StarterCategoryAnswer.model_validate(one, from_attributes=True) for one in starter]

    @routes.post("/starter-categories", status_code=201)
    def add_starter_categories() -> list[CategoryAnswer]:
        """Save the starter list. Only if there are no categories yet."""
        return [_plain(category) for category in settings.add_starter_categories(starter)]

    return routes


def _plain(category: Category) -> CategoryAnswer:
    return CategoryAnswer.model_validate(category, from_attributes=True)


def _answer(category: Category, response: Response) -> CategoryAnswer:
    response.headers["ETag"] = revision_out(category.revision)
    return _plain(category)
