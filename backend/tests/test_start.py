"""Starts and stops the real program, with an invented page and a stand-in for the browser."""

import mimetypes
import shutil
import signal
import socket
import threading
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient

from transaction_classification import main
from transaction_classification.adapters.private_folder import create_private_folder
from transaction_classification.adapters.running_program import (
    RunningProgram,
    announced,
    find_running_program,
    only_one_program,
)
from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    UserSettings,
    open_settings,
)
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app
from transaction_classification.application.session import Session
from transaction_classification.main import listen_on_free_port, run

from .conftest import new_session


@pytest.fixture
def page_folder(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<h1>Invented page</h1>", encoding="utf-8")
    (tmp_path / "page.js").write_text("export {};", encoding="utf-8")
    return tmp_path


@pytest.fixture
def own_folder(tmp_path: Path) -> Path:
    """The folder of this user. The program has to create it."""
    return tmp_path / "data" / "own"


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


def opened_client(page_folder: Path, settings: UserSettings) -> TestClient:
    """Return a browser that has already used its start key."""
    access = Access("127.0.0.1", 50123)
    app = create_app(page_folder, access, settings, new_session(settings), lambda: None)
    client = TestClient(app, base_url=access.origin)
    assert client.get(access.new_start_address()).status_code == 200
    return client


def test_it_opens_the_page_and_stops_on_ctrl_c(
    page_folder: Path, own_folder: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    opened: list[str] = []
    answers: list[httpx2.Response] = []

    def visit_then_press_ctrl_c(url: str) -> None:
        try:
            # The first start on a computer can take several seconds.
            # The connection stays open, like in a real browser, and must not block the stop.
            answers.append(client.get(url, timeout=60))
        finally:
            signal.raise_signal(signal.SIGINT)

    def open_browser(url: str) -> bool:
        opened.append(url)
        visitor.start()
        return True

    with httpx2.Client(trust_env=False, follow_redirects=True) as client:
        visitor = threading.Thread(target=lambda: visit_then_press_ctrl_c(opened[0]))
        exit_code = run(page_folder, own_folder, open_browser)
        visitor.join(timeout=10)

    assert exit_code == 0
    assert [answer.text for answer in answers] == ["<h1>Invented page</h1>"]
    # The key is gone from the address, and nothing that the program printed contains it (SEC-02).
    assert urlsplit(str(answers[0].url)).query == ""
    printed = "".join(capfd.readouterr())
    assert "open in your browser" in printed
    assert parse_qs(urlsplit(opened[0]).query)["key"][0] not in printed
    port = urlsplit(opened[0]).port
    assert port is not None
    with pytest.raises(OSError):  # noqa: PT011 - refused or timed out, depending on the system
        socket.create_connection(("127.0.0.1", port), timeout=1)


def test_the_page_can_stop_the_program_without_a_signal(
    page_folder: Path, own_folder: Path
) -> None:
    opened: list[str] = []
    statuses: list[int] = []
    signals: list[str] = []
    starter: list[object] = []

    def press_ctrl_c(reason: str) -> None:
        signals.append(reason)
        signal.raise_signal(signal.SIGINT)

    def visit_then_quit(url: str) -> None:
        try:
            statuses.append(client.get(url, timeout=60).status_code)
            origin = url.partition("/start")[0]
            starter.extend(client.get(f"{origin}/api/v1/starter-categories").json())
            headers = {"Origin": origin, "X-TC-Request": "1"}
            statuses.append(client.post(f"{origin}/api/v1/quit", headers=headers).status_code)
        except httpx2.HTTPError:
            press_ctrl_c("the page got no answer")

    def open_browser(url: str) -> bool:
        opened.append(url)
        visitor.start()
        return True

    # Without this, a broken Quit would let the test run forever.
    rescue = threading.Timer(90, press_ctrl_c, ["the program did not stop"])
    with httpx2.Client(trust_env=False, follow_redirects=True) as client:
        visitor = threading.Thread(target=lambda: visit_then_quit(opened[0]))
        rescue.start()
        exit_code = run(page_folder, own_folder, open_browser)
        rescue.cancel()
        visitor.join(timeout=10)

    assert signals == []
    assert starter  # the real program has the list that comes with it
    assert statuses == [200, 204]  # the answer arrived before the program stopped
    assert exit_code == 0
    port = urlsplit(opened[0]).port
    assert port is not None
    with pytest.raises(OSError):  # noqa: PT011 - refused or timed out, depending on the system
        socket.create_connection(("127.0.0.1", port), timeout=1)


def test_a_second_start_opens_the_running_program_again(
    page_folder: Path, own_folder: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """API-08."""
    opened: list[str] = []
    results: dict[str, object] = {}
    secrets: list[str] = []

    def remember(url: str) -> bool:
        opened.append(url)
        return True

    def visit_come_back_and_quit() -> None:
        with (
            httpx2.Client(trust_env=False, follow_redirects=True, timeout=60) as first,
            httpx2.Client(trust_env=False, follow_redirects=True, timeout=60) as second,
        ):
            try:
                results["first page"] = first.get(opened[0]).status_code
                program = find_running_program(own_folder)
                assert program is not None
                secrets.append(program.secret)
                results["second start"] = run(page_folder, own_folder, remember)
                results["second page"] = second.get(opened[1]).status_code
                # The open review belongs to the same program, and the first page still works.
                origin = opened[0].partition("/start")[0]
                results["same program"] = opened[1].startswith(f"{origin}/start?key=")
                results["first page later"] = first.get(origin).status_code
                headers = {"Origin": origin, "X-TC-Request": "1"}
                results["quit"] = first.post(f"{origin}/api/v1/quit", headers=headers).status_code
            finally:
                if results.get("quit") != 204:
                    signal.raise_signal(signal.SIGINT)

    def open_browser(url: str) -> bool:
        remember(url)
        visitor.start()
        return True

    visitor = threading.Thread(target=visit_come_back_and_quit)
    exit_code = run(page_folder, own_folder, open_browser)
    visitor.join(timeout=10)

    assert results == {
        "first page": 200,
        "second start": 0,
        "second page": 200,
        "same program": True,
        "first page later": 200,
        "quit": 204,
    }
    assert exit_code == 0
    printed = "".join(capfd.readouterr())
    assert "already running" in printed
    for private in (*secrets, *(parse_qs(urlsplit(url).query)["key"][0] for url in opened)):
        assert private not in printed
    # Nothing is left that a later start could mistake for a running program.
    assert find_running_program(own_folder) is None
    with only_one_program(own_folder) as is_only_one:
        assert is_only_one


def test_a_running_program_that_does_not_answer_is_explained(
    page_folder: Path,
    own_folder: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(main, "SECONDS_TO_FIND_PROGRAM", 0)
    with listen_on_free_port() as listener:
        unused_port = listener.getsockname()[1]
    opened: list[str] = []

    def open_browser(url: str) -> bool:
        opened.append(url)
        return True

    create_private_folder(own_folder)
    silent = RunningProgram(unused_port, "invented-secret")
    with only_one_program(own_folder), announced(own_folder, silent):
        assert run(page_folder, own_folder, open_browser) == 1

    printed = "".join(capsys.readouterr())
    assert "does not answer" in printed
    assert "invented-secret" not in printed
    assert opened == []


def test_it_does_not_start_without_usable_settings(
    page_folder: Path, own_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    opened: list[str] = []

    def open_browser(url: str) -> bool:
        opened.append(url)
        return True

    create_private_folder(own_folder)
    (own_folder / FILE_NAME).write_text("not a settings file", encoding="utf-8")

    assert run(page_folder, own_folder, open_browser) == 1
    assert "damaged" in capsys.readouterr().err
    assert opened == []
    assert find_running_program(own_folder) is None


def test_the_first_start_creates_the_settings(page_folder: Path, own_folder: Path) -> None:
    run(page_folder, own_folder, lambda _: False)

    assert (own_folder / FILE_NAME).is_file()
    assert open_settings(own_folder).local_user_id


def test_an_upgrade_says_where_the_copy_is(
    page_folder: Path,
    own_folder: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_private_folder(own_folder)
    opened = open_settings(own_folder)
    run(page_folder, own_folder, lambda _: False)
    assert "upgraded" not in capsys.readouterr().out

    opened.copy_before_upgrade = own_folder / "settings-before-0002.db"
    monkeypatch.setattr(main, "open_settings", lambda _: opened)
    run(page_folder, own_folder, lambda _: False)

    assert str(opened.copy_before_upgrade) in capsys.readouterr().out


def test_a_folder_that_cannot_be_protected_is_explained(
    page_folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "file").touch()

    assert run(page_folder, tmp_path / "file", lambda _: True) == 1
    assert "cannot create or protect" in capsys.readouterr().err


def test_a_missing_page_is_explained(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    opened: list[str] = []

    def open_browser(url: str) -> bool:
        opened.append(url)
        return True

    assert run(tmp_path, tmp_path / "own", open_browser) == 1
    assert "npm run build" in capsys.readouterr().err
    assert opened == []


def test_it_stops_if_no_browser_opens(
    page_folder: Path, own_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    opened: list[str] = []

    def no_browser(url: str) -> bool:
        opened.append(url)
        return False

    assert run(page_folder, own_folder, no_browser) == 1
    printed = "".join(capsys.readouterr())
    assert "No browser could be opened" in printed
    assert parse_qs(urlsplit(opened[0]).query)["key"][0] not in printed


def test_scripts_have_the_right_type_whatever_the_system_says(
    page_folder: Path, local_settings: UserSettings
) -> None:
    original = mimetypes.guess_type("page.js")[0] or "text/javascript"
    mimetypes.add_type("text/plain", ".js")
    try:
        answer = opened_client(page_folder, local_settings).get("/page.js")
    finally:
        mimetypes.add_type(original, ".js")

    assert answer.headers["content-type"].startswith("text/javascript")


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_pages_that_need_the_internet_are_off(
    page_folder: Path, path: str, local_settings: UserSettings
) -> None:
    assert opened_client(page_folder, local_settings).get(path).status_code == 404


def test_a_damaged_bank_layout_is_explained(
    page_folder: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "packs" / "import-profiles"
    folder.mkdir(parents=True)
    (folder / "broken.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr(main, "PACKS_FOLDER", tmp_path / "packs")

    assert run(page_folder, tmp_path / "own", lambda _: True) == 1

    assert "broken.json" in capsys.readouterr().err
    assert not (tmp_path / "own").exists()


def test_it_starts_without_a_damaged_list_of_brands(
    page_folder: Path,
    own_folder: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    packs = tmp_path / "packs"
    shutil.copytree(main.PACKS_FOLDER, packs)
    (packs / "brands" / "words.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr(main, "PACKS_FOLDER", packs)
    sessions: list[Session] = []

    def kept(*parts: Any) -> Session:  # noqa: ANN401
        sessions.append(Session(*parts))
        return sessions[-1]

    monkeypatch.setattr(main, "Session", kept)
    opened: list[str] = []

    def no_browser(url: str) -> bool:
        opened.append(url)
        suggestions = sessions[0].review().suggestions
        assert suggestions is not None
        assert not suggestions.has_brands  # the page says so too
        return False  # so that it stops at once

    run(page_folder, own_folder, no_browser)

    assert opened  # everything was ready
    said = capsys.readouterr().out
    assert "list of known brands cannot be used" in said
    assert "words.json" in said


def test_the_shipped_list_of_brands_needs_no_message(
    page_folder: Path, own_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(page_folder, own_folder, lambda _: False)

    assert "brands" not in "".join(capsys.readouterr())
