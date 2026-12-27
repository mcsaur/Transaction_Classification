"""Open files through the API: API-03, API-05 and SEC-06. All rows are invented."""

import asyncio
import tracemalloc
from collections.abc import AsyncIterator
from typing import Any, cast

import httpx2
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from transaction_classification.api.session import read_body
from transaction_classification.application.reading import MAX_FILE_BYTES, FileRefusedError

PATH = "/api/v1/session"
FILES = f"{PATH}/files"
NOTHING_SAVED: dict[str, list[object]] = {
    "not_saved": [],
    "changed_after_saving": [],
    "left_out_after_saving": [],
    "unknown_after_saving": [],
}
NO_ROWS = {"undecided": 0, "decided": 0, "in_several_files": 0, **NOTHING_SAVED}
CONTENT = (
    "Date,Transaction Details,Funds Out,Funds In\n"
    "10/05/2026, COFFEE,3.50,\n"
    "10/02/2026,PAY,,2000.00\n"
    "10/06/2026,WRONG,abc,\n"
    "10/06/2026,TOO FEW\n"
)


def open_file(
    page: TestClient, content: str | bytes = CONTENT, name: str = "a.csv"
) -> httpx2.Response:
    headers = {"X-File-Name": name, "Content-Type": "text/csv"}
    return page.post(FILES, content=content, headers=headers)


def new_account(page: TestClient, **other: object) -> str:
    body = {"reference_key": "example-one", "name": "One", "currency_code": "CAD", **other}
    return str(page.post("/api/v1/accounts", json=body).json()["id"])


def at(revision: int) -> dict[str, str]:
    return {"If-Match": f'"{revision}"'}


def opened_for_account(page: TestClient) -> dict[str, Any]:
    account_id = new_account(page)
    state = open_file(page).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    answer = page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    assert answer.status_code == 200
    return cast("dict[str, Any]", answer.json())


def test_a_file_from_opening_to_closing(page: TestClient) -> None:
    assert page.get(PATH).json() == {
        "revision": 1,
        "files": [],
        "accounts": [],
        "rows": NO_ROWS,
        "history_name": None,
    }

    answer = open_file(page, name="Relev%C3%A9%20%231.csv")
    assert (answer.status_code, answer.headers["etag"]) == (201, '"2"')
    (file,) = answer.json()["files"]
    assert file == {
        "id": file["id"],
        "name": "Relevé #1.csv",
        "profile_key": "simplii-bank-csv",
        "profile_name": "Simplii",
        "layout_choices": [],
        "account_id": None,
        "also_open_for": [],
        "own_decisions": 0,
        "reading": None,
    }
    path = f"{FILES}/{file['id']}"
    assert page.get(path).json() == {"first_transactions": [], "skipped": [], "invalid": []}

    account_id = new_account(page)
    answer = page.patch(path, json={"account_id": account_id}, headers=at(2))
    totals = {
        "currency_code": "CAD",
        "transactions": 2,
        "money_in": "2000.00",
        "money_out": "-3.50",
    }
    reading = {
        "totals": totals,
        "already_open": 0,
        "undecided": totals["transactions"],
        "skipped": 0,
        "invalid": 2,
        "first_date": "2026-10-02",
        "last_date": "2026-10-05",
    }
    assert answer.json() == {
        "revision": 3,
        "files": [{**file, "account_id": account_id, "reading": reading}],
        "accounts": [{"account_id": account_id, "totals": totals}],
        "rows": {
            "undecided": totals["transactions"],
            "decided": 0,
            "in_several_files": 0,
            **NOTHING_SAVED,
        },
        "history_name": None,
    }
    assert page.get(PATH).json() == answer.json()
    assert page.get(path).json() == {
        "first_transactions": [
            {
                "line": 2,
                "date": "2026-10-05",
                "amount": "-3.50",
                "currency_code": "CAD",
                "original_text": " COFFEE",
                "cleaned_text": "coffee",
                "type": "expense",
                "type_reason": {"source": "fallback", "direction": "money_out", "pattern": None},
                "payee": {"reason": "no_match", "candidates": [], "text": None},
            },
            {
                "line": 3,
                "date": "2026-10-02",
                "amount": "2000.00",
                "currency_code": "CAD",
                "original_text": "PAY",
                "cleaned_text": "pay",
                "type": "income",
                "type_reason": {"source": "fallback", "direction": "money_in", "pattern": None},
                "payee": {"reason": "no_match", "candidates": [], "text": None},
            },
        ],
        "skipped": [],
        "invalid": [
            {"line": 4, "problem": "not_an_amount", "column": "Funds Out"},
            {"line": 5, "problem": "wrong_number_of_columns", "column": None},
        ],
    }

    closed = page.delete(path, headers=at(3))
    assert closed.json() == {
        "revision": 4,
        "files": [],
        "accounts": [],
        "rows": NO_ROWS,
        "history_name": None,
    }
    assert page.get(path).status_code == 404


def test_pending_rows_are_listed_and_only_the_first_rows_are_sent(page: TestClient) -> None:
    content = "Date,Description,Original Description,Category,Amount,Status\n"
    content += "2026-12-14,A,A,,-1.00,Pending\n" + "2026-12-13,A,A,,-1.00,Posted\n" * 12
    state = open_file(page, content).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    body = {"account_id": new_account(page, currency_code="USD")}
    state = page.patch(path, json=body, headers=at(2)).json()

    assert state["files"][0]["reading"]["skipped"] == 1
    assert state["files"][0]["reading"]["totals"]["transactions"] == 12
    rows = page.get(path).json()
    assert rows["skipped"] == [2]
    assert [one["line"] for one in rows["first_transactions"]] == list(range(3, 13))


def test_finish_discards_everything(page: TestClient) -> None:
    state = opened_for_account(page)

    answer = page.delete(PATH, headers=at(state["revision"]))

    assert answer.json() == {
        "revision": state["revision"] + 1,
        "files": [],
        "accounts": [],
        "rows": NO_ROWS,
        "history_name": None,
    }


@pytest.mark.parametrize(
    ("headers", "status", "code"),
    [(at(1), 412, "OLD_REVISION"), ({}, 428, "MISSING_REVISION")],
)
def test_a_change_needs_the_current_revision(
    page: TestClient, headers: dict[str, str], status: int, code: str
) -> None:
    state = opened_for_account(page)
    path = f"{FILES}/{state['files'][0]['id']}"
    body = {"account_id": state["files"][0]["account_id"]}

    for answer in (
        page.patch(path, json=body, headers=headers),
        page.delete(path, headers=headers),
        page.delete(PATH, headers=headers),
    ):
        assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert page.get(PATH).json() == state


def test_an_account_without_bank_files_is_refused(page: TestClient) -> None:
    state = open_file(page).json()
    path = f"{FILES}/{state['files'][0]['id']}"

    for account_id in ("unknown", new_account(page, is_imported=False)):
        answer = page.patch(path, json={"account_id": account_id}, headers=at(2))
        assert (answer.status_code, answer.json()["code"]) == (409, "ACCOUNT_CANNOT_BE_USED")


# --- SEC-06: files that cannot be used


@pytest.mark.parametrize(
    ("content", "status", "code"),
    [
        (b"", 422, "EMPTY_FILE"),
        (b" ,\n;\n", 422, "EMPTY_FILE"),
        (b"PRIVATE\0\n", 422, "NOT_A_TEXT_FILE"),
        (b"PRIVATE\n" * 50_002, 413, "TOO_MANY_ROWS"),
        (b"PRIVATE\n" * (MAX_FILE_BYTES // 8 + 1), 413, "FILE_TOO_LARGE"),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_a_bad_file_is_refused_and_not_repeated(
    page: TestClient, content: bytes, status: int, code: str
) -> None:
    answer = open_file(page, content)

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert "PRIVATE" not in answer.text
    assert page.get(PATH).json()["files"] == []
    assert open_file(page).status_code == 201  # the program still works


@pytest.mark.parametrize("name", ["", "%FF", "a%0Ab", "a%00", "a" * 256, "%E2%80%AEcsv.exe"])
def test_a_bad_file_name_is_refused(page: TestClient, name: str) -> None:
    answer = open_file(page, name=name)

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert page.get(PATH).json()["files"] == []


def test_a_missing_file_name_is_refused(page: TestClient) -> None:
    assert page.post(FILES, content=CONTENT).status_code == 422


def test_a_huge_request_never_fills_the_memory() -> None:
    class Endless:
        async def stream(self) -> AsyncIterator[bytes]:
            for _ in range(300):
                yield bytes(1024 * 1024)

    tracemalloc.start()
    try:
        with pytest.raises(FileRefusedError):
            asyncio.run(read_body(cast("Request", Endless())))
        _, most = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert most < 3 * MAX_FILE_BYTES


# --- Quit


def test_quit_needs_an_agreement_while_files_are_open(page: TestClient) -> None:
    state = open_file(page).json()

    refused = page.post("/api/v1/quit")
    assert (refused.status_code, refused.json()["code"]) == (409, "FILES_ARE_OPEN")
    refused = page.post("/api/v1/quit", headers=at(state["revision"] - 1))
    assert (refused.status_code, refused.json()["code"]) == (412, "OLD_REVISION")
    assert page.get(PATH).json() == state

    assert page.post("/api/v1/quit", headers=at(state["revision"])).status_code == 204


# --- M2-03: a file without a layout

CARD = "Tag;Text;Betrag;\n01.02.2026;PRIVATE CAFE;12,50;\n"
DRAFT: dict[str, Any] = {
    "delimiter": ";",
    "decimal_character": ",",
    "columns": {
        "transaction_date": {"name": "Tag", "format": "DD.MM.YYYY"},
        "original_description": {"name": "Text"},
        "amount": {"name": "Betrag", "money_out": "positive"},
    },
}
LAYOUT = {
    **DRAFT,
    "schema_version": 1,
    "key": "example-card",
    "name": "Example Card",
    "format_key": "csv",
    "header": ["Tag", "Text", "Betrag", ""],
}


@pytest.mark.parametrize("content", [CARD.encode(), b"PRIVATE,\xc9\n", b'"PRIVATE\n1,2\n'])
def test_a_file_without_a_layout_is_opened_without_one(page: TestClient, content: bytes) -> None:
    answer = open_file(page, content)

    assert answer.status_code == 201
    (file,) = answer.json()["files"]
    assert {key: file[key] for key in ("profile_key", "profile_name", "layout_choices")} == {
        "profile_key": None,
        "profile_name": None,
        "layout_choices": [],
    }
    assert "PRIVATE" not in answer.text
    assert page.get(f"{FILES}/{file['id']}").json()["first_transactions"] == []


def test_a_draft_is_tried_and_the_layout_chosen(page: TestClient) -> None:
    state = open_file(page, CARD).json()
    path = f"{FILES}/{state['files'][0]['id']}"

    shown = page.post(f"{path}/preview", json={"delimiter": ";"}).json()
    assert shown["header"] == ["Tag", "Text", "Betrag", ""]
    assert shown["first_rows"] == [
        {"line": 2, "values": ["01.02.2026", "PRIVATE CAFE", "12,50", ""]}
    ]
    assert (shown["suggested"], shown["reading"], shown["problem"]) == ({}, None, None)
    assert shown["values"] == {}
    with_status = page.post(
        f"{path}/preview", json={**DRAFT, "columns": {"status": {"name": "Text"}}}
    )
    assert with_status.json()["values"] == {"status": ["PRIVATE CAFE"]}

    account_id = new_account(page)
    state = page.patch(path, json={"account_id": account_id}, headers=at(2)).json()
    tried = page.post(f"{path}/preview", json=DRAFT).json()
    assert (tried["layout_problems"], tried["date_formats"]) == ([], ["DD.MM.YYYY"])
    assert tried["reading"]["totals"] == {
        "currency_code": "CAD",
        "transactions": 1,
        "money_in": "0.00",
        "money_out": "-12.50",
    }
    assert tried["reading"]["first_transactions"][0]["amount"] == "-12.50"
    assert page.get(PATH).json() == state  # trying changes nothing

    assert page.post("/api/v1/import-profiles", json={"definition": LAYOUT}).status_code == 201
    chosen = page.patch(path, json={"profile_key": "example-card"}, headers=at(3))
    (file,) = chosen.json()["files"]
    assert (file["profile_key"], file["profile_name"]) == ("example-card", "Example Card")
    assert file["reading"]["totals"] == tried["reading"]["totals"]
    again = page.post(f"{path}/preview", json=DRAFT)
    assert (again.status_code, again.json()["code"]) == (409, "LAYOUT_ALREADY_CHOSEN")


def test_a_draft_shows_every_invalid_row(page: TestClient) -> None:
    rows = "".join(f"0{day}.02.2026;ROW;x;\n" for day in range(1, 4))
    path = f"{FILES}/{open_file(page, 'Tag;Text;Betrag;\n' + rows).json()['files'][0]['id']}"
    changed = page.patch(path, json={"account_id": new_account(page)}, headers=at(2))
    assert changed.status_code == 200

    reading = page.post(f"{path}/preview", json=DRAFT).json()["reading"]

    assert (reading["invalid"], reading["first_transactions"]) == (3, [])
    assert reading["invalid_rows"] == [
        {"line": line, "problem": "not_an_amount", "column": "Betrag"} for line in (2, 3, 4)
    ]


def test_a_draft_that_cannot_be_read_is_explained(page: TestClient) -> None:
    accents = CARD.replace("CAFE", "CAFÉ")
    path = f"{FILES}/{open_file(page, accents.encode()).json()['files'][0]['id']}"

    answer = page.post(f"{path}/preview", json={**DRAFT, "encoding": "windows-1252"})

    assert answer.status_code == 200
    assert answer.json()["problem"] == "wrong_encoding"
    assert "PRIVATE" not in answer.text


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"profile_key": "simplii-bank-csv"}, 409, "LAYOUT_DOES_NOT_FIT"),
        ({"profile_key": "unknown"}, 409, "LAYOUT_DOES_NOT_FIT"),
        ({}, 422, "INVALID_INPUT"),
        ({"profile_key": ""}, 422, "INVALID_INPUT"),
    ],
)
def test_a_wrong_layout_choice_is_refused(
    page: TestClient, body: dict[str, str], status: int, code: str
) -> None:
    state = open_file(page, CARD).json()

    answer = page.patch(f"{FILES}/{state['files'][0]['id']}", json=body, headers=at(2))

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert page.get(PATH).json() == state


@pytest.mark.parametrize(
    "draft",
    [
        {"delimiter": ":"},
        {"encoding": "utf-16"},
        {"lines_before_header": 51},
        {"decimal_character": "'"},
        {"columns": []},
        {"type_patterns": {}},
        {"type_patterns": ["PRIVATE"]},
        {"type_fallback": "expense"},
        {"unknown": 1},
    ],
)
def test_a_wrong_draft_is_refused(page: TestClient, draft: dict[str, object]) -> None:
    path = f"{FILES}/{open_file(page, CARD).json()['files'][0]['id']}"

    answer = page.post(f"{path}/preview", json=draft)

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")


def test_a_row_shows_which_pattern_decided_its_type(page: TestClient) -> None:
    """FIN-16: the reason names the pattern of the layout, never more of the row."""
    account_id = new_account(page)
    content = (
        "Date,Transaction Details,Funds Out,Funds In\n"
        "10/05/2026, INTERAC E-TRANSFER RECEIVE Sample Person,,5.00\n"
        "10/05/2026,EXAMPLE FREE OFFER,0.00,\n"
    )
    state = open_file(page, content).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))

    first, zero = page.get(path).json()["first_transactions"]

    assert (first["type"], first["type_reason"]) == (
        "transfer_candidate",
        {
            "source": "profile_pattern",
            "direction": "money_in",
            "pattern": {
                "field": "original_description",
                "op": "starts_with",
                "value": "INTERAC E-TRANSFER RECEIVE",
                "direction": None,
                "ask_each_time": True,
                "suggested_kind": "person",
            },
        },
    )
    assert (zero["type"], zero["type_reason"]) == (
        "unknown",
        {"source": "zero_amount", "direction": None, "pattern": None},
    )


def test_the_reason_names_the_direction_of_a_pattern(page: TestClient) -> None:
    account_id = new_account(page, currency_code="USD")
    content = (
        "Date,Description,Original Description,Category,Amount,Status\n"
        "2026-12-08,Example,EXAMPLE EMPLOYER,Paycheck,100.00,Posted\n"
    )
    state = open_file(page, content).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))

    (row,) = page.get(path).json()["first_transactions"]

    assert (row["type"], row["type_reason"]["pattern"]) == (
        "income",
        {
            "field": "bank_category",
            "op": "eq",
            "value": "Paycheck",
            "direction": "money_in",
            "ask_each_time": False,
            "suggested_kind": None,
        },
    )


def test_described_types_are_tried_saved_and_used_for_the_next_file(page: TestClient) -> None:
    account_id = new_account(page)
    path = f"{FILES}/{open_file(page, CARD).json()['files'][0]['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(2))
    pattern = {"field": "original_description", "op": "starts_with", "type": "fee"}
    types: dict[str, object] = {
        "type_patterns": [
            {**pattern, "value": "Private Cafe", "direction": None},
            {**pattern, "value": "PRIVATE"},
            {**pattern, "value": "OTHER"},
        ],
        "type_fallback": {"money_out": "unknown", "money_in": "refund"},
    }

    reading = page.post(f"{path}/preview", json={**DRAFT, **types}).json()["reading"]

    assert reading["types"] == [{"type": "fee", "transactions": 1}]
    assert reading["patterns"] == [
        {"fits": 1, "decides": 1},
        {"fits": 1, "decides": 0},
        {"fits": 0, "decides": 0},
    ]
    only_fallback = {**DRAFT, "type_fallback": types["type_fallback"]}
    reading = page.post(f"{path}/preview", json=only_fallback).json()["reading"]
    assert reading["types"] == [{"type": "unknown", "transactions": 1}]

    saved = page.post("/api/v1/import-profiles", json={"definition": {**LAYOUT, **types}})
    assert saved.status_code == 201
    text = "Tag;Text;Betrag;\n03.02.2026;PRIVATE PLACE;1,00;\n04.02.2026;OTHERWISE;-2,00;\n"
    text += "05.02.2026;ELSE;-3,00;\n"
    state = open_file(page, text).json()
    file = state["files"][-1]
    assert file["profile_key"] == "example-card"
    path = f"{FILES}/{file['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    rows = page.get(path).json()["first_transactions"]
    assert [row["type"] for row in rows] == ["fee", "fee", "refund"]
