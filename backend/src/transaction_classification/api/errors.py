"""Gives every error of the API the same shape (API Specification, section 2).

An error never repeats what was sent, and the log never shows the text of an unexpected error:
both could contain a part of a bank row (System Architecture, section 8).
"""

import logging
import traceback
from collections.abc import Mapping, Sequence
from enum import StrEnum
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from transaction_classification.api.review import MOST_ROWS
from transaction_classification.application.bank_categories import WrongBankCategoryError
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    ArchivedParentError,
    CannotMergeError,
    CategoriesExistError,
    CategoryInUseError,
    CategoryNameTakenByArchivedError,
    CategoryNameTakenError,
    CategoryNotFoundError,
    UnknownCategoryError,
    WrongParentError,
)
from transaction_classification.application.decisions import (
    CategoryDoesNotSuitError,
    ConfirmedRowsUseItError,
    NothingToUndoError,
    RowCannotBeDecidedError,
    RowNotCompleteError,
    RowNotFoundError,
)
from transaction_classification.application.export import ExportStoppedError
from transaction_classification.application.history import (
    HistoryAlreadyOpenError,
    HistoryWithoutLayoutError,
)
from transaction_classification.application.history_categories import (
    NameCannotBeAddedError,
    WrongCategoryNameError,
)
from transaction_classification.application.history_proposals import (
    NewNamesTakenError,
    WrongProposalError,
)
from transaction_classification.application.layouts import BuiltInLayoutError, KeyChangedError
from transaction_classification.application.own_targets import (
    BuiltInTargetError,
    FixedInTargetError,
    NotTestedError,
)
from transaction_classification.application.payee_defaults import (
    PayeeDefaultExistsError,
    PayeeDefaultNotFoundError,
)
from transaction_classification.application.payees import (
    AliasTakenBySwitchedOffError,
    AliasTakenError,
    PayeeNameTakenError,
    PayeeNotFoundError,
)
from transaction_classification.application.reading import FileProblem, FileRefusedError
from transaction_classification.application.remember import (
    PayeeKindMissingError,
    PayeeNotRecognizedError,
    RowsNotAlikeError,
)
from transaction_classification.application.rules import (
    PayeeUsedByRuleError,
    RuleNameTakenError,
    RuleNotFoundError,
)
from transaction_classification.application.session import (
    AccountCannotBeUsedError,
    FileNotOpenError,
    FilesAreOpenError,
    LayoutAlreadyChosenError,
    LayoutDoesNotFitError,
)
from transaction_classification.application.settings import (
    AccountNotFoundError,
    LayoutKeyTakenError,
    LayoutNameTakenError,
    LayoutNotFoundError,
    NameTakenError,
    OldRevisionError,
    ReferenceKeyTakenError,
    TargetKeyTakenError,
    TargetNameTakenBySwitchedOffError,
    TargetNameTakenError,
    TargetNotFoundError,
)
from transaction_classification.application.transfers import (
    NotATransferError,
    TransferNotSettledError,
)
from transaction_classification.core.payees import SHORTEST_PART, WrongIdentifyingTextError
from transaction_classification.core.rules import RuleProblem, WrongRuleError

API_PATH = "/api/v1"

# The server's own messages go there too: to the window of the program, not to a file.
log = logging.getLogger("uvicorn.error")


class Code(StrEnum):
    """The page decides by these codes, so an existing one never changes its meaning."""

    UNREADABLE_REQUEST = "UNREADABLE_REQUEST"
    START_AGAIN = "START_AGAIN"
    NOT_FROM_THE_PAGE = "NOT_FROM_THE_PAGE"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    NAME_TAKEN = "NAME_TAKEN"
    REFERENCE_KEY_TAKEN = "REFERENCE_KEY_TAKEN"
    PAYEE_NAME_TAKEN = "PAYEE_NAME_TAKEN"
    TEXT_TAKEN = "TEXT_TAKEN"
    TEXT_TAKEN_BY_SWITCHED_OFF = "TEXT_TAKEN_BY_SWITCHED_OFF"
    TEXT_TOO_SHORT = "TEXT_TOO_SHORT"
    CATEGORY_NAME_TAKEN = "CATEGORY_NAME_TAKEN"
    CATEGORY_NAME_TAKEN_BY_ARCHIVED = "CATEGORY_NAME_TAKEN_BY_ARCHIVED"
    WRONG_PARENT = "WRONG_PARENT"
    ARCHIVED_PARENT = "ARCHIVED_PARENT"
    CATEGORY_IN_USE = "CATEGORY_IN_USE"
    CATEGORIES_EXIST = "CATEGORIES_EXIST"
    UNKNOWN_CATEGORY = "UNKNOWN_CATEGORY"
    ARCHIVED_CATEGORY = "ARCHIVED_CATEGORY"
    CANNOT_MERGE = "CANNOT_MERGE"
    WRONG_BANK_CATEGORY = "WRONG_BANK_CATEGORY"
    ROW_NOT_COMPLETE = "ROW_NOT_COMPLETE"
    ROW_CANNOT_BE_DECIDED = "ROW_CANNOT_BE_DECIDED"
    TRANSFER_NOT_SETTLED = "TRANSFER_NOT_SETTLED"
    NOT_A_TRANSFER = "NOT_A_TRANSFER"
    CATEGORY_DOES_NOT_SUIT = "CATEGORY_DOES_NOT_SUIT"
    NOTHING_TO_UNDO = "NOTHING_TO_UNDO"
    CONFIRMED_ROWS_USE_IT = "CONFIRMED_ROWS_USE_IT"
    CHOICE_EXISTS = "CHOICE_EXISTS"
    ROWS_NOT_ALIKE = "ROWS_NOT_ALIKE"
    PAYEE_KIND_MISSING = "PAYEE_KIND_MISSING"
    PAYEE_NOT_RECOGNIZED = "PAYEE_NOT_RECOGNIZED"
    ACCOUNT_CANNOT_BE_USED = "ACCOUNT_CANNOT_BE_USED"
    RULE_NAME_TAKEN = "RULE_NAME_TAKEN"
    WRONG_RULE = "WRONG_RULE"
    PAYEE_USED_BY_RULE = "PAYEE_USED_BY_RULE"
    LAYOUT_NAME_TAKEN = "LAYOUT_NAME_TAKEN"
    LAYOUT_KEY_TAKEN = "LAYOUT_KEY_TAKEN"
    BUILT_IN_LAYOUT = "BUILT_IN_LAYOUT"
    TARGET_NAME_TAKEN = "TARGET_NAME_TAKEN"
    TARGET_NAME_TAKEN_BY_SWITCHED_OFF = "TARGET_NAME_TAKEN_BY_SWITCHED_OFF"
    TARGET_KEY_TAKEN = "TARGET_KEY_TAKEN"
    BUILT_IN_TARGET = "BUILT_IN_TARGET"
    LAYOUT_ALREADY_CHOSEN = "LAYOUT_ALREADY_CHOSEN"
    LAYOUT_DOES_NOT_FIT = "LAYOUT_DOES_NOT_FIT"
    FILES_ARE_OPEN = "FILES_ARE_OPEN"
    HISTORY_ALREADY_OPEN = "HISTORY_ALREADY_OPEN"
    HISTORY_WITHOUT_LAYOUT = "HISTORY_WITHOUT_LAYOUT"
    WRONG_CATEGORY_NAME = "WRONG_CATEGORY_NAME"
    NAME_CANNOT_BE_ADDED = "NAME_CANNOT_BE_ADDED"
    WRONG_PROPOSAL = "WRONG_PROPOSAL"
    OLD_REVISION = "OLD_REVISION"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    TOO_MANY_ROWS = "TOO_MANY_ROWS"
    NOT_UTF8 = "NOT_UTF8"
    WRONG_ENCODING = "WRONG_ENCODING"
    NOT_A_TEXT_FILE = "NOT_A_TEXT_FILE"
    EMPTY_FILE = "EMPTY_FILE"
    BROKEN_HEADER = "BROKEN_HEADER"
    EXPORT_STOPPED = "EXPORT_STOPPED"
    INVALID_INPUT = "INVALID_INPUT"
    MISSING_REVISION = "MISSING_REVISION"
    UNEXPECTED_ERROR = "UNEXPECTED_ERROR"


class FieldProblem(BaseModel):
    """One wrong value. The value itself is never repeated."""

    field: str
    code: str


class Problem(BaseModel):
    """An error as RFC 9457 describes it."""

    type: str
    title: str
    status: int
    code: Code
    detail: str
    errors: list[FieldProblem] = []
    # The open rows that are the reason, if it is not about all of them.
    row_ids: list[str] = []
    # The names of the user's rules that are the reason.
    rule_names: list[str] = []


_PROBLEM = {"application/problem+json": {"schema": {"$ref": "#/components/schemas/Problem"}}}
# For the contract: every address can answer with a problem, at least if the cookie is missing.
PROBLEM_ANSWERS: dict[int | str, dict[str, object]] = {
    "4XX": {"description": "The program refused the request", "content": _PROBLEM},
    "default": {"description": "Any other error", "content": _PROBLEM},
}

# Errors that the framework raises itself.
_OF_THE_FRAMEWORK = {
    400: (Code.UNREADABLE_REQUEST, "The request cannot be read."),
    404: (Code.NOT_FOUND, "This does not exist."),
    405: (Code.METHOD_NOT_ALLOWED, "This is not possible here."),
}


# Reasons why the program did not do something.
_OF_THE_PROGRAM: dict[type[Exception], tuple[int, Code, str]] = {
    AccountNotFoundError: (404, Code.NOT_FOUND, "This does not exist."),
    NameTakenError: (409, Code.NAME_TAKEN, "Another account has this name already."),
    ReferenceKeyTakenError: (
        409,
        Code.REFERENCE_KEY_TAKEN,
        "Another account has this reference key already.",
    ),
    OldRevisionError: (
        412,
        Code.OLD_REVISION,
        "This was changed in the meantime, for example in another tab. Nothing was saved.",
    ),
    PayeeDefaultExistsError: (
        409,
        Code.CHOICE_EXISTS,
        "There is another choice for the same payee, direction and account. Nothing was changed.",
    ),
    PayeeDefaultNotFoundError: (404, Code.NOT_FOUND, "This does not exist."),
    PayeeNotFoundError: (404, Code.NOT_FOUND, "This does not exist."),
    RuleNotFoundError: (404, Code.NOT_FOUND, "This does not exist."),
    RuleNameTakenError: (409, Code.RULE_NAME_TAKEN, "Another rule has this name already."),
    PayeeNameTakenError: (409, Code.PAYEE_NAME_TAKEN, "Another payee has this name already."),
    AliasTakenError: (409, Code.TEXT_TAKEN, "A payee has this text already."),
    AliasTakenBySwitchedOffError: (
        409,
        Code.TEXT_TAKEN_BY_SWITCHED_OFF,
        "Another payee has this text already. That payee is switched off.",
    ),
    WrongIdentifyingTextError: (
        422,
        Code.TEXT_TOO_SHORT,
        f"The start of a name, or a text it contains, needs at least {SHORTEST_PART} characters.",
    ),
    CategoryNotFoundError: (404, Code.NOT_FOUND, "This does not exist."),
    CategoryNameTakenError: (
        409,
        Code.CATEGORY_NAME_TAKEN,
        "Another category in the same place has this name already.",
    ),
    CategoryNameTakenByArchivedError: (
        409,
        Code.CATEGORY_NAME_TAKEN_BY_ARCHIVED,
        "Another category in the same place has this name already. It is archived.",
    ),
    WrongParentError: (
        409,
        Code.WRONG_PARENT,
        "The category cannot be below this one. There are only two levels, each of one kind.",
    ),
    ArchivedParentError: (
        409,
        Code.ARCHIVED_PARENT,
        "The category above is archived. Restore it first.",
    ),
    CategoryInUseError: (
        409,
        Code.CATEGORY_IN_USE,
        "The category is still used. Archive or merge it instead.",
    ),
    UnknownCategoryError: (409, Code.UNKNOWN_CATEGORY, "This category does not exist any more."),
    ArchivedCategoryError: (
        409,
        Code.ARCHIVED_CATEGORY,
        "This category is archived. Restore it first.",
    ),
    CannotMergeError: (
        409,
        Code.CANNOT_MERGE,
        "Only a category without others below it can be merged, into another one of its kind.",
    ),
    WrongBankCategoryError: (
        422,
        Code.WRONG_BANK_CATEGORY,
        "Each one needs a bank and one of its categories, and no category can be there twice.",
    ),
    CategoriesExistError: (409, Code.CATEGORIES_EXIST, "There are categories already."),
    ExportStoppedError: (
        409,
        Code.EXPORT_STOPPED,
        "Something stops the export. No file was written.",
    ),
    TargetNotFoundError: (404, Code.NOT_FOUND, "This budget program is not known here."),
    RowNotFoundError: (404, Code.NOT_FOUND, "This row is not open."),
    RowNotCompleteError: (
        409,
        Code.ROW_NOT_COMPLETE,
        "A row needs a payee, a known type and a category. Nothing was changed.",
    ),
    RowCannotBeDecidedError: (
        409,
        Code.ROW_CANNOT_BE_DECIDED,
        "This is not possible for a row that is left out or older than the changeover date.",
    ),
    TransferNotSettledError: (
        409,
        Code.TRANSFER_NOT_SETTLED,
        "This looks like a transfer. First say what its other side is. Nothing was changed.",
    ),
    NotATransferError: (
        409,
        Code.NOT_A_TRANSFER,
        "These cannot be the two sides of one transfer, or the other side is open already.",
    ),
    CategoryDoesNotSuitError: (
        409,
        Code.CATEGORY_DOES_NOT_SUIT,
        "This category does not suit the type of the row. Nothing was changed.",
    ),
    NothingToUndoError: (409, Code.NOTHING_TO_UNDO, "There is nothing to take back."),
    ConfirmedRowsUseItError: (
        409,
        Code.CONFIRMED_ROWS_USE_IT,
        "A confirmed row still uses it. Change that row first, or finish the review.",
    ),
    RowsNotAlikeError: (
        409,
        Code.ROWS_NOT_ALIKE,
        "One choice needs the same payee, type, category and direction for all rows.",
    ),
    PayeeKindMissingError: (409, Code.PAYEE_KIND_MISSING, "A new payee needs its kind."),
    PayeeNotRecognizedError: (
        409,
        Code.PAYEE_NOT_RECOGNIZED,
        "The program would not recognize this payee next time. Nothing was changed.",
    ),
    LayoutNotFoundError: (404, Code.NOT_FOUND, "This does not exist."),
    LayoutNameTakenError: (409, Code.LAYOUT_NAME_TAKEN, "Another layout has this name already."),
    LayoutKeyTakenError: (409, Code.LAYOUT_KEY_TAKEN, "Another layout has this key already."),
    BuiltInLayoutError: (
        409,
        Code.BUILT_IN_LAYOUT,
        "A layout that comes with the program cannot be changed, only copied.",
    ),
    KeyChangedError: (422, Code.INVALID_INPUT, "The key of a layout never changes."),
    TargetNameTakenError: (
        409,
        Code.TARGET_NAME_TAKEN,
        "Another budget program with this format has this name already.",
    ),
    TargetNameTakenBySwitchedOffError: (
        409,
        Code.TARGET_NAME_TAKEN_BY_SWITCHED_OFF,
        "Another budget program with this format has this name already. It is switched off.",
    ),
    TargetKeyTakenError: (
        409,
        Code.TARGET_KEY_TAKEN,
        "Another budget program has this key already.",
    ),
    BuiltInTargetError: (
        409,
        Code.BUILT_IN_TARGET,
        "This comes with the program. It cannot be changed, only copied.",
    ),
    FixedInTargetError: (
        422,
        Code.INVALID_INPUT,
        "The key and the format of a budget program never change.",
    ),
    NotTestedError: (
        422,
        Code.INVALID_INPUT,
        "Only what comes with the program can name tested versions.",
    ),
    LayoutAlreadyChosenError: (
        409,
        Code.LAYOUT_ALREADY_CHOSEN,
        "This file has a layout already. To use another one, open the file again.",
    ),
    LayoutDoesNotFitError: (
        409,
        Code.LAYOUT_DOES_NOT_FIT,
        "This layout does not fit the file, or it is switched off.",
    ),
    FileNotOpenError: (404, Code.NOT_FOUND, "This file is not open."),
    AccountCannotBeUsedError: (
        409,
        Code.ACCOUNT_CANNOT_BE_USED,
        "This account does not exist, is switched off, or has no bank files.",
    ),
    FilesAreOpenError: (
        409,
        Code.FILES_ARE_OPEN,
        "Files are still open. Stopping the program would discard them.",
    ),
    HistoryAlreadyOpenError: (
        409,
        Code.HISTORY_ALREADY_OPEN,
        "An export of a budget program is open already. Close it first.",
    ),
    HistoryWithoutLayoutError: (
        409,
        Code.HISTORY_WITHOUT_LAYOUT,
        "The export has no layout yet. Choose one first.",
    ),
    WrongCategoryNameError: (
        422,
        Code.WRONG_CATEGORY_NAME,
        "Each name has to be in the export and only once, with what its choice needs.",
    ),
    NameCannotBeAddedError: (
        409,
        Code.NAME_CANNOT_BE_ADDED,
        "A name cannot become a category as it is. Nothing was saved.",
    ),
    WrongProposalError: (
        422,
        Code.WRONG_PROPOSAL,
        "Only what was proposed can be saved, each payee once and with a text. Nothing was saved.",
    ),
}

# Reasons why a bank file cannot be opened. Each has the code of the same name.
_OF_A_FILE = {
    FileProblem.FILE_TOO_LARGE: (413, "The file is larger than 20 MiB."),
    FileProblem.TOO_MANY_ROWS: (413, "All open files together can have 50,000 rows."),
    FileProblem.NOT_UTF8: (422, "The file is not written in UTF-8."),
    FileProblem.WRONG_ENCODING: (422, "The file is written in another encoding."),
    FileProblem.NOT_A_TEXT_FILE: (422, "The file is not a text file."),
    FileProblem.EMPTY_FILE: (422, "The file is empty."),
    FileProblem.BROKEN_HEADER: (422, "The first line of the file cannot be read."),
}


def problem(
    status: int,
    code: Code,
    detail: str,
    errors: Sequence[FieldProblem] = (),
    headers: Mapping[str, str] | None = None,
    row_ids: Sequence[str] = (),
    rule_names: Sequence[str] = (),
) -> Response:
    """Return an error. detail is a fixed text for the user."""
    content = Problem(
        type="about:blank",
        title=HTTPStatus(status).phrase,
        status=status,
        code=code,
        detail=detail,
        errors=list(errors),
        row_ids=list(row_ids),
        rule_names=list(rule_names),
    ).model_dump(mode="json", exclude_defaults=True)
    return JSONResponse(content, status, headers, media_type="application/problem+json")


def is_api(path: str) -> bool:
    """Say whether the page's code reads the answer, and not a person."""
    return path.startswith(f"{API_PATH}/")


def answer_errors(api: FastAPI) -> None:
    """Replace the framework's own error answers."""
    api.exception_handler(HTTPException)(_refused)
    api.exception_handler(RequestValidationError)(_invalid)
    for kind in _OF_THE_PROGRAM:
        api.exception_handler(kind)(_not_done)
    api.exception_handler(NewNamesTakenError)(_names_taken)
    api.exception_handler(FileRefusedError)(_file_refused)
    api.exception_handler(WrongRuleError)(_wrong_rule)
    api.exception_handler(PayeeUsedByRuleError)(_used_by_rule)
    api.exception_handler(ClientDisconnect)(_gone)
    api.exception_handler(Exception)(_unexpected)


class UnexpectedErrors:
    """Stops an unexpected error before the server prints all of it."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer the request, also if it fails."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def send_and_remember(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            await self._app(scope, receive, send_and_remember)
        except Exception as error:  # noqa: BLE001 - logged here without its text
            log.error("Unexpected error: %s in %s", type(error).__name__, _place(error))
            if not started:  # the API has answered already, see _unexpected
                await PlainTextResponse(_SORRY, 500)(scope, receive, send)


_SORRY = "Something went wrong in the program. Its window shows where."


async def _refused(_: Request, error: HTTPException) -> Response:
    code, detail = _OF_THE_FRAMEWORK[error.status_code]
    return problem(error.status_code, code, detail, headers=error.headers)


async def _invalid(_: Request, error: RequestValidationError) -> Response:
    found = error.errors()
    if any(one["type"] == "json_invalid" for one in found):
        code, detail = _OF_THE_FRAMEWORK[400]
        return problem(400, code, detail)
    if any(one["type"] == "missing" and one["loc"] == ("header", "if-match") for one in found):
        detail = "This change does not say which version of the settings it is based on."
        return problem(428, Code.MISSING_REVISION, detail)
    errors = [
        FieldProblem(field=_field(one["type"], one["loc"]), code=one["type"]) for one in found
    ]
    return problem(422, Code.INVALID_INPUT, "Some values are not valid.", errors)


async def _not_done(_: Request, error: Exception) -> Response:
    row_ids: tuple[str, ...] = ()
    if isinstance(error, (PayeeNotRecognizedError, ExportStoppedError)):
        row_ids = error.row_ids[:MOST_ROWS]  # as many as the page can ask for at once
    return problem(*_OF_THE_PROGRAM[type(error)], row_ids=row_ids)


async def _names_taken(_: Request, error: NewNamesTakenError) -> Response:
    detail = "Other payees have some of the new names already. Nothing was saved."
    fields = (f"body.payees.{place}.new_name" for place in error.places)
    errors = [FieldProblem(field=one, code="name_taken") for one in fields]
    return problem(409, Code.PAYEE_NAME_TAKEN, detail, errors)


async def _file_refused(_: Request, error: FileRefusedError) -> Response:
    status, detail = _OF_A_FILE[error.problem]
    return problem(status, Code[error.problem.name], detail)


async def _wrong_rule(_: Request, error: WrongRuleError) -> Response:
    if error.place is not None:
        field = f"body.conditions.{error.place}"
    elif error.problem is RuleProblem.UNSUITABLE_CATEGORY:
        field = "body.category_id"
    else:
        field = "body.conditions"
    errors = [FieldProblem(field=field, code=error.problem.value)]
    return problem(422, Code.WRONG_RULE, "This rule cannot be used. Nothing was saved.", errors)


async def _used_by_rule(_: Request, error: PayeeUsedByRuleError) -> Response:
    detail = "A rule uses this payee. Change or delete that rule first, or switch the payee off."
    return problem(409, Code.PAYEE_USED_BY_RULE, detail, rule_names=error.names)


async def _gone(_: Request, __: ClientDisconnect) -> Response:
    """Answer nobody: the page was closed while it sent a file. That is not a mistake."""
    return problem(400, *_OF_THE_FRAMEWORK[400])


async def _unexpected(_: Request, __: Exception) -> Response:
    return problem(500, Code.UNEXPECTED_ERROR, _SORRY)


def _field(kind: str, location: Sequence[str | int]) -> str:
    """Return for example "body.theme". The name of an unknown field comes from the sender."""
    known = location[:-1] if kind == "extra_forbidden" else location
    return ".".join(str(part) for part in known)


def _place(error: Exception) -> str:
    """Return the last line of this program that took part, for example "api.app:32"."""
    package = __name__.partition(".")[0]
    places = [
        (frame.f_globals.get("__name__", "?"), line)
        for frame, line in traceback.walk_tb(error.__traceback__)
    ]
    # This file is always part of it, because it catches the error.
    own = [place for place in places if place[0].startswith(f"{package}.") and place[0] != __name__]
    name, line = (own or places)[-1]
    return f"{name}:{line}"
