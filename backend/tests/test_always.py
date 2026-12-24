"""What "always" choices do to open rows: CE-23, CE-28 and FIN-16. All rows are invented."""

from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.review import review
from transaction_classification.application.settings import NewAccount
from transaction_classification.core.choices import ChoiceEffect, effect_of_choice
from transaction_classification.core.review import RowState
from transaction_classification.core.types import (
    Direction,
    TransactionType,
    TypeDecision,
    TypeSource,
)

from .conftest import new_session
from .test_decisions import decide, delete, open_amounts, refused, row, states, undo
from .test_review import add_category, find
from .test_row_payees import add_payee, change, text

DEFAULTS = "/api/v1/payee-defaults"
TRANSFER = "INTERAC E-TRANSFER SEND STORE"

SPENDING, FEE = TransactionType.EXPENSE, TransactionType.FEE
REFUND, POSSIBLE = TransactionType.REFUND, TransactionType.TRANSFER_CANDIDATE
UNKNOWN = TransactionType.UNKNOWN


def choose(page: TestClient, payee: dict[str, Any], category: str, **other: object) -> Any:  # noqa: ANN401
    """Save a choice for money out and all accounts, unless something else is said."""
    (now,) = [one for one in page.get("/api/v1/payees").json() if one["id"] == payee["id"]]
    new = {
        "payee_id": payee["id"],
        "direction": "money_out",
        "account_id": None,
        "type": "expense",
        "category_id": category,
        "layout_type": "expense",
    }
    match = {"If-Match": f'"{now["revision"]}"'}
    answer = page.post(DEFAULTS, json={**new, **other}, headers=match)
    assert answer.status_code == 201, answer.json()
    return answer.json()


@pytest.fixture
def food(page: TestClient) -> str:
    """A category."""
    return add_category(page, "Food")


@pytest.fixture
def store(page: TestClient) -> dict[str, Any]:
    """A payee with two kinds of rows, among them one that looks like a transfer."""
    return add_payee(page, "Store", text("store"), text("interac e-transfer send store"))


def shown(one: dict[str, Any]) -> tuple[str, str | None]:
    """Return the state, and what the choice does."""
    return one["state"], one["choice"] and one["choice"]["effect"]


# --- What a choice does


@pytest.mark.parametrize(
    ("found", "chosen", "made_for", "is_other"),
    [
        (SPENDING, SPENDING, SPENDING, False),
        (POSSIBLE, SPENDING, SPENDING, True),
        (POSSIBLE, SPENDING, UNKNOWN, True),
        (REFUND, SPENDING, SPENDING, True),
        (FEE, SPENDING, SPENDING, True),
        # Made for such a row, for example a rent paid by e-transfer.
        (POSSIBLE, SPENDING, POSSIBLE, False),
        # The layout says the same as the user.
        (FEE, FEE, SPENDING, False),
        (UNKNOWN, SPENDING, POSSIBLE, False),
    ],
)
def test_a_choice_does_not_hide_another_type(
    found: TransactionType, chosen: TransactionType, made_for: TransactionType, is_other: bool
) -> None:
    def effect(source: TypeSource, *, is_archived: bool = False, asks: bool = False) -> str:
        decision = TypeDecision(found, source, Direction.MONEY_OUT)
        return effect_of_choice(
            decision, chosen, made_for, is_archived=is_archived, asks_each_time=asks
        )

    pattern = TypeSource.PROFILE_PATTERN
    assert effect(pattern) == (ChoiceEffect.OTHER_TYPE if is_other else ChoiceEffect.READY)
    asked = ChoiceEffect.OTHER_TYPE if is_other else ChoiceEffect.ASKS_EACH_TIME
    assert effect(pattern, asks=True) == asked
    # An assumed type says nothing about the row.
    assert effect(TypeSource.FALLBACK) == ChoiceEffect.READY
    assert effect(pattern, is_archived=True, asks=True) == ChoiceEffect.ARCHIVED


# --- Ready rows


def test_later_rows_are_ready(page: TestClient, store: dict[str, Any], food: str) -> None:
    """CE-23: also in a file that is opened afterwards, and money in is something else."""
    change(page, store, category_ids=[add_category(page, "Other")])
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "", "5.00"), ("ELSE", "5.00", ""))
    assert [shown(one) for one in find(page)["rows"]] == [("needs_review", None)] * 3

    choice = choose(page, store, food)

    ready = row(page, "STORE 1")
    assert [shown(one) for one in find(page)["rows"]] == [
        ("ready", "ready"),
        ("needs_review", None),
        ("needs_review", None),
    ]
    assert ready["choice"] == {
        "id": choice["id"],
        "type": "expense",
        "category": {"id": food, "name": "Food", "parent_name": None},
        "is_for_account": False,
        "created_on": choice["created_on"],
        "effect": "ready",
    }
    # Stronger than the possible category of the payee.
    assert (ready["category"]["reason"], len(ready["category"]["candidates"])) == (
        "payee_default",
        1,
    )
    assert ready["can_be_confirmed"] is False  # nothing is left to agree to
    assert {"state": "ready", "rows": 1} in find(page)["states"]
    assert [one["id"] for one in find(page, state="ready", category_id=food)["rows"]] == [
        ready["id"]
    ]


def test_a_choice_can_be_switched_off(page: TestClient, store: dict[str, Any], food: str) -> None:
    """CE-23. Switching it on again, or deleting it, works at once too."""
    open_amounts(page, ("STORE 1", "5.00", ""))
    choice = choose(page, store, food)
    path = f"{DEFAULTS}/{choice['id']}"
    seen = []
    for number, is_active in ((2, False), (3, True)):
        match = {"If-Match": f'"{number}"'}
        assert page.patch(path, json={"is_active": is_active}, headers=match).is_success
        seen.append(states(page))
    deleted = delete(page, f"payee-defaults/{choice['id']}", 4).json()
    assert deleted == {"rows_back_to_review": 1, "became_ready": 0, "back_because": []}
    assert [*seen, states(page)] == [["needs_review"], ["ready"], ["needs_review"]]


def test_a_choice_for_the_account_is_stronger(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    fun = add_category(page, "Fun")
    open_amounts(page, ("STORE 1", "5.00", ""))
    account = row(page, "STORE 1")["account_id"]
    other = page.post(
        "/api/v1/accounts",
        json={"reference_key": "example-two", "name": "Two", "currency_code": "CAD"},
    ).json()["id"]
    choose(page, store, fun, account_id=other)
    assert states(page) == ["needs_review"]

    choose(page, store, food)
    only = choose(page, store, fun, account_id=account)

    choice = row(page, "STORE 1")["choice"]
    assert (choice["category"]["name"], choice["is_for_account"]) == ("Fun", True)
    match = {"If-Match": f'"{only["payee_revision"]}"'}
    page.patch(f"{DEFAULTS}/{only['id']}", json={"is_active": False}, headers=match)
    assert row(page, "STORE 1")["choice"]["category"]["name"] == "Food"


def test_several_choices_in_a_row_need_only_the_revision_of_the_last_answer(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """The page takes over each new revision, so its own changes never cause a refusal."""
    number = store["revision"]
    for direction, row_type in (
        ("money_out", "expense"),
        ("money_in", "refund"),
        ("money_out", "fee"),
    ):
        new = {
            "payee_id": store["id"],
            "direction": direction,
            "account_id": None,
            "type": row_type,
            "category_id": food,
            "layout_type": row_type,
        }
        answer = page.post(DEFAULTS, json=new, headers={"If-Match": f'"{number}"'})
        assert answer.status_code == 201
        number = answer.json()["payee_revision"]
        assert answer.headers["ETag"] == f'"{number}"'
    assert [one["type"] for one in page.get(DEFAULTS).json()] == ["fee", "refund"]


# --- Only filled in


def test_a_row_of_another_type_is_only_filled_in(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """The user can still confirm it, and then it is what the user chose."""
    choose(page, store, food)
    open_amounts(page, ("STORE 1", "5.00", ""), (TRANSFER, "9.00", ""))

    other = row(page, TRANSFER)

    assert shown(other) == ("needs_review", "other_type")
    assert (other["type"], other["choice"]["type"]) == ("transfer_candidate", "expense")
    assert other["can_be_confirmed"] is True
    assert find(page, type="expense")["found"] == 2  # as it is shown
    decide(page, [other], "confirm")
    confirmed = row(page, TRANSFER)["decision"]
    assert (confirmed["type"], confirmed["category"]["name"]) == ("expense", "Food")


def test_a_choice_that_was_made_for_a_transfer_makes_the_next_one_ready(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    choose(page, store, food, layout_type="transfer_candidate")
    open_amounts(page, (TRANSFER, "9.00", ""))
    assert shown(row(page, TRANSFER)) == ("ready", "ready")


def test_a_payee_that_is_asked_about_gets_only_a_default(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """CE-28."""
    fun = add_category(page, "Fun")
    change(page, store, ask_each_time=True)
    open_amounts(page, *((f"STORE {number}", "5.00", "") for number in (1, 2, 3)))
    assert row(page, "STORE 1")["choice"] is None  # without a default, nothing is filled in

    choice = choose(page, store, food)
    first, second, _ = find(page)["rows"]
    assert {shown(one) for one in find(page)["rows"]} == {("needs_review", "asks_each_time")}

    decide(page, [first], "confirm")
    decide(page, [second], "correct", category_id=fun)  # changes only this row

    decided = [one["decision"] and one["decision"]["category"]["name"] for one in rows(page)]
    assert decided == ["Food", "Fun", None]
    assert shown(rows(page)[2]) == ("needs_review", "asks_each_time")
    assert page.get(DEFAULTS).json() == [choice]


def rows(page: TestClient) -> list[dict[str, Any]]:
    return cast("list[dict[str, Any]]", find(page)["rows"])


def test_an_archived_category_makes_nothing_ready(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    fun = add_category(page, "Fun")
    change(page, store, category_ids=[fun])
    choose(page, store, food, type="fee")
    match = {"If-Match": '"1"'}
    page.patch(f"/api/v1/categories/{food}", json={"is_active": False}, headers=match)
    open_amounts(page, ("STORE 1", "5.00", ""))

    one = row(page, "STORE 1")

    assert shown(one) == ("needs_review", "archived")
    assert one["choice"]["category"]["name"] == "Food"
    assert one["category"]["reason"] == "one_possible"  # as if there were no choice
    decide(page, [one], "confirm")
    confirmed = row(page, "STORE 1")["decision"]
    assert (confirmed["type"], confirmed["category"]["name"]) == ("expense", "Fun")


# --- Together with decisions


def test_a_new_choice_never_changes_what_the_user_decided(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """CE-12."""
    fun = add_category(page, "Fun")
    change(page, store, category_ids=[fun])
    open_amounts(page, *((f"STORE {number}", "5.00", "") for number in (1, 2, 3, 4)))
    first, second, third, _ = rows(page)
    decide(page, [first], "confirm")
    decide(page, [second], "leave_out")
    decide(page, [third], "unknown")

    choose(page, store, food)

    assert states(page) == ["confirmed", "left_out", "marked_unknown", "ready"]
    assert rows(page)[0]["decision"]["category"]["name"] == "Fun"


def test_a_ready_row_can_still_be_decided(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    fun = add_category(page, "Fun")
    choose(page, store, food)
    open_amounts(page, *((f"STORE {number}", "5.00", "") for number in (1, 2, 3)))
    first, second, third = rows(page)
    decide(page, [first], "correct", category_id=fun)
    decide(page, [second], "leave_out")
    decide(page, [third], "unknown")
    assert states(page) == ["confirmed", "left_out", "marked_unknown"]

    # Nothing is left of these decisions, so the choice counts again.
    undo(page)
    decide(page, [second], "put_back")
    assert states(page) == ["confirmed", "ready", "ready"]


def test_a_row_that_undo_could_not_restore_waits_for_the_user(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """The user had decided something else about it, so a choice alone is not enough."""
    fun = add_category(page, "Fun")
    choose(page, store, food)
    open_amounts(page, ("STORE 1", "5.00", ""))
    decide(page, rows(page), "correct", category_id=fun)
    decide(page, rows(page), "leave_out")
    assert delete(page, f"categories/{fun}", 1).status_code == 204

    undo(page)

    (one,) = rows(page)
    assert (one["state"], one["returned_because"]) == ("needs_review", "category_deleted")
    assert one["can_be_confirmed"] is True


def test_another_category_uses_the_chosen_type_only_if_it_suits(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    travel = add_category(page, "Travel")
    moved = add_category(page, "Moved", "transfer")
    pay = add_category(page, "Pay", "income")
    choose(page, store, food, type="fee")
    open_amounts(page, (TRANSFER, "9.00", ""), ("STORE 1", "5.00", ""))

    assert row(page, TRANSFER)["type_with_category"] == {
        "expense": "fee",
        "income": None,
        "transfer": "transfer_candidate",
        "neutral": "transfer_candidate",
    }
    decide(page, [row(page, "STORE 1")], "correct", category_id=travel)
    assert row(page, "STORE 1")["decision"]["type"] == "fee"
    decide(page, [row(page, TRANSFER)], "correct", category_id=moved)
    assert row(page, TRANSFER)["decision"]["type"] == "transfer_candidate"
    assert refused(page, [row(page, TRANSFER)], "correct", category_id=pay) == (
        "CATEGORY_DOES_NOT_SUIT"
    )


def test_a_merge_keeps_rows_ready(page: TestClient, store: dict[str, Any], food: str) -> None:
    fun = add_category(page, "Fun")
    choose(page, store, food)
    open_amounts(page, ("STORE 1", "5.00", ""))
    match = {"If-Match": '"1"'}
    assert page.post(
        f"/api/v1/categories/{food}/merge", json={"into_id": fun}, headers=match
    ).is_success
    one = row(page, "STORE 1")
    assert (one["state"], one["choice"]["category"]["name"]) == ("ready", "Fun")


def test_rows_before_the_changeover_date_are_never_ready(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    choose(page, store, food)
    open_amounts(page, ("STORE 1", "5.00", ""))
    account = f"/api/v1/accounts/{rows(page)[0]['account_id']}"
    match = {"If-Match": '"1"'}
    page.patch(account, json={"changeover_date": "2026-12-01"}, headers=match)
    assert states(page) == ["before_changeover"]


def test_a_choice_whose_category_was_deleted_a_moment_ago_does_nothing(
    page: TestClient, local_settings: UserSettings, store: dict[str, Any], food: str
) -> None:
    """Choices and categories are read one after the other, so they can differ for a moment."""
    choose(page, store, food)
    session = new_session(local_settings)
    account = local_settings.add_account(NewAccount("example-one", "One", "", "CAD"))
    content = b"Date,Transaction Details,Funds Out,Funds In\n10/02/2026,STORE,1.00,\n"
    state = session.open("a.csv", content)
    session.set_account(state.files[0].file.id, account.id, state.revision)
    opened = session.review().rows
    assert opened[0].state is RowState.READY

    payees, choices = local_settings.payees(), local_settings.payee_defaults()
    found = review(1, opened, payees, [account], [], defaults=choices)

    assert (found.rows[0].state, found.rows[0].choice) == (RowState.NEEDS_REVIEW, None)
