"""Starts the program: a free port on this computer, the browser, and a clean stop."""

import socket
import sys
import webbrowser
from collections.abc import Callable
from pathlib import Path

import uvicorn

from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app

# Never make this a setting: no other computer may reach the program (Security, section 4).
ADDRESS = "127.0.0.1"
SECONDS_TO_FINISH_REQUESTS = 3

# Works in a copy of the repository. M7 puts the built page into the installed program.
PAGE_FOLDER = Path(__file__).parents[3] / "frontend" / "dist"


def listen_on_free_port() -> socket.socket:
    """Return a socket that already accepts connections, so nothing else can take its port."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind((ADDRESS, 0))  # 0: the operating system chooses a free port
        listener.listen()
    except OSError:
        listener.close()
        raise
    return listener


def run(page_folder: Path, open_browser: Callable[[str], bool]) -> int:
    """Serve the page until the user stops the program. Return the exit code."""
    if not (page_folder / "index.html").is_file():
        return _cannot_start(
            "The page is not built yet. Run 'npm run build' in the frontend folder first."
        )
    try:
        with listen_on_free_port() as listener:
            access = Access(ADDRESS, listener.getsockname()[1])

            def stop() -> None:
                # Not a signal: those work differently on Windows. Open requests are finished first.
                server.should_exit = True

            config = uvicorn.Config(
                create_app(page_folder, access, stop),
                access_log=False,  # it would contain the start key
                log_level="warning",
                timeout_graceful_shutdown=SECONDS_TO_FINISH_REQUESTS,
            )
            server = uvicorn.Server(config)
            # The socket is listening already: an early request waits until the server runs.
            if not open_browser(access.new_start_address()):
                return _cannot_start("No browser could be opened.")
            # Without the start key the address is useless, and the key must not be shown.
            print(  # noqa: T201 - no private data
                "The program is open in your browser.\n"
                "Choose Quit there or press Ctrl+C here to stop it.",
                flush=True,
            )
            server.run(sockets=[listener])
    except KeyboardInterrupt:
        pass  # Uvicorn stops cleanly on Ctrl+C and then raises it again.
    return 0


def _cannot_start(reason: str) -> int:
    print(reason, file=sys.stderr)  # noqa: T201 - no private data
    return 1


def main() -> int:
    """Run the program with the user's own browser."""
    return run(PAGE_FOLDER, webbrowser.open)
