"""Lists, adds and changes the layouts of all files (Import Profiles, section 7)."""

from typing import Annotated, Self

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.history import HistoryLayout
from transaction_classification.application.layouts import Layout, Layouts
from transaction_classification.application.profiles import FileLayout, ImportProfile


class AnyLayoutAnswer(BaseModel):
    """What both kinds of layouts have in common."""

    key: str
    name: str
    version: int
    is_builtin: bool
    is_active: bool
    # None for a layout that comes with the program: it cannot be changed, only copied.
    revision: int | None


class LayoutAnswer(AnyLayoutAnswer):
    """A layout for bank files that comes with the program, or one of the user."""

    # None if a saved layout breaks a rule of this version of the program. It is not used.
    definition: ImportProfile | None


class HistoryLayoutAnswer(AnyLayoutAnswer):
    """The same for the exports of budget programs."""

    definition: HistoryLayout | None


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


class HistoryLayoutToAdd(BaseModel):
    """A new layout of the user for the exports of a budget program."""

    model_config = ConfigDict(extra="forbid")

    definition: HistoryLayout


class HistoryLayoutChange(BaseModel):
    """A new version, or the switch. Whatever is left out stays as it is."""

    model_config = ConfigDict(extra="forbid")

    definition: HistoryLayout | None = None
    is_active: Annotated[bool | None, Field(strict=True)] = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.definition is None and self.is_active is None:
            raise ValueError("nothing to change")
        return self


def layouts_routes(layouts: Layouts) -> APIRouter:
    """Return the addresses for the layouts of one user."""
    routes = APIRouter()

    @routes.get("/import-profiles")
    def get_layouts() -> list[LayoutAnswer]:
        return [_answer(one) for one in layouts.all()]

    @routes.post("/import-profiles", status_code=201)
    def add_layout(layout: LayoutToAdd, response: Response) -> LayoutAnswer:
        return _saved(_answer(layouts.add(layout.definition)), response)

    @routes.patch("/import-profiles/{key}")
    def change_layout(
        key: str, change: LayoutChange, if_match: Annotated[str, Header()], response: Response
    ) -> LayoutAnswer:
        saved = layouts.change(
            key, revision_in(if_match), profile=change.definition, is_active=change.is_active
        )
        return _saved(_answer(saved), response)

    @routes.get("/history-layouts")
    def get_history_layouts() -> list[HistoryLayoutAnswer]:
        return [_history_answer(one) for one in layouts.for_history.all()]

    @routes.post("/history-layouts", status_code=201)
    def add_history_layout(layout: HistoryLayoutToAdd, response: Response) -> HistoryLayoutAnswer:
        return _saved(_history_answer(layouts.for_history.add(layout.definition)), response)

    @routes.patch("/history-layouts/{key}")
    def change_history_layout(
        key: str,
        change: HistoryLayoutChange,
        if_match: Annotated[str, Header()],
        response: Response,
    ) -> HistoryLayoutAnswer:
        saved = layouts.for_history.change(
            key, revision_in(if_match), profile=change.definition, is_active=change.is_active
        )
        return _saved(_history_answer(saved), response)

    return routes


def _saved[Answer: AnyLayoutAnswer](answer: Answer, response: Response) -> Answer:
    if answer.revision is not None:
        response.headers["ETag"] = revision_out(answer.revision)
    return answer


def _answer(layout: Layout[ImportProfile]) -> LayoutAnswer:
    return LayoutAnswer(**vars(_common(layout)), definition=layout.profile)


def _history_answer(layout: Layout[HistoryLayout]) -> HistoryLayoutAnswer:
    return HistoryLayoutAnswer(**vars(_common(layout)), definition=layout.profile)


def _common[Definition: FileLayout](layout: Layout[Definition]) -> AnyLayoutAnswer:
    return AnyLayoutAnswer(
        key=layout.key,
        name=layout.name,
        version=layout.version,
        is_builtin=layout.is_builtin,
        is_active=layout.is_active,
        revision=layout.revision,
    )
