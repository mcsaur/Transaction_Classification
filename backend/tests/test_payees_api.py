"""The payees through the API: API-02 and API-03. All names are invented."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings

PATH = "/api/v1/payees"
TEXT = {"match": "prefix", "text": "Example Pets", "institution": None}
NEW = {"name": "Example Pets", "kind": "merchant", "aliases": [TEXT]}


def revision(number: int) -> dict[str, str]:
    return {"If-Match": f'"{number}"'}


def test_the_page_manages_a_payee_and_its_texts(page: TestClient) -> None:
    added = page.post(PATH, json=NEW)
    payee = added.json()
    path = f"{PATH}/{payee['id']}"
    text = payee["aliases"][0]

    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    assert payee == {
        "id": payee["id"],
        "name": "Example Pets",
        "kind": "merchant",
        "merchant_type": None,
        "ask_each_time": False,
        "is_active": True,
        "aliases": [{**TEXT, "text": "example pets", "id": text["id"]}],
        "category_ids": [],
        "revision": 1,
    }

    changed = page.patch(path, json={"name": "Pet Shop", "kind": "other"}, headers=revision(1))
    more = page.post(
        f"{path}/aliases",
        json={"match": "exact", "text": "Pets", "institution": "Example Bank"},
        headers=revision(2),
    )
    longer = page.patch(
        f"{path}/aliases/{text['id']}", json={"text": "example pets shop"}, headers=revision(3)
    )
    less = page.delete(f"{path}/aliases/{text['id']}", headers=revision(4))

    assert (changed.status_code, changed.json()["name"]) == (200, "Pet Shop")
    assert (more.status_code, len(more.json()["aliases"])) == (201, 2)
    assert {"example pets shop", "pets"} == {one["text"] for one in longer.json()["aliases"]}
    assert (less.status_code, less.headers["etag"]) == (200, '"5"')
    assert [one["institution"] for one in less.json()["aliases"]] == ["example bank"]
    assert page.get(PATH).json() == [less.json()]

    gone = page.delete(path, headers=revision(5))

    assert (gone.status_code, gone.content) == (204, b"")
    assert page.get(PATH).json() == []


def test_the_page_chooses_and_removes_a_merchant_type(page: TestClient) -> None:
    """A change without it leaves it as it is, and null takes it away."""
    payee = page.post(PATH, json={**NEW, "merchant_type": "pet_store"}).json()
    path = f"{PATH}/{payee['id']}"
    changes: list[dict[str, object]] = [
        {"name": "Pet Shop"},
        {"merchant_type": "online_store"},
        {"merchant_type": None},
    ]

    answers = [
        page.patch(path, json=one, headers=revision(number))
        for number, one in enumerate(changes, start=1)
    ]

    assert payee["merchant_type"] == "pet_store"
    assert [one.json()["merchant_type"] for one in answers] == ["pet_store", "online_store", None]


WRONG = [
    *(({**NEW, "name": name}, "body.name") for name in ("", "  ", "a" * 81, "two\nlines", None)),
    *(({**NEW, "kind": kind}, "body.kind") for kind in ("bank", "", None)),
    *(({**NEW, "merchant_type": one}, "body.merchant_type") for one in ("gas", "", "Pet supplies")),
    ({**NEW, "ask_each_time": "yes"}, "body.ask_each_time"),
    ({**NEW, "is_active": False}, "body"),  # an unknown name is not repeated
    ({**NEW, "aliases": [{**TEXT, "text": " "}]}, "body.aliases.0.text"),
    ({**NEW, "aliases": [{**TEXT, "text": "a" * 201}]}, "body.aliases.0.text"),
    ({**NEW, "aliases": [{**TEXT, "match": "regex"}]}, "body.aliases.0.match"),
    *(
        ({**NEW, "aliases": [{**TEXT, "institution": bank}]}, "body.aliases.0.institution")
        for bank in ("", "   ", "a" * 81)
    ),
    # All banks must be chosen, not forgotten.
    (
        {**NEW, "aliases": [{"match": "exact", "text": "pets"}]},
        "body.aliases.0.institution",
    ),
    ({**NEW, "aliases": [TEXT] * 101}, "body.aliases"),
]


@pytest.mark.parametrize(("body", "field"), WRONG)
def test_wrong_values_are_refused(page: TestClient, body: dict[str, object], field: str) -> None:
    answer = page.post(PATH, json=body)

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert [error["field"] for error in answer.json()["errors"]] == [field]
    assert page.get(PATH).json() == []


@pytest.mark.parametrize("bank", ["", "   "])
def test_a_text_cannot_lose_its_bank_by_accident(page: TestClient, bank: str) -> None:
    text = {**TEXT, "institution": "Example Bank"}
    payee = page.post(PATH, json={**NEW, "aliases": [text]}).json()
    path = f"{PATH}/{payee['id']}/aliases"

    added = page.post(path, json={**TEXT, "institution": bank}, headers=revision(1))
    changed = page.patch(
        f"{path}/{payee['aliases'][0]['id']}", json={"institution": bank}, headers=revision(1)
    )

    for answer in (added, changed):
        assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
        assert [error["field"] for error in answer.json()["errors"]] == ["body.institution"]
    assert page.get(PATH).json() == [payee]


def test_the_reasons_can_be_told_apart(page: TestClient) -> None:
    pets = page.post(PATH, json=NEW).json()
    other = {"name": "Other", "kind": "other"}

    same_name = page.post(PATH, json={**other, "name": "EXAMPLE pets"})
    short = page.post(PATH, json={**other, "aliases": [{**TEXT, "text": " \u00c9 "}]})
    taken = page.post(PATH, json={**other, "aliases": [TEXT]})
    page.patch(f"{PATH}/{pets['id']}", json={"is_active": False}, headers=revision(1))
    off = page.post(PATH, json={**other, "aliases": [TEXT]})

    answers = [(one.status_code, one.json()["code"]) for one in (same_name, short, taken, off)]
    assert answers == [
        (409, "PAYEE_NAME_TAKEN"),
        (422, "TEXT_TOO_SHORT"),
        (409, "TEXT_TAKEN"),
        (409, "TEXT_TAKEN_BY_SWITCHED_OFF"),
    ]
    assert "switched off" in off.json()["detail"]
    assert "\u00e9" not in short.text.lower()
    assert short.json()["detail"] == (
        "The start of a name, or a text it contains, needs at least 2 characters."
    )


@pytest.mark.parametrize(
    ("method", "address"),
    [
        ("PATCH", ""),
        ("DELETE", ""),
        ("POST", "/aliases"),
        ("PATCH", "/aliases/unknown"),
        ("DELETE", "/aliases/unknown"),
    ],
)
def test_every_change_needs_a_revision(page: TestClient, method: str, address: str) -> None:
    path = f"{PATH}/{page.post(PATH, json=NEW).json()['id']}{address}"
    body = {"POST": TEXT, "PATCH": {}, "DELETE": None}[method]

    missing = page.request(method, path, json=body)
    old = page.request(method, path, json=body, headers=revision(7))
    unknown = page.request(method, path.replace(PATH, f"{PATH}/no"), json=body, headers=revision(1))

    assert (missing.status_code, missing.json()["code"]) == (428, "MISSING_REVISION")
    assert (old.status_code, old.json()["code"]) == (412, "OLD_REVISION")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")


def test_the_page_can_delete_the_copies_from_before_upgrades(
    page: TestClient, local_settings: UserSettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(local_settings, "_folder", tmp_path)
    (tmp_path / "settings-before-0004.db").touch()
    path = "/api/v1/settings-copies"

    assert page.get(path).json() == {"names": ["settings-before-0004.db"]}
    assert page.delete(path).json() == {"names": []}
    assert page.get(path).json() == {"names": []}
