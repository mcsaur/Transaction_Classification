"""Two whole sessions of the real program with invented files (SEC-01, SEC-09).

The program runs without a network: every attempt to reach another computer fails and is written
down. The exported files then go into a small stand-in for the import of MMEX, which has to come to
the counts and balances that the checklist promises.
"""

import contextlib
import json
import os
import platform
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from transaction_classification.main import PAGE_FOLDER

from .test_marker import Browser
from .test_running_program import kill_with_children

FILES = Path(__file__).parents[2] / "fixtures" / "synthetic" / "first-import"
EXPECTED: dict[str, Any] = json.loads((FILES / "expected.json").read_text(encoding="utf-8"))
CHECKLISTS = Path(__file__).parents[2] / "docs" / "First_Import_Checklists.md"

# Runs in the program before anything else is loaded, so nothing can connect unseen.
WATCH = """
import os
import re
import sys

seen = open(sys.argv[1], "a", buffering=1, encoding="utf-8")
WITH_ADDRESS = {"socket.bind", "socket.connect", "socket.sendto", "socket.sendmsg"}
WITH_NAME = {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}
# Where the event has the command. The environment variables are never written down.
PROGRAMS = {"subprocess.Popen": slice(0, 2), "os.system": slice(0, 1), "os.startfile": slice(0, 1),
            "os.exec": slice(0, 2), "os.posix_spawn": slice(0, 2), "os.spawn": slice(1, 3),
            "webbrowser.open": slice(0, 1)}

def watch(event, args):
    if event in WITH_ADDRESS:
        host = args[1][0] if isinstance(args[1], tuple) else "a file"
    elif event in WITH_NAME:
        host = args[0]
    elif event in PROGRAMS:
        # An address can contain the start key.
        command = re.sub("[^ '\\"]*://[^ '\\"]*", "(address)", ascii(args[PROGRAMS[event]]))
        seen.write(f"{event} another program: {command}\\n")
        return
    else:
        return
    seen.write(f"{event} {host}\\n")
    if event != "socket.bind" and host not in ("127.0.0.1", "a file"):
        raise OSError("the network is switched off")

sys.addaudithook(watch)
"""

PROGRAM = """
from pathlib import Path
from transaction_classification import main

folder = Path(sys.argv[2])

def open_browser(address):
    (folder / "new").write_text(address)
    (folder / "new").rename(folder / "address")
    return True

sys.exit(main.run(folder / "page", folder / "own", open_browser))
"""


@dataclass
class Sessions:
    """What two sessions left behind."""

    files: list[str] = field(default_factory=list)
    counts: list[tuple[int, int]] = field(default_factory=list)
    ready: list[int] = field(default_factory=list)
    # Addresses that the running program answered, although they are not 127.0.0.1.
    reached: list[str] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)


class Page:
    """Does what the checklist says, like a user on the page."""

    def __init__(self, browser: Browser) -> None:
        self._browser = browser
        self._accounts: dict[str, str] = {}
        self._categories: dict[str, str] = {}

    def send(self, method: str, path: str, body: object = None, **headers: str) -> Any:  # noqa: ANN401
        content = None if body is None else json.dumps(body).encode()
        status, text = self._browser.send(
            method, path, content, Content_Type="application/json", **headers
        )
        assert status < 300, (method, path, text)
        return json.loads(text) if text else None

    def change(self, method: str, path: str, body: object = None) -> Any:  # noqa: ANN401
        """Send a change with the revision of now."""
        revision = self.send("GET", "/session")["revision"]
        return self.send(method, path, body, If_Match=f'"{revision}"')

    def prepare(self) -> None:
        """Add the accounts and the categories."""
        for key, account in EXPECTED["accounts"].items():
            values = {name: value for name, value in account.items() if name != "opening_balance"}
            self._accounts[key] = self.send("POST", "/accounts", values)["id"]
        self.send("POST", "/starter-categories")
        self.send("POST", "/categories", {"name": EXPECTED["new_category"], "kind": "expense"})
        found = {one["id"]: one for one in self.send("GET", "/categories")}
        for one in found.values():
            above = found.get(one["parent_id"])
            self._categories[f"{above['name']}:{one['name']}" if above else one["name"]] = one["id"]

    def open_files(self, month: str) -> None:
        for key, account_id in self._accounts.items():
            content = (FILES / month / f"{key}.csv").read_bytes()
            status, text = self._browser.send(
                "POST", "/session/files", content, X_File_Name=f"{key}.csv"
            )
            assert status == 201, text
            opened = json.loads(text)["files"][-1]
            self.change("PATCH", f"/session/files/{opened['id']}", {"account_id": account_id})

    def rows(self) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = self.send("POST", "/session/rows", {})["rows"]
        return found

    def choose(self) -> None:
        """Answer the questions of the first month."""
        for choice in EXPECTED["choices"]:
            rows = [one for one in self.rows() if one["original_text"].strip() == choice["text"]]
            body: dict[str, Any] = {
                "row_ids": [one["id"] for one in rows],
                "action": "correct",
                "category_id": self._categories[choice["category"]],
            }
            # The program recognizes the shop of the refund by itself.
            if not rows[0]["payee"]["candidates"]:
                body["payee"] = {"name": choice["payee"]}
            if choice["always"]:
                text = {"match": "exact", "text": rows[0]["cleaned_text"], "institution": None}
                body["remember"] = {"kind": "merchant", "text": text}
            self.change("POST", "/session/decisions", body)

    def confirm_transfers(self) -> None:
        """Confirm the pairs, and write the one whose other side comes later."""
        for one in self.rows():
            transfer = one["transfer"]
            if transfer is None or one["state"] == "confirmed":
                continue
            if transfer["state"] == "paired":
                body = {"row_ids": [one["id"]], "action": "confirm"}
                self.change("POST", "/session/decisions", body)
            else:
                assert (one["amount"], transfer["state"]) == ("-150.00", "waiting")
                other = self._accounts["savings"]
                body = {"row_ids": [one["id"]], "action": "write", "other_account_id": other}
                self.change("POST", "/session/transfers", body)

    def export(self) -> tuple[str, tuple[int, int]]:
        wanted = {"target_profile": "mmex-qif"}
        check = self.send("POST", "/session/export-preview", wanted)
        assert check["stopped_by"] == []
        status, text = self._browser.send(
            "POST",
            "/session/export",
            json.dumps(wanted).encode(),
            Content_Type="application/json",
            If_Match=f'"{check["revision"]}"',
        )
        assert status == 200, text
        return text, (check["entries"], check["linked_transfers"])


def other_addresses() -> set[str]:
    """Return addresses of this computer that other computers could use, and two special ones."""
    found = {"127.0.0.2", "::1"}
    with contextlib.suppress(OSError):  # a computer does not have to know its own name
        found |= {str(one[4][0]) for one in socket.getaddrinfo(socket.gethostname(), None)}
    return found - {"127.0.0.1"}


def answers(address: str, port: int) -> bool:
    try:
        socket.create_connection((address, port), timeout=1).close()
    except OSError:
        return False
    return True


@pytest.fixture(scope="module")
def sessions(tmp_path_factory: pytest.TempPathFactory) -> Sessions:
    """Use the real program for both months, without a network."""
    folder = tmp_path_factory.mktemp("first-import")
    (folder / "page").mkdir()
    (folder / "page" / "index.html").touch()
    seen, address = folder / "seen", folder / "address"
    done = Sessions()
    command = [sys.executable, "-c", WATCH + PROGRAM, str(seen), str(folder)]
    with subprocess.Popen(command, env=os.environ | {"PYTHONUTF8": "1"}) as program:  # noqa: S603
        try:
            give_up = time.monotonic() + 60
            while not address.exists() and time.monotonic() < give_up:
                time.sleep(0.05)
            start = address.read_text(encoding="utf-8")
            port = int(start.partition("/start")[0].rpartition(":")[2])
            with contextlib.closing(Browser(start)) as browser:
                page = Page(browser)
                page.prepare()
                for month in ("november", "december"):
                    page.open_files(month)
                    done.ready.append(sum(one["state"] == "ready" for one in page.rows()))
                    if month == "november":
                        page.choose()
                    page.confirm_transfers()
                    file, counts = page.export()
                    done.files.append(file)
                    done.counts.append(counts)
                    page.change("DELETE", "/session")
                # This can take longer than the program keeps an unused connection.
                # The next request opens a new one, like a real browser.
                browser.close()
                done.reached = [one for one in other_addresses() if answers(one, port)]
                assert answers("127.0.0.1", port)
                page.change("POST", "/quit")
            assert program.wait(60) == 0
        finally:
            if program.poll() is None:
                kill_with_children(program)
    done.seen = set(seen.read_text(encoding="utf-8").splitlines())
    return done


# --- SEC-01 and SEC-09


def test_the_running_program_answers_only_on_this_computer(sessions: Sessions) -> None:
    """SEC-01. The program opened no other port either."""
    assert sessions.reached == []
    assert {one for one in sessions.seen if one.startswith("socket.bind")} == {
        "socket.bind 127.0.0.1"
    }


def windows_version_command(windows_folder: str) -> str:
    """Return what the watch writes if Python asks Windows for its version with a command.

    Python does that if Windows does not answer in another way, for example on a busy computer.
    The command only prints the version. SQLAlchemy wants to know it (owner, 2026-12-31).
    """
    shell = f"{windows_folder}\\system32\\cmd.exe"
    command = ascii((shell, f'{shell} /c "ver"'))
    return f"subprocess.Popen another program: {command}"


def without_windows_version(seen: set[str], windows_folder: str | None) -> set[str]:
    """Return what was seen without exactly this command. Windows ignores case in its paths."""
    if windows_folder is None:  # not on Windows
        return seen
    allowed = windows_version_command(windows_folder).lower()
    return {one for one in seen if one.lower() != allowed}


def test_nothing_leaves_the_computer(sessions: Sessions) -> None:
    """SEC-09. Everything worked, and nothing looked for another computer or program."""
    assert len(sessions.files) == 2
    folder = os.environ["SYSTEMROOT"] if sys.platform == "win32" else None
    seen = without_windows_version(sessions.seen, folder)
    assert {one.partition(" ")[2] for one in seen} == {"127.0.0.1"}


def test_only_the_question_for_the_windows_version_is_allowed() -> None:
    """Every other command, shell or folder still makes the test above fail."""
    allowed = windows_version_command("C:\\WINDOWS")
    assert allowed == (
        "subprocess.Popen another program: "
        r"""('C:\\WINDOWS\\system32\\cmd.exe', 'C:\\WINDOWS\\system32\\cmd.exe /c "ver"')"""
    )
    assert without_windows_version({allowed}, "c:\\windows") == set()
    others = {
        allowed.replace("ver", "ver & example"),
        allowed.replace("ver", "echo example"),
        allowed.replace("cmd.exe", "example.exe"),
        allowed.replace("WINDOWS", "Example"),
        allowed.replace("'C:", "'D:", 1),
        allowed.replace("subprocess.Popen", "os.system"),
        f"{allowed} example",
        "socket.connect 192.0.2.1",
    }
    assert without_windows_version(others, "C:\\WINDOWS") == others
    assert without_windows_version({allowed}, None) == {allowed}


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has this command")
def test_python_asks_for_the_windows_version_like_this(tmp_path: Path) -> None:
    """With the failure that a busy computer can cause. Otherwise the exception has no use."""
    # Python asks Windows through platform._wmi first, and runs the command only if that fails.
    # Nothing public can cause this failure, so the test switches the internal part off.
    assert hasattr(platform, "_wmi"), "Python changed this internal part. Adjust the test."
    seen = tmp_path / "seen"
    code = "import platform\nplatform._wmi = None\nplatform.machine()"
    command = [sys.executable, "-c", f"{WATCH}\n{code}", str(seen)]
    subprocess.run(command, capture_output=True, check=True)  # noqa: S603
    lines = set(seen.read_text(encoding="utf-8").splitlines())
    assert len(lines) == 1
    assert without_windows_version(lines, os.environ["SYSTEMROOT"]) == set()


@pytest.mark.parametrize(
    ("code", "event"),
    [
        ("socket.create_connection(('192.0.2.1', 80))", "socket.getaddrinfo 192.0.2.1"),
        ("socket.socket().connect(('192.0.2.1', 80))", "socket.connect 192.0.2.1"),
        (
            "socket.socket(type=socket.SOCK_DGRAM).sendto(b'x', ('192.0.2.1', 53))",
            "socket.sendto 192.0.2.1",
        ),
        ("socket.gethostbyname('example.com')", "socket.gethostbyname example.com"),
        ("socket.socket().bind(('0.0.0.0', 0))", "socket.bind 0.0.0.0"),
    ],
)
def test_the_watch_notices_it(tmp_path: Path, code: str, event: str) -> None:
    """Otherwise the two tests above could pass for no reason. 192.0.2.1 belongs to nobody."""
    seen = tmp_path / "seen"
    command = [sys.executable, "-c", f"{WATCH}\nimport socket, subprocess\n{code}", str(seen)]
    result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    assert event in seen.read_text(encoding="utf-8").splitlines()
    is_blocked = event.partition(" ")[2] in {"192.0.2.1", "example.com"}
    assert ("the network is switched off" in result.stderr) is is_blocked


START = "http://127.0.0.1/start#example-key"
VARIABLES = "{'EXAMPLE': 'example-secret'}"


@pytest.mark.parametrize(
    ("event", "code", "command"),
    [
        (
            "subprocess.Popen",
            f"subprocess.run([sys.executable, '-V', '{START}'], env=os.environ | {VARIABLES})",
            "-V",
        ),
        ("os.system", f"os.system('echo hello {START}')", "echo hello (address)"),
        # Not every system has the others, so only their events are sent, as Python describes them.
        ("os.startfile", f"sys.audit('os.startfile', '{START}', 'open')", "('(address)',)"),
        (
            "os.exec",
            f"sys.audit('os.exec', 'run', ['-V', '{START}'], {VARIABLES})",
            "('run', ['-V', '(address)'])",
        ),
        (
            "os.posix_spawn",
            f"sys.audit('os.posix_spawn', 'run', ['-V', '{START}'], {VARIABLES})",
            "('run', ['-V', '(address)'])",
        ),
        (
            "os.spawn",
            f"sys.audit('os.spawn', 0, 'run', ['-V', '{START}'], {VARIABLES})",
            "('run', ['-V', '(address)'])",
        ),
        ("webbrowser.open", f"sys.audit('webbrowser.open', '{START}')", "('(address)',)"),
    ],
)
def test_the_watch_says_which_program_was_started(
    tmp_path: Path, event: str, code: str, command: str
) -> None:
    """Otherwise nobody can find out later why the test above failed."""
    seen = tmp_path / "seen"
    program = [sys.executable, "-c", f"{WATCH}\nimport subprocess\n{code}", str(seen)]
    subprocess.run(program, capture_output=True, check=True)  # noqa: S603
    # Linux reports a second event for subprocess.Popen, because that calls os.posix_spawn.
    lines = seen.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith(f"{event} another program: ")
    for line in lines:
        assert command in line
        assert "(address)" in line
        assert "example-" not in line


def test_the_page_loads_nothing_from_elsewhere() -> None:
    """The browser would refuse it too, because of the content security policy (test_access)."""
    folder = PAGE_FOLDER.parent
    files = [folder / "index.html", *(folder / "src").rglob("*.css")]
    assert len(files) > 1
    for file in files:
        assert "//" not in file.read_text(encoding="utf-8")


# --- What MMEX makes of the files


@dataclass
class Budget:
    """The import of MMEX 1.9.5 as its source code describes it, as far as it matters here."""

    balances: dict[str, Decimal]
    numbers: set[str] = field(default_factory=set)
    payees: set[str] = field(default_factory=set)
    categories: set[str] = field(default_factory=set)
    notes: set[str] = field(default_factory=set)

    def read(self, file: str) -> tuple[int, int]:
        """Return how many entries were imported and skipped."""
        known, imported, skipped = set(self.numbers), 0, 0
        account, in_account_list = "", False
        for block in file.split("^\r\n"):
            fields = {}
            for line in block.splitlines():
                if line.startswith("!"):
                    in_account_list = line == "!Account"
                else:
                    fields[line[0]] = line[1:]
            if in_account_list:
                account = fields["N"].lower()
                continue
            if not fields:
                continue
            if fields["N"] in known:
                skipped += 1
                continue
            imported += 1
            amount, category = Decimal(fields["T"]), fields.get("L", "")
            self.numbers.add(fields["N"])
            self.notes.add(fields["M"])
            self.balances[account] += amount
            if category.startswith("["):
                self.balances[category[1:-1].lower()] -= amount
            else:
                self.payees.add(fields["P"])
                self.categories.add(category)
        return imported, skipped


@pytest.fixture
def budget() -> Budget:
    """A new budget with the three accounts and their opening balances."""
    return Budget(
        {
            one["name"].lower(): Decimal(one["opening_balance"])
            for one in EXPECTED["accounts"].values()
        }
    )


def test_every_import_has_the_promised_result(sessions: Sessions, budget: Budget) -> None:
    files = dict(zip(("november", "december"), sessions.files, strict=True))
    for step in EXPECTED["imports"]:
        assert budget.read(files[step["month"]]) == (step["imported"], step["skipped"])
        assert budget.balances == {
            EXPECTED["accounts"][key]["name"].lower(): Decimal(value)
            for key, value in step["balances"].items()
        }
    assert sessions.counts == [
        (one["entries"], one["transfers"]) for one in EXPECTED["imports"][:2]
    ]


def test_the_balances_are_those_of_the_bank(sessions: Sessions, budget: Budget) -> None:
    """Without the program: the opening balance and every posted row of the bank, once."""
    for file in sessions.files:
        budget.read(file)
    bank = dict(EXPECTED["imports"][-1]["balances"])
    for key, account in EXPECTED["accounts"].items():
        rows: dict[str, int] = {}
        for month in ("november", "december"):
            lines = (FILES / month / f"{key}.csv").read_text(encoding="utf-8").splitlines()[1:]
            for line in set(lines):
                rows[line] = max(rows.get(line, 0), lines.count(line))
        total = Decimal(account["opening_balance"])
        for line, times in rows.items():
            if key == "us-checking":
                amount, status = line.rsplit(",", 2)[1:]
                total += Decimal(amount) * times * (status == "Posted")
            else:
                money_out, money_in = (Decimal(one or 0) for one in line.rsplit(",", 2)[1:])
                total += (money_in - money_out) * times
        assert total == Decimal(bank[key])
        assert total == budget.balances[account["name"].lower()]


def test_special_characters_arrive(sessions: Sessions, budget: Budget) -> None:
    budget.read(sessions.files[0])
    assert {"Café Example", "Example Fish & Chips", 'Example "Corner" Shop'} <= budget.payees
    assert 'POS MERCHANDISE EXAMPLE "CORNER" SHOP' in budget.notes
    # A slash would start a tag in MMEX.
    assert "Snacks-Drinks" in budget.categories
    assert not any("/" in one for one in budget.categories)


def test_the_checklist_says_the_same() -> None:
    """Whoever follows it has to end up with the numbers above."""
    lines = {" ".join(one.split()) for one in CHECKLISTS.read_text(encoding="utf-8").splitlines()}
    for account in EXPECTED["accounts"].values():
        name, currency = account["name"], account["currency_code"]
        # MMEX does not mind capitals, and the checklist tries that with one account.
        in_budget = f"| {name} | {currency} | {account['opening_balance']} |".lower()
        assert in_budget in {one.lower() for one in lines}
        assert any(
            one.startswith(f"| {name} | ") and one.endswith(f"| {account['reference_key']} |")
            for one in lines
        )
    for number, step in enumerate(EXPECTED["imports"], start=1):
        balances = [
            f"{step['balances'][key]} {account['currency_code']}"
            for key, account in EXPECTED["accounts"].items()
        ]
        counts = [str(step[one]) for one in ("entries", "imported", "skipped")]
        end = " | ".join([*counts, *balances])
        assert any(one.startswith(f"| {number} |") and one.endswith(f"| {end} |") for one in lines)
    for choice in EXPECTED["choices"]:
        if choice["always"]:
            text, category = " ".join(choice["text"].split()), choice["category"].replace(":", ": ")
            assert f"| {text} | {choice['payee']} | {category} | Always for this payee |" in lines
    assert any(f"**Ready: {EXPECTED['ready_in_december']}**" in one for one in lines)


def test_the_second_month_needs_only_the_transfers(sessions: Sessions) -> None:
    assert sessions.ready == [0, EXPECTED["ready_in_december"]]
