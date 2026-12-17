"""Lets in only the page that the program opened itself (Security, section 4).

There is no login. The program opens the browser with a start key that works once. The key is
exchanged for a cookie, and every other request needs that cookie.
"""

import secrets
import time
from collections.abc import Callable

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

START_PATH = "/start"
CHANGE_HEADER = "X-TC-Request"
KEY_BYTES = 32  # 256 bits
KEY_SECONDS = 60

ANSWER_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'; object-src 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


class Access:
    """Holds the secrets of one running program. They exist only in memory."""

    def __init__(
        self, address: str, port: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.host = f"{address}:{port}"
        self.origin = f"http://{self.host}"
        # Browsers share cookies between all ports of an address. With the port in the name,
        # two running programs do not overwrite each other's cookie.
        self.cookie_name = f"tc_session_{port}"
        self._cookie = secrets.token_urlsafe(KEY_BYTES)
        self._start_key: str | None = None
        self._start_key_ends = 0.0
        self._clock = clock

    def new_start_address(self) -> str:
        """Return the address to open. It works once and for one minute. Never log or print it."""
        self._start_key = secrets.token_urlsafe(KEY_BYTES)
        self._start_key_ends = self._clock() + KEY_SECONDS
        return f"{self.origin}{START_PATH}?key={self._start_key}"

    def exchange(self, key: str) -> Response:
        """Trade the start key for the cookie and go to the page, or refuse."""
        # A wrong key does not use up the right one. Otherwise any program could lock the user out.
        if (
            self._start_key is None
            or self._clock() >= self._start_key_ends
            or not _equal(key, self._start_key)
        ):
            return _start_again()
        self._start_key = None
        answer = RedirectResponse("/", status_code=303)
        # No "secure": the connection is plain HTTP inside this computer.
        # No end date: the browser forgets the cookie when it is closed.
        answer.set_cookie(self.cookie_name, self._cookie, httponly=True, samesite="strict")
        return answer

    def refusal(self, connection: HTTPConnection, method: str) -> Response | None:
        """Return the answer for a request that must not continue, or None if it may."""
        headers = connection.headers
        # A website can point its own name at this computer, but it cannot change the Host.
        if headers.getlist("host") != [self.host]:
            return _forbidden()
        is_change = method not in ("GET", "HEAD")
        origins = headers.getlist("origin")
        # Browsers may leave out the Origin when reading, but send it with every change.
        if (origins or is_change) and origins != [self.origin]:
            return _forbidden()
        # Other websites cannot add this header without asking, and they are never allowed.
        if is_change and headers.get(CHANGE_HEADER) != "1":
            return _forbidden()
        if connection.url.path == START_PATH:
            return None
        if not _equal(connection.cookies.get(self.cookie_name, ""), self._cookie):
            return _start_again()
        return None


class AccessMiddleware:
    """Checks every request before any other code sees it, and protects every answer."""

    def __init__(self, app: ASGIApp, access: Access) -> None:
        self._app = app
        self._access = access

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Answer the request, or refuse it."""
        if scope["type"] == "lifespan":  # start and stop of the server, not a request
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            raise ValueError("Only HTTP is supported.")

        async def send_protected(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(ANSWER_HEADERS)
            await send(message)

        refusal = self._access.refusal(HTTPConnection(scope), scope["method"])
        await (refusal or self._app)(scope, receive, send_protected)


def _equal(given: str, expected: str) -> bool:
    """Compare in constant time, so that the duration says nothing about the secret."""
    return secrets.compare_digest(given.encode(), expected.encode())


def _start_again() -> Response:
    return PlainTextResponse(
        "This page is not open any more. Stop the program and start it again.", status_code=401
    )


def _forbidden() -> Response:
    return PlainTextResponse("This request did not come from the program's page.", status_code=403)
