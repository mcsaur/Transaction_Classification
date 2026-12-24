"""The user's own categories for the categories that a bank sends."""

from typing import Annotated

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field
from pydantic import StringConstraints as Text

from transaction_classification.api.accounts import ONE_LINE
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.bank_categories import (
    BankCategoryMapping,
    BankCategoryMappings,
)
from transaction_classification.application.reading import MAX_VALUE_LENGTH
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings

type BankName = Annotated[
    str, Text(strip_whitespace=True, min_length=1, max_length=200, pattern=ONE_LINE)
]
# As long as a bank may write it.
type BankCategoryName = Annotated[
    str, Text(strip_whitespace=True, min_length=1, max_length=MAX_VALUE_LENGTH)
]
MOST_MAPPINGS = 5_000


class Mapping(BaseModel):
    """One of the user's categories for a category of a bank. Capitals do not matter."""

    model_config = ConfigDict(extra="forbid")

    institution: BankName
    bank_category: BankCategoryName
    category_id: str


class MappingsToSave(BaseModel):
    """All mappings that there should be. Whatever is left out is removed."""

    model_config = ConfigDict(extra="forbid")

    mappings: Annotated[list[Mapping], Field(max_length=MOST_MAPPINGS)]


class SavedMapping(BaseModel):
    """A saved mapping, with the texts as they are compared."""

    institution: str
    bank_category: str
    category_id: str


class MappingsAnswer(BaseModel):
    """All mappings, sorted by bank."""

    # One for all of them together.
    revision: int
    mappings: list[SavedMapping]


class OpenBankCategoryAnswer(BaseModel):
    """A category that a bank sent in the open files."""

    # Empty: the account has no bank name, so nothing can be saved for it.
    institution: str
    bank_category: str
    rows: int


class OpenBankCategoriesAnswer(BaseModel):
    """The categories of the banks in the open files, by bank and the most frequent first."""

    found: list[OpenBankCategoryAnswer]
    not_shown: int
    files_not_counted: int


def bank_categories_routes(settings: Settings, session: Session) -> APIRouter:
    """Return the addresses for the categories of the banks."""
    routes = APIRouter()

    @routes.get("/bank-category-mappings")
    def get_bank_category_mappings(response: Response) -> MappingsAnswer:
        return _answer(settings.bank_categories(), response)

    @routes.put("/bank-category-mappings")
    def save_bank_category_mappings(
        wanted: MappingsToSave, if_match: Annotated[str, Header()], response: Response
    ) -> MappingsAnswer:
        """Save these mappings instead of all others, or nothing."""
        new = [BankCategoryMapping(**dict(one)) for one in wanted.mappings]
        return _answer(settings.save_bank_categories(revision_in(if_match), new), response)

    @routes.get("/session/bank-categories")
    def get_open_bank_categories() -> OpenBankCategoriesAnswer:
        """Return the categories that the banks sent in the open files. Saves nothing."""
        return OpenBankCategoriesAnswer.model_validate(
            session.bank_categories(), from_attributes=True
        )

    return routes


def _answer(saved: BankCategoryMappings, response: Response) -> MappingsAnswer:
    response.headers["ETag"] = revision_out(saved.revision)
    return MappingsAnswer(
        revision=saved.revision,
        mappings=[SavedMapping.model_validate(one, from_attributes=True) for one in saved.mappings],
    )
