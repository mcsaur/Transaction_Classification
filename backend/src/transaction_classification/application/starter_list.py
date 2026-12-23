"""Checks the file with the starter categories."""

from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from transaction_classification.application.categories import CategoryKind, StarterCategory
from transaction_classification.core.categories import has_forbidden_character
from transaction_classification.core.cleanup import simple_text


def _usable(name: str) -> str:
    if name != name.strip() or has_forbidden_character(name):
        raise ValueError("a name has no colon, no square brackets and no spaces at the ends")
    return name


Name = Annotated[str, StringConstraints(min_length=1, max_length=80), AfterValidator(_usable)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class _Child(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: Annotated[str, StringConstraints(pattern=r"^[a-z]+(_[a-z]+)*\.[a-z]+(_[a-z]+)*$")]
    name: Name
    description: Description = ""


class _Main(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: Annotated[str, StringConstraints(pattern=r"^[a-z]+(_[a-z]+)*$")]
    name: Name
    description: Description = ""
    # Also the kind of those below it.
    kind: CategoryKind
    children: tuple[_Child, ...] = ()

    @model_validator(mode="after")
    def _check_children(self) -> Self:
        if any(one.key.partition(".")[0] != self.key for one in self.children):
            raise ValueError("a key starts with the key of the main category")
        _refuse_twice([one.key for one in self.children])
        _refuse_twice([simple_text(one.name) for one in self.children])
        return self


class StarterList(BaseModel):
    """The file, in two levels."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # The version of this description. It grows when an existing field changes its meaning.
    schema_version: Literal[1]
    categories: Annotated[tuple[_Main, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        _refuse_twice([one.key for one in self.categories])
        _refuse_twice([simple_text(one.name) for one in self.categories])
        return self

    def as_categories(self) -> tuple[StarterCategory, ...]:
        """Return the list as the settings use it."""
        return tuple(
            StarterCategory(
                main.key,
                main.name,
                main.description,
                main.kind,
                tuple(
                    StarterCategory(one.key, one.name, one.description, main.kind)
                    for one in main.children
                ),
            )
            for main in self.categories
        )


def _refuse_twice(values: list[str]) -> None:
    if len(set(values)) < len(values):
        raise ValueError("a key or a name is there twice")
