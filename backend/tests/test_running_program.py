"""Coming back to a running program: the private folder, the lock and the file (SEC-14)."""

import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from transaction_classification.adapters.private_folder import create_private_folder
from transaction_classification.adapters.running_program import (
    FILE_NAME,
    LOCK_NAME,
    RunningProgram,
    announced,
    find_running_program,
    only_one_program,
)

PROGRAM = RunningProgram(port=50123, secret="invented-secret")  # noqa: S106 - invented


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    create_private_folder(tmp_path / "own")
    return tmp_path / "own"


def test_the_file_exists_only_while_the_program_runs(folder: Path) -> None:
    assert find_running_program(folder) is None
    with announced(folder, PROGRAM):
        assert find_running_program(folder) == PROGRAM
    assert not (folder / FILE_NAME).exists()


def test_the_file_is_deleted_after_an_error(folder: Path) -> None:
    with pytest.raises(KeyboardInterrupt), announced(folder, PROGRAM):
        raise KeyboardInterrupt
    assert not (folder / FILE_NAME).exists()


def test_the_next_start_replaces_a_file_left_by_a_crash(folder: Path) -> None:
    (folder / FILE_NAME).write_text('{"port": 1, "secret": "old", "more": "x"}', encoding="utf-8")

    with announced(folder, PROGRAM):
        assert find_running_program(folder) == PROGRAM


@pytest.mark.parametrize(
    "text", ["", "{", "[]", "null", '{"port": 1}', '{"port": "x", "secret": ""}']
)
def test_a_broken_file_counts_as_missing(folder: Path, text: str) -> None:
    (folder / FILE_NAME).write_text(text, encoding="utf-8")

    assert find_running_program(folder) is None


def test_the_secret_is_not_shown_in_messages() -> None:
    assert PROGRAM.secret not in repr(PROGRAM)


def test_only_one_program_gets_the_lock(folder: Path) -> None:
    with only_one_program(folder) as first, only_one_program(folder) as second:
        assert (first, second) == (True, False)
    with only_one_program(folder) as later:
        assert later


def test_the_lock_ends_when_the_program_is_killed(folder: Path) -> None:
    code = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from transaction_classification.adapters.running_program import only_one_program\n"
        "with only_one_program(Path(sys.argv[1])) as first:\n"
        "    print(first, flush=True)\n"
        "    time.sleep(60)\n"
    )
    command = [sys.executable, "-c", code, str(folder)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as other:  # noqa: S603
        assert other.stdout is not None
        assert other.stdout.readline().strip() == "True"
        with only_one_program(folder) as while_running:
            assert not while_running
        # On Windows, Python of a virtual environment starts a child, which holds the lock.
        kill_with_children(other)
    with only_one_program(folder) as after_the_kill:
        assert after_the_kill


def kill_with_children(process: subprocess.Popen[str] | subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        taskkill = shutil.which("taskkill")
        assert taskkill is not None
        # It stops the child first. The parent can then end by itself, before its turn comes, and
        # taskkill reports an error although nothing is left. So the result does not count.
        subprocess.run(  # noqa: S603
            [taskkill, "/PID", str(process.pid), "/T", "/F"], check=False, capture_output=True
        )
    else:
        process.kill()
    # The parent waits for its child, so this fails if one of them still runs.
    process.wait(timeout=20)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other permissions, see below")
def test_other_users_cannot_read_the_folder(tmp_path: Path) -> None:
    folder = tmp_path / "own"
    folder.mkdir(mode=0o755)  # for example made by hand

    create_private_folder(folder)

    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    with announced(folder, PROGRAM):
        assert stat.S_IMODE((folder / FILE_NAME).stat().st_mode) == 0o600


@pytest.mark.skipif(sys.platform != "win32", reason="Only Windows has these permissions")
@pytest.mark.parametrize("exists_already", [False, True])
def test_other_users_cannot_read_the_folder_on_windows(
    tmp_path: Path, exists_already: bool
) -> None:
    everyone = "*S-1-1-0"  # the same in every language
    icacls = shutil.which("icacls")
    assert icacls is not None
    subprocess.run(  # noqa: S603
        [icacls, str(tmp_path), "/grant", f"{everyone}:(OI)(CI)(RX)"],
        check=True,
        capture_output=True,
    )

    def everyone_can_read(file: Path) -> bool:
        found = subprocess.run(  # noqa: S603
            [icacls, str(file), "/findsid", everyone], check=True, capture_output=True, text=True
        )
        return file.name in found.stdout

    ordinary = tmp_path / "ordinary.txt"
    ordinary.touch()
    folder = tmp_path / "own"
    if exists_already:  # for example made by hand, with a file in it
        folder.mkdir()
        (folder / FILE_NAME).touch()
        assert everyone_can_read(folder / FILE_NAME)
        subprocess.run(  # noqa: S603
            [icacls, str(folder), "/grant", f"{everyone}:(OI)(CI)(F)"],
            check=True,
            capture_output=True,
        )
    create_private_folder(folder)
    with only_one_program(folder), announced(folder, PROGRAM):
        assert everyone_can_read(ordinary)  # shows that this check notices it
        assert not everyone_can_read(folder)
        assert not everyone_can_read(folder / FILE_NAME)
        assert not everyone_can_read(folder / LOCK_NAME)
        assert find_running_program(folder) == PROGRAM  # this user still can
