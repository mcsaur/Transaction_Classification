"""Every error has the documented shape and shows no private value: API-02 and API-06."""

import http.client
import socket
import threading
from decimal import Decimal
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from starlette.routing import Mount

from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app
from transaction_classification.api.errors import API_PATH, Code

from .conftest import new_session

MARKER = "MARKER-7319"
CHANGE = {"Origin": "http://127.0.0.1:50123", "X-TC-Request": "1"}


class Limit(BaseModel):
    """An invented request, because no real one takes values yet."""

    model_config = ConfigDict(extra="forbid")
    name: str
    amount: Decimal


def app_with_test_paths(page_folder: Path, access: Access, settings: UserSettings) -> FastAPI:
    """Return the real application with a few more paths."""
    app = create_app(page_folder, access, settings, new_session(settings), lambda: None)
    mount = next(route for route in app.routes if isinstance(route, Mount))
    assert mount.path == API_PATH
    api = mount.app
    assert isinstance(api, FastAPI)

    @api.post("/limits")
    async def limits(limit: Limit) -> Limit:
        return limit

    @api.get("/broken")
    async def broken() -> None:
        raise ValueError(MARKER)

    @api.get("/wrong-answer")
    async def wrong_answer() -> Limit:
        return {"name": MARKER}  # type: ignore[return-value]

    async def broken_page() -> None:
        raise ValueError(MARKER)

    app.add_api_route("/broken-page", broken_page)
    app.router.routes.insert(0, app.router.routes.pop())  # before the folder with the page
    return app


@pytest.fixture
def access() -> Access:
    return Access("127.0.0.1", 50123)


@pytest.fixture
def stranger(tmp_path: Path, access: Access, local_settings: UserSettings) -> TestClient:
    """A browser without the cookie."""
    (tmp_path / "index.html").write_text("<h1>Invented page</h1>", encoding="utf-8")
    return TestClient(app_with_test_paths(tmp_path, access, local_settings), base_url=access.origin)


@pytest.fixture
def page(stranger: TestClient, access: Access) -> TestClient:
    """A browser that the program opened."""
    assert stranger.get(access.new_start_address()).status_code == 200
    return stranger


@pytest.mark.parametrize(
    ("method", "path", "body", "status", "code"),
    [
        ("GET", "/unknown", None, 404, Code.NOT_FOUND),
        ("POST", "/unknown", None, 404, Code.NOT_FOUND),
        ("GET", "/", None, 404, Code.NOT_FOUND),
        ("POST", "/quit/", None, 404, Code.NOT_FOUND),
        ("GET", "/quit", None, 405, Code.METHOD_NOT_ALLOWED),
        ("POST", "/limits", b"{" + MARKER.encode(), 400, Code.UNREADABLE_REQUEST),
        ("POST", "/limits", b'{"name": "\xff"}', 400, Code.UNREADABLE_REQUEST),
        ("POST", "/limits", b"", 422, Code.INVALID_INPUT),
        ("POST", "/limits", b"[]", 422, Code.INVALID_INPUT),
        ("GET", "/broken", None, 500, Code.UNEXPECTED_ERROR),
        ("GET", "/wrong-answer", None, 500, Code.UNEXPECTED_ERROR),
    ],
)
def test_every_error_has_the_same_shape(
    page: TestClient, method: str, path: str, body: bytes | None, status: int, code: Code
) -> None:
    headers = CHANGE | {"Content-Type": "application/json"}
    answer = page.request(method, API_PATH + path, content=body, headers=headers)

    assert answer.status_code == status
    assert answer.headers["content-type"] == "application/problem+json"
    assert answer.headers["cache-control"] == "no-store"
    content = answer.json()
    assert content.keys() - {"errors"} == {"type", "title", "status", "code", "detail"}
    assert (content["type"], content["status"], content["code"]) == ("about:blank", status, code)
    assert content["title"]
    assert content["detail"]
    assert MARKER not in answer.text


def test_a_wrong_method_says_which_one_is_right(page: TestClient) -> None:
    assert page.get(f"{API_PATH}/quit").headers["allow"] == "POST"


def test_wrong_input_names_the_field_but_never_the_value(page: TestClient) -> None:
    body = {"amount": MARKER, f"{MARKER}-field": MARKER}

    answer = page.post(f"{API_PATH}/limits", json=body, headers=CHANGE)

    assert answer.json()["errors"] == [
        {"field": "body.name", "code": "missing"},
        {"field": "body.amount", "code": "decimal_parsing"},
        {"field": "body", "code": "extra_forbidden"},
    ]
    assert MARKER not in answer.text


def test_input_that_is_right_gets_through(page: TestClient) -> None:
    body = {"name": "Example", "amount": "50.10"}

    answer = page.post(f"{API_PATH}/limits", json=body, headers=CHANGE)

    assert (answer.status_code, answer.json()) == (200, body)


# --- Refused access: a problem for the page's code, a plain text for a person


def test_the_page_learns_by_code_that_it_must_start_again(stranger: TestClient) -> None:
    for path in ("/quit", "/unknown", "/"):
        answer = stranger.post(API_PATH + path, headers=CHANGE)
        assert answer.status_code == 401
        assert answer.headers["content-type"] == "application/problem+json"
        assert answer.json()["code"] == "START_AGAIN"


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": CHANGE["Origin"]},
        {"X-TC-Request": "1"},
        CHANGE | {"Origin": "http://example.com"},
        CHANGE | {"Host": "example.com"},
    ],
)
def test_a_request_from_elsewhere_is_refused_by_code(
    page: TestClient, headers: dict[str, str]
) -> None:
    answer = page.post(f"{API_PATH}/quit", headers=headers)

    assert answer.status_code == 403
    assert answer.json()["code"] == "NOT_FROM_THE_PAGE"


@pytest.mark.parametrize("path", ["/", "/start?key=old", "/api/v1", "/api/v10"])
def test_a_person_reads_a_plain_text(stranger: TestClient, path: str) -> None:
    answer = stranger.get(path)

    assert answer.status_code == 401
    assert answer.headers["content-type"].startswith("text/plain")
    assert "Start the program again" in answer.text


def test_an_error_outside_the_api_is_a_plain_text(page: TestClient) -> None:
    answer = page.get("/broken-page")

    assert answer.status_code == 500
    assert answer.headers["content-type"].startswith("text/plain")
    assert answer.headers["cache-control"] == "no-store"
    assert MARKER not in answer.text


# --- What the program's window shows


def test_the_window_shows_the_place_of_an_error_but_not_its_text(
    tmp_path: Path, local_settings: UserSettings, capfd: pytest.CaptureFixture[str]
) -> None:
    """Uses the real server, because the server itself would print the whole error."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        access = Access("127.0.0.1", port)
        config = uvicorn.Config(
            app_with_test_paths(tmp_path, access, local_settings),
            access_log=False,
            log_level="warning",
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=lambda: server.run(sockets=[listener]))
        thread.start()
        try:
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            client.request("GET", access.new_start_address().partition(str(port))[2])
            answer = client.getresponse()
            answer.read()
            cookie = (answer.headers["set-cookie"] or "").partition(";")[0]
            for path in ("/api/v1/broken", "/api/v1/wrong-answer", "/broken-page"):
                client.request("GET", path, headers={"Cookie": cookie})
                answer = client.getresponse()
                answer.read()
                assert answer.status == 500
            client.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)

    shown = "".join(capfd.readouterr()).splitlines()
    assert len(shown) == 3, shown
    assert "Unexpected error: ValueError in " in shown[0]
    assert "ResponseValidationError" in shown[1]
    assert MARKER not in "".join(shown)
