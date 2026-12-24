"""Reads, saves, changes and deletes the "always" choices of the user."""

from dataclasses import asdict
from datetime import date
from typing import Annotated, TypedDict, cast

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.payee_defaults import (
    NewPayeeDefault,
    PayeeDefault,
    PayeeDefaultChange,
    RowChanges,
)
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.choices import ChoiceEffect
from transaction_classification.core.review import suitable_types
from transaction_classification.core.types import Direction, TransactionType

type Revision = Annotated[str, Header()]


class PayeeDefaultToSave(BaseModel):
    """A choice for a payee, money in one direction and one account, or null for all accounts."""

    model_config = ConfigDict(extra="forbid")

    payee_id: str
    direction: Direction
    # Must be there, so that nobody forgets it by accident.
    account_id: str | None
    type: TransactionType
    category_id: str
    # The type that the bank's layout gave the row.
    layout_type: TransactionType


class PayeeDefaultToChange(TypedDict, total=False):
    """What to change. Whatever is left out stays as it is."""

    __pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[misc]

    type: TransactionType
    category_id: str
    is_active: Annotated[bool, Field(strict=True)]


class PayeeDefaultAnswer(BaseModel):
    """A saved choice. A change of it is a change of the payee."""

    id: str
    payee_id: str
    direction: Direction
    account_id: str | None
    type: TransactionType
    category_id: str
    layout_type: TransactionType
    is_active: bool
    created_on: date
    payee_revision: int
    # The types that can be chosen with a category of each kind, for money in this direction.
    suitable_types: dict[CategoryKind, list[TransactionType]]


class RowChangesAnswer(BaseModel):
    """What a change of a choice did to the open rows."""

    # Rows that were ready and are not any more, and the other way round.
    rows_back_to_review: int
    became_ready: int
    # Why, if a choice still fills in the rows that went back or is archived.
    back_because: list[ChoiceEffect]


class ChangedChoiceAnswer(PayeeDefaultAnswer, RowChangesAnswer):
    """A changed choice, and what the change did to the open rows."""


def payee_defaults_routes(settings: Settings, session: Session) -> APIRouter:
    """Return the addresses for the choices of one user."""
    routes = APIRouter()

    # No "async": reading the file would stop all other requests for that time.
    @routes.get("/payee-defaults")
    def get_payee_defaults() -> list[PayeeDefaultAnswer]:
        return [_described(one) for one in settings.payee_defaults()]

    # If-Match has the revision of the payee, here and below.
    @routes.post("/payee-defaults", status_code=201)
    def save_payee_default(
        default: PayeeDefaultToSave, if_match: Revision, response: Response
    ) -> PayeeDefaultAnswer:
        """Save a choice. It replaces the one for the same payee, direction and account."""
        new = NewPayeeDefault(**dict(default))
        return _answer(settings.save_payee_default(revision_in(if_match), new), response)

    @routes.patch("/payee-defaults/{default_id}")
    def change_payee_default(
        default_id: str, change: PayeeDefaultToChange, if_match: Revision, response: Response
    ) -> ChangedChoiceAnswer:
        changed, rows = session.change_choice(
            default_id, revision_in(if_match), cast("PayeeDefaultChange", change)
        )
        return _changed(changed, rows, response)

    @routes.delete("/payee-defaults/{default_id}")
    def delete_payee_default(default_id: str, if_match: Revision) -> RowChangesAnswer:
        rows = session.delete_choice(default_id, revision_in(if_match))
        return RowChangesAnswer(**asdict(rows))

    # Without If-Match, because it never replaces anything.
    @routes.post("/payee-defaults/{default_id}/bring-back")
    def bring_back_payee_default(default_id: str, response: Response) -> ChangedChoiceAnswer:
        """Save a choice again that was deleted since the program started, exactly as it was."""
        return _changed(*session.bring_back_choice(default_id), response)

    return routes


def _answer(default: PayeeDefault, response: Response) -> PayeeDefaultAnswer:
    response.headers["ETag"] = revision_out(default.payee_revision)
    return _described(default)


def _changed(default: PayeeDefault, rows: RowChanges, response: Response) -> ChangedChoiceAnswer:
    return ChangedChoiceAnswer(**dict(_answer(default, response)), **asdict(rows))


def _described(default: PayeeDefault) -> PayeeDefaultAnswer:
    return PayeeDefaultAnswer(**asdict(default), suitable_types=suitable_types(default.direction))
