"""Starts and stops the real program, with an invented page and a stand-in for the browser."""

import mimetypes
import signal
import socket
import threading
from pathlib import Path
from urllib.parse import urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient

from transaction_classification.api.app import create_app
from transaction_classification.main import listen_on_free_port, run


@pytest.fixture
def page_folder(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<h1>Invented page</h1>", encoding="utf-8")
    (tmp_path / "page.js").write_text("export {};", encoding="utf-8")
    return tmp_path


def test_only_this_computer_can_connect() -> None:
    """The part of SEC-01 about ports."""
    with listen_on_free_port() as listener:
        address, port = listener.getsockname()
        assert address == "127.0.0.1"
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        # 127.0.0.2 also means this computer. It would answer if the program used all addresses.
        with pytest.raises(OSError):  # noqa: PT011 - refused or timed out, depending on the system
            socket.create_connection(("127.0.0.2", port), timeout=1)


def test_two_programs_get_different_ports() -> None:
    with listen_on_free_port() as first, listen_on_free_port() as second:
        assert first.getsockname() != second.getsockname()


def test_it_opens_the_page_and_stops_on_ctrl_c(page_folder: Path) -> None:
    opened: list[str] = []
    answers: list[httpx2.Response] = []

    def visit_then_press_ctrl_c(url: str) -> None:
        try:
            # The first start on a computer can take several seconds.
            # The connection stays open, like in a real browser, and must not block the stop.
            answers.append(client.get(url, timeout=60))
        finally:
            signal.raise_signal(signal.SIGINT)

    def open_browser(url: str) -> None:
        opened.append(url)
        visitor.start()

    with httpx2.Client(trust_env=False) as client:
        visitor = threading.Thread(target=lambda: visit_then_press_ctrl_c(opened[0]))
        exit_code = run(page_folder, open_browser)
        visitor.join(timeout=10)

    assert exit_code == 0
    assert [answer.text for answer in answers] == ["<h1>Invented page</h1>"]
    port = urlsplit(opened[0]).port
    assert port is not None
    with pytest.raises(OSError):  # noqa: PT011 - refused or timed out, depending on the system
        socket.create_connection(("127.0.0.1", port), timeout=1)


def test_a_missing_page_is_explained(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    opened: list[str] = []

    assert run(tmp_path, opened.append) == 1
    assert "npm run build" in capsys.readouterr().err
    assert opened == []


def test_scripts_have_the_right_type_whatever_the_system_says(page_folder: Path) -> None:
    original = mimetypes.guess_type("page.js")[0] or "text/javascript"
    mimetypes.add_type("text/plain", ".js")
    try:
        answer = TestClient(create_app(page_folder)).get("/page.js")
    finally:
        mimetypes.add_type(original, ".js")

    assert answer.headers["content-type"].startswith("text/javascript")


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_pages_that_need_the_internet_are_off(page_folder: Path, path: str) -> None:
    assert TestClient(create_app(page_folder)).get(path).status_code == 404
