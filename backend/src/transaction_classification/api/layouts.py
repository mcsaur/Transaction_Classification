"""Lists, adds and changes bank layouts (Import Profiles, section 7)."""

from typing import Annotated, Self

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.layouts import Layout, Layouts
from transaction_classification.application.profiles import ImportProfile


class LayoutAnswer(BaseModel):
    """A layout that comes with the program, or one of the user."""

    key: str
    name: str
    version: int
    is_builtin: bool
    is_active: bool
    # None for a layout that comes with the program: it cannot be changed, only copied.
    revision: int | None
    # None if a saved layout breaks a rule of this version of the program. It is not used.
    definition: ImportProfile | None


class LayoutToAdd(BaseModel):
    """A new layout of the user."""

    model_config = ConfigDict(extra="forbid")

    definition: ImportProfile


class LayoutChange(BaseModel):
    """A new version, or the switch. Whatever is left out stays as it is."""

    model_config = ConfigDict(extra="forbid")

    definition: ImportProfile | None = None
    is_active: Annotated[bool | None, Field(strict=True)] = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.definition is None and self.is_active is None:
            raise ValueError("nothing to change")
        return self


def layouts_routes(layouts: Layouts) -> APIRouter:
    """Return the addresses for the bank layouts of one user."""
    routes = APIRouter()

    @routes.get("/import-profiles")
    def get_layouts() -> list[LayoutAnswer]:
        return [_answer(one) for one in layouts.all()]

    @routes.post("/import-profiles", status_code=201)
    def add_layout(layout: LayoutToAdd, response: Response) -> LayoutAnswer:
        return _answer(layouts.add(layout.definition), response)

    @routes.patch("/import-profiles/{key}")
    def change_layout(
        key: str, change: LayoutChange, if_match: Annotated[str, Header()], response: Response
    ) -> LayoutAnswer:
        saved = layouts.change(
            key, revision_in(if_match), profile=change.definition, is_active=change.is_active
        )
        return _answer(saved, response)

    return routes


def _answer(layout: Layout, response: Response | None = None) -> LayoutAnswer:
    if response is not None and layout.revision is not None:
        response.headers["ETag"] = revision_out(layout.revision)
    return LayoutAnswer(
        key=layout.key,
        name=layout.name,
        version=layout.version,
        is_builtin=layout.is_builtin,
        is_active=layout.is_active,
        revision=layout.revision,
        definition=layout.profile,
    )
