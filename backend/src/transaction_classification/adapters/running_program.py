"""Lets a second start find the program that is already running (System Architecture, section 7).

The running program holds a lock and keeps a small file with its port and a secret. Whoever can
read the file may open the page, so both are in a folder that only this user can read.
"""

import contextlib
import json
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

LOCK_NAME = "running.lock"
FILE_NAME = "running.json"


@dataclass(frozen=True)
class RunningProgram:
    """Where the running program listens, and the secret that it accepts."""

    port: int
    secret: str = field(repr=False)  # never in an error message


def create_private_folder(folder: Path) -> None:
    """Create the folder so that other users cannot read what is in it."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    # On Windows, Python gives exactly this mode a meaning: the folder does not take over the
    # permissions of its parent, which other users of the computer can have.
    folder.mkdir(mode=0o700, exist_ok=True)
    if sys.platform != "win32":
        folder.chmod(0o700)


@contextlib.contextmanager
def only_one_program(folder: Path) -> Iterator[bool]:
    """Yield whether this is the only program. The system ends the lock even after a crash."""
    with (folder / LOCK_NAME).open("ab") as lock:
        try:
            _lock(lock)
        except BlockingIOError, PermissionError:
            yield False
            return
        try:
            yield True
        finally:
            _unlock(lock)


@contextlib.contextmanager
def announced(folder: Path, program: RunningProgram) -> Iterator[None]:
    """Keep the file while the program runs. Only the program that holds the lock may do this."""
    file = folder / FILE_NAME
    file.touch(mode=0o600)
    file.write_text(json.dumps({"port": program.port, "secret": program.secret}), encoding="utf-8")
    try:
        yield
    finally:
        # Windows refuses while a second start reads the file. A file that stays is harmless: the
        # secret is worthless without its program, and the next start replaces it.
        with contextlib.suppress(PermissionError):
            file.unlink(missing_ok=True)


def find_running_program(folder: Path) -> RunningProgram | None:
    """Read the file. None if it is missing or only half written."""
    try:
        content = json.loads((folder / FILE_NAME).read_text(encoding="utf-8"))
        return RunningProgram(port=int(content["port"]), secret=str(content["secret"]))
    except OSError, ValueError, KeyError, TypeError:
        return None


if sys.platform == "win32":

    def _lock(file: IO[bytes]) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(file: IO[bytes]) -> None:
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

else:

    def _lock(file: IO[bytes]) -> None:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(file: IO[bytes]) -> None:
        fcntl.flock(file, fcntl.LOCK_UN)
