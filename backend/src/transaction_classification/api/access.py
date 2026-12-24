"""Lets in only the page that the program opened itself (Security, section 4).

There is no login. The program opens the browser with a start key that works once. The key is
exchanged for a cookie, and every other request needs that cookie.

A second start of the program cannot have the cookie. It shows the restart secret instead, which
it reads from a file of this user, and gets a new start key.
"""

import http.client
import json
import secrets
import time
from collections.abc import Callable

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from transaction_classification.api.errors import Code, is_api, problem

START_PATH = "/start"
CHANGE_HEADER = "X-TC-Request"
KEY_BYTES = 32  # 256 bits
KEY_SECONDS = 60
ANSWER_SECONDS = 10  # the running program may still be starting

REFUSALS = {
    401: (
        Code.START_AGAIN,
        (
            "Start the program again to open this page. "
            "If it is still running, your open review is kept."
        ),
    ),
    403: (Code.NOT_FROM_THE_PAGE, "This request did not come from the program's page."),
}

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
    """Holds the secrets of one running program. Only the restart secret leaves the memory."""

    def __init__(
        self, address: str, port: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.host = f"{address}:{port}"
        self.origin = f"http://{self.host}"
        # Browsers share cookies between all ports of an address. With the port in the name,
        # two running programs do not overwrite each other's cookie.
        self.cookie_name = f"tc_session_{port}"
        self.restart_secret = secrets.token_urlsafe(KEY_BYTES)
        self._cookie = secrets.token_urlsafe(KEY_BYTES)
        self._start_key: str | None = None
        self._start_key_ends = 0.0
        self._clock = clock

    def new_start_key(self) -> str:
        """Return a key that works once and for one minute. An earlier key stops working."""
        self._start_key = secrets.token_urlsafe(KEY_BYTES)
        self._start_key_ends = self._clock() + KEY_SECONDS
        return self._start_key

    def new_start_address(self) -> str:
        """Return the address to open. Never log or print it."""
        return _start_address(self.host, self.new_start_key())

    def exchange(self, key: str) -> Response:
        """Trade the start key for the cookie and go to the page, or refuse."""
        # A wrong key does not use up the right one. Otherwise any program could lock the user out.
        if (
            self._start_key is None
            or self._clock() >= self._start_key_ends
            or not _equal(key, self._start_key)
        ):
            return _plain_refusal(401)
        self._start_key = None
        answer = RedirectResponse("/", status_code=303)
        # No "secure": the connection is plain HTTP inside this computer.
        # No end date: the browser forgets the cookie when it is closed.
        answer.set_cookie(self.cookie_name, self._cookie, httponly=True, samesite="strict")
        return answer

    def refusal(self, connection: HTTPConnection, method: str) -> Response | None:
        """Return the answer for a request that must not continue, or None if it may."""
        status = self._refused_with(connection, method)
        if status is None:
            return None
        if is_api(connection.scope["path"]):
            return problem(status, *REFUSALS[status])
        return _plain_refusal(status)

    def _refused_with(self, connection: HTTPConnection, method: str) -> int | None:
        headers = connection.headers
        # A website can point its own name at this computer, but it cannot change the Host.
        if headers.getlist("host") != [self.host]:
            return 403
        is_change = method not in ("GET", "HEAD")
        origins = headers.getlist("origin")
        if method == "POST" and connection.url.path == START_PATH:
            # Only a second start of the program asks for a key. Browsers always send an Origin
            # with a POST, so a page is refused even if it knows the secret.
            is_second_start = (
                not origins
                and headers.get(CHANGE_HEADER) == "1"
                and _equal(headers.get("Authorization", ""), f"Bearer {self.restart_secret}")
            )
            return None if is_second_start else 403
        # Browsers may leave out the Origin when reading, but send it with every change.
        if (origins or is_change) and origins != [self.origin]:
            return 403
        # Other websites cannot add this header without asking, and they are never allowed.
        if is_change and headers.get(CHANGE_HEADER) != "1":
            return 403
        if connection.url.path == START_PATH:
            return None
        if not _equal(connection.cookies.get(self.cookie_name, ""), self._cookie):
            return 401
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


def ask_for_start_address(address: str, port: int, restart_secret: str) -> str | None:
    """Ask the running program for a new address to open. None if it refuses or does not answer."""
    connection = http.client.HTTPConnection(address, port, timeout=ANSWER_SECONDS)
    try:
        headers = {"Authorization": f"Bearer {restart_secret}", CHANGE_HEADER: "1"}
        connection.request("POST", START_PATH, headers=headers)
        answer = connection.getresponse()
        if answer.status != 200:
            return None
        return _start_address(f"{address}:{port}", json.loads(answer.read())["start_key"])
    except OSError, http.client.HTTPException, ValueError, KeyError:
        return None
    finally:
        connection.close()


def _start_address(host: str, key: str) -> str:
    return f"http://{host}{START_PATH}?key={key}"


def _equal(given: str, expected: str) -> bool:
    """Compare in constant time, so that the duration says nothing about the secret."""
    return secrets.compare_digest(given.encode(), expected.encode())


def _plain_refusal(status: int) -> Response:
    """Return a text without any format, because a person reads it."""
    return PlainTextResponse(REFUSALS[status][1], status)
