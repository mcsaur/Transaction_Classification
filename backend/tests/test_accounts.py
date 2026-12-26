"""The accounts through the API: API-02 and API-03. All names and numbers are invented."""

import pytest
from fastapi.testclient import TestClient

from transaction_classification.application.settings import Currency

PATH = "/api/v1/accounts"
NEW = {
    "reference_key": "example-bank-checking",
    "name": "Checking",
    "institution": "Example Bank",
    "currency_code": "CAD",
    "changeover_date": "2026-12-01",
    "is_imported": True,
}


def test_the_page_adds_and_changes_an_account(page: TestClient) -> None:
    added = page.post(PATH, json=NEW)
    account = added.json()

    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    assert account == {**NEW, "id": account["id"], "is_active": True, "revision": 1}

    changed = page.patch(
        f"{PATH}/{account['id']}",
        json={"name": "Everyday", "changeover_date": None, "is_active": False},
        headers={"If-Match": '"1"'},
    )

    assert (changed.status_code, changed.headers["etag"]) == (200, '"2"')
    assert changed.json() == {
        **account,
        "name": "Everyday",
        "changeover_date": None,
        "is_active": False,
        "revision": 2,
    }
    assert page.get(PATH).json() == [changed.json()]


def test_only_the_important_values_are_needed(page: TestClient) -> None:
    body = {"reference_key": "cash", "name": "  Cash\u00a0", "currency_code": "EUR"}

    account = page.post(PATH, json=body).json()

    assert (account["name"], account["institution"]) == ("Cash", "")
    assert (account["changeover_date"], account["is_imported"]) == (None, True)


@pytest.mark.parametrize("currency", ["CAD", "USD", "EUR", "GBP"])
def test_these_currencies_can_be_chosen(page: TestClient, currency: str) -> None:
    assert page.post(PATH, json={**NEW, "currency_code": currency}).status_code == 201
    assert len(Currency) == 4


@pytest.mark.parametrize("key", ["abc", "visa-1234", "a1b2c3d4e5", "12-34", "1234-a-5678"])
def test_good_reference_keys_are_accepted(page: TestClient, key: str) -> None:
    assert page.post(PATH, json={**NEW, "reference_key": key}).status_code == 201


WRONG = [
    *(("reference_key", key) for key in ("ab", "Checking", "é-bank", "a b", "-ab", "ab-", "a--b")),
    *(
        ("reference_key", key)
        for key in ("abc\n", "a" * 61, "visa-12345", "4111-1111", "1-2-3-4-5")
    ),
    *(("reference_key", key) for key in ("", None, 12345)),
    *(("name", name) for name in ("", "   ", "a" * 81, "two\nlines", None)),
    *(("institution", text) for text in ("a" * 81, "tab\there", None)),
    *(("currency_code", code) for code in ("QQQ", "cad", "", None)),
    *(("changeover_date", day) for day in ("", "2026-02-30", "0026-12-01", "01.12.2026")),
    *(("changeover_date", day) for day in ("2026-12-01T00:00:00", 1764547200, "1999-12-31")),
    *(("is_imported", value) for value in ("yes", 1, None)),
]


@pytest.mark.parametrize(("field", "value"), WRONG)
def test_wrong_values_are_refused_and_not_repeated(
    page: TestClient, field: str, value: object
) -> None:
    answer = page.post(PATH, json={**NEW, field: value})

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert [error["field"] for error in answer.json()["errors"]] == [f"body.{field}"]
    if isinstance(value, str) and len(value) > 3:
        assert value not in answer.text
    assert page.get(PATH).json() == []


@pytest.mark.parametrize(
    "change",
    [
        {"reference_key": "another-key"},
        {"currency_code": "USD"},
        {"revision": 9},
        {"id": "another-id"},
        {"name": " "},
        {"name": None},
        {"is_active": 0},
        {"changeover_date": "0026-12-01"},
    ],
)
def test_what_cannot_be_changed_stays(page: TestClient, change: dict[str, object]) -> None:
    account = page.post(PATH, json=NEW).json()

    answer = page.patch(f"{PATH}/{account['id']}", json=change, headers={"If-Match": '"1"'})

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert page.get(PATH).json() == [account]


@pytest.mark.parametrize(
    ("same", "code"), [("name", "NAME_TAKEN"), ("reference_key", "REFERENCE_KEY_TAKEN")]
)
def test_an_account_exists_once(page: TestClient, same: str, code: str) -> None:
    page.post(PATH, json=NEW)
    other = {**NEW, "name": "Savings", "reference_key": "savings", same: NEW[same]}

    answer = page.post(PATH, json=other)

    assert (answer.status_code, answer.json()["code"]) == (409, code)
    assert len(page.get(PATH).json()) == 1


def test_an_account_cannot_take_the_name_of_another(page: TestClient) -> None:
    page.post(PATH, json=NEW)
    other = page.post(PATH, json={**NEW, "name": "Savings", "reference_key": "savings"}).json()

    answer = page.patch(
        f"{PATH}/{other['id']}", json={"name": NEW["name"]}, headers={"If-Match": '"1"'}
    )

    assert (answer.status_code, answer.json()["code"]) == (409, "NAME_TAKEN")


@pytest.mark.parametrize(
    ("headers", "status", "code"),
    [
        ({"If-Match": '"1"'}, 412, "OLD_REVISION"),
        ({"If-Match": "2"}, 412, "OLD_REVISION"),
        ({}, 428, "MISSING_REVISION"),
    ],
)
def test_a_change_needs_the_current_revision(
    page: TestClient, headers: dict[str, str], status: int, code: str
) -> None:
    path = f"{PATH}/{page.post(PATH, json=NEW).json()['id']}"
    now = page.patch(path, json={"name": "Everyday"}, headers={"If-Match": '"1"'}).json()

    answer = page.patch(path, json={"name": "Other"}, headers=headers)

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert page.get(PATH).json() == [now]


def test_an_unknown_account_is_not_found(page: TestClient) -> None:
    answer = page.patch(f"{PATH}/unknown", json={"name": "Other"}, headers={"If-Match": '"1"'})

    assert (answer.status_code, answer.json()["code"]) == (404, "NOT_FOUND")


# --- one changeover date for several accounts (Export Design, section 4)

DATE_PATH = f"{PATH}/changeover-date"


def three_accounts(page: TestClient) -> list[dict[str, object]]:
    """Add three accounts. The last one has been changed since, so its revision is 2."""
    names = ("Card", "Checking", "Savings")
    added = [
        page.post(PATH, json={**NEW, "name": name, "reference_key": name.lower()}).json()
        for name in names
    ]
    path = f"{PATH}/{added[2]['id']}"
    page.patch(path, json={"changeover_date": None}, headers={"If-Match": '"1"'})
    accounts: list[dict[str, object]] = page.get(PATH).json()
    return accounts


def test_several_accounts_get_the_same_changeover_date(page: TestClient) -> None:
    card, checking, savings = three_accounts(page)
    wanted = {
        "changeover_date": "2026-12-05",
        "revisions": {savings["id"]: savings["revision"], card["id"]: card["revision"]},
    }

    answer = page.post(DATE_PATH, json=wanted)

    new_card = {**card, "changeover_date": "2026-12-05", "revision": 2}
    new_savings = {**savings, "changeover_date": "2026-12-05", "revision": 3}
    assert (answer.status_code, answer.json()) == (200, [new_savings, new_card])
    assert page.get(PATH).json() == [new_card, checking, new_savings]


@pytest.mark.parametrize(
    ("is_known", "status", "code"), [(True, 412, "OLD_REVISION"), (False, 404, "NOT_FOUND")]
)
def test_all_accounts_get_the_date_or_none(
    page: TestClient, *, is_known: bool, status: int, code: str
) -> None:
    before = three_accounts(page)
    card, _, savings = before
    # The right one comes first, so it has been changed already when the wrong one fails.
    revisions = {card["id"]: card["revision"], savings["id"] if is_known else "unknown": 1}

    answer = page.post(DATE_PATH, json={"changeover_date": "2026-12-05", "revisions": revisions})

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert page.get(PATH).json() == before


@pytest.mark.parametrize(
    "change",
    [
        {"changeover_date": None},
        {"changeover_date": "0026-12-01"},
        {"changeover_date": "1999-12-31"},
        {"revisions": {}},
        {"revisions": {"id": 0}},
        {"revisions": {"id": "1"}},
        {"revisions": {"id": 2**53}},
        {"revisions": {"": 1}},
        {"revisions": {str(n): 1 for n in range(201)}},
        {"name": "Other"},
    ],
)
def test_a_wrong_date_for_several_accounts_is_refused(
    page: TestClient, change: dict[str, object]
) -> None:
    good = {"changeover_date": "2026-12-05", "revisions": {"id": 1}}

    answer = page.post(DATE_PATH, json={**good, **change})

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")


def test_accounts_cannot_be_deleted(page: TestClient) -> None:
    account = page.post(PATH, json=NEW).json()

    assert page.delete(f"{PATH}/{account['id']}").status_code == 405
    assert page.get(PATH).json() == [account]
