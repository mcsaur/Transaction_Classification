"""The preferences through the API: API-03."""

import pytest
from fastapi.testclient import TestClient

PATH = "/api/v1/preferences"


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
