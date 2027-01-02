"""Starts the program, or opens the page of the one that is already running."""

import socket
import sys
import time
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path

import platformdirs
import uvicorn

from transaction_classification.adapters.brand_files import load_brand_finder
from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.private_folder import create_private_folder
from transaction_classification.adapters.profile_files import (
    ProfileFileError,
    load_history_layouts,
    load_import_profiles,
    load_target_profiles,
)
from transaction_classification.adapters.running_program import (
    RunningProgram,
    announced,
    find_running_program,
    only_one_program,
)
from transaction_classification.adapters.settings_file import SettingsFileError, open_settings
from transaction_classification.adapters.starter_file import load_starter_categories
from transaction_classification.api.access import Access, ask_for_start_address
from transaction_classification.api.app import create_app
from transaction_classification.application.categories import StarterCategory
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings
from transaction_classification.application.targets import TargetProfile
from transaction_classification.core.brands import BrandFinder

# Never make this a setting: no other computer may reach the program (Security, section 4).
ADDRESS = "127.0.0.1"
SECONDS_TO_FINISH_REQUESTS = 3
SECONDS_TO_FIND_PROGRAM = 15

# Works in a copy of the repository. M7 puts the built page into the installed program.
PAGE_FOLDER = Path(__file__).parents[3] / "frontend" / "dist"
# The same for the bank layouts and the starter categories.
PACKS_FOLDER = Path(__file__).parents[3] / "packs"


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


def run(page_folder: Path, own_folder: Path, open_browser: Callable[[str], bool]) -> int:
    """Start the program, or open the page of the running one. Return the exit code."""
    if not (page_folder / "index.html").is_file():
        return _cannot_start(
            "The page is not built yet. Run 'npm run build' in the frontend folder first."
        )
    try:
        profiles = load_import_profiles(PACKS_FOLDER)
        history_layouts = load_history_layouts(PACKS_FOLDER)
        starter = load_starter_categories(PACKS_FOLDER)
        targets = load_target_profiles(PACKS_FOLDER)
    except ProfileFileError as error:
        return _cannot_start(f"A file of the program cannot be used.\n{error}")
    try:
        create_private_folder(own_folder)
    except OSError:
        return _cannot_start(
            f"The program cannot create or protect its folder for your settings.\n{own_folder}"
        )
    give_up = time.monotonic() + SECONDS_TO_FIND_PROGRAM
    try:
        while True:
            with only_one_program(own_folder) as is_only_one:
                if is_only_one:
                    settings = open_settings(own_folder)
                    if settings.copy_before_upgrade:
                        _say(
                            "Your settings were upgraded for this version of the program. "
                            f"A copy from before is here:\n{settings.copy_before_upgrade}"
                        )
                    _load_brands()  # the page gets them with part 2 of M6-04
                    user_settings = settings.for_user(settings.local_user_id)
                    layouts = Layouts(user_settings, profiles, history_layouts)
                    session = Session(user_settings, CsvReader(), layouts, WRITERS)
                    return _serve(
                        page_folder,
                        own_folder,
                        user_settings,
                        session,
                        starter,
                        targets,
                        open_browser,
                    )
            program = find_running_program(own_folder)
            address = program and ask_for_start_address(ADDRESS, program.port, program.secret)
            if address:
                return _come_back(address, open_browser)
            # The other program is just starting or just stopping: look again.
            if time.monotonic() >= give_up:
                return _cannot_start(
                    "The program is already running, but it does not answer. "
                    "Close its window and start it again."
                )
            time.sleep(0.2)
    except SettingsFileError as error:
        return _cannot_start(str(error))
    except KeyboardInterrupt:
        return 0  # Uvicorn stops cleanly on Ctrl+C and then raises it again.


def _load_brands() -> BrandFinder | None:
    """Return the search for known brands, or None. The program is useful without it."""
    try:
        return load_brand_finder(PACKS_FOLDER)
    except ProfileFileError as error:
        _say(
            "The list of known brands cannot be used, so the program does not suggest any. "
            f"Everything else works.\n{error}"
        )
        return None


def _serve(
    page_folder: Path,
    own_folder: Path,
    settings: Settings,
    session: Session,
    starter: Sequence[StarterCategory],
    targets: Sequence[TargetProfile],
    open_browser: Callable[[str], bool],
) -> int:
    """Serve the page until the user stops the program."""
    with listen_on_free_port() as listener:
        port = listener.getsockname()[1]
        access = Access(ADDRESS, port)

        def stop() -> None:
            # Not a signal: those work differently on Windows. Open requests are finished first.
            server.should_exit = True

        config = uvicorn.Config(
            create_app(page_folder, access, settings, session, stop, starter, targets),
            access_log=False,  # it would contain the start key
            log_level="warning",
            timeout_graceful_shutdown=SECONDS_TO_FINISH_REQUESTS,
        )
        server = uvicorn.Server(config)
        with announced(own_folder, RunningProgram(port, access.restart_secret)):
            # The socket is listening already: an early request waits until the server runs.
            if not open_browser(access.new_start_address()):
                return _cannot_start("No browser could be opened.")
            # Without the start key the address is useless, and the key must not be shown.
            _say(
                "The program is open in your browser.\n"
                "Choose Quit there or press Ctrl+C here to stop it."
            )
            server.run(sockets=[listener])
    return 0


def _come_back(address: str, open_browser: Callable[[str], bool]) -> int:
    if not open_browser(address):
        return _cannot_start("No browser could be opened.")
    _say("The program was already running. Its page is open in your browser again.")
    return 0


def _say(text: str) -> None:
    print(text, flush=True)  # noqa: T201 - fixed texts and the place of the own folder


def _cannot_start(reason: str) -> int:
    print(reason, file=sys.stderr)  # noqa: T201 - fixed texts and the place of the own folder
    return 1


def main() -> int:
    """Run the program with the user's own browser and folder."""
    own_folder = platformdirs.user_data_path("TransactionClassification", appauthor=False)
    return run(PAGE_FOLDER, own_folder, webbrowser.open)
