"""The preferences through the API: API-03."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.api.access import Access
from transaction_classification.api.app import create_app

PATH = "/api/v1/preferences"


@pytest.fixture
def page(tmp_path: Path, local_settings: UserSettings) -> TestClient:
    """A page that the program opened."""
    (tmp_path / "index.html").touch()
    access = Access("127.0.0.1", 50123)
    app = create_app(tmp_path, access, local_settings, lambda: None)
    headers = {"Origin": access.origin, "X-TC-Request": "1"}
    page = TestClient(app, base_url=access.origin, headers=headers)
    assert page.get(access.new_start_address()).status_code == 200
    return page


def test_the_page_reads_and_changes_the_preferences(page: TestClient) -> None:
    first = page.get(PATH)
    assert first.json() == {"theme": "harbor", "color_mode": "system", "revision": 1}

    changed = page.patch(PATH, json={"theme": "plum"}, headers={"If-Match": first.headers["etag"]})

    assert changed.status_code == 200
    assert changed.json() == {"theme": "plum", "color_mode": "system", "revision": 2}
    assert changed.headers["etag"] == '"2"'
    assert page.get(PATH).json() == changed.json()


@pytest.mark.parametrize(
    "revision", ['"1"', '"3"', '"0"', "2", "*", 'W/"2"', '"2", "3"', '"x"', '"' + "9" * 99 + '"']
)
def test_a_change_based_on_another_revision_is_refused(page: TestClient, revision: str) -> None:
    before = page.patch(PATH, json={"theme": "plum"}, headers={"If-Match": '"1"'}).json()

    answer = page.patch(PATH, json={"theme": "evergreen"}, headers={"If-Match": revision})

    assert (answer.status_code, answer.json()["code"]) == (412, "OLD_REVISION")
    assert page.get(PATH).json() == before


def test_a_change_without_a_revision_is_refused(page: TestClient) -> None:
    answer = page.patch(PATH, json={"theme": "plum"})

    assert (answer.status_code, answer.json()["code"]) == (428, "MISSING_REVISION")
    assert page.get(PATH).json()["revision"] == 1


@pytest.mark.parametrize(
    "body", [{"theme": "pink"}, {"theme": None}, {"color_mode": 1}, {"revision": 5}, []]
)
def test_wrong_values_are_refused(page: TestClient, body: object) -> None:
    answer = page.patch(PATH, json=body, headers={"If-Match": '"1"'})

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert "pink" not in answer.text
    assert page.get(PATH).json()["revision"] == 1
