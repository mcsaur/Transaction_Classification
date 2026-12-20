"""The page arrives in the saved colors: UI-04."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import FILE_NAME, open_settings
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app
from transaction_classification.application.settings import ColorMode, Theme

from .conftest import new_session

# The real page, because the program changes two of its values.
REAL_PAGE = Path(__file__).parents[2] / "frontend" / "index.html"


def first_element(folder: Path, path: str = "/") -> str:
    """Start the program with the settings in this folder and return the first element."""
    opened = open_settings(folder)
    access = Access("127.0.0.1", 50123)
    settings = opened.for_user(opened.local_user_id)
    page_folder = folder / "page"
    page_folder.mkdir(exist_ok=True)
    (page_folder / "index.html").write_bytes(REAL_PAGE.read_bytes())
    client = TestClient(
        create_app(page_folder, access, settings, new_session(settings), lambda: None),
        base_url=access.origin,
    )
    client.get(access.new_start_address())
    answer = client.get(path)
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "text/html; charset=utf-8"
    return next(line for line in answer.text.splitlines() if line.startswith("<html"))


def test_without_a_choice_the_page_is_unchanged(tmp_path: Path) -> None:
    assert first_element(tmp_path) == '<html lang="en" data-theme="harbor" data-mode="system">'


@pytest.mark.parametrize("path", ["/", "/index.html"])
def test_the_chosen_colors_survive_a_restart(tmp_path: Path, path: str) -> None:
    opened = open_settings(tmp_path)
    opened.for_user(opened.local_user_id).change_preferences(
        1, theme=Theme.PLUM, color_mode=ColorMode.DARK
    )

    assert first_element(tmp_path, path) == '<html lang="en" data-theme="plum" data-mode="dark">'


def test_an_unknown_saved_theme_becomes_harbor(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    opened.for_user(opened.local_user_id).change_preferences(1, theme=Theme.PLUM)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("UPDATE app_settings SET value = '\"><script>'")

    assert 'data-theme="harbor"' in first_element(tmp_path)
