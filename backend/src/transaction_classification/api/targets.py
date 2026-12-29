"""Lists, adds and changes the target profiles (Export Design, section 2)."""

from typing import Annotated, Self

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.api.session import LayoutProblemAnswer
from transaction_classification.application.own_targets import Target, Targets
from transaction_classification.application.session import Session
from transaction_classification.application.target_preview import preview_target
from transaction_classification.application.targets import TargetProfile


class TargetAnswer(BaseModel):
    """A budget program that files can be written for."""

    key: str
    program: str
    format: str
    version: int
    is_builtin: bool
    is_active: bool
    # None for a profile that comes with the program: it cannot be changed, only copied.
    revision: int | None
    # None if a saved profile breaks a rule of this version of the program. It is not used.
    definition: TargetProfile | None


class TargetToAdd(BaseModel):
    """A new target profile of the user. It cannot name tested versions."""

    model_config = ConfigDict(extra="forbid")

    definition: TargetProfile


class TargetChange(BaseModel):
    """A new version, or the switch. Whatever is left out stays as it is."""

    model_config = ConfigDict(extra="forbid")

    definition: TargetProfile | None = None
    is_active: Annotated[bool | None, Field(strict=True)] = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.definition is None and self.is_active is None:
            raise ValueError("nothing to change")
        return self


class TargetToTry(BaseModel):
    """A target profile that may be incomplete. Its key and name can be left out."""

    model_config = ConfigDict(extra="forbid")

    definition: dict[str, object]


class TargetPreviewAnswer(BaseModel):
    """What the draft makes of invented entries. Nothing was saved."""

    # Why the draft is not usable yet. Then there is no text.
    problems: list[LayoutProblemAnswer]
    # The whole file.
    text: str | None


def targets_routes(targets: Targets, session: Session) -> APIRouter:
    """Return the addresses for the target profiles of one user."""
    routes = APIRouter()

    @routes.get("/target-profiles")
    def list_target_profiles() -> list[TargetAnswer]:
        """Return the budget programs that files can be written for."""
        return [_answer(one) for one in targets.all()]

    @routes.post("/target-profiles", status_code=201)
    def add_target_profile(target: TargetToAdd, response: Response) -> TargetAnswer:
        return _saved(targets.add(target.definition), response)

    @routes.post("/target-profiles/preview")
    def preview_target_profile(target: TargetToTry) -> TargetPreviewAnswer:
        """Show the file that a draft makes of invented entries. Saves nothing."""
        found = preview_target(target.definition, session.writers)
        return TargetPreviewAnswer(
            problems=[
                LayoutProblemAnswer(field=one.field, code=one.code, message=one.message)
                for one in found.problems
            ],
            text=found.text,
        )

    @routes.patch("/target-profiles/{key}")
    def change_target_profile(
        key: str, change: TargetChange, if_match: Annotated[str, Header()], response: Response
    ) -> TargetAnswer:
        saved = targets.change(
            key, revision_in(if_match), profile=change.definition, is_active=change.is_active
        )
        return _saved(saved, response)

    return routes


def _saved(target: Target, response: Response) -> TargetAnswer:
    if target.revision is not None:
        response.headers["ETag"] = revision_out(target.revision)
    return _answer(target)


def _answer(target: Target) -> TargetAnswer:
    return TargetAnswer(
        key=target.key,
        program=target.program,
        format=target.format,
        version=target.version,
        is_builtin=target.is_builtin,
        is_active=target.is_active,
        revision=target.revision,
        definition=target.profile,
    )
