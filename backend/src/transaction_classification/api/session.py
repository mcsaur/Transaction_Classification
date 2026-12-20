"""Opens, shows and closes bank files. Nothing from them is ever written or logged."""

from datetime import date
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from pydantic_core import PydanticCustomError

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.reading import (
    MAX_FILE_BYTES,
    FileProblem,
    FileRefusedError,
    RowProblem,
)
from transaction_classification.application.session import FileState, Session, SessionState, Totals
from transaction_classification.core.values import ValueProblem

MAX_NAME_LENGTH = 255
FIRST_TRANSACTIONS = 10

# The bytes are read from the request itself. A form upload would write them to a temporary file.
CSV_BODY: dict[str, object] = {
    "requestBody": {
        "required": True,
        "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
    }
}


def _file_name(encoded: str) -> str:
    try:
        name = unquote(encoded, errors="strict")
    except UnicodeDecodeError:
        name = ""
    if not 0 < len(name) <= MAX_NAME_LENGTH or not name.isprintable():
        raise PydanticCustomError("not_a_file_name", "This is not a usable file name.")
    return name


FileName = Annotated[str, Header(), AfterValidator(_file_name)]


class TotalsAnswer(BaseModel):
    """What some transactions add up to. Amounts are exact texts; money out is negative."""

    currency_code: str
    transactions: int
    money_in: str
    money_out: str


class FileReading(BaseModel):
    """What the program made of a file. Every row is in one of the three counts."""

    totals: TotalsAnswer
    # Part of the transactions that an earlier open file of this account has already.
    already_open: int
    skipped: int
    invalid: int
    first_date: date | None
    last_date: date | None


class FileAnswer(BaseModel):
    """An open file. It has no reading until the user chooses its account."""

    id: str
    name: str
    profile_key: str
    profile_name: str
    account_id: str | None
    # Other accounts for which the same content is open. One of them is probably wrong.
    also_open_for: list[str]
    reading: FileReading | None


class AccountAnswerTotals(BaseModel):
    """All open files of one account together, with each transaction once."""

    account_id: str
    totals: TotalsAnswer


class SessionAnswer(BaseModel):
    """Everything that is open. Every change answers with the new state."""

    revision: int
    files: list[FileAnswer]
    accounts: list[AccountAnswerTotals]


class TransactionAnswer(BaseModel):
    """A row as the bank wrote it."""

    line: int
    date: date
    amount: str
    currency_code: str
    original_text: str


class InvalidRowAnswer(BaseModel):
    """A row that cannot be used, and why."""

    line: int
    problem: RowProblem | ValueProblem
    column: str | None


class FileRows(BaseModel):
    """The rows of a file that help to check it."""

    first_transactions: list[TransactionAnswer]
    # Lines that are still pending at the bank.
    skipped: list[int]
    invalid: list[InvalidRowAnswer]


class FileChange(BaseModel):
    """What to change in an open file."""

    model_config = ConfigDict(extra="forbid")

    account_id: Annotated[str, Field(min_length=1, max_length=100)]


def session_routes(session: Session) -> APIRouter:
    """Return the addresses for the open files."""
    routes = APIRouter()

    @routes.get("/session")
    def get_session(response: Response) -> SessionAnswer:
        return _answer(session.state(), response)

    @routes.delete("/session")
    def finish_session(if_match: Annotated[str, Header()], response: Response) -> SessionAnswer:
        return _answer(session.finish(revision_in(if_match)), response)

    @routes.post("/session/files", status_code=201, openapi_extra=CSV_BODY)
    async def open_file(
        request: Request, x_file_name: FileName, response: Response
    ) -> SessionAnswer:
        content = await _read_body(request)
        # In another thread, so that other requests are answered in the meantime.
        return _answer(await run_in_threadpool(session.open, x_file_name, content), response)

    @routes.get("/session/files/{file_id}")
    def get_file_rows(file_id: str) -> FileRows:
        content = session.file(file_id).content
        if content is None:
            return FileRows(first_transactions=[], skipped=[], invalid=[])
        return FileRows(
            first_transactions=[
                TransactionAnswer(
                    line=one.line,
                    date=one.date,
                    amount=str(one.amount),
                    currency_code=one.currency_code,
                    original_text=one.original_text,
                )
                for one in content.transactions[:FIRST_TRANSACTIONS]
            ],
            skipped=list(content.skipped),
            invalid=[
                InvalidRowAnswer(line=one.line, problem=one.problem, column=one.column)
                for one in content.invalid
            ],
        )

    @routes.patch("/session/files/{file_id}")
    def change_file(
        file_id: str, change: FileChange, if_match: Annotated[str, Header()], response: Response
    ) -> SessionAnswer:
        state = session.set_account(file_id, change.account_id, revision_in(if_match))
        return _answer(state, response)

    @routes.delete("/session/files/{file_id}")
    def close_file(
        file_id: str, if_match: Annotated[str, Header()], response: Response
    ) -> SessionAnswer:
        return _answer(session.close(file_id, revision_in(if_match)), response)

    return routes


async def _read_body(request: Request) -> bytes:
    """Return the file. Never keeps more than the limit, whatever is sent."""
    content = bytearray()
    too_large = False
    async for part in request.stream():
        too_large = too_large or len(content) + len(part) > MAX_FILE_BYTES
        if too_large:
            # Keeps nothing, but receives the rest. Browsers do not show an answer that comes
            # before they have sent everything.
            content.clear()
        else:
            content += part
    if too_large:
        raise FileRefusedError(FileProblem.FILE_TOO_LARGE)
    return bytes(content)


def _answer(state: SessionState, response: Response) -> SessionAnswer:
    response.headers["ETag"] = revision_out(state.revision)
    return SessionAnswer(
        revision=state.revision,
        files=[_file(one) for one in state.files],
        accounts=[
            AccountAnswerTotals(account_id=account_id, totals=_totals(totals))
            for account_id, totals in state.accounts.items()
        ],
    )


def _file(state: FileState) -> FileAnswer:
    file, content = state.file, state.file.content
    reading = None
    if content is not None and state.totals is not None:
        dates = [one.date for one in content.transactions]
        reading = FileReading(
            totals=_totals(state.totals),
            already_open=state.already_open,
            skipped=len(content.skipped),
            invalid=len(content.invalid),
            first_date=min(dates, default=None),
            last_date=max(dates, default=None),
        )
    return FileAnswer(
        id=file.id,
        name=file.name,
        profile_key=file.profile.key,
        profile_name=file.profile.name,
        account_id=file.account_id,
        also_open_for=list(state.also_open_for),
        reading=reading,
    )


def _totals(totals: Totals) -> TotalsAnswer:
    return TotalsAnswer(
        currency_code=totals.currency_code,
        transactions=totals.transactions,
        money_in=str(totals.money_in),
        money_out=str(totals.money_out),
    )
