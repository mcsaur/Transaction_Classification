"""Who may use the program: SEC-02, SEC-03, SEC-14, API-06 and API-08, with an invented page."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app

from .conftest import new_session

PORT = 50123
OWN = f"http://127.0.0.1:{PORT}"
CHANGE = {"Origin": OWN, "X-TC-Request": "1"}


class Clock:
    """A clock that moves only when the test says so."""

    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def access(clock: Clock) -> Access:
    return Access("127.0.0.1", PORT, clock)


@pytest.fixture
def stops() -> list[str]:
    """One entry for each time the program was told to stop."""
    return []


@pytest.fixture
def browser(
    tmp_path: Path, access: Access, local_settings: UserSettings, stops: list[str]
) -> TestClient:
    """A browser that has not used a start key yet."""
    (tmp_path / "index.html").write_text("<h1>Invented page</h1>", encoding="utf-8")
    app = create_app(
        tmp_path, access, local_settings, new_session(local_settings), lambda: stops.append("stop")
    )
    return TestClient(app, base_url=OWN, follow_redirects=False)


@pytest.fixture
def opened(browser: TestClient, access: Access) -> TestClient:
    """A browser that the program opened."""
    assert browser.get(access.new_start_address()).status_code == 303
    return browser


def test_the_start_key_opens_the_page_and_leaves_the_address(
    browser: TestClient, access: Access
) -> None:
    answer = browser.get(access.new_start_address())

    assert answer.status_code == 303
    assert answer.headers["location"] == "/"
    cookie = answer.headers["set-cookie"].lower()
    assert cookie.startswith(f"tc_session_{PORT}=")
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    # Only for this address, and forgotten when the browser closes.
    assert not any(word in cookie for word in ("domain", "expires", "max-age"))
    assert browser.get("/").text == "<h1>Invented page</h1>"


def test_a_start_key_works_only_once(browser: TestClient, access: Access) -> None:
    address = access.new_start_address()
    browser.get(address)
    browser.cookies.clear()

    answer = browser.get(address)

    assert answer.status_code == 401
    assert "set-cookie" not in answer.headers


@pytest.mark.parametrize(("seconds", "status"), [(59.9, 303), (60, 401)])
def test_a_start_key_works_for_one_minute(
    browser: TestClient, access: Access, clock: Clock, seconds: float, status: int
) -> None:
    address = access.new_start_address()
    clock.now += seconds

    assert browser.get(address).status_code == status


@pytest.mark.parametrize("query", ["", "?key=", "?key=wrong", "?key=%C3%A9", "?key=%FF"])
def test_a_wrong_start_key_is_refused_and_does_not_use_up_the_right_one(
    browser: TestClient, access: Access, query: str
) -> None:
    address = access.new_start_address()

    assert browser.get(f"/start{query}").status_code == 401
    assert browser.get(address).status_code == 303


def test_no_key_works_before_one_was_made(browser: TestClient) -> None:
    assert browser.get("/start?key=").status_code == 401


def test_a_new_start_key_replaces_the_old_one(browser: TestClient, access: Access) -> None:
    old, new = access.new_start_address(), access.new_start_address()

    assert browser.get(old).status_code == 401
    assert browser.get(new).status_code == 303


@pytest.mark.parametrize("path", ["/", "/index.html", "/unknown", "//start", "/start/"])
def test_nothing_is_shown_without_the_cookie(browser: TestClient, path: str) -> None:
    answer = browser.get(OWN + path)

    assert answer.status_code == 401
    assert "Start the program again" in answer.text
    assert "review is kept" in answer.text


@pytest.mark.parametrize("value", ["", "wrong", "é"])
def test_a_wrong_cookie_is_refused(browser: TestClient, value: str) -> None:
    cookie = f"tc_session_{PORT}={value}".encode("latin-1")

    assert browser.get("/", headers={b"Cookie": cookie}).status_code == 401


def test_the_cookie_of_an_earlier_start_is_refused(
    opened: TestClient, tmp_path: Path, local_settings: UserSettings
) -> None:
    app = create_app(
        tmp_path,
        Access("127.0.0.1", PORT),
        local_settings,
        new_session(local_settings),
        lambda: None,
    )
    restarted = TestClient(app, base_url=OWN, cookies=opened.cookies)

    assert restarted.get("/").status_code == 401


@pytest.mark.parametrize(
    "host", ["website.example", f"website.example:{PORT}", "127.0.0.1", "127.0.0.1:1", "localhost"]
)
def test_another_host_is_refused(opened: TestClient, access: Access, host: str) -> None:
    assert opened.get("/", headers={"Host": host}).status_code == 403
    # It must not be able to use the start key either.
    address = access.new_start_address()
    assert opened.get(address, headers={"Host": host}).status_code == 403
    assert opened.get(address).status_code == 303


@pytest.mark.parametrize("origin", ["http://website.example", "http://127.0.0.1:1", "null", ""])
def test_another_website_is_refused(opened: TestClient, origin: str) -> None:
    answer = opened.get("/", headers={"Origin": origin})

    assert answer.status_code == 403
    assert "access-control-allow-origin" not in answer.headers


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "UNKNOWN"])
@pytest.mark.parametrize("missing", ["Origin", "X-TC-Request"])
def test_a_change_needs_the_origin_and_the_header(
    opened: TestClient, method: str, missing: str
) -> None:
    headers = {name: value for name, value in CHANGE.items() if name != missing}

    assert opened.request(method, "/", headers=headers).status_code == 403


def test_a_change_needs_the_cookie(browser: TestClient) -> None:
    assert browser.post("/", headers=CHANGE).status_code == 401


def test_a_change_from_the_page_gets_through(opened: TestClient) -> None:
    # 405: it passed the checks, but there is nothing to change yet.
    assert opened.post("/", headers=CHANGE).status_code == 405


def test_the_page_can_stop_the_program(opened: TestClient, stops: list[str]) -> None:
    answer = opened.post("/api/v1/quit", headers=CHANGE)

    assert answer.status_code == 204
    assert stops == ["stop"]


@pytest.mark.parametrize("missing", ["Origin", "X-TC-Request"])
def test_another_website_cannot_stop_the_program(
    opened: TestClient, stops: list[str], missing: str
) -> None:
    headers = {name: value for name, value in CHANGE.items() if name != missing}

    assert opened.post("/api/v1/quit", headers=headers).status_code == 403
    assert stops == []


def test_stopping_needs_the_cookie(browser: TestClient, stops: list[str]) -> None:
    assert browser.post("/api/v1/quit", headers=CHANGE).status_code == 401
    assert stops == []


def test_reading_the_address_does_not_stop_the_program(
    opened: TestClient, stops: list[str]
) -> None:
    assert opened.get("/api/v1/quit").status_code in (404, 405)
    assert stops == []


def second_start(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}", "X-TC-Request": "1"}


def test_a_second_start_gets_a_new_key(browser: TestClient, access: Access) -> None:
    answer = browser.post("/start", headers=second_start(access.restart_secret))

    assert answer.status_code == 200
    assert browser.get(f"/start?key={answer.json()['start_key']}").status_code == 303


def test_coming_back_keeps_open_pages_working(opened: TestClient, access: Access) -> None:
    opened.post("/start", headers=second_start(access.restart_secret))

    assert opened.get("/").status_code == 200


@pytest.mark.parametrize(
    "changes",
    [
        {"Authorization": ""},
        {"Authorization": "Bearer wrong"},
        {"Authorization": "Bearer "},
        {"X-TC-Request": ""},
        {"Origin": OWN},  # a page, even the program's own
        {"Origin": "http://website.example"},
        {"Origin": "null"},
        {"Host": "website.example"},
    ],
)
def test_nobody_else_gets_a_new_key(
    opened: TestClient, access: Access, changes: dict[str, str]
) -> None:
    waiting = access.new_start_address()

    answer = opened.post("/start", headers=second_start(access.restart_secret) | changes)

    assert answer.status_code == 403
    assert "key" not in answer.text
    assert opened.get(waiting).status_code == 303  # the key of the real start still works


def test_the_secret_of_an_earlier_start_is_refused(browser: TestClient) -> None:
    earlier = Access("127.0.0.1", PORT)

    answer = browser.post("/start", headers=second_start(earlier.restart_secret))

    assert answer.status_code == 403


def test_the_restart_secret_opens_nothing_else(browser: TestClient, access: Access) -> None:
    headers = second_start(access.restart_secret)

    assert browser.get("/", headers=headers).status_code == 401
    assert browser.get(f"/start?key={access.restart_secret}").status_code == 401
    assert browser.post("/api/v1/quit", headers=headers | CHANGE).status_code == 401


def test_every_answer_is_protected(opened: TestClient, access: Access) -> None:
    answers = {
        200: opened.get("/"),
        303: opened.get(access.new_start_address()),
        401: opened.get("/start?key=wrong"),
        403: opened.get("/", headers={"Host": "website.example"}),
        404: opened.get("/unknown"),
    }

    for status, answer in answers.items():
        assert answer.status_code == status
        assert answer.headers["cache-control"] == "no-store"
        assert "default-src 'self'" in answer.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in answer.headers["content-security-policy"]
        assert answer.headers["referrer-policy"] == "no-referrer"
        assert answer.headers["x-content-type-options"] == "nosniff"
