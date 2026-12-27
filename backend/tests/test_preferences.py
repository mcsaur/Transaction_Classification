"""The preferences through the API: API-03."""

from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import open_settings

from .test_targets import SECOND

PATH = "/api/v1/preferences"


def test_the_page_reads_and_changes_the_preferences(page: TestClient) -> None:
    first = page.get(PATH)
    assert first.json() == {
        "theme": "harbor",
        "color_mode": "system",
        "preferred_target": None,
        "revision": 1,
    }

    changed = page.patch(PATH, json={"theme": "plum"}, headers={"If-Match": first.headers["etag"]})

    assert changed.status_code == 200
    assert changed.json() == {**first.json(), "theme": "plum", "revision": 2}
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


# --- The budget program that an export starts with (M5-05)

TARGETS = "/api/v1/target-profiles"
OWN = {**SECOND, "tested_versions": []}


def prefer(page: TestClient, key: str | None) -> httpx2.Response:
    revision = page.get(PATH).headers["etag"]
    return page.patch(PATH, json={"preferred_target": key}, headers={"If-Match": revision})


def test_the_preferred_target_is_saved_and_taken_back(page: TestClient) -> None:
    saved = prefer(page, "mmex-qif")
    assert (saved.status_code, saved.json()["preferred_target"]) == (200, "mmex-qif")

    # Another change leaves it as it is.
    page.patch(PATH, json={"theme": "plum"}, headers={"If-Match": saved.headers["etag"]})
    assert page.get(PATH).json()["preferred_target"] == "mmex-qif"

    assert prefer(page, None).json() == {
        "theme": "plum",
        "color_mode": "system",
        "preferred_target": None,
        "revision": 4,
    }
    assert page.get(PATH).json()["preferred_target"] is None


@pytest.mark.parametrize("key", ["unknown", "MMEX-QIF", "a\nb"])
def test_an_unknown_target_cannot_be_preferred(page: TestClient, key: str) -> None:
    before = prefer(page, "mmex-qif").json()

    answer = prefer(page, key)

    assert (answer.status_code, answer.json()["code"]) == (404, "NOT_FOUND")
    assert page.get(PATH).json() == before


def test_an_own_target_is_preferred_until_the_user_takes_it_back(page: TestClient) -> None:
    page.post(TARGETS, json={"definition": OWN})
    own = f"{TARGETS}/{OWN['key']}"
    assert prefer(page, OWN["key"]).status_code == 200

    page.patch(own, json={"is_active": False}, headers={"If-Match": '"1"'})

    # The page then asks again. Nothing else is chosen instead, and the choice is not lost.
    assert page.get(PATH).json()["preferred_target"] == OWN["key"]
    # While it is off, it cannot be preferred anew.
    assert prefer(page, OWN["key"]).json()["code"] == "NOT_FOUND"


def test_the_preferred_target_survives_a_restart(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    opened.for_user(opened.local_user_id).change_preferences(1, preferred_target="mmex-qif")

    again = open_settings(tmp_path)

    assert again.for_user(again.local_user_id).preferences().preferred_target == "mmex-qif"
