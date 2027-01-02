"""The open rows in the review: state, suggested category, reason, filters and revision."""

import re
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings, open_settings
from transaction_classification.application.categories import NewCategory
from transaction_classification.application.payees import NewAlias, NewPayee, PayeeKind
from transaction_classification.application.review import RowFilter, review
from transaction_classification.application.settings import NewAccount
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.payees import TextMatch
from transaction_classification.core.review import (
    CategoryReason,
    PossibleCategory,
    RowCategory,
    suggest_category,
)
from transaction_classification.core.types import TransactionType

from .conftest import new_session
from .test_row_payees import BANK, add_account, add_payee, change, open_described, open_rows, text

ROWS = "/api/v1/session/rows"
SESSION = "/api/v1/session"
CATEGORIES = "/api/v1/categories"


def find(page: TestClient, **wanted: object) -> dict[str, Any]:
    answer = page.post(ROWS, json=wanted)
    assert answer.status_code == 200
    return cast("dict[str, Any]", answer.json())


def texts(answer: dict[str, Any]) -> list[str]:
    return [row["original_text"] for row in answer["rows"]]


def add_category(page: TestClient, name: str, kind: str = "expense", parent: str = "") -> str:
    body = {"name": name} | ({"parent_id": parent} if parent else {"kind": kind})
    answer = page.post(CATEGORIES, json=body)
    assert answer.status_code == 201
    return cast("str", answer.json()["id"])


def revision(page: TestClient) -> int:
    return cast("int", page.get(SESSION).json()["revision"])


# --- The suggestion

E, IN, T, N = CategoryKind.EXPENSE, CategoryKind.INCOME, CategoryKind.TRANSFER, CategoryKind.NEUTRAL


@pytest.mark.parametrize(
    ("row_type", "kinds"),
    [
        (TransactionType.EXPENSE, {E, N}),
        (TransactionType.FEE, {E}),
        (TransactionType.REFUND, {E}),
        (TransactionType.INCOME, {IN}),
        (TransactionType.TRANSFER_CANDIDATE, {T, N}),
        (TransactionType.UNKNOWN, set()),
    ],
)
def test_only_categories_that_suit_the_type_are_suggested(
    row_type: TransactionType, kinds: set[CategoryKind]
) -> None:
    """So a transfer never becomes spending by itself, and a refund never becomes income."""
    suggested = {
        kind
        for kind in CategoryKind
        if suggest_category(row_type, [PossibleCategory("a", kind, is_active=True)]).category_id
    }
    assert suggested == kinds


def test_the_reason_says_why_there_is_a_suggestion_or_none() -> None:
    food, snacks = (PossibleCategory(one, E, is_active=True) for one in ("food", "snacks"))
    pay = PossibleCategory("pay", IN, is_active=True)
    old = PossibleCategory("old", E, is_active=False)
    spending = TransactionType.EXPENSE

    assert suggest_category(spending, [pay, food, old]) == RowCategory(
        CategoryReason.ONE_POSSIBLE, ("food",)
    )
    several = suggest_category(spending, [food, snacks])
    assert several == RowCategory(CategoryReason.SEVERAL_POSSIBLE, ("food", "snacks"))
    assert several.category_id is None
    for row_type, possible, reason in (
        (spending, None, CategoryReason.NO_PAYEE),
        (TransactionType.UNKNOWN, None, CategoryReason.NO_PAYEE),
        (TransactionType.UNKNOWN, [food], CategoryReason.TYPE_UNKNOWN),
        (spending, [], CategoryReason.NONE_CHOSEN),
        (spending, [pay, old], CategoryReason.NONE_SUITABLE),
    ):
        assert suggest_category(row_type, possible) == RowCategory(reason)


# --- The rows


def test_a_row_comes_with_everything_that_was_found_out(page: TestClient) -> None:
    account = add_account(page)
    open_rows(page, ["EXAMPLE PETS 12"], account)
    animals = add_category(page, "Animals")
    food = add_category(page, "Food", parent=animals)
    pets = add_payee(page, "Pets", text("example pets"))
    change(page, pets, category_ids=[food], ask_each_time=True)

    answer = page.post(ROWS, json={})
    found = answer.json()

    (row,) = found["rows"]
    assert answer.headers["etag"] == f'"{found["revision"]}"'
    assert found["revision"] == revision(page)
    assert (found["found"], found["states"]) == (1, [{"state": "needs_review", "rows": 1}])
    assert row["payee"]["candidates"] == [{"id": pets["id"], "name": "Pets"}]
    assert row["category"] == {
        "reason": "one_possible",
        "candidates": [{"id": food, "name": "Food", "parent_name": "Animals"}],
        "archived_match": None,
        "day": None,
    }
    assert row["file_id"] == page.get(SESSION).json()["files"][0]["id"]
    assert {
        "account_id": account,
        "original_text": "EXAMPLE PETS 12",
        "amount": "-1.50",
        "type": "expense",
        "state": "needs_review",
        "asks_each_time": True,
        "bank_payee": None,
        "suggested_payee": None,
        "bank_category": None,
    }.items() <= row.items()


def test_rows_are_sorted_by_date_and_come_once(page: TestClient) -> None:
    account = add_account(page)
    header = "Date,Transaction Details,Funds Out,Funds In"
    for rows in (
        ("10/03/2026,B,1.00,", "10/01/2026,A,1.00,", "10/03/2026,A,1.00,"),
        ("10/03/2026,B,1.00,", "10/03/2026,B,1.00,", "10/02/2026,C,1.00,"),
    ):
        state = page.post(
            f"{SESSION}/files", content="\n".join((header, *rows)), headers={"X-File-Name": "a.csv"}
        ).json()
        match = {"If-Match": f'"{state["revision"]}"'}
        path = f"{SESSION}/files/{state['files'][-1]['id']}"
        assert page.patch(path, json={"account_id": account}, headers=match).status_code == 200

    found = find(page)

    # The second B on the same day is another purchase, not a copy.
    assert [(one["date"][-2:], one["original_text"]) for one in found["rows"]] == [
        ("01", "A"),
        ("02", "C"),
        ("03", "B"),
        ("03", "A"),
        ("03", "B"),
    ]
    assert len({one["id"] for one in found["rows"]}) == 5


def test_rows_before_the_changeover_date_are_shown_as_such(page: TestClient) -> None:
    account = add_account(page)
    open_rows(page, ["EXAMPLE PETS"], account)  # on 2 October 2026
    path = f"/api/v1/accounts/{account}"

    for number, (day, state) in enumerate(
        (("2026-10-03", "before_changeover"), ("2026-10-02", "needs_review")), 1
    ):
        answer = page.patch(
            path, json={"changeover_date": day}, headers={"If-Match": f'"{number}"'}
        )
        assert answer.status_code == 200
        assert [one["state"] for one in find(page)["rows"]] == [state]


def test_a_row_keeps_its_id_while_a_file_contains_it(page: TestClient) -> None:
    account = add_account(page)
    first = open_rows(page, ["EXAMPLE PETS"], account)
    before = find(page)["rows"][0]
    second = open_rows(page, ["EXAMPLE PETS"], account)
    page.delete(first, headers={"If-Match": f'"{revision(page)}"'})

    (after,) = find(page)["rows"]
    assert after["id"] == before["id"]
    assert after["file_id"] == second.rpartition("/")[2] != before["file_id"]

    page.delete(second, headers={"If-Match": f'"{revision(page)}"'})
    nothing = {"rows": [], "other_sides": [], "rows_found": 0}
    empty = {**nothing, "found": 0, "offset": 0, "states": [], "transfers": [], "undo_steps": 0}
    empty |= {"confirmed_before_changeover": 0, "has_brands": True}
    assert find(page) == {"revision": revision(page), **empty}
    open_rows(page, ["EXAMPLE PETS"], account)
    assert find(page)["rows"][0]["id"] != before["id"]  # it was forgotten


# --- Filters


def test_each_filter_finds_its_rows(page: TestClient) -> None:
    one, two = add_account(page, "one"), add_account(page, "two")
    open_rows(page, ["EXAMPLE PETS", "BOOKS", "ABM WITHDRAWAL SAMPLE ST"], one)
    open_described(
        page,
        [("CORNER 12", "Corner Cafe", "Restaurants"), ("OTHER", "Other", "Pet  Food")],
        two,
    )
    food = add_category(page, "Food")
    pets = add_payee(page, "Animal Shop", text("example pets"))
    change(page, pets, category_ids=[food])
    everything = texts(find(page))
    assert len(everything) == 5

    for wanted, expected in (
        ({"state": "before_changeover"}, []),
        ({"account_id": two}, ["CORNER 12", "OTHER"]),
        ({"type": "transfer_candidate"}, ["ABM WITHDRAWAL SAMPLE ST"]),
        ({"has_payee": True}, ["EXAMPLE PETS"]),
        ({"has_category": True}, ["EXAMPLE PETS"]),
        ({"payee_id": pets["id"]}, ["EXAMPLE PETS"]),
        ({"category_id": food}, ["EXAMPLE PETS"]),
        ({"payee_id": "unknown"}, []),
        ({"bank_category": "pet food"}, ["OTHER"]),
        ({"text": "example  PETS"}, ["EXAMPLE PETS"]),  # the bank's text
        ({"text": "animal"}, ["EXAMPLE PETS"]),  # the name of the payee
        ({"text": "cafe"}, ["CORNER 12"]),  # the name that the bank gives
        ({"text": "example", "type": "income"}, []),
    ):
        assert (wanted, texts(find(page, **wanted))) == (wanted, expected)
    for has in ("has_payee", "has_category"):
        assert texts(find(page, **{has: False})) == [
            one for one in everything if one != "EXAMPLE PETS"
        ]
    # The counts are of all rows, so that the page can offer the other states.
    assert find(page, text="cafe")["states"] == [{"state": "needs_review", "rows": 5}]


def test_the_whole_text_of_the_bank_is_searched(page: TestClient) -> None:
    open_rows(page, ["POS MERCHANDISE CORNER", "BOOKS"], add_account(page))

    (row,) = find(page, text="pos merchandise")["rows"]

    assert row["cleaned_text"] == "corner"  # these words are gone from it


def test_both_days_of_a_period_are_included(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE PETS"], add_account(page))  # on 2 October 2026
    day, before, after = "2026-10-02", "2026-10-01", "2026-10-03"

    assert find(page, first_date=day, last_date=day)["found"] == 1
    assert find(page, first_date=after)["found"] == 0
    assert find(page, last_date=before)["found"] == 0


def test_long_lists_come_in_parts(page: TestClient) -> None:
    names = [f"SHOP {number}" for number in range(250)]
    open_rows(page, names, add_account(page))

    first, second = find(page), find(page, offset=200, limit=200)

    assert (len(first["rows"]), first["found"]) == (100, 250)
    assert texts(first) == names[:100]
    assert (texts(second), second["found"]) == (names[200:], 250)


def test_a_list_can_start_with_a_row_or_with_the_one_that_follows(page: TestClient) -> None:
    open_rows(page, ["A 1", "B 1", "A 2", "B 2", "A 3"], add_account(page))
    ids = {row["original_text"]: row["id"] for row in find(page)["rows"]}

    for start, wanted, expected, offset in (
        ("A 2", "a ", ["A 2", "A 3"], 1),
        ("B 1", "a ", ["A 2", "A 3"], 1),  # not found, so the next one
        ("A 1", "a ", ["A 1", "A 2", "A 3"], 0),
        ("A 3", "b ", [], 2),
    ):
        answer = find(page, text=wanted, from_row_id=ids[start])
        assert (texts(answer), answer["offset"]) == (expected, offset)
        assert answer["found"] == (3 if wanted == "a " else 2)
    assert texts(find(page, from_row_id=ids["B 2"], limit=1)) == ["B 2"]
    assert find(page, offset=3)["offset"] == 3

    closed = page.post(ROWS, json={"from_row_id": "someone"})
    assert (closed.status_code, closed.json()["code"]) == (404, "NOT_FOUND")


@pytest.mark.parametrize(
    "wrong",
    [
        {"limit": 201},
        {"limit": 0},
        {"offset": -1},
        {"text": ""},
        {"text": "a" * 201},
        {"state": "ready?"},
        {"first_date": "PRIVATE"},
        {"unknown": 1},
    ],
)
def test_a_wrong_filter_is_refused(page: TestClient, wrong: dict[str, object]) -> None:
    answer = page.post(ROWS, json=wrong)
    assert answer.status_code == 422
    assert "PRIVATE" not in answer.text


# --- The revision


def test_each_change_that_can_concern_rows_gives_a_new_revision(page: TestClient) -> None:
    """API-03 for the review: a decision based on the state before is refused."""
    account = add_account(page)
    path = open_rows(page, ["EXAMPLE PETS"], account)
    known = [revision(page)]

    def is_new() -> bool:
        known.append(revision(page))
        assert find(page)["revision"] == known[-1]
        old = page.delete(path, headers={"If-Match": f'"{known[-2]}"'})
        assert old.status_code == (412 if known[-1] > known[-2] else 200)
        return known[-1] > known[-2]

    def at(number: int) -> dict[str, str]:
        return {"If-Match": f'"{number}"'}

    pets = add_payee(page, "Pets", text("example"))
    assert is_new()
    payee = f"/api/v1/payees/{pets['id']}"
    animals = add_category(page, "Animals")
    assert is_new()
    food = add_category(page, "Food")
    assert is_new()
    alias = f"{payee}/aliases/{pets['aliases'][0]['id']}"
    for method, address, body, number in (
        ("PATCH", payee, {"category_ids": [animals]}, 1),
        ("PATCH", alias, {"text": "example pets"}, 2),
        ("POST", f"{payee}/aliases", text("animals"), 3),
        ("DELETE", alias, None, 4),
        ("PATCH", f"{CATEGORIES}/{food}", {"name": "Meals"}, 1),
        ("POST", f"{CATEGORIES}/{animals}/merge", {"into_id": food}, 1),
        ("PATCH", f"/api/v1/accounts/{account}", {"institution": "Another Bank"}, 1),
        ("DELETE", payee, None, 6),
        ("DELETE", f"{CATEGORIES}/{food}", None, 2),
    ):
        answer = page.request(method, address, json=body, headers=at(number))
        assert (address, answer.is_success) == (address, True)
        assert (address, is_new()) == (address, True)
    assert page.post("/api/v1/starter-categories").status_code == 201
    assert is_new()


def test_nothing_else_changes_the_revision(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE PETS"], add_account(page))
    pets = add_payee(page, "Pets")
    before = revision(page)

    page.patch("/api/v1/preferences", json={"theme": "plum"}, headers={"If-Match": '"1"'})
    refused = page.patch(
        f"/api/v1/payees/{pets['id']}", json={"name": "Other"}, headers={"If-Match": '"9"'}
    )
    taken = page.post("/api/v1/payees", json={"name": "Pets", "kind": "other", "aliases": []})
    find(page)

    assert (refused.status_code, taken.status_code) == (412, 409)
    assert revision(page) == before


def test_the_settings_of_another_user_change_nothing(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    mine, theirs = opened.for_user(opened.local_user_id), opened.for_user("someone else")
    session = new_session(mine)
    before = session.state().revision
    opened._changes.add("someone else")

    assert theirs.row_changes() == 1
    assert session.state().revision == before
    # The same user can have the settings open twice.
    opened.for_user(opened.local_user_id).add_payee(NewPayee("Pets", PayeeKind.OTHER))
    assert session.state().revision == before + 1


def test_repr_shows_no_text_of_a_row(local_settings: UserSettings) -> None:
    """An error message can contain repr(). The filter has what the user typed."""
    account = local_settings.add_account(NewAccount("example-one", "One", BANK, "CAD"))
    local_settings.add_payee(
        NewPayee("PRIVATE NAME", PayeeKind.OTHER, aliases=(NewAlias(TextMatch.PREFIX, "private"),))
    )
    session = new_session(local_settings)
    content = b"Date,Transaction Details,Funds Out,Funds In\n10/02/2026,PRIVATE TEXT,64738.91,\n"
    state = session.open("a.csv", content)
    session.set_account(state.files[0].file.id, account.id, state.revision)
    review = session.review()

    assert review.find(RowFilter(text="private name", bank_category=None)) == list(review.rows)
    for one in (review, review.rows[0], RowFilter(text="PRIVATE", bank_category="PRIVATE")):
        assert not re.search("private|64738", repr(one), re.IGNORECASE)


def test_nothing_is_kept_after_finishing(local_settings: UserSettings) -> None:
    """FR-039."""
    account = local_settings.add_account(NewAccount("example-one", "One", BANK, "CAD"))
    session = new_session(local_settings)
    content = b"Date,Transaction Details,Funds Out,Funds In\n10/02/2026,PRIVATE TEXT,1.00,\n"
    state = session.open("a.csv", content)
    state = session.set_account(state.files[0].file.id, account.id, state.revision)
    assert session.review().rows

    session.finish(state.revision)

    assert (session._review, session._row_ids) == (None, {})


def test_another_bank_name_together_with_its_texts_counts_too(
    local_settings: UserSettings,
) -> None:
    account = local_settings.add_account(NewAccount("example-one", "One", BANK, "CAD"))
    before = local_settings.row_changes()

    local_settings.change_account_with_texts(account.id, 1, {"institution": "Another Bank"})

    assert local_settings.row_changes() == before + 1


def test_a_category_that_was_deleted_a_moment_ago_is_left_out(
    local_settings: UserSettings,
) -> None:
    """Payees and categories are read one after the other, so they can differ for a moment."""
    account = local_settings.add_account(NewAccount("example-one", "One", BANK, "CAD"))
    food = local_settings.add_category(NewCategory("Food", kind=CategoryKind.EXPENSE))
    aliases = (NewAlias(TextMatch.PREFIX, "store"),)
    local_settings.add_payee(
        NewPayee("Store", PayeeKind.OTHER, aliases=aliases, category_ids=(food.id,))
    )
    session = new_session(local_settings)
    content = b"Date,Transaction Details,Funds Out,Funds In\n10/02/2026,STORE,1.00,\n"
    state = session.open("a.csv", content)
    session.set_account(state.files[0].file.id, account.id, state.revision)

    found = review(1, session.review().rows, local_settings.payees(), [account], [])

    assert found.rows[0].category == RowCategory(CategoryReason.NONE_CHOSEN)
