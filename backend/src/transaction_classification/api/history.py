"""Opens and closes the export of a budget program. Nothing from it is ever written or logged."""

from collections import Counter
from collections.abc import Iterable
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.api.session import (
    CSV_BODY,
    FileName,
    SessionAnswer,
    read_body,
    session_answer,
)
from transaction_classification.application.history import (
    EntryKind,
    HistoryEntry,
    HistoryProblem,
)
from transaction_classification.application.history_categories import (
    CannotAdd,
    NameAction,
    WantedChoice,
)
from transaction_classification.application.history_matches import AccountMatches
from transaction_classification.application.reading import MAX_VALUE_LENGTH, RowProblem
from transaction_classification.application.review import OpenRow
from transaction_classification.application.session import (
    CategoryNamesState,
    HistoryState,
    Session,
)
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.values import ValueProblem

# Of each list for one account. The counts are always complete.
MOST_SHOWN = 100
# Category names. A budget has some dozens of them.
MOST_NAMES = 1000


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


class BankRowInHistory(BaseModel):
    """A bank row without a clear match. Money out is negative."""

    date: date
    amount: str
    original_text: str


class EntryInHistory(BaseModel):
    """An entry of the budget without a clear match."""

    line: int
    date: date
    amount: str
    kind: EntryKind
    payee: str | None
    category: str | None


class NotClearAnswer(BaseModel):
    """Equal rows and entries of one day. Nobody can tell which belongs to which."""

    rows: list[BankRowInHistory]
    entries: list[EntryInHistory]


class AccountMatchesAnswer(BaseModel):
    """What matches for one account.

    For the bank rows, matched, rows_not_matched, rows_not_clear and rows_outside add up to all
    open rows of the account. The same goes for the entries.
    """

    account_id: str
    matched: int
    rows_not_matched: int
    entries_not_matched: int
    rows_not_clear: int
    entries_not_clear: int
    # From days that the other side does not cover, so that nothing could match.
    rows_outside: int
    entries_outside: int
    # The first ones, the oldest first.
    rows: list[BankRowInHistory]
    entries: list[EntryInHistory]
    not_clear: list[NotClearAnswer]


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
    # For each account with open bank rows or entries.
    matches: list[AccountMatchesAnswer]
    # Bank files that are not compared, because they have no account or layout yet.
    files_not_counted: int


class NameChoiceAnswer(BaseModel):
    """What a category name becomes. It is never "add", because a new category is saved at once."""

    action: NameAction
    # Only for "use".
    category_id: str | None


class CategoryNameAnswer(BaseModel):
    """A category name of the budget with everything that helps to decide about it."""

    name: str
    rows: int
    # null: not decided yet.
    choice: NameChoiceAnswer | None
    # Only a suggestion. Nothing happens until it is sent as a choice.
    suggested: NameChoiceAnswer | None
    # Why it cannot be added as it is. null: it can.
    cannot_add: CannotAdd | None
    # The kind that a new one probably has. If it is fixed, the category above it has it already.
    # null: the rows do not say it, so the user has to choose.
    kind: CategoryKind | None
    kind_is_fixed: bool
    # The name of the category above it, if that would be added too.
    also_adds: str | None


class CategoryNamesAnswer(BaseModel):
    """The category names of the budget, the most frequent first."""

    revision: int
    names: list[CategoryNameAnswer]
    names_not_shown: int


class NameToChoose(BaseModel):
    """A choice for one name: "use" needs category_id, and "add" needs kind."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=MAX_VALUE_LENGTH)]
    action: NameAction
    category_id: str | None = None
    kind: CategoryKind | None = None


class NamesToChoose(BaseModel):
    """All choices that there should be. A name that is left out has none any more."""

    model_config = ConfigDict(extra="forbid")

    choices: Annotated[list[NameToChoose], Field(max_length=MOST_NAMES)]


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

    @routes.get("/session/history/category-map")
    def get_category_names(response: Response) -> CategoryNamesAnswer:
        return _names(session.category_names(), response)

    @routes.put("/session/history/category-map")
    def choose_category_names(
        wanted: NamesToChoose, if_match: Annotated[str, Header()], response: Response
    ) -> CategoryNamesAnswer:
        """Remember these choices instead of all others, and save the new categories."""
        choices = [WantedChoice(**dict(one)) for one in wanted.choices]
        return _names(session.choose_category_names(choices, revision_in(if_match)), response)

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
        matches=[_matches(one) for one in state.matches],
        files_not_counted=state.files_not_counted,
    )


def _names(state: CategoryNamesState, response: Response) -> CategoryNamesAnswer:
    response.headers["ETag"] = revision_out(state.revision)
    return CategoryNamesAnswer(
        revision=state.revision,
        names=[
            CategoryNameAnswer.model_validate(one, from_attributes=True)
            for one in state.names[:MOST_NAMES]
        ],
        names_not_shown=max(0, len(state.names) - MOST_NAMES),
    )


def _matches(found: AccountMatches) -> AccountMatchesAnswer:
    return AccountMatchesAnswer(
        account_id=found.account_id,
        matched=len(found.matches),
        rows_not_matched=len(found.rows),
        entries_not_matched=len(found.entries),
        rows_not_clear=sum(len(one.rows) for one in found.not_clear),
        entries_not_clear=sum(len(one.entries) for one in found.not_clear),
        rows_outside=found.rows_outside,
        entries_outside=found.entries_outside,
        rows=_rows(found.rows[:MOST_SHOWN]),
        entries=_entries(found.entries[:MOST_SHOWN]),
        not_clear=[
            NotClearAnswer(
                rows=_rows(one.rows[:MOST_SHOWN]), entries=_entries(one.entries[:MOST_SHOWN])
            )
            for one in found.not_clear[:MOST_SHOWN]
        ],
    )


def _rows(rows: Iterable[OpenRow]) -> list[BankRowInHistory]:
    return [
        BankRowInHistory(
            date=one.transaction.date,
            amount=str(one.transaction.amount),
            original_text=one.transaction.original_text,
        )
        for one in rows
    ]


def _entries(entries: Iterable[HistoryEntry]) -> list[EntryInHistory]:
    return [
        EntryInHistory(
            line=one.line,
            date=one.date,
            amount=str(one.amount),
            kind=one.kind,
            payee=one.payee,
            category=one.category,
        )
        for one in entries
    ]
