"""The user's own layouts for the exports of budget programs (M4-04, part 7). All invented."""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from transaction_classification.application.reading import MAX_ROWS

from .test_history import HISTORY, WIDE, open_history
from .test_layouts import CARD
from .test_layouts import PATH as BANK_LAYOUTS
from .test_session_api import FILES, PATH, at, new_account, open_file

LAYOUTS = "/api/v1/history-layouts"
PREVIEW = f"{HISTORY}/preview"
HEADER = ",".join(WIDE["header"])
EXPORT = "\n".join(
    [
        HEADER,
        "Checking,2026-10-03,Corner Shop,Home,Food,12.50,0.00",
        "Checking,2026-10-04,Savings,,,100.00,0.00",
        "Savings,2026-10-04,Checking,,,0.00,100.00",
        "Checking,2026-10-05,Example Work,,Pay,0.00,900.00",
        "Checking,2026-10-06,Corner Shop,Home,Food,$3.00,0.00",
    ]
).encode()


def save(page: TestClient, **changes: object) -> httpx2.Response:
    return page.post(LAYOUTS, json={"definition": {**WIDE, **changes}})


def tried(page: TestClient, columns: dict[str, Any] | None, **others: object) -> dict[str, Any]:
    answer = page.post(PREVIEW, json={"columns": columns, **others})
    assert answer.status_code == 200
    found: dict[str, Any] = answer.json()
    return found


# --- Saving them


def test_a_layout_is_saved_changed_and_switched_off(page: TestClient) -> None:
    (shipped,) = page.get(LAYOUTS).json()
    assert (shipped["key"], shipped["is_builtin"], shipped["revision"]) == (
        "mmex-csv-export",
        True,
        None,
    )

    added = save(page)
    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    path = f"{LAYOUTS}/wide-export"
    renamed = page.patch(path, json={"definition": {**WIDE, "name": "Wider"}}, headers=at(1))
    off = page.patch(path, json={"is_active": False}, headers=at(2))

    assert (renamed.json()["name"], renamed.json()["version"]) == ("Wider", 2)
    assert off.headers["etag"] == '"3"'
    assert off.json() == {
        "key": "wide-export",
        "name": "Wider",
        "version": 2,
        "is_builtin": False,
        "is_active": False,
        "revision": 3,
        "definition": renamed.json()["definition"],
    }
    assert page.get(LAYOUTS).json() == [shipped, off.json()]


def test_the_two_kinds_are_kept_apart(page: TestClient) -> None:
    save(page)
    page.post(BANK_LAYOUTS, json={"definition": CARD})

    assert "wide-export" not in {one["key"] for one in page.get(BANK_LAYOUTS).json()}
    assert "example-card" not in {one["key"] for one in page.get(LAYOUTS).json()}
    off = {"is_active": False}
    for path in (f"{BANK_LAYOUTS}/wide-export", f"{LAYOUTS}/example-card"):
        assert page.patch(path, json=off, headers=at(1)).status_code == 404
    # A bank file is never read with one, and an export never with a bank layout.
    assert open_file(page, EXPORT.decode()).json()["files"][0]["profile_key"] is None
    export = open_history(page, b"Tag;Text;Betrag;\n01.02.2026;CAFE;12,50;\n")
    assert (export.json()["layout_key"], export.json()["layout_choices"]) == (None, [])


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"key": "example-card"}, "LAYOUT_KEY_TAKEN"),
        ({"key": "usaa-bank-csv"}, "LAYOUT_KEY_TAKEN"),
        ({"key": "mmex-csv-export"}, "LAYOUT_KEY_TAKEN"),
        ({"name": "example CARD"}, "LAYOUT_NAME_TAKEN"),
        ({"name": "USAA"}, "LAYOUT_NAME_TAKEN"),
        ({"name": "money manager ex"}, "LAYOUT_NAME_TAKEN"),
    ],
)
def test_a_key_or_name_is_used_once_for_both_kinds(
    page: TestClient, changes: dict[str, str], code: str
) -> None:
    page.post(BANK_LAYOUTS, json={"definition": CARD})

    answer = save(page, **changes)

    assert (answer.status_code, answer.json()["code"]) == (409, code)
    assert len(page.get(LAYOUTS).json()) == 1


def test_a_bank_layout_cannot_take_a_name_from_the_other_kind(page: TestClient) -> None:
    save(page)

    for changes, code in (
        ({"key": "wide-export"}, "LAYOUT_KEY_TAKEN"),
        ({"name": "wide budget"}, "LAYOUT_NAME_TAKEN"),
    ):
        answer = page.post(BANK_LAYOUTS, json={"definition": {**CARD, **changes}})
        assert (answer.status_code, answer.json()["code"]) == (409, code)


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"definition": WIDE}, 409, "BUILT_IN_LAYOUT"),
        ({"is_active": False}, 409, "BUILT_IN_LAYOUT"),
        ({}, 422, "INVALID_INPUT"),
        ({"definition": CARD}, 422, "INVALID_INPUT"),
    ],
)
def test_wrong_changes_are_refused(
    page: TestClient, body: dict[str, Any], status: int, code: str
) -> None:
    answer = page.patch(f"{LAYOUTS}/mmex-csv-export", json=body, headers=at(1))

    assert (answer.status_code, answer.json()["code"]) == (status, code)


# --- An export that no layout fits, or several


def test_an_unknown_export_stays_open_until_it_has_a_layout(page: TestClient) -> None:
    checking = new_account(page, name="Checking")

    opened = open_history(page, EXPORT)
    assert (opened.status_code, opened.headers["etag"]) == (201, '"2"')
    assert opened.json() == {
        "revision": 2,
        "name": "Budget 2026.csv",
        "layout_key": None,
        "layout_name": None,
        "layout_choices": [],
        "entries": 0,
        "transfers": 0,
        "splits": 0,
        "first_date": None,
        "last_date": None,
        "invalid": [],
        "accounts": [],
        "matches": [],
        "files_not_counted": 0,
        "category_names": 0,
        "category_names_decided": 0,
    }
    assert page.get(PATH).json()["history_name"] == "Budget 2026.csv"
    assert open_history(page, EXPORT).json()["code"] == "HISTORY_ALREADY_OPEN"

    save(page)
    # A layout is not used by itself for a file that is open already.
    assert page.get(HISTORY).json()["layout_key"] is None
    chosen = page.patch(HISTORY, json={"layout_key": "wide-export"}, headers=at(2))
    assert (chosen.status_code, chosen.headers["etag"]) == (200, '"3"')
    found = chosen.json()
    assert (found["layout_key"], found["layout_name"]) == ("wide-export", "Wide Budget")
    assert (found["entries"], found["transfers"], found["category_names"]) == (3, 1, 2)
    assert found["accounts"][0] == {"name": "Checking", "account_id": checking, "rows": 4}
    assert page.get(HISTORY).json() == found

    # The next export is recognized.
    page.delete(HISTORY, headers=at(3))
    assert open_history(page, EXPORT).json()["layout_key"] == "wide-export"


def test_without_a_layout_there_is_nothing_to_learn_from(page: TestClient) -> None:
    open_history(page, EXPORT)

    answers = [
        page.get(f"{HISTORY}/category-map"),
        page.put(f"{HISTORY}/category-map", json={"choices": []}, headers=at(2)),
        page.get(f"{HISTORY}/proposals"),
        page.get(f"{HISTORY}/replay"),
        page.post(
            f"{HISTORY}/approval",
            json={"payees": [{"name": "Corner Shop", "kind": "merchant"}]},
            headers=at(2),
        ),
    ]

    assert [(one.status_code, one.json()["code"]) for one in answers] == [
        (409, "HISTORY_WITHOUT_LAYOUT")
    ] * 5


def test_the_user_chooses_if_several_layouts_fit(page: TestClient) -> None:
    save(page)
    save(page, key="twin", name="Twin")
    save(page, key="off", name="Off")
    page.patch(f"{LAYOUTS}/off", json={"is_active": False}, headers=at(1))

    opened = open_history(page, EXPORT).json()
    assert opened["layout_key"] is None
    assert opened["layout_choices"] == [
        {"key": "twin", "name": "Twin"},
        {"key": "wide-export", "name": "Wide Budget"},
    ]

    chosen = page.patch(HISTORY, json={"layout_key": "twin"}, headers=at(2)).json()
    assert (chosen["layout_key"], chosen["layout_choices"]) == ("twin", [])


@pytest.mark.parametrize(
    ("key", "revision", "status", "code"),
    [
        ("mmex-csv-export", 2, 409, "LAYOUT_DOES_NOT_FIT"),
        ("example-card", 2, 409, "LAYOUT_DOES_NOT_FIT"),
        ("off", 2, 409, "LAYOUT_DOES_NOT_FIT"),
        ("unknown", 2, 409, "LAYOUT_DOES_NOT_FIT"),
        ("wide-export", 1, 412, "OLD_REVISION"),
        ("", 2, 422, "INVALID_INPUT"),
    ],
)
def test_a_layout_that_cannot_be_used_is_refused(
    page: TestClient, key: str, revision: int, status: int, code: str
) -> None:
    before = open_history(page, EXPORT).json()
    save(page)
    save(page, key="off", name="Off")
    page.patch(f"{LAYOUTS}/off", json={"is_active": False}, headers=at(1))
    # It has the same header, but it is for bank files.
    columns = {
        "transaction_date": {"name": "Date", "format": "YYYY-MM-DD"},
        "original_description": {"name": "Payee"},
        "money_out": {"name": "Out"},
        "money_in": {"name": "In"},
    }
    bank = {**CARD, "delimiter": ",", "decimal_character": ".", "header": WIDE["header"]}
    added = page.post(BANK_LAYOUTS, json={"definition": {**bank, "columns": columns}})
    assert added.status_code == 201

    answer = page.patch(HISTORY, json={"layout_key": key}, headers=at(revision))

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert page.get(HISTORY).json() == before


def test_a_layout_is_chosen_only_once_and_only_for_an_open_export(page: TestClient) -> None:
    save(page)
    choice = {"layout_key": "wide-export"}
    assert page.patch(HISTORY, json=choice, headers=at(1)).status_code == 404
    assert page.post(PREVIEW, json={}).status_code == 404

    open_history(page, EXPORT)
    again = page.patch(HISTORY, json=choice, headers=at(2))
    assert (again.status_code, again.json()["code"]) == (409, "LAYOUT_ALREADY_CHOSEN")
    assert page.post(PREVIEW, json={}).json()["code"] == "LAYOUT_ALREADY_CHOSEN"
    assert page.patch(HISTORY, json=choice).status_code == 428


def test_every_line_counts_towards_the_limit_without_a_layout(page: TestClient) -> None:
    bank = "Date,Transaction Details,Funds Out,Funds In\n" + "10/05/2026,A,1.00,\n" * (MAX_ROWS - 4)
    open_file(page, bank)

    assert open_history(page, EXPORT).json()["code"] == "TOO_MANY_ROWS"
    (file,) = page.get(PATH).json()["files"]
    page.delete(f"{FILES}/{file['id']}", headers=at(2))
    open_history(page, EXPORT)
    assert open_file(page, bank).json()["code"] == "TOO_MANY_ROWS"
    assert open_file(page, bank.removesuffix("10/05/2026,A,1.00,\n")).status_code == 201


def test_quitting_and_finishing_know_an_export_without_a_layout(page: TestClient) -> None:
    open_history(page, EXPORT)

    assert page.post("/api/v1/quit").json()["code"] == "FILES_ARE_OPEN"
    assert page.delete(PATH, headers=at(2)).json()["history_name"] is None
    assert page.get(HISTORY).status_code == 404


# --- Trying a layout


def test_a_first_look_suggests_the_columns(page: TestClient) -> None:
    header = '"Account","Flag","Date","Payee","Category Group","Category","Outflow","Inflow"'
    open_history(page, f"{header}\nOne,,10/03/2026,Shop,Home,Food,1.00,0.00\n".encode())

    found = tried(page, None)

    assert found["suggested"] == {
        "transaction_date": "Date",
        "account": "Account",
        "payee": "Payee",
        "main_category": "Category Group",
        "category": "Category",
        "money_out": "Outflow",
        "money_in": "Inflow",
    }
    assert found["date_formats"] == ["MM/DD/YYYY", "DD/MM/YYYY"]
    assert found["values"] == {"category": ["Home:Food"]}
    assert (found["rows"], found["reading"], found["layout_problems"]) == (1, None, [])
    assert found["first_rows"][0]["values"][3] == "Shop"


def test_a_complete_draft_shows_what_it_reads(page: TestClient) -> None:
    checking = new_account(page, name="Checking")
    before = open_history(page, EXPORT).json()

    found = tried(page, WIDE["columns"])

    reading = found["reading"]
    assert (reading["entries"], reading["transfers"], reading["splits"]) == (3, 1, 0)
    assert reading["first_entries"][0] == {
        "line": 2,
        "date": "2026-10-03",
        "amount": "-12.50",
        "kind": "ordinary",
        "payee": "Corner Shop",
        "category": "Home:Food",
        "account_id": checking,
        "currency_code": "CAD",
    }
    assert [one["kind"] for one in reading["first_entries"]] == ["ordinary", "transfer", "ordinary"]
    assert reading["invalid"] == [{"line": 6, "problem": "not_an_amount", "column": "Out"}]
    assert reading["accounts"] == [
        {"name": "Checking", "account_id": checking, "rows": 4},
        {"name": "Savings", "account_id": None, "rows": 1},
    ]
    assert reading["totals"] == [
        {
            "account_id": checking,
            "totals": {
                "currency_code": "CAD",
                "transactions": 3,
                "money_in": "900.00",
                "money_out": "-112.50",
            },
        }
    ]
    # Nothing was saved or changed.
    assert page.get(HISTORY).json() == before
    assert len(page.get(LAYOUTS).json()) == 1


def test_totals_are_never_across_accounts(page: TestClient) -> None:
    first = new_account(page, name="Checking")
    second = new_account(page, name="Savings", reference_key="example-savings", currency_code="USD")
    open_history(page, EXPORT)

    totals = tried(page, WIDE["columns"])["reading"]["totals"]

    assert {
        one["account_id"]: (one["totals"]["currency_code"], one["totals"]["money_in"])
        for one in totals
    } == {first: ("CAD", "900.00"), second: ("USD", "100.00")}


def test_only_the_first_entries_are_shown(page: TestClient) -> None:
    new_account(page, name="One")
    row = "One,2026-10-03,Shop,Home,Food,1.00,\n"
    open_history(page, f"{HEADER}\n{row * 21}".encode())

    reading = tried(page, WIDE["columns"])["reading"]

    assert (reading["entries"], len(reading["first_entries"])) == (21, 20)


def test_words_to_choose_from_never_contain_payees(page: TestClient) -> None:
    rows = ["One,2026-10-03,Alex Example,Buy, Food ,1.00,", "One,2026-10-04,Shop,Move,,1.00,"]
    long = f"One,2026-10-04,Shop,Move,{'x' * 41},1.00,"
    open_history(page, "\n".join([HEADER, *rows, long]).encode())
    columns = {"payee": {"name": "Payee"}, "category": {"name": "Category"}}

    # Only the columns of the draft count, not the suggested ones.
    assert tried(page, columns)["values"] == {"category": ["Food"]}
    with_type = {**columns, "entry_type": {"name": "Group"}}
    assert tried(page, with_type)["values"] == {"entry_type": ["Buy", "Move"], "category": ["Food"]}
    joined = {**columns, "main_category": {"name": "Group"}}
    assert tried(page, joined)["values"] == {"category": ["Buy:Food", "Move"]}


def test_a_role_that_the_user_took_away_is_not_suggested_again(page: TestClient) -> None:
    open_history(page, b"Date,Payee,Category Group,Category\n2026-10-03,Shop,Home,Food\n")

    assert tried(page, None)["values"] == {"category": ["Home:Food"]}
    assert tried(page, {"category": {"name": "Category"}})["values"] == {"category": ["Food"]}
    assert tried(page, {})["values"] == {}


def test_a_draft_that_is_not_usable_says_why(page: TestClient) -> None:
    open_history(page, EXPORT)
    columns = {**WIDE["columns"]}
    del columns["account"]

    found = tried(page, columns)
    assert [(one["field"], one["code"]) for one in found["layout_problems"]] == [
        ("columns.account", "missing")
    ]
    assert found["reading"] is None
    assert tried(page, None, lines_before_header=20)["problem"] == "empty_file"
    assert page.post(PREVIEW, json={"type_patterns": []}).status_code == 422
