"""Shared by several test files."""

from functools import cache
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.brand_files import load_brand_finder
from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.profile_files import (
    load_history_layouts,
    load_import_profiles,
    load_target_profiles,
)
from transaction_classification.adapters.settings_file import UserSettings, open_settings
from transaction_classification.adapters.starter_file import load_starter_categories
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.session import Session
from transaction_classification.core.brands import BrandFinder
from transaction_classification.main import PACKS_FOLDER


@cache
def shipped_brands() -> BrandFinder:
    """Return the brands of the program, which never change. Loading them takes a moment."""
    return load_brand_finder(PACKS_FOLDER)


def new_session(settings: UserSettings) -> Session:
    """Return a session without files, as the program creates it."""
    shipped, for_history = load_import_profiles(PACKS_FOLDER), load_history_layouts(PACKS_FOLDER)
    layouts = Layouts(settings, shipped, for_history)
    return Session(settings, CsvReader(), layouts, WRITERS, shipped_brands())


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
        load_target_profiles(PACKS_FOLDER),
    )
    headers = {"Origin": access.origin, "X-TC-Request": "1"}
    page = TestClient(app, base_url=access.origin, headers=headers)
    assert page.get(access.new_start_address()).status_code == 200
    return page


@pytest.fixture
def accounts(page: TestClient) -> dict[str, str]:
    """Return three accounts, one in US dollars, and a card without bank files."""
    return {
        name: add_account(page, name, currency, is_imported=name != "card")
        for name, currency in (
            ("chequing", "CAD"),
            ("savings", "CAD"),
            ("dollars", "USD"),
            ("card", "CAD"),
        )
    }


@pytest.fixture
def own(page: TestClient) -> str:
    """Return the category Transfer:Own Accounts of the starter list, renamed."""
    assert page.post("/api/v1/starter-categories").is_success
    (category,) = [
        one for one in page.get("/api/v1/categories").json() if one["name"] == "Own Accounts"
    ]
    path = f"/api/v1/categories/{category['id']}"
    match = {"If-Match": f'"{category["revision"]}"'}
    assert page.patch(path, json={"name": "Between us"}, headers=match).is_success
    return cast("str", category["id"])


def add_account(
    page: TestClient, name: str, currency: str = "CAD", *, is_imported: bool = True
) -> str:
    body = {
        "reference_key": f"example-{name}",
        "name": name,
        "institution": "Example Bank",
        "currency_code": currency,
        "is_imported": is_imported,
    }
    return cast("str", page.post("/api/v1/accounts", json=body).json()["id"])
