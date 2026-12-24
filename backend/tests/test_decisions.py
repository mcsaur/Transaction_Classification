"""Deciding about open rows and taking it back: CE-12, CE-14, API-03, API-04 and FIN-27.

"Always" choices follow (M4-02), and with them the second half of CE-14. All rows are invented.
"""

from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.categories import NewCategory
from transaction_classification.application.decisions import UNDO_STEPS, Action, Correction
from transaction_classification.application.review import Decision, Review
from transaction_classification.application.settings import NewAccount, OldRevisionError
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.review import RowState, fitting_type, suits, type_with_category
from transaction_classification.core.types import Direction, TransactionType

from .conftest import new_session
from .test_review import add_category, find, revision
from .test_row_payees import add_account, add_payee, change, open_rows, text

SESSION = "/api/v1/session"
Row = dict[str, Any]
HEADER = "Date,Transaction Details,Funds Out,Funds In"


def send(page: TestClient, address: str, body: object, at: int | None = None) -> Any:  # noqa: ANN401
    match = {"If-Match": f'"{revision(page) if at is None else at}"'}
    return page.post(f"{SESSION}/{address}", json=body, headers=match)


def decide(page: TestClient, rows: list[Row], action: str, **values: object) -> dict[str, Any]:
    body = {"row_ids": [one["id"] for one in rows], "action": action, **values}
    answer = send(page, "decisions", body)
    assert answer.status_code == 200, answer.json()
    return cast("dict[str, Any]", answer.json())


def refused(page: TestClient, rows: list[Row], action: str, **values: object) -> str:
    """Return the code. Nothing may change."""
    before = find(page)
    body = {"row_ids": [one["id"] for one in rows], "action": action, **values}
    answer = send(page, "decisions", body)
    assert not answer.is_success
    assert find(page) == before
    return cast("str", answer.json()["code"])


def undo(page: TestClient) -> dict[str, Any]:
    answer = send(page, "undo", None)
    assert answer.status_code == 200
    return cast("dict[str, Any]", answer.json())


def row(page: TestClient, original_text: str) -> Row:
    (one,) = [one for one in find(page)["rows"] if one["original_text"] == original_text]
    return cast("Row", one)


def states(page: TestClient) -> list[str]:
    return [one["state"] for one in find(page)["rows"]]


def delete(page: TestClient, address: str, number: int) -> Any:  # noqa: ANN401
    return page.delete(f"/api/v1/{address}", headers={"If-Match": f'"{number}"'})


def open_amounts(page: TestClient, *rows: tuple[str, str, str]) -> str:
    """Open rows with text, money out and money in. Return the address of the file."""
    account = add_account(page)
    lines = [f"10/02/2026,{one},{out},{into}" for one, out, into in rows]
    state = page.post(
        f"{SESSION}/files", content="\n".join((HEADER, *lines)), headers={"X-File-Name": "a.csv"}
    ).json()
    path = f"{SESSION}/files/{state['files'][-1]['id']}"
    match = {"If-Match": f'"{state["revision"]}"'}
    assert page.patch(path, json={"account_id": account}, headers=match).is_success
    return path


@pytest.fixture
def food(page: TestClient) -> str:
    """Three rows. The first two can be confirmed, the last has no payee."""
    food = add_category(page, "Food")
    store = add_payee(page, "Store", text("store"))
    change(page, store, category_ids=[food])
    open_rows(page, ["STORE 1", "STORE 2", "OTHER"], add_account(page))
    return food


# --- The type follows the category (owner, 2026-12-23)

E, IN, T, N = CategoryKind.EXPENSE, CategoryKind.INCOME, CategoryKind.TRANSFER, CategoryKind.NEUTRAL
POSSIBLE, UNKNOWN = TransactionType.TRANSFER_CANDIDATE, TransactionType.UNKNOWN
EXPENSE, FEE = TransactionType.EXPENSE, TransactionType.FEE
REFUND, INCOME = TransactionType.REFUND, TransactionType.INCOME


@pytest.mark.parametrize("before", [POSSIBLE, UNKNOWN])
def test_a_category_sets_the_type_of_a_possible_transfer(before: TransactionType) -> None:
    for direction, expected in (
        (Direction.MONEY_IN, {E: REFUND, IN: INCOME, T: POSSIBLE, N: before}),
        (Direction.MONEY_OUT, {E: EXPENSE, IN: None, T: POSSIBLE, N: before}),
    ):
        assert {kind: type_with_category(before, kind, direction) for kind in expected} == expected


def test_all_other_types_are_strict() -> None:
    """So a refund never becomes income by choosing a category."""
    for before, kinds in ((EXPENSE, {E, N}), (FEE, {E}), (REFUND, {E}), (INCOME, {IN})):
        expected = {kind: before if kind in kinds else None for kind in CategoryKind}
        found = {
            kind: type_with_category(before, kind, Direction.MONEY_IN) for kind in CategoryKind
        }
        assert found == expected
    assert type_with_category(INCOME, IN, Direction.MONEY_OUT) is None


def test_a_zero_amount_says_nothing_about_the_direction() -> None:
    assert [type_with_category(UNKNOWN, kind, None) for kind in (E, IN, T, N)] == [
        UNKNOWN,
        UNKNOWN,
        POSSIBLE,
        UNKNOWN,
    ]


def test_money_between_friends(page: TestClient) -> None:
    """FIN-27: only the repayment lowers a spending category."""
    food = add_category(page, "Food")
    friends = add_category(page, "Friends", "transfer")
    pay = add_category(page, "Pay", "income")
    names = ("SEND SAM", "RECEIVE SAM", "RECEIVE A")
    sent, repaid, helped = (f"INTERAC E-TRANSFER {one}" for one in names)
    open_amounts(page, (sent, "50.00", ""), (repaid, "", "20.00"), (helped, "", "50.00"))
    sam = add_payee(page, "Sam", kind="person")
    assert {one["type"] for one in find(page)["rows"]} == {"transfer_candidate"}
    assert states(page) == ["needs_review"] * 3

    # The page shows this before the user confirms.
    assert row(page, repaid)["type_with_category"] == {
        "expense": "refund",
        "income": "income",
        "transfer": "transfer_candidate",
        "neutral": "transfer_candidate",
    }
    payee = {"id": sam["id"]}
    decide(page, [row(page, repaid)], "correct", payee=payee, category_id=food)
    decide(page, [row(page, sent), row(page, helped)], "correct", payee=payee, category_id=friends)

    assert [
        (one["decision"]["type"], one["decision"]["category"]["name"])
        for one in (row(page, sent), row(page, repaid), row(page, helped))
    ] == [("transfer_candidate", "Friends"), ("refund", "Food"), ("transfer_candidate", "Friends")]
    assert row(page, sent)["type_with_category"]["income"] is None
    assert refused(page, [row(page, sent)], "correct", category_id=pay) == "CATEGORY_DOES_NOT_SUIT"
    # Another category gives another type again, as long as the user did not choose the type.
    decide(page, [row(page, repaid)], "correct", category_id=friends)
    assert row(page, repaid)["decision"]["type"] == "transfer_candidate"


def test_the_type_to_offer_always_suits() -> None:
    for direction, expected in (
        (Direction.MONEY_IN, {E: REFUND, IN: INCOME, T: POSSIBLE, N: None}),
        (Direction.MONEY_OUT, {E: EXPENSE, IN: None, T: POSSIBLE, N: None}),
        (None, {E: None, IN: None, T: POSSIBLE, N: None}),
    ):
        offered = {kind: fitting_type(kind, direction) for kind in expected}
        assert offered == expected
        assert all(one is None or suits(one, kind, direction) for kind, one in offered.items())


def test_a_row_says_which_types_suit(page: TestClient) -> None:
    open_amounts(page, ("STORE", "1.00", ""), ("PAY", "", "1.00"))
    out, into = row(page, "STORE"), row(page, "PAY")
    assert set(out["suitable_types"]["expense"]) == {"expense", "fee", "refund"}
    assert out["suitable_types"]["income"] == []
    assert into["suitable_types"]["income"] == ["income"]
    assert out["fitting_type"]["transfer"] == "transfer_candidate"
    assert into["fitting_type"]["expense"] == "refund"


def test_a_row_shows_what_its_chosen_type_does(page: TestClient, food: str) -> None:
    """After the user chose the type, the category no longer gives another one."""
    transfer = add_category(page, "Between accounts", "transfer")
    rows = find(page)["rows"][:1]
    assert rows[0]["type_with_category"]["transfer"] is None
    decide(page, rows, "correct", type="transfer_candidate", category_id=transfer)
    after = find(page)["rows"][0]["type_with_category"]
    assert after == {
        "expense": None,
        "income": None,
        "transfer": "transfer_candidate",
        "neutral": "transfer_candidate",
    }
    assert refused(page, rows, "correct", category_id=food) == "CATEGORY_DOES_NOT_SUIT"
    # It also stays chosen after another correction.
    decide(page, rows, "correct", payee={"name": "Someone"})
    assert find(page)["rows"][0]["type_with_category"] == after


def test_rows_can_be_read_by_their_ids(page: TestClient, food: str) -> None:
    """The form needs its rows, also if they left the list."""
    first, _, last = find(page)["rows"]
    wanted = [first["id"], last["id"], "unknown"]
    assert [one["id"] for one in find(page, row_ids=wanted)["rows"]] == wanted[:2]
    assert page.post(f"{SESSION}/rows", json={"row_ids": []}).status_code == 422


def test_a_chosen_type_stays_with_another_category(page: TestClient, food: str) -> None:
    helper = add_category(page, "Helpers", "neutral")
    pay = add_category(page, "Pay", "income")
    first = row(page, "STORE 1")
    decide(page, [first], "correct", type="fee")
    assert row(page, "STORE 1")["decision"]["type"] == "fee"

    assert refused(page, [first], "correct", category_id=helper) == "CATEGORY_DOES_NOT_SUIT"
    decide(page, [first], "correct", type="expense", category_id=helper)
    assert refused(page, [first], "correct", type="unknown") == "ROW_NOT_COMPLETE"
    # Money out is never income, also if the user says so.
    assert (
        refused(page, [first], "correct", type="income", category_id=pay)
        == "CATEGORY_DOES_NOT_SUIT"
    )


def test_an_unknown_type_needs_a_choice_with_a_neutral_category(page: TestClient) -> None:
    helper = add_category(page, "Helpers", "neutral")
    open_amounts(page, ("NOTHING", "0.00", ""))
    nothing = row(page, "NOTHING")
    assert nothing["type"] == "unknown"
    name = {"name": "Example Bank"}

    values = {"payee": name, "category_id": helper}
    assert refused(page, [nothing], "correct", **values) == "ROW_NOT_COMPLETE"
    decide(page, [nothing], "correct", type="expense", **values)
    assert states(page) == ["confirmed"]


# --- Deciding


def test_rows_are_confirmed_together_as_they_are_shown(page: TestClient, food: str) -> None:
    rows = find(page)["rows"]
    assert [one["can_be_confirmed"] for one in rows] == [True, True, False]
    before = revision(page)

    done = decide(page, rows[:2], "confirm")

    assert done == {
        "revision": before + 1,
        "rows": 2,
        "undo_steps": 1,
        "became_ready": 0,
        "refunds_back": 0,
    }
    found = find(page)
    assert (found["revision"], found["undo_steps"]) == (before + 1, 1)
    assert states(page) == ["confirmed", "confirmed", "needs_review"]
    assert found["states"] == [
        {"state": "needs_review", "rows": 1},
        {"state": "confirmed", "rows": 2},
    ]
    first = found["rows"][0]
    assert first["decision"] == {
        "type": "expense",
        "payee": {"id": first["payee"]["candidates"][0]["id"], "name": "Store"},
        "category": {"id": food, "name": "Food", "parent_name": None},
    }
    assert not first["can_be_confirmed"]
    # The same again changes nothing, so it is no step.
    again = decide(page, rows[:2], "confirm")
    assert again == {**done, "rows": 0}


def test_several_rows_are_decided_completely_or_not_at_all(page: TestClient, food: str) -> None:
    """API-04."""
    rows = find(page)["rows"]
    assert refused(page, rows, "confirm") == "ROW_NOT_COMPLETE"
    assert refused(page, [*rows, {"id": "unknown"}], "leave_out") == "NOT_FOUND"
    decide(page, rows[1:2], "leave_out")
    assert refused(page, rows[:2], "confirm") == "ROW_CANNOT_BE_DECIDED"


def test_a_decision_needs_the_current_revision(page: TestClient, food: str) -> None:
    """API-03. A changed payee counts too."""
    rows = find(page)
    add_category(page, "Travel")
    body = {"row_ids": [rows["rows"][0]["id"]], "action": "confirm"}

    old = send(page, "decisions", body, at=rows["revision"])
    missing = page.post(f"{SESSION}/decisions", json=body)

    assert (old.status_code, old.json()["code"]) == (412, "OLD_REVISION")
    assert missing.status_code == 428
    assert set(states(page)) == {"needs_review"}
    decide(page, rows["rows"][:1], "confirm")
    assert send(page, "undo", None, at=rows["revision"]).status_code == 412
    assert states(page)[0] == "confirmed"


def test_a_correction_keeps_what_it_does_not_name(page: TestClient, food: str) -> None:
    snacks = add_category(page, "Snacks", parent=food)
    first = row(page, "STORE 1")

    decide(page, [first], "correct", category_id=snacks)
    decide(page, [first], "correct", payee={"name": "  Corner Shop "})

    assert row(page, "STORE 1")["decision"] == {
        "type": "expense",
        "payee": {"id": None, "name": "Corner Shop"},
        "category": {"id": snacks, "name": "Snacks", "parent_name": "Food"},
    }


def test_a_new_name_is_only_for_the_row(page: TestClient, food: str) -> None:
    payees = page.get("/api/v1/payees").json()
    other = row(page, "OTHER")

    decide(page, [other], "correct", payee={"name": "Corner Shop"}, category_id=food)

    assert page.get("/api/v1/payees").json() == payees
    assert find(page, text="corner")["found"] == 1
    assert find(page, has_payee=True)["found"] == 3
    # A saved payee is chosen by its ID, so that it is not there twice.
    assert refused(page, [other], "correct", payee={"name": " STORE"}) == "PAYEE_NAME_TAKEN"


def test_filters_use_what_the_user_confirmed(page: TestClient, food: str) -> None:
    travel = add_category(page, "Travel")
    hotel = add_payee(page, "Hotel")
    first = row(page, "STORE 1")
    decide(page, [first], "correct", payee={"id": hotel["id"]}, type="fee", category_id=travel)

    for wanted in (
        {"type": "fee"},
        {"payee_id": hotel["id"]},
        {"category_id": travel},
        {"text": "hotel"},
        {"state": "confirmed"},
    ):
        assert [one["id"] for one in find(page, **wanted)["rows"]] == [first["id"]]


def test_what_does_not_exist_or_is_archived_is_refused(page: TestClient, food: str) -> None:
    first = row(page, "STORE 1")
    old = add_category(page, "Old")
    path = f"/api/v1/categories/{old}"
    page.patch(path, json={"is_active": False}, headers={"If-Match": '"1"'})

    for values, code in (
        ({"category_id": "unknown"}, "UNKNOWN_CATEGORY"),
        ({"category_id": old}, "ARCHIVED_CATEGORY"),
        ({"payee": {"id": "unknown"}}, "NOT_FOUND"),
    ):
        assert refused(page, [first], "correct", **values) == code
    # A row that has the category already keeps it.
    decide(page, [first], "confirm")
    page.patch(f"/api/v1/categories/{food}", json={"is_active": False}, headers={"If-Match": '"1"'})
    decide(page, [first], "correct", payee={"name": "Corner Shop"})
    assert row(page, "STORE 1")["decision"]["category"]["id"] == food


@pytest.mark.parametrize(
    "wrong",
    [
        {"row_ids": []},
        {"action": "PRIVATE"},
        {"action": "correct"},
        {"category_id": "a"},
        {"action": "correct", "payee": {}},
        {"action": "correct", "payee": {"id": "a", "name": "PRIVATE"}},
        {"action": "correct", "payee": {"name": " "}},
        {"remember": True},
    ],
)
def test_a_wrong_decision_is_refused(page: TestClient, wrong: dict[str, object]) -> None:
    answer = send(page, "decisions", {"row_ids": ["a"], "action": "confirm", **wrong})
    assert answer.status_code == 422
    assert "PRIVATE" not in answer.text


def test_rows_are_left_out_put_back_and_marked(page: TestClient, food: str) -> None:
    rows = find(page)["rows"]
    decide(page, rows[:1], "confirm")
    decide(page, rows, "leave_out")
    assert states(page) == ["left_out"] * 3
    assert find(page)["rows"][0]["decision"] is None

    decide(page, rows, "put_back")
    assert states(page) == ["needs_review"] * 3  # also the one that was confirmed
    assert refused(page, rows, "put_back") == "ROW_CANNOT_BE_DECIDED"

    decide(page, rows, "unknown")
    assert states(page) == ["marked_unknown"] * 3
    decide(page, rows[:1], "confirm")
    assert states(page) == ["confirmed", "marked_unknown", "marked_unknown"]


def test_rows_before_the_changeover_date_are_not_decided(page: TestClient, food: str) -> None:
    rows = find(page)["rows"]
    decide(page, rows[:1], "confirm")
    account = f"/api/v1/accounts/{rows[0]['account_id']}"
    later = {"changeover_date": "2026-12-01"}
    assert page.patch(account, json=later, headers={"If-Match": '"1"'}).is_success

    # The export leaves out the first one too, because of its date (M5-02).
    assert states(page) == ["confirmed", "before_changeover", "before_changeover"]
    for action in ("confirm", "leave_out", "unknown", "put_back"):
        assert refused(page, rows[1:2], action) == "ROW_CANNOT_BE_DECIDED"

    # The page counts the first one separately.
    answer = find(page)
    assert [one["is_before_changeover"] for one in answer["rows"]] == [True] * 3
    assert answer["confirmed_before_changeover"] == 1
    assert find(page, is_before_changeover=False)["found"] == 0
    assert find(page, is_before_changeover=True, state="confirmed")["found"] == 1


def test_only_confirmed_rows_before_the_changeover_date_are_counted(
    page: TestClient, food: str
) -> None:
    rows = find(page)["rows"]
    assert find(page)["confirmed_before_changeover"] == 0
    decide(page, rows[:1], "confirm")
    assert find(page)["confirmed_before_changeover"] == 0  # the account has no such date
    assert find(page, is_before_changeover=False, state="confirmed")["found"] == 1


# --- What the user decided stays


def test_changed_settings_never_change_what_the_user_decided(page: TestClient, food: str) -> None:
    """CE-12."""
    travel = add_category(page, "Travel")
    rows = find(page)["rows"]
    decide(page, rows[:1], "confirm")
    decide(page, rows[1:2], "leave_out")
    decide(page, rows[2:], "unknown")
    before = [(one["state"], one["decision"]) for one in find(page)["rows"]]

    (store,) = page.get("/api/v1/payees").json()
    change(page, store, category_ids=[travel], ask_each_time=True)
    add_payee(page, "Exact", text("store 1", "exact"), text("other"))
    account = f"/api/v1/accounts/{rows[0]['account_id']}"
    page.patch(account, json={"institution": "Another"}, headers={"If-Match": '"1"'})

    found = find(page)["rows"]
    assert found[0]["payee"]["candidates"][0]["name"] == "Exact"  # what the program thinks now
    assert [(one["state"], one["decision"]) for one in found] == before


def test_a_confirmed_payee_or_category_cannot_be_deleted(page: TestClient) -> None:
    account = add_account(page)
    open_rows(page, ["STORE"], account)
    category, payee = add_category(page, "Food"), add_payee(page, "Store")
    rows = find(page)["rows"]
    decide(page, rows, "correct", payee={"id": payee["id"]}, category_id=category)

    for address in (f"payees/{payee['id']}", f"categories/{category}"):
        answer = delete(page, address, 1)
        assert (answer.status_code, answer.json()["code"]) == (409, "CONFIRMED_ROWS_USE_IT")
    assert states(page) == ["confirmed"]

    decide(page, rows, "leave_out")
    for address in (f"payees/{payee['id']}", f"categories/{category}"):
        assert delete(page, address, 1).status_code == 204


def test_a_merge_gives_confirmed_rows_the_category_that_stays(page: TestClient, food: str) -> None:
    groceries = add_category(page, "Groceries")
    rows = find(page)["rows"]
    decide(page, rows[:2], "confirm")
    decide(page, rows[1:2], "leave_out")

    merged = page.post(
        f"/api/v1/categories/{food}/merge",
        json={"into_id": groceries},
        headers={"If-Match": '"1"'},
    )

    assert merged.is_success
    first = find(page)["rows"][0]
    assert (first["state"], first["decision"]["category"]["id"]) == ("confirmed", groceries)
    # An older step also uses the category that stays.
    assert undo(page)["returned"] == 0
    second = find(page)["rows"][1]
    assert (second["state"], second["decision"]["category"]["id"]) == ("confirmed", groceries)


def test_a_refused_merge_changes_no_decision(page: TestClient, food: str) -> None:
    pay = add_category(page, "Pay", "income")
    decide(page, find(page)["rows"][:1], "confirm")
    before = find(page)

    answer = page.post(
        f"/api/v1/categories/{food}/merge", json={"into_id": pay}, headers={"If-Match": '"1"'}
    )

    assert answer.status_code == 409
    assert find(page) == before


# --- Undo


def test_undo_takes_back_one_step_after_another(page: TestClient, food: str) -> None:
    """CE-14. Confirming many rows is one step."""
    rows = find(page)["rows"]
    seen = [states(page)]
    for action, some in (("confirm", rows[:2]), ("leave_out", rows[1:]), ("put_back", rows[2:])):
        decide(page, some, action)
        seen.append(states(page))

    for left in (2, 1, 0):
        before = revision(page)
        done = undo(page)
        assert done == {
            "revision": before + 1,
            "rows": [2, 2, 1][left],
            "undo_steps": left,
            "returned": 0,
            "refunds_back": 0,
            "choice": None,
        }
        assert states(page) == seen[left]
    assert find(page)["rows"] == rows
    assert send(page, "undo", None).json()["code"] == "NOTHING_TO_UNDO"


@pytest.mark.parametrize("what", ["payee", "category"])
def test_undo_does_not_bring_back_what_was_deleted(page: TestClient, what: str) -> None:
    open_rows(page, ["STORE", "OTHER"], add_account(page))
    category, payee = add_category(page, "Food"), add_payee(page, "Store")
    other = {"payee": {"name": "Someone"}, "category_id": add_category(page, "Travel")}
    first, second = find(page)["rows"]
    decide(page, [first], "correct", payee={"id": payee["id"]}, category_id=category)
    decide(page, [second], "correct", **other)
    decide(page, [first, second], "leave_out")
    address = f"payees/{payee['id']}" if what == "payee" else f"categories/{category}"
    assert delete(page, address, 1).status_code == 204

    done = undo(page)

    assert (done["rows"], done["returned"]) == (2, 1)
    first, second = find(page)["rows"]
    assert (first["state"], first["returned_because"]) == ("needs_review", f"{what}_deleted")
    assert (second["state"], second["returned_because"]) == ("confirmed", None)
    # The next decision makes the reason unnecessary.
    decide(page, [first], "correct", **other)
    assert find(page)["rows"][0]["returned_because"] is None


def test_only_the_latest_steps_can_be_taken_back(page: TestClient, food: str) -> None:
    first = find(page)["rows"][:1]
    for _ in range(UNDO_STEPS // 2 + 1):
        decide(page, first, "leave_out")
        done = decide(page, first, "put_back")
    assert done["undo_steps"] == UNDO_STEPS


# --- Files


def test_decisions_last_as_long_as_a_file_has_the_row(page: TestClient, food: str) -> None:
    rows = find(page)["rows"]
    account = rows[0]["account_id"]
    second = open_rows(page, ["STORE 1", "MORE"], account)
    decide(page, find(page)["rows"], "leave_out")

    def own() -> list[int]:
        files = page.get(SESSION).json()["files"]
        return [one["own_decisions"] for one in files]

    assert own() == [2, 1]  # both files contain the first row
    first = page.get(SESSION).json()["files"][0]["id"]
    assert page.delete(
        f"{SESSION}/files/{first}", headers={"If-Match": f'"{revision(page)}"'}
    ).is_success
    assert (own(), states(page)) == ([2], ["left_out"] * 2)
    # The step now has only the rows that are still open.
    assert undo(page)["rows"] == 2
    assert own() == [0]

    decide(page, find(page)["rows"], "leave_out")
    other = {"account_id": add_account(page, "two")}
    match = {"If-Match": f'"{revision(page)}"'}
    assert page.patch(second, json=other, headers=match).is_success
    assert (own(), states(page), find(page)["undo_steps"]) == ([0], ["needs_review"] * 2, 0)

    decide(page, find(page)["rows"], "leave_out")
    decide(page, find(page)["rows"][:1], "put_back")
    assert own() == [1]  # nothing is lost for the row that was put back
    # Opened again, the file is as new.
    match = {"If-Match": f'"{revision(page)}"'}
    assert page.delete(second, headers=match).is_success
    open_rows(page, ["STORE 1", "MORE"], other["account_id"])
    assert states(page) == ["needs_review"] * 2


def test_finishing_forgets_all_decisions(page: TestClient, food: str) -> None:
    decide(page, find(page)["rows"], "leave_out")
    page.delete(SESSION, headers={"If-Match": f'"{revision(page)}"'})
    assert find(page)["undo_steps"] == 0


def test_settings_that_change_during_a_decision_stop_it(
    local_settings: UserSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    account = local_settings.add_account(NewAccount("example-one", "One", "", "CAD"))
    session = new_session(local_settings)
    state = session.open("a.csv", f"{HEADER}\n10/02/2026,STORE,1.00,\n".encode())
    session.set_account(state.files[0].file.id, account.id, state.revision)
    before = session.review()

    def review_and_change() -> Review:
        local_settings.add_category(NewCategory("Food", kind=CategoryKind.EXPENSE))
        return before

    with monkeypatch.context() as patched:
        patched.setattr(session, "review", review_and_change)
        with pytest.raises(OldRevisionError):
            session.decide([before.rows[0].id], Action.LEAVE_OUT, Correction(), before.revision)

    assert session.review().rows[0].state is RowState.NEEDS_REVIEW


def test_repr_shows_no_name() -> None:
    """An error message can contain repr()."""
    for one in (
        Correction(payee_name="PRIVATE"),
        Decision(RowState.CONFIRMED, payee_name="PRIVATE"),
    ):
        assert "PRIVATE" not in repr(one)
