"""Reads, adds, changes and deletes the rules of the user."""

from typing import Annotated, TypedDict, cast

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from transaction_classification.api.accounts import Name
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.rules import (
    NewRule,
    RuleChange,
    SavedRule,
    WrittenCondition,
    read_conditions,
    write_conditions,
)
from transaction_classification.application.settings import Settings
from transaction_classification.core.rules import RuleMode, RulePriority

type Revision = Annotated[str, Header()]


class RuleAnswer(BaseModel):
    """A saved rule."""

    id: str
    name: str
    # null: a general rule.
    account_id: str | None
    # All must be true.
    conditions: list[WrittenCondition]
    category_id: str
    priority: RulePriority
    mode: RuleMode
    is_active: bool
    revision: int


class RuleToAdd(BaseModel):
    """A new rule. It only suggests, unless it says something else."""

    model_config = ConfigDict(extra="forbid")

    name: Name
    # Must be there, so that nobody forgets it by accident. null: for all accounts.
    account_id: str | None
    conditions: list[WrittenCondition]
    category_id: str
    priority: RulePriority = RulePriority.NORMAL
    mode: RuleMode = RuleMode.SUGGEST
    is_active: Annotated[bool, Field(strict=True)] = True


class RuleToChange(TypedDict, total=False):
    """What to change. Whatever is left out stays as it is."""

    __pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[misc]

    name: Name
    account_id: str | None
    # Replaces all conditions.
    conditions: list[WrittenCondition]
    category_id: str
    priority: RulePriority
    mode: RuleMode
    is_active: Annotated[bool, Field(strict=True)]


def rules_routes(settings: Settings) -> APIRouter:
    """Return the addresses for the rules of one user."""
    routes = APIRouter()

    # No "async": reading the file would stop all other requests for that time.
    @routes.get("/rules")
    def get_rules() -> list[RuleAnswer]:
        """Return them in the order in which they win."""
        return [_described(one) for one in settings.rules()]

    @routes.post("/rules", status_code=201)
    def add_rule(rule: RuleToAdd, response: Response) -> RuleAnswer:
        values = dict(rule) | {"conditions": read_conditions(rule.conditions)}
        return _answer(settings.add_rule(NewRule(**values)), response)

    @routes.patch("/rules/{rule_id}")
    def change_rule(
        rule_id: str, change: RuleToChange, if_match: Revision, response: Response
    ) -> RuleAnswer:
        values: dict[str, object] = {**change}
        if "conditions" in change:
            values["conditions"] = read_conditions(change["conditions"])
        saved = settings.change_rule(rule_id, revision_in(if_match), cast("RuleChange", values))
        return _answer(saved, response)

    @routes.delete("/rules/{rule_id}", status_code=204)
    def delete_rule(rule_id: str, if_match: Revision) -> None:
        settings.delete_rule(rule_id, revision_in(if_match))

    return routes


def _described(rule: SavedRule) -> RuleAnswer:
    return RuleAnswer(
        id=rule.id,
        name=rule.name,
        account_id=rule.account_id,
        conditions=write_conditions(rule.conditions),
        category_id=rule.category_id,
        priority=rule.priority,
        mode=rule.mode,
        is_active=rule.is_active,
        revision=rule.revision,
    )


def _answer(rule: SavedRule, response: Response) -> RuleAnswer:
    response.headers["ETag"] = revision_out(rule.revision)
    return _described(rule)
