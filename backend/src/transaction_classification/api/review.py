"""The addresses for reviewing the open rows (API Specification, section 3)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from transaction_classification.api.revisions import revision_out
from transaction_classification.api.session import (
    TransactionAnswer,
    payee_answer,
    transaction_answer,
)
from transaction_classification.application.review import Review, ReviewRow, RowFilter
from transaction_classification.application.session import Session
from transaction_classification.core.review import CategoryReason, RowState
from transaction_classification.core.types import TransactionType

MOST_ROWS = 200

Id = Annotated[str, Field(min_length=1, max_length=100)]
SearchText = Annotated[str, Field(min_length=1, max_length=200)]


class RowsToFind(BaseModel):
    """Which rows to send. Everything that is left out does not matter."""

    model_config = ConfigDict(extra="forbid")

    state: RowState | None = None
    account_id: Id | None = None
    # Both days are included.
    first_date: date | None = None
    last_date: date | None = None
    type: TransactionType | None = None
    has_payee: bool | None = None
    # Whether the row has a suggested category.
    has_category: bool | None = None
    payee_id: Id | None = None
    category_id: Id | None = None
    bank_category: SearchText | None = None
    # Part of a text from the bank or of the name of the payee.
    text: SearchText | None = None
    # How many of the rows found are left out at the start.
    offset: Annotated[int, Field(ge=0)] = 0
    limit: Annotated[int, Field(ge=1, le=MOST_ROWS)] = 100


class CategoryCandidate(BaseModel):
    """A category that suits a row."""

    id: str
    name: str
    parent_name: str | None


class RowCategoryAnswer(BaseModel):
    """The category that a row could have and why. A single candidate is the suggestion."""

    reason: CategoryReason
    candidates: list[CategoryCandidate]


class RowAnswer(TransactionAnswer):
    """An open row with everything that the program found out about it."""

    # Only for this session.
    id: str
    # The first open file that contains the row.
    file_id: str
    account_id: str
    bank_payee: str | None
    bank_category: str | None
    state: RowState
    category: RowCategoryAnswer
    # Never confirmed together with others unless the user selected it.
    asks_each_time: bool


class StateCount(BaseModel):
    """How many open rows are in a state."""

    state: RowState
    rows: int


class RowsAnswer(BaseModel):
    """A part of the rows that were found, by date."""

    # The state that the rows show. A decision is based on it.
    revision: int
    rows: list[RowAnswer]
    # How many rows the filter found.
    found: int
    # All open rows, whatever the filter says.
    states: list[StateCount]


def review_routes(session: Session) -> APIRouter:
    """Return the addresses for the review."""
    routes = APIRouter()

    # The filter is in the body: it can contain a name, and addresses can be kept in a history.
    @routes.post("/session/rows")
    def find_rows(wanted: RowsToFind, response: Response) -> RowsAnswer:
        """Return the open rows that the filter describes. Changes nothing."""
        review = session.review()
        found = review.find(RowFilter(**wanted.model_dump(exclude={"offset", "limit"})))
        states = review.states()
        response.headers["ETag"] = revision_out(review.revision)
        return RowsAnswer(
            revision=review.revision,
            rows=[_row(review, one) for one in found[wanted.offset : wanted.offset + wanted.limit]],
            found=len(found),
            states=[StateCount(state=one, rows=states[one]) for one in RowState if one in states],
        )

    return routes


def _row(review: Review, row: ReviewRow) -> RowAnswer:
    transaction = row.transaction
    return RowAnswer(
        **dict(transaction_answer(transaction, payee_answer(review.payees, row.payee))),
        id=row.id,
        file_id=row.file_id,
        account_id=row.account_id,
        bank_payee=transaction.bank_payee,
        bank_category=transaction.bank_category,
        state=row.state,
        category=RowCategoryAnswer(
            reason=row.category.reason,
            candidates=[_category(review, one) for one in row.category.candidates],
        ),
        asks_each_time=row.asks_each_time,
    )


def _category(review: Review, category_id: str) -> CategoryCandidate:
    category = review.categories[category_id]
    parent = review.categories.get(category.parent_id or "")
    return CategoryCandidate(id=category.id, name=category.name, parent_name=parent and parent.name)
