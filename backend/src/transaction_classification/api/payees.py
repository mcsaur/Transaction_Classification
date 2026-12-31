"""Reads, adds, changes and deletes the payees of the user and the texts that identify them."""

from typing import Annotated, TypedDict, cast

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field
from pydantic import StringConstraints as Text

from transaction_classification.api.accounts import ONE_LINE, Name
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.payees import (
    AliasChange,
    NewAlias,
    NewPayee,
    Payee,
    PayeeChange,
    PayeeKind,
)
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import TextMatch

MAX_ALIASES = 100  # in one request
MAX_CATEGORIES = 100

AliasText = Annotated[
    str, Text(strip_whitespace=True, min_length=1, max_length=200, pattern=ONE_LINE)
]
# null means all banks. An empty name is refused, because it can be a mistake.
Bank = Name
YesOrNo = Annotated[bool, Field(strict=True)]
CategoryIds = Annotated[list[str], Field(max_length=MAX_CATEGORIES)]


class AliasAnswer(BaseModel):
    """A saved identifying text, in lower case and with single spaces."""

    id: str
    match: TextMatch
    text: str
    institution: str | None


class PayeeAnswer(BaseModel):
    """A saved payee with its texts and possible categories."""

    id: str
    name: str
    kind: PayeeKind
    # What sort of store it is, for rules. null: not chosen.
    merchant_type: MerchantType | None
    ask_each_time: bool
    is_active: bool
    aliases: list[AliasAnswer]
    # The possible categories, in the order of /categories.
    category_ids: list[str]
    revision: int


class AliasToAdd(BaseModel):
    """A new identifying text. The bank must be there, so that nobody forgets it by accident."""

    model_config = ConfigDict(extra="forbid")

    match: TextMatch
    text: AliasText
    institution: Bank | None


class AliasToChange(TypedDict, total=False):
    """What to change. Whatever is left out stays as it is."""

    __pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[misc]

    match: TextMatch
    text: AliasText
    institution: Bank | None


class PayeeToAdd(BaseModel):
    """A new payee. Without ask_each_time, the kind decides.

    A person, an own account and cash have no merchant type. One that is sent is not saved.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name
    kind: PayeeKind
    merchant_type: MerchantType | None = None
    ask_each_time: YesOrNo | None = None
    aliases: Annotated[list[AliasToAdd], Field(max_length=MAX_ALIASES)] = []
    category_ids: CategoryIds = []


class PayeeToChange(TypedDict, total=False):
    """What to change. Whatever is left out stays as it is."""

    __pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[misc]

    name: Name
    # A person, an own account and cash have no merchant type, so these kinds remove it.
    kind: PayeeKind
    merchant_type: MerchantType | None
    ask_each_time: YesOrNo
    is_active: YesOrNo
    # Replaces all possible categories.
    category_ids: CategoryIds


class CopiesAnswer(BaseModel):
    """The copies of the settings from before upgrades. Deleted names can still be in them."""

    names: list[str]


type Revision = Annotated[str, Header()]


def payees_routes(settings: Settings, session: Session) -> APIRouter:
    """Return the addresses for the payees of one user."""
    routes = APIRouter()

    # No "async": reading the file would stop all other requests for that time.
    @routes.get("/payees")
    def get_payees() -> list[PayeeAnswer]:
        return [PayeeAnswer.model_validate(one, from_attributes=True) for one in settings.payees()]

    @routes.post("/payees", status_code=201)
    def add_payee(payee: PayeeToAdd, response: Response) -> PayeeAnswer:
        new = NewPayee(
            name=payee.name,
            kind=payee.kind,
            merchant_type=payee.merchant_type,
            ask_each_time=payee.ask_each_time,
            aliases=tuple(new_alias(alias) for alias in payee.aliases),
            category_ids=tuple(payee.category_ids),
        )
        return _answer(settings.add_payee(new), response)

    @routes.patch("/payees/{payee_id}")
    def change_payee(
        payee_id: str, change: PayeeToChange, if_match: Revision, response: Response
    ) -> PayeeAnswer:
        saved = settings.change_payee(payee_id, revision_in(if_match), cast("PayeeChange", change))
        return _answer(saved, response)

    @routes.delete("/payees/{payee_id}", status_code=204)
    def delete_payee(payee_id: str, if_match: Revision) -> None:
        """Remove the payee with its texts and choices.

        Copies from before upgrades can still contain them.
        """
        session.delete_payee(payee_id, revision_in(if_match))

    # The revision of a payee also counts the changes of its texts.
    @routes.post("/payees/{payee_id}/aliases", status_code=201)
    def add_alias(
        payee_id: str, alias: AliasToAdd, if_match: Revision, response: Response
    ) -> PayeeAnswer:
        saved = settings.add_alias(payee_id, revision_in(if_match), new_alias(alias))
        return _answer(saved, response)

    @routes.patch("/payees/{payee_id}/aliases/{alias_id}")
    def change_alias(
        payee_id: str, alias_id: str, change: AliasToChange, if_match: Revision, response: Response
    ) -> PayeeAnswer:
        saved = settings.change_alias(
            payee_id, revision_in(if_match), alias_id, cast("AliasChange", change)
        )
        return _answer(saved, response)

    @routes.delete("/payees/{payee_id}/aliases/{alias_id}")
    def delete_alias(
        payee_id: str, alias_id: str, if_match: Revision, response: Response
    ) -> PayeeAnswer:
        return _answer(settings.delete_alias(payee_id, revision_in(if_match), alias_id), response)

    @routes.get("/settings-copies")
    def get_settings_copies() -> CopiesAnswer:
        return CopiesAnswer(names=settings.copies())

    @routes.delete("/settings-copies")
    def delete_settings_copies() -> CopiesAnswer:
        """Delete all copies. The answer names those that are still there."""
        return CopiesAnswer(names=settings.delete_copies())

    return routes


def new_alias(alias: AliasToAdd) -> NewAlias:
    """Return the text as the settings and the session use it."""
    return NewAlias(match=alias.match, text=alias.text, institution=alias.institution)


def _answer(payee: Payee, response: Response) -> PayeeAnswer:
    response.headers["ETag"] = revision_out(payee.revision)
    return PayeeAnswer.model_validate(payee, from_attributes=True)
