"""Deleting an "always" choice and bringing it back (Engine Design 8.1). All names are invented."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters import payee_default_table
from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.categories import NewCategory
from transaction_classification.application.payee_defaults import (
    NewPayeeDefault,
    PayeeDefaultNotFoundError,
)
from transaction_classification.application.payees import NewPayee, PayeeKind
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.types import Direction, TransactionType

from .conftest import new_session
from .test_always import DEFAULTS, choose
from .test_decisions import decide, delete, open_amounts, row, states
from .test_review import add_category
from .test_row_payees import add_payee, text

ROWS = [("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""), ("STORE 3", "", "7.00")]


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The day of the test. A test can change it."""
    day = ["2025-11-30"]
    monkeypatch.setattr(payee_default_table, "_today", lambda: day[0])
    return day


@pytest.fixture
def food(page: TestClient) -> str:
    """A category."""
    return add_category(page, "Food")


@pytest.fixture
def store(page: TestClient) -> dict[str, Any]:
    """A payee with two kinds of rows, among them one that looks like a transfer."""
    return add_payee(page, "Store", text("store"), text("interac e-transfer send store"))


def choices(page: TestClient) -> list[dict[str, Any]]:
    """Return all choices without the revision of the payee, which grows with each change."""
    every = page.get(DEFAULTS).json()
    return [{name: one[name] for name in one if name != "payee_revision"} for one in every]


def payee_revision(page: TestClient) -> int:
    (payee,) = page.get("/api/v1/payees").json()
    return int(payee["revision"])


def remove(page: TestClient, choice: dict[str, Any]) -> Any:  # noqa: ANN401
    return delete(page, f"payee-defaults/{choice['id']}", payee_revision(page)).json()


def bring_back(page: TestClient, choice: dict[str, Any]) -> tuple[int, Any]:
    answer = page.post(f"{DEFAULTS}/{choice['id']}/bring-back")
    return answer.status_code, answer.json().get("code", answer.json())


@pytest.mark.parametrize("is_active", [True, False])
def test_a_choice_comes_back_exactly_as_it_was(
    page: TestClient, store: dict[str, Any], food: str, today: list[str], *, is_active: bool
) -> None:
    open_amounts(page, *ROWS)
    account = row(page, "STORE 1")["account_id"]
    choice = choose(
        page, store, food, account_id=account, type="fee", layout_type="transfer_candidate"
    )
    other = choose(page, store, food, direction="money_in", type="refund")
    match = {"If-Match": f'"{payee_revision(page)}"'}
    path = f"{DEFAULTS}/{choice['id']}"
    assert page.patch(path, json={"is_active": is_active}, headers=match).is_success
    # Archived by now, so it could not be chosen any more.
    path = f"/api/v1/categories/{food}"
    first = {"If-Match": '"1"'}
    assert page.patch(path, json={"is_active": False}, headers=first).is_success
    before, revision = choices(page), payee_revision(page)
    today[0] = "2026-02-01"

    remove(page, choice)
    assert [one["id"] for one in choices(page)] == [other["id"]]
    assert bring_back(page, choice)[0] == 200

    assert choices(page) == before
    (back,) = [one for one in before if one["id"] == choice["id"]]
    assert back["created_on"] == "2025-11-30"
    assert (back["layout_type"], back["is_active"]) == ("transfer_candidate", is_active)
    assert payee_revision(page) == revision + 2  # an old tab notices both
    assert bring_back(page, choice) == (404, "NOT_FOUND")  # only once


def test_the_answers_count_the_rows(page: TestClient, store: dict[str, Any], food: str) -> None:
    """Only rows that change: not a confirmed one, and not money in."""
    open_amounts(page, *ROWS, ("STORE 4", "8.00", ""))
    choice = choose(page, store, food)
    decide(page, [row(page, "STORE 1")], "correct", category_id=food)
    assert states(page) == ["confirmed", "ready", "needs_review", "ready"]

    assert remove(page, choice) == {"rows_back_to_review": 2, "became_ready": 0, "back_because": []}
    assert states(page) == ["confirmed", "needs_review", "needs_review", "needs_review"]

    status, back = bring_back(page, choice)
    assert (status, back["rows_back_to_review"], back["became_ready"]) == (200, 0, 2)
    assert back["id"] == choice["id"]  # the whole choice, for the reason
    assert states(page) == ["confirmed", "ready", "needs_review", "ready"]


def test_rows_that_another_choice_keeps_ready_do_not_count(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    open_amounts(page, *ROWS)
    choose(page, store, food)
    account = row(page, "STORE 1")["account_id"]
    only = choose(page, store, add_category(page, "Fun"), account_id=account)

    assert remove(page, only) == {"rows_back_to_review": 0, "became_ready": 0, "back_because": []}
    assert row(page, "STORE 1")["choice"]["category"]["name"] == "Food"


def test_a_newer_choice_is_not_overwritten(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    choice = choose(page, store, food)
    remove(page, choice)
    newer = choose(page, store, add_category(page, "Fun"))
    before = choices(page), payee_revision(page)

    assert bring_back(page, choice) == (409, "CHOICE_EXISTS")

    assert (choices(page), payee_revision(page)) == before
    # It is still possible once the newer one is gone, and that one can come back too.
    remove(page, newer)
    assert bring_back(page, choice)[0] == 200
    assert bring_back(page, newer) == (409, "CHOICE_EXISTS")


def test_several_deleted_choices_come_back_in_any_order(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    both = [choose(page, store, food), choose(page, store, food, direction="money_in")]
    before = choices(page)
    for one in both:
        remove(page, one)
    for one in both:
        assert bring_back(page, one)[0] == 200
    assert choices(page) == before


def test_a_merged_category_counts_and_a_deleted_one_does_not(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    fun, more = add_category(page, "Fun"), add_category(page, "More")
    merged = choose(page, store, fun)
    gone = choose(page, store, more, direction="money_in", type="refund")
    remove(page, merged)
    remove(page, gone)
    path = f"/api/v1/categories/{fun}/merge"
    assert page.post(path, json={"into_id": food}, headers={"If-Match": '"1"'}).is_success
    assert delete(page, f"categories/{more}", 1).is_success

    assert bring_back(page, merged)[0] == 200
    assert bring_back(page, gone) == (409, "UNKNOWN_CATEGORY")
    assert [one["category_id"] for one in choices(page)] == [food]


def test_a_deleted_payee_takes_its_deleted_choices_along(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    choice = choose(page, store, food)
    remove(page, choice)
    assert delete(page, f"payees/{store['id']}", payee_revision(page)).is_success

    assert bring_back(page, choice) == (404, "NOT_FOUND")


def test_a_deleted_payee_leaves_no_choice_in_memory(local_settings: UserSettings) -> None:
    """Only those of this payee are forgotten."""
    session = new_session(local_settings)
    food = local_settings.add_category(NewCategory("Food", kind=CategoryKind.EXPENSE))
    saved = []
    for name in ("Store", "Other"):
        payee = local_settings.add_payee(NewPayee(name, PayeeKind.MERCHANT))
        out, spending = Direction.MONEY_OUT, TransactionType.EXPENSE
        new = NewPayeeDefault(payee.id, out, None, spending, food.id, spending)
        saved.append(local_settings.save_payee_default(1, new))
        session.delete_choice(saved[-1].id, 2)
    store, other = saved
    assert store.id in str(vars(session))

    session.delete_payee(store.payee_id, 3)

    assert store.id not in str(vars(session))
    assert store.payee_id not in str(vars(session))
    with pytest.raises(PayeeDefaultNotFoundError):
        session.bring_back_choice(store.id)
    session.bring_back_choice(other.id)
    assert [one.id for one in local_settings.payee_defaults()] == [other.id]


def switch(page: TestClient, choice: dict[str, Any], *, is_active: bool) -> tuple[int, int]:
    """Return how many rows went back to review, and how many are ready now."""
    match = {"If-Match": f'"{payee_revision(page)}"'}
    path = f"{DEFAULTS}/{choice['id']}"
    answer = page.patch(path, json={"is_active": is_active}, headers=match).json()
    return answer["rows_back_to_review"], answer["became_ready"]


def test_switching_counts_the_rows(page: TestClient, store: dict[str, Any], food: str) -> None:
    open_amounts(page, *ROWS, ("STORE 4", "8.00", ""))
    choice = choose(page, store, food)
    decide(page, [row(page, "STORE 1")], "correct", category_id=food)

    assert switch(page, choice, is_active=False) == (2, 0)
    assert switch(page, choice, is_active=False) == (0, 0)
    assert switch(page, choice, is_active=True) == (0, 2)


def test_switching_on_can_send_rows_back(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """The one for the account is stronger than the one for all, also if it makes nothing ready."""
    open_amounts(page, *ROWS)
    choose(page, store, food)
    fun = add_category(page, "Fun")
    only = choose(page, store, fun, account_id=row(page, "STORE 1")["account_id"])
    path = f"/api/v1/categories/{fun}"
    assert page.patch(path, json={"is_active": False}, headers={"If-Match": '"1"'}).is_success

    assert switch(page, only, is_active=False) == (0, 2)
    assert switch(page, only, is_active=True) == (2, 0)
    assert row(page, "STORE 1")["choice"]["effect"] == "archived"

    # The same for deleting it and bringing it back.
    assert remove(page, only) == {"rows_back_to_review": 0, "became_ready": 2, "back_because": []}
    back = bring_back(page, only)[1]
    assert (back["rows_back_to_review"], back["became_ready"]) == (2, 0)
    assert back["back_because"] == ["archived"]


def test_another_type_can_send_rows_back_too(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """The page names the reasons. The third one is a transfer, see below."""
    transfer = "INTERAC E-TRANSFER SEND STORE"
    open_amounts(page, *ROWS, (transfer, "9.00", ""))
    choose(page, store, food, layout_type="transfer_candidate")
    account = row(page, "STORE 1")["account_id"]
    only = choose(page, store, food, account_id=account)

    assert switch(page, only, is_active=False) == (0, 1)
    assert switch(page, only, is_active=True) == (1, 0)
    assert row(page, transfer)["choice"]["effect"] == "other_type"


def test_saving_another_type_counts_the_rows_too(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """The layout says that the last row can be a transfer."""
    choice = choose(page, store, food)
    open_amounts(page, *ROWS, ("INTERAC E-TRANSFER SEND STORE", "9.00", ""))
    move = add_category(page, "Savings", kind="transfer")
    path = f"{DEFAULTS}/{choice['id']}"

    def save(**values: str) -> tuple[int, int]:
        match = {"If-Match": f'"{payee_revision(page)}"'}
        answer = page.patch(path, json=values, headers=match).json()
        return answer["rows_back_to_review"], answer["became_ready"]

    assert states(page) == ["ready", "ready", "needs_review", "needs_review"]
    # The e-transfer is ready. The two others are transfers now, and wait for their other side.
    assert save(type="transfer_candidate", category_id=move) == (2, 1)
    assert save(type="expense", category_id=food) == (1, 2)


def test_a_refused_deletion_offers_nothing(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    choice = choose(page, store, food)
    assert delete(page, f"payee-defaults/{choice['id']}", 1).status_code == 412
    assert bring_back(page, choice) == (404, "NOT_FOUND")
