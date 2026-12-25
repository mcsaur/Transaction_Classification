"""Opens and closes the export of a budget program. Nothing from it is ever written or logged."""

from collections import Counter
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.api.session import (
    CSV_BODY,
    FileName,
    SessionAnswer,
    read_body,
    session_answer,
)
from transaction_classification.application.history import EntryKind, HistoryProblem
from transaction_classification.application.reading import RowProblem
from transaction_classification.application.session import HistoryState, Session
from transaction_classification.core.values import ValueProblem


class HistoryAccountAnswer(BaseModel):
    """An account that the export names."""

    name: str
    # None if no account here has this name, or several do with other capitals.
    account_id: str | None
    rows: int


class InvalidHistoryRowAnswer(BaseModel):
    """A row that cannot be used, with the reason. Its content is not repeated."""

    line: int
    problem: RowProblem | ValueProblem | HistoryProblem
    column: str | None


class HistoryAnswer(BaseModel):
    """What the program read in the export.

    Entries are counted once for each account, so a transfer counts twice. An entry with several
    categories has several rows.
    """

    revision: int
    name: str
    layout_name: str
    entries: int
    # Parts of the entries. The program learns nothing from them.
    transfers: int
    splits: int
    first_date: date | None
    last_date: date | None
    invalid: list[InvalidHistoryRowAnswer]
    accounts: list[HistoryAccountAnswer]


def history_routes(session: Session) -> APIRouter:
    """Return the addresses for the open export."""
    routes = APIRouter()

    @routes.post("/session/history", status_code=201, openapi_extra=CSV_BODY)
    async def open_history(
        request: Request, x_file_name: FileName, response: Response
    ) -> HistoryAnswer:
        content = await read_body(request)
        return _answer(
            await run_in_threadpool(session.open_history, x_file_name, content), response
        )

    @routes.get("/session/history")
    def get_history(response: Response) -> HistoryAnswer:
        return _answer(session.history(), response)

    @routes.delete("/session/history")
    def close_history(if_match: Annotated[str, Header()], response: Response) -> SessionAnswer:
        return session_answer(session.close_history(revision_in(if_match)), response)

    return routes


def _answer(state: HistoryState, response: Response) -> HistoryAnswer:
    response.headers["ETag"] = revision_out(state.revision)
    content = state.content
    kinds = Counter(one.kind for one in content.entries)
    dates = [one.date for one in content.entries]
    return HistoryAnswer(
        revision=state.revision,
        name=state.file.name,
        layout_name=state.file.layout.name,
        entries=len(content.entries),
        transfers=kinds[EntryKind.TRANSFER],
        splits=kinds[EntryKind.SPLIT],
        first_date=min(dates, default=None),
        last_date=max(dates, default=None),
        invalid=[
            InvalidHistoryRowAnswer(line=one.line, problem=one.problem, column=one.column)
            for one in content.invalid
        ],
        accounts=[
            HistoryAccountAnswer(name=one.name, account_id=one.account_id, rows=one.rows)
            for one in content.accounts
        ],
    )
