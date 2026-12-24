"""What a refund pays back: FIN-28 (Engine Design 8.2). All names are invented."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.core.review import (
    CategoryReason,
    Purchase,
    RowCategory,
    purchase_paid_back,
)

from .test_always import DEFAULTS, choose
from .test_bank_categories import MAPPINGS
from .test_bring_back import payee_revision, switch
from .test_decisions import decide, open_amounts, row, undo
from .test_review import add_category
from .test_row_payees import add_payee, change, text

BUY, REFUND = "POS MERCHANDISE STORE", "POS REFUND STORE"


@pytest.fixture
def food(page: TestClient) -> str:
    """A category for spending."""
    return add_category(page, "Food")


@pytest.fixture
def fun(page: TestClient) -> str:
    """Another one."""
    return add_category(page, "Fun")


@pytest.fixture
def store(page: TestClient) -> dict[str, Any]:
    """A store without possible categories."""
    return add_payee(page, "Store", text("store"))


def suggested(one: dict[str, Any]) -> tuple[str, list[str]]:
    category = one["category"]
    return category["reason"], [found["name"] for found in category["candidates"]]


# --- The rule


def test_only_a_purchase_before_the_refund_counts() -> None:
    day = date(2026, 10, 5)
    early, same = Purchase("food", date(2026, 10, 1)), Purchase("food", day)
    late = Purchase("fun", date(2026, 10, 6))

    assert purchase_paid_back(day, []) is None
    assert purchase_paid_back(day, [late]) is None
    # The latest one gives the day, whatever the order.
    assert purchase_paid_back(day, [same, late, early]) == RowCategory(
        CategoryReason.SAME_PURCHASE, ("food",), day=day
    )
    several = purchase_paid_back(day, [Purchase("fun", day), early])
    assert several == RowCategory(CategoryReason.SEVERAL_PURCHASES, ("food", "fun"))
    assert several.category_id is None


# --- The rows


def test_a_refund_gets_the_category_of_the_purchase(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """A known store, FIN-28. The purchase says more than the possible category."""
    change(page, store, category_ids=[fun])
    open_amounts(page, (BUY, "60.00", ""), (REFUND, "", "60.00"), (REFUND + " 2", "", "20.00"))
    assert suggested(row(page, REFUND)) == ("one_possible", ["Fun"])

    decide(page, [row(page, BUY)], "correct", category_id=food)
    refund = row(page, REFUND)
    assert suggested(refund) == ("same_purchase", ["Food"])
    assert refund["category"]["day"] == "2026-10-02"
    assert (refund["type"], refund["state"]) == ("refund", "needs_review")
    # Another amount says nothing.
    assert suggested(row(page, REFUND + " 2")) == ("one_possible", ["Fun"])

    undo(page)
    assert suggested(row(page, REFUND)) == ("one_possible", ["Fun"])
    decide(page, [row(page, BUY)], "correct", category_id=food)
    decide(page, [row(page, REFUND)], "confirm")
    decision = row(page, REFUND)["decision"]
    assert (decision["type"], decision["category"]["id"]) == ("refund", food)


def test_a_general_store_asks(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    """FIN-28: with purchases in two categories, the user chooses."""
    assert store
    open_amounts(page, (BUY, "5.00", ""), (BUY + " 2", "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    decide(page, [row(page, BUY + " 2")], "correct", category_id=fun)

    refund = row(page, REFUND)
    assert suggested(refund) == ("several_purchases", ["Food", "Fun"])
    assert not refund["can_be_confirmed"]


def test_only_purchases_from_the_same_payee_count(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    assert store
    add_payee(page, "Other", text("other"))
    buy = "POS MERCHANDISE OTHER"
    open_amounts(page, (buy, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, buy)], "correct", category_id=food)
    assert suggested(row(page, REFUND)) == ("none_chosen", [])


def test_the_choice_for_purchases_counts_but_never_makes_a_refund_ready(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """It is for money out. Then a purchase that is ready because of it says even more."""
    choice = choose(page, store, food)
    open_amounts(page, (REFUND, "", "5.00"), (BUY, "8.00", ""))
    refund = row(page, REFUND)
    assert suggested(refund) == ("purchase_choice", ["Food"])
    assert refund["category"]["day"] == choice["created_on"]
    assert (refund["state"], refund["choice"]) == ("needs_review", None)

    switch(page, choice, is_active=False)
    assert suggested(row(page, REFUND)) == ("none_chosen", [])


def test_a_ready_purchase_counts_too(page: TestClient, store: dict[str, Any], food: str) -> None:
    choose(page, store, food)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    assert row(page, BUY)["state"] == "ready"
    assert suggested(row(page, REFUND)) == ("same_purchase", ["Food"])


# --- With an "always" choice for refunds (owner, 2026-12-24)


def choose_refund(page: TestClient, store: dict[str, Any], category: str) -> Any:  # noqa: ANN401
    values = {"direction": "money_in", "type": "refund", "layout_type": "refund"}
    return choose(page, store, category, **values)


def test_a_choice_makes_a_refund_ready_if_the_purchase_agrees_or_none_fits(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    choose_refund(page, store, food)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"), (REFUND + " 2", "", "3.00"))
    # The purchase has no category yet.
    assert row(page, REFUND)["state"] == "ready"

    decide(page, [row(page, BUY)], "correct", category_id=food)
    for text_of_row in (REFUND, REFUND + " 2"):
        refund = row(page, text_of_row)
        assert (refund["state"], suggested(refund)) == ("ready", ("payee_default", ["Food"]))


def test_a_purchase_with_another_category_keeps_the_refund_in_review(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """The purchase is filled in, and the row still has the choice to show."""
    choose_refund(page, store, fun)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)

    refund = row(page, REFUND)
    assert (refund["state"], suggested(refund)) == ("needs_review", ("same_purchase", ["Food"]))
    assert refund["choice"]["effect"] == "other_purchase"
    assert refund["choice"]["category"]["id"] == fun

    decide(page, [refund], "confirm")
    decision = row(page, REFUND)["decision"]
    assert (decision["type"], decision["category"]["id"]) == ("refund", food)


def test_several_purchases_keep_the_refund_in_review_too(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    choose_refund(page, store, fun)
    open_amounts(page, (BUY, "5.00", ""), (BUY + " 2", "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    decide(page, [row(page, BUY + " 2")], "correct", category_id=fun)

    refund = row(page, REFUND)
    assert suggested(refund) == ("several_purchases", ["Food", "Fun"])
    assert (refund["state"], refund["can_be_confirmed"]) == ("needs_review", False)


def test_a_confirmed_refund_stays_as_it_is(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    choose_refund(page, store, fun)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, REFUND)], "correct", category_id=fun)
    decide(page, [row(page, BUY)], "correct", category_id=food)
    refund = row(page, REFUND)
    assert (refund["state"], refund["decision"]["category"]["id"]) == ("confirmed", fun)


def test_a_choice_for_income_is_not_about_refunds(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """A row that is no refund, by the bank or by the choice, does not look for a purchase."""
    pay = add_category(page, "Pay", "income")
    choose(page, store, pay, direction="money_in", type="income", layout_type="income")
    open_amounts(page, (BUY, "5.00", ""), ("STORE", "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    assert row(page, "STORE")["state"] == "ready"


def test_a_choice_says_when_a_purchase_sends_rows_back(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """Otherwise the message would blame the layout of the bank."""
    choice = choose_refund(page, store, food)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    match = {"If-Match": f'"{payee_revision(page)}"'}
    answer = page.patch(f"{DEFAULTS}/{choice['id']}", json={"category_id": fun}, headers=match)
    changed = answer.json()
    assert (changed["rows_back_to_review"], changed["back_because"]) == (1, ["other_purchase"])


def test_an_archived_category_is_not_suggested(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    path = f"/api/v1/categories/{food}"
    assert page.patch(path, json={"is_active": False}, headers={"If-Match": '"1"'}).is_success
    assert suggested(row(page, REFUND)) == ("none_chosen", [])


def test_a_transfer_or_unallocated_cash_is_no_purchase(
    page: TestClient, store: dict[str, Any]
) -> None:
    """A refund always goes back to spending, never to income."""
    assert store
    neutral = add_category(page, "Unallocated", "neutral")
    move = add_category(page, "Move", "transfer")
    send = "INTERAC E-TRANSFER SEND STORE"
    open_amounts(page, (BUY, "5.00", ""), (send, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=neutral)
    decide(page, [row(page, send)], "correct", category_id=move)
    assert suggested(row(page, REFUND)) == ("none_chosen", [])


# --- Money in of an unknown type


USAA = "Date,Description,Original Description,Category,Amount,Status"


def open_unknown(page: TestClient, *rows: tuple[str, str], bank_category: str = "") -> None:
    """Open a file of a bank that does not say what money in is."""
    body = {"reference_key": "two", "name": "Two", "institution": "USAA", "currency_code": "USD"}
    account = page.post("/api/v1/accounts", json=body).json()["id"]
    lines = [f"2026-10-02,Name,{one},{bank_category},{amount},Posted" for one, amount in rows]
    state = page.post(
        "/api/v1/session/files",
        content="\n".join((USAA, *lines)),
        headers={"X-File-Name": "b.csv"},
    ).json()
    path = f"/api/v1/session/files/{state['files'][-1]['id']}"
    match = {"If-Match": f'"{state["revision"]}"'}
    assert page.patch(path, json={"account_id": account}, headers=match).is_success


def test_an_unknown_row_only_says_what_it_would_be_as_a_refund(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    open_unknown(page, ("STORE 1", "-5.00"), ("STORE 2", "5.00"))
    assert row(page, "STORE 2")["as_refund"] is None

    change(page, store, category_ids=[fun])
    assert row(page, "STORE 2")["as_refund"]["reason"] == "one_possible"

    decide(page, [row(page, "STORE 1")], "correct", category_id=food)
    unknown = row(page, "STORE 2")
    assert (unknown["type"], unknown["state"]) == ("unknown", "needs_review")
    assert suggested(unknown) == ("type_unknown", [])
    assert not unknown["can_be_confirmed"]
    refund = unknown["as_refund"]
    assert refund["day"] == "2026-10-02"
    assert (refund["reason"], refund["candidates"][0]["id"]) == ("same_purchase", food)
    assert row(page, "STORE 1")["as_refund"] is None  # money out

    # Choosing the category is the agreement.
    decide(page, [unknown], "correct", category_id=refund["candidates"][0]["id"])
    assert row(page, "STORE 2")["decision"]["type"] == "refund"


def test_the_bank_category_counts_last_for_an_unknown_row(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    assert store
    mapping = {"institution": "USAA", "bank_category": "Groceries", "category_id": food}
    match = {"If-Match": page.get(MAPPINGS).headers["etag"]}
    answer = page.put(MAPPINGS, json={"mappings": [mapping]}, headers=match)
    assert answer.is_success, answer.json()
    open_unknown(page, ("STORE 2", "5.00"), bank_category="Groceries")
    assert row(page, "STORE 2")["as_refund"]["reason"] == "bank_category"


def test_a_choice_for_refunds_counts_for_an_unknown_row_too(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """Here only the choice says that the row is a refund. The purchase can still differ."""
    choose_refund(page, store, fun)
    open_unknown(page, ("STORE 1", "-5.00"), ("STORE 2", "5.00"))
    assert row(page, "STORE 2")["state"] == "ready"

    decide(page, [row(page, "STORE 1")], "correct", category_id=food)
    refund = row(page, "STORE 2")
    assert (refund["state"], suggested(refund)) == ("needs_review", ("same_purchase", ["Food"]))
    assert refund["can_be_confirmed"]
    decide(page, [refund], "confirm")
    decision = row(page, "STORE 2")["decision"]
    assert (decision["type"], decision["category"]["id"]) == ("refund", food)
