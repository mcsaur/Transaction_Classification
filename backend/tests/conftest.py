"""Shared by several test files."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.profile_files import (
    load_history_layouts,
    load_import_profiles,
)
from transaction_classification.adapters.settings_file import UserSettings, open_settings
from transaction_classification.adapters.starter_file import load_starter_categories
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.session import Session
from transaction_classification.main import PACKS_FOLDER


def new_session(settings: UserSettings) -> Session:
    """Return a session without files, as the program creates it."""
    shipped, for_history = load_import_profiles(PACKS_FOLDER), load_history_layouts(PACKS_FOLDER)
    return Session(settings, CsvReader(), Layouts(settings, shipped, for_history))


@pytest.fixture
def local_settings(tmp_path_factory: pytest.TempPathFactory) -> UserSettings:
    """New settings of the local user, in a folder that no other part of the test uses."""
    folder: Path = tmp_path_factory.mktemp("settings")
    opened = open_settings(folder)
    return opened.for_user(opened.local_user_id)


@pytest.fixture
def session(local_settings: UserSettings) -> Session:
    """The session behind the page."""
    return new_session(local_settings)


@pytest.fixture
def page(tmp_path: Path, local_settings: UserSettings, session: Session) -> TestClient:
    """A page that the program opened."""
    (tmp_path / "index.html").touch()
    access = Access("127.0.0.1", 50123)
    app = create_app(
        tmp_path,
        access,
        local_settings,
        session,
        lambda: None,
        load_starter_categories(PACKS_FOLDER),
    )
    headers = {"Origin": access.origin, "X-TC-Request": "1"}
    page = TestClient(app, base_url=access.origin, headers=headers)
    assert page.get(access.new_start_address()).status_code == 200
    return page
