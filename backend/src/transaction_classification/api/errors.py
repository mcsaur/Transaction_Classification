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
from starlette.exceptions import HTTPException
from starlette.responses import PlainTextResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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
    INVALID_INPUT = "INVALID_INPUT"
    UNEXPECTED_ERROR = "UNEXPECTED_ERROR"


# Errors that the framework raises itself.
_OF_THE_FRAMEWORK = {
    400: (Code.UNREADABLE_REQUEST, "The request cannot be read."),
    404: (Code.NOT_FOUND, "This does not exist."),
    405: (Code.METHOD_NOT_ALLOWED, "This is not possible here."),
}


def problem(
    status: int,
    code: Code,
    detail: str,
    errors: Sequence[Mapping[str, str]] = (),
    headers: Mapping[str, str] | None = None,
) -> Response:
    """Return an error as RFC 9457 describes it. detail is a fixed text for the user."""
    content: dict[str, object] = {
        "type": "about:blank",
        "title": HTTPStatus(status).phrase,
        "status": status,
        "code": code,
        "detail": detail,
    }
    if errors:
        content["errors"] = errors
    return JSONResponse(content, status, headers, media_type="application/problem+json")


def is_api(path: str) -> bool:
    """Say whether the page's code reads the answer, and not a person."""
    return path.startswith(f"{API_PATH}/")


def answer_errors(api: FastAPI) -> None:
    """Replace the framework's own error answers."""
    api.exception_handler(HTTPException)(_refused)
    api.exception_handler(RequestValidationError)(_invalid)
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
    errors = [{"field": _field(one["type"], one["loc"]), "code": one["type"]} for one in found]
    return problem(422, Code.INVALID_INPUT, "Some values are not valid.", errors)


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
