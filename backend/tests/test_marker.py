"""Nothing from a bank file reaches the disk, a log or the console: SEC-04 and SEC-05.

Runs the real program in a folder of its own and searches every file there afterwards. The
markers are invented.
"""

import contextlib
import http.client
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from transaction_classification.application.reading import MAX_FILE_BYTES

from .test_running_program import kill_with_children

NAME, TEXT, PAYEE, AMOUNT = "Marker-Name-8841", "MARKER-TEXT-7319", "MARKER-PAYEE-5527", "64738.91"
MARKERS = (NAME, TEXT, PAYEE, AMOUNT, "64738")
HEADER = "Date,Description,Original Description,Category,Amount,Status\n"
ROW = f"2026-12-01,{PAYEE},{TEXT},{PAYEE},-{AMOUNT},Posted\n"
CRASH = ROW.replace(TEXT, f"{TEXT} CRASH")

# The file "address" is how this test plays the browser. Everything else is the real program.
PROGRAM = """
import sys
from pathlib import Path
from transaction_classification import main
from transaction_classification.application import session

real = session.to_transactions

def to_transactions(file, *others):
    rows = [row.values for row in file.rows]
    if "CRASH" in str(rows):
        raise ValueError(f"an invented mistake with {rows}")
    return real(file, *others)

session.to_transactions = to_transactions
folder = Path(sys.argv[1])

def open_browser(address):
    (folder / "new").write_text(address)
    (folder / "new").rename(folder / "address")
    return True

sys.exit(main.run(folder / "page", folder / "own", open_browser))
"""


class Browser:
    """Sends requests like the page."""

    def __init__(self, address: str) -> None:
        self._origin, _, start = address.partition("/start")
        self._connection = http.client.HTTPConnection(
            self._origin.removeprefix("http://"), timeout=60
        )
        self._connection.request("GET", f"/start{start}")
        answer = self._connection.getresponse()
        answer.read()
        self._cookie = (answer.headers["set-cookie"] or "").partition(";")[0]

    def close(self) -> None:
        self._connection.close()

    def send(
        self, method: str, path: str, body: bytes | None = None, **headers: str
    ) -> tuple[int, str]:
        own = {"Cookie": self._cookie, "Origin": self._origin, "X-TC-Request": "1"}
        more = {name.replace("_", "-"): value for name, value in headers.items()}
        self._connection.request(method, f"/api/v1{path}", body, own | more)
        answer = self._connection.getresponse()
        return answer.status, answer.read().decode()


def found_markers(folder: Path) -> list[tuple[str, str]]:
    """Return every marker in the name or content of any file, in the usual encodings."""
    found: list[tuple[str, str]] = []
    for file in folder.rglob("*"):
        content = file.name.encode() + (file.read_bytes() if file.is_file() else b"")
        for marker in MARKERS:
            found.extend(
                (file.name, marker)
                for encoding in ("utf-8", "utf-16-le")
                if marker.lower().encode(encoding) in content.lower()
            )
    return found


def use_everything(browser: Browser) -> None:
    """Open, read and refuse files with markers, and make the program fail on one."""
    account = {"reference_key": "example-one", "name": "One", "currency_code": "USD"}
    as_json = {"Content_Type": "application/json"}
    status, text = browser.send("POST", "/accounts", json.dumps(account).encode(), **as_json)
    assert status == 201
    food = json.dumps({"name": "Food", "kind": "expense"}).encode()
    status, answer = browser.send("POST", "/categories", food, **as_json)
    assert status == 201
    category_id = json.loads(answer)["id"]
    choice = json.dumps({"account_id": json.loads(text)["id"]}).encode()

    def open_file(content: bytes) -> tuple[int, str]:
        return browser.send("POST", "/session/files", content, X_File_Name=f"{NAME}.csv")

    invalid = ROW.replace("2026-12-01", TEXT) + ROW.replace("Posted", TEXT) + f'"{TEXT}\n'
    for rows, expected in ((ROW + invalid, 200), (CRASH, 500)):
        status, text = open_file((HEADER + rows).encode())
        assert status == 201
        state = json.loads(text)
        path = f"/session/files/{state['files'][-1]['id']}"
        match = {"If_Match": f'"{state["revision"]}"'}
        assert browser.send("PATCH", path, choice, **as_json, **match)[0] == expected
        if expected == 200:
            _, shown = browser.send("GET", path)
            assert TEXT in shown  # the program really has the markers
            assert AMOUNT in shown
            _, shown = browser.send("GET", "/session/names-without-payee")
            assert TEXT.lower() in shown
            _, shown = browser.send("GET", "/session/bank-categories")
            assert PAYEE in shown
            # Trying a text saves nothing, also not a text that is refused.
            tried = {"match": "exact", "text": TEXT, "institution": None}
            for attempt in (
                tried,
                {**tried, "match": "prefix", "text": NAME, "institution": PAYEE},
            ):
                status, shown = browser.send(
                    "POST", "/session/try-text", json.dumps(attempt).encode(), **as_json
                )
                assert status == 200
            status, shown = browser.send(
                "POST", "/session/rows", json.dumps({"text": TEXT}).encode(), **as_json
            )
            assert status == 200
            assert AMOUNT in shown
            # A decision with a name that is only for this row, and undoing it.
            found = json.loads(shown)
            assert found["has_brands"]
            decision = {
                "row_ids": [found["rows"][0]["id"]],
                "action": "correct",
                "payee": {"name": PAYEE},
                "type": "expense",
                "category_id": category_id,
            }
            for address, step in (("decisions", decision), ("undo", None), ("decisions", decision)):
                match = {"If_Match": f'"{found["revision"]}"'}
                status, shown = browser.send(
                    "POST", f"/session/{address}", json.dumps(step).encode(), **as_json, **match
                )
                assert status == 200
                found = json.loads(shown)
            # What would be written, and what is refused about it.
            for program, code in (("mmex-qif", 200), (TEXT, 404)):
                body = json.dumps({"target_profile": program}).encode()
                status, shown = browser.send("POST", "/session/export-preview", body, **as_json)
                assert (status, AMOUNT in shown) == (code, code == 200)
                assert TEXT not in shown
            # The file has everything, and only the page gets it. A refusal has nothing.
            body = json.dumps({"target_profile": "mmex-qif"}).encode()
            for number, code in ((found["revision"], 200), (found["revision"] + 1, 412)):
                match = {"If_Match": f'"{number}"'}
                status, shown = browser.send("POST", "/session/export", body, **as_json, **match)
                assert status == code
                assert all((one in shown) == (code == 200) for one in (TEXT, PAYEE, AMOUNT))
            # What is refused about the other side of a transfer names nothing either.
            side = {"row_ids": decision["row_ids"], "action": "write", "other_account_id": TEXT}
            match = {"If_Match": f'"{found["revision"]}"'}
            for wrong_side, code in ((side, 409), ({**side, "action": TEXT}, 422)):
                body = json.dumps(wrong_side).encode()
                status, shown = browser.send("POST", "/session/transfers", body, **as_json, **match)
                assert status == code
                assert TEXT not in shown
            for wrong_part in (
                {"payee": {"name": TEXT, "id": TEXT}},
                {"remember": {"kind": "merchant", "merchant_type": TEXT}},
            ):
                body = json.dumps({**decision, **wrong_part}).encode()
                status, shown = browser.send("POST", "/session/decisions", body, **as_json, **match)
                assert status == 422
                assert TEXT not in shown
            unknown = json.dumps({"text": TEXT, "state": TEXT}).encode()
            status, shown = browser.send("POST", "/session/rows", unknown, **as_json)
            assert status == 422
            assert TEXT not in shown
            wrong = {**tried, "institution": " ", "other": TEXT}
            status, shown = browser.send(
                "POST", "/session/try-text", json.dumps(wrong).encode(), **as_json
            )
            assert status == 422
            assert TEXT not in shown

    # A layout of the user. Its file is written in another way.
    layout = {
        "schema_version": 1,
        "key": "example-own",
        "name": "Example Own",
        "format_key": "csv",
        "delimiter": ";",
        "decimal_character": ",",
        "header": ["Day", "Text", "Sum"],
        "columns": {
            "transaction_date": {"name": "Day", "format": "DD.MM.YYYY"},
            "original_description": {"name": "Text"},
            "amount": {"name": "Sum", "money_out": "negative"},
        },
    }
    body = json.dumps({"definition": layout}).encode()
    assert browser.send("POST", "/import-profiles", body, **as_json)[0] == 201
    own = f"Day;Text;Sum\n01.12.2026;{TEXT};-{AMOUNT.replace('.', ',')}\n".encode()
    status, text = open_file(own)
    assert status == 201
    state = json.loads(text)
    path = f"/session/files/{state['files'][-1]['id']}"
    match = {"If_Match": f'"{state["revision"]}"'}
    assert browser.send("PATCH", path, choice, **as_json, **match)[0] == 200
    assert AMOUNT in browser.send("GET", path)[1]

    # An export that no layout fits stays open, and drafts are tried on it.
    first_line = "Account,When,Payee,Kind,Sum\n"
    row_of_it = f"{NAME},2026-12-01,{PAYEE},{TEXT},-{AMOUNT}\n"
    status, text = browser.send(
        "POST", "/session/history", (first_line + row_of_it).encode(), X_File_Name=f"{NAME}.csv"
    )
    assert (status, json.loads(text)["layout_key"], TEXT in text) == (201, None, False)
    columns = {
        "transaction_date": {"name": "When", "format": "YYYY-MM-DD"},
        "account": {"name": "Account"},
        "payee": {"name": "Payee"},
        "category": {"name": "Kind"},
        "amount": {"name": "Sum", "money_out": "negative"},
    }
    for tried_columns in ({}, columns, {**columns, "payee": {"name": TEXT}}):
        described = json.dumps({"columns": tried_columns}).encode()
        status, answer = browser.send("POST", "/session/history/preview", described, **as_json)
        assert (status, TEXT in answer) == (200, True)  # the program really has the markers
    # A layout that would contain a part of a row is refused, and not repeated.
    for wrong_words in ({"transfer_starts": [f"{TEXT} 12.34"]}, {"name": f"{TEXT} 12.34"}):
        definition = {
            "schema_version": 1,
            "key": "example-budget",
            "name": "Example Budget",
            "format_key": "csv",
            "first_lineer": ["Account", "When", "Payee", "Kind", "Sum"],
            "columns": {**columns, "payee": {"name": "Payee", **wrong_words}},
        }
        new_layout = json.dumps({"definition": definition}).encode()
        status, text = browser.send("POST", "/history-layouts", new_layout, **as_json)
        assert (status, TEXT in text) == (422, False)
    # Without a layout, there is nothing to learn from.
    assert browser.send("GET", "/session/history/proposals")[0] == 409
    _, text = browser.send("GET", "/session/history")
    revision = f'"{json.loads(text)["revision"]}"'
    assert browser.send("DELETE", "/session/history", If_Match=revision)[0] == 200

    # The export of a budget program, also one that is refused.
    export = "ID,Date,Status,Type,Account,Payee,Category,Amount,Currency,Number,Notes\n"
    export += f"1,2026-12-01,,Withdrawal,One,{PAYEE},{TEXT},-{AMOUNT},USD,,{TEXT}\n"
    export += f"2,{TEXT},,Withdrawal,One,{PAYEE},{TEXT},-{AMOUNT},USD,,\n"
    export += f"3,2026-12-01,,Withdrawal,{NAME},{PAYEE},{TEXT},-{AMOUNT},USD,,\n"
    for content, expected in (
        (f"{TEXT}\n".encode("utf-16"), 422),
        (export.encode(), 201),
        (export.encode(), 409),
    ):
        status, text = browser.send("POST", "/session/history", content, X_File_Name=f"{NAME}.csv")
        assert status == expected
        assert TEXT not in text
    status, text = browser.send("GET", "/session/history")
    assert status == 200
    assert (json.loads(text)["entries"], NAME in text) == (1, True)

    # Choices about its category names are kept only in memory.
    status, text = browser.send("GET", "/session/history/category-map")
    assert (status, TEXT in text) == (200, True)
    revision = json.loads(text)["revision"]
    # One that the export does not have is refused, and the refusal does not repeat it.
    for name, expected in ((f"{TEXT} not there", 422), (TEXT, 200)):
        names = json.dumps({"choices": [{"name": name, "action": "ignore"}]}).encode()
        path = "/session/history/category-map"
        match = {"If_Match": f'"{revision}"'}
        status, text = browser.send("PUT", path, names, **as_json, **match)
        assert (status, TEXT in text) == (expected, expected == 200)

    # Proposals are kept only in memory too. Nothing here is approved, so nothing may be saved.
    status, text = browser.send("GET", "/session/history/proposals")
    assert (status, PAYEE in text) == (200, True)
    match = {"If_Match": f'"{json.loads(text)["revision"]}"'}
    status, text = browser.send("GET", "/session/history/replay")
    assert (status, PAYEE in text) == (200, False)
    approval = json.dumps({"payees": [{"name": PAYEE, "kind": "merchant"}]}).encode()
    status, text = browser.send(
        "POST",
        "/session/history/approval",
        approval,
        **as_json,
        **match,
    )
    assert (status, PAYEE in text) == (422, False)

    # Files without a layout stay open, and drafts are tried on them.
    for content in (f"{TEXT},Other\n{ROW}".encode(), (HEADER + ROW).encode() + b"\xc9"):
        status, text = open_file(content)
        assert status == 201
        assert TEXT not in text
        path = f"/session/files/{json.loads(text)['files'][-1]['id']}/preview"
        shown = ""
        pattern = {"field": TEXT, "op": "eq", "value": AMOUNT, "type": "fee"}
        for draft in (
            {},
            {"encoding": "windows-1252", "columns": {}},
            {"encoding": "windows-1252", "columns": {}, "type_patterns": [pattern]},
        ):
            status, text = browser.send("POST", path, json.dumps(draft).encode(), **as_json)
            assert status == 200
            shown += text
        assert TEXT in shown  # the program really has the markers

    for content, expected in (
        (f"{TEXT}\n".encode("utf-16"), 422),
        (ROW.encode() * (MAX_FILE_BYTES // len(ROW) + 1), 413),
    ):
        status, text = open_file(content)
        assert status == expected
        assert TEXT not in text
    assert browser.send("GET", "/session")[0] == 200


@pytest.mark.parametrize("end", ["quit", "forced stop"])
def test_no_marker_is_left_anywhere(tmp_path: Path, end: str) -> None:
    for name in ("page", "temp", "home", "work"):
        (tmp_path / name).mkdir()
    (tmp_path / "page" / "index.html").touch()
    temp, home = str(tmp_path / "temp"), str(tmp_path / "home")
    places = dict.fromkeys(("TEMP", "TMP", "TMPDIR"), temp) | dict.fromkeys(
        ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CACHE_HOME", "XDG_DATA_HOME"), home
    )
    command = [sys.executable, "-c", PROGRAM, str(tmp_path)]
    with (
        contextlib.ExitStack() as stack,
        (tmp_path / "console").open("wb") as console,
        subprocess.Popen(  # noqa: S603
            command, stdout=console, stderr=console, env=os.environ | places, cwd=tmp_path / "work"
        ) as program,
    ):
        try:
            address = tmp_path / "address"
            give_up = time.monotonic() + 60
            while not address.exists() and time.monotonic() < give_up:
                time.sleep(0.05)
            browser = Browser(address.read_text())
            stack.callback(browser.close)
            use_everything(browser)
            if end == "quit":
                _, text = browser.send("GET", "/session")
                match = f'"{json.loads(text)["revision"]}"'
                assert browser.send("POST", "/quit", If_Match=match)[0] == 204
                assert program.wait(60) == 0
        finally:
            if program.poll() is None:
                kill_with_children(program)

    assert "Unexpected error: ValueError" in (tmp_path / "console").read_text()
    assert (tmp_path / "own" / "settings.db").is_file()
    assert found_markers(tmp_path) == []


def test_the_search_finds_markers(tmp_path: Path) -> None:
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "log").write_bytes(b"\0\1" + TEXT.lower().encode("utf-16-le"))
    (tmp_path / f"{NAME}.tmp").touch()

    assert {marker for _, marker in found_markers(tmp_path)} == {TEXT, NAME}
