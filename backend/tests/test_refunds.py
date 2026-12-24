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


def open_unknown(
    page: TestClient, *rows: tuple[str, str], bank_category: str = "", each_day: bool = False
) -> None:
    """Open a file of a bank that does not say what money in is. With each_day, one row a day."""
    body = {"reference_key": "two", "name": "Two", "institution": "USAA", "currency_code": "USD"}
    account = page.post("/api/v1/accounts", json=body).json()["id"]
    lines = [
        f"2026-10-{2 + day * each_day:02},Name,{one},{bank_category},{amount},Posted"
        for day, (one, amount) in enumerate(rows)
    ]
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


# --- Refunds that go back to review


def test_deciding_says_how_many_refunds_go_back(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    choose_refund(page, store, fun)
    more = REFUND + " 2"
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"), (more, "", "3.00"))
    bought = row(page, BUY)

    assert decide(page, [bought], "correct", category_id=food)["refunds_back"] == 1
    assert row(page, more)["state"] == "ready"
    # It is in review already, so there is nothing new to say.
    pets = add_category(page, "Pets")
    assert decide(page, [bought], "correct", category_id=pets)["refunds_back"] == 0
    # Now it has the category of the choice. Undoing sends the refund back again.
    assert decide(page, [bought], "correct", category_id=fun)["refunds_back"] == 0
    assert row(page, REFUND)["state"] == "ready"
    assert undo(page)["refunds_back"] == 1


def test_a_refund_that_is_decided_in_the_same_step_does_not_go_back(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    choose_refund(page, store, fun)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    both = [row(page, BUY), row(page, REFUND)]
    assert decide(page, both, "correct", category_id=food)["refunds_back"] == 0
    assert row(page, REFUND)["state"] == "confirmed"


# --- Earlier purchases to choose from (owner, 2026-12-24)


def earlier(one: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [
        (each["date"], each["amount"], each["category"]["name"])
        for each in one["earlier_purchases"]
    ]


def test_a_refund_of_another_amount_offers_the_latest_three_purchases(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    prices = ["-1.00", "-2.00", "-3.00", "-4.00"]
    open_unknown(
        page,
        *[(f"STORE {price}", price) for price in prices],
        ("STORE BACK", "2.50"),
        each_day=True,
    )
    # A suggestion does not count.
    assert row(page, "STORE BACK")["earlier_purchases"] == []
    for number, price in enumerate(prices):
        one = row(page, f"STORE {price}")
        decide(page, [one], "correct", category_id=fun if number == 3 else food)

    refund = row(page, "STORE BACK")
    days = {price: row(page, f"STORE {price}")["date"] for price in prices}
    assert earlier(refund) == [
        (days["-4.00"], "-4.00", "Fun"),
        (days["-3.00"], "-3.00", "Food"),
        (days["-2.00"], "-2.00", "Food"),
    ]
    assert (refund["state"], refund["as_refund"]) == ("needs_review", None)


def test_the_same_amount_or_another_payee_offers_none(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    add_payee(page, "Bakery", text("invented bakery"))
    open_unknown(
        page,
        ("STORE 1", "-5.00"),
        ("STORE 2", "5.00"),
        ("INVENTED BAKERY 3", "4.00"),
        each_day=True,
    )
    decide(page, [row(page, "STORE 1")], "correct", category_id=food)
    assert row(page, "STORE 2")["as_refund"]["reason"] == "same_purchase"
    assert row(page, "STORE 2")["earlier_purchases"] == []
    assert row(page, "INVENTED BAKERY 3")["earlier_purchases"] == []


def test_a_later_purchase_is_not_offered(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    open_unknown(page, ("STORE 1", "5.00"), ("STORE 2", "-4.00"), each_day=True)
    decide(page, [row(page, "STORE 2")], "correct", category_id=food)
    assert row(page, "STORE 1")["date"] < row(page, "STORE 2")["date"]
    assert row(page, "STORE 1")["earlier_purchases"] == []


def test_a_ready_refund_offers_purchases_and_income_does_not(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    choose_refund(page, store, fun)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "3.00"), ("STORE", "", "3.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    refund = row(page, REFUND)
    assert refund["state"] == "ready"
    assert [name for _, _, name in earlier(refund)] == ["Food"]

    pay = add_category(page, "Pay", "income")
    decide(page, [row(page, "STORE")], "correct", category_id=pay)
    assert row(page, "STORE")["decision"]["type"] == "income"
    assert row(page, "STORE")["earlier_purchases"] == []


def test_a_purchase_from_another_account_is_offered_but_never_suggested(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """A refund can arrive on another card. Even the same amount is only offered then."""
    open_amounts(page, (BUY, "5.00", ""))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    open_unknown(page, ("STORE 9", "5.00"))
    refund, bought = row(page, "STORE 9"), row(page, BUY)
    assert refund["account_id"] != bought["account_id"]
    (found,) = refund["earlier_purchases"]
    assert (found["row_id"], found["account_id"]) == (bought["id"], bought["account_id"])
    assert found["currency_code"] == "CAD"
    assert refund["as_refund"] is None


def test_purchases_that_still_need_a_review_are_counted(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """Otherwise the user would not know why there is nothing to choose from."""
    add_payee(page, "Bakery", text("invented bakery"))
    bought = [("STORE 1", "-5.00"), ("STORE 2", "-4.00"), ("INVENTED BAKERY 3", "-1.00")]
    open_unknown(page, *bought, ("STORE 4", "3.00"), ("STORE 5", "-2.00"), each_day=True)
    # Neither another payee nor a later purchase counts.
    assert row(page, "STORE 4")["purchases_in_review"] == 2
    assert row(page, "STORE 1")["purchases_in_review"] is None

    decide(page, [row(page, "STORE 1")], "leave_out")
    assert row(page, "STORE 4")["purchases_in_review"] == 1
    transfer = add_category(page, "Friends", "transfer")
    decide(page, [row(page, "STORE 2")], "correct", type="transfer_candidate", category_id=transfer)
    assert row(page, "STORE 4")["purchases_in_review"] == 0

    # There is one to choose from, so the question does not come up.
    decide(page, [row(page, "STORE 2")], "correct", type="expense", category_id=food)
    refund = row(page, "STORE 4")
    assert (len(refund["earlier_purchases"]), refund["purchases_in_review"]) == (1, None)


def test_a_purchase_of_the_same_amount_leaves_no_question(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    open_unknown(page, ("STORE 1", "-5.00"), ("STORE 2", "5.00"), each_day=True)
    assert row(page, "STORE 2")["purchases_in_review"] == 1
    decide(page, [row(page, "STORE 1")], "correct", category_id=food)
    assert row(page, "STORE 2")["purchases_in_review"] is None


def test_a_possible_transfer_in_review_is_no_purchase(
    page: TestClient, store: dict[str, Any]
) -> None:
    transfer = add_category(page, "Friends", "transfer")
    change(page, store, ask_each_time=True)
    choose(page, store, transfer, type="transfer_candidate")
    open_unknown(page, ("STORE 1", "-5.00"), ("STORE 2", "3.00"))
    waiting = row(page, "STORE 1")
    assert (waiting["state"], waiting["choice"]["type"]) == ("needs_review", "transfer_candidate")
    assert row(page, "STORE 2")["purchases_in_review"] == 0


# --- People who are asked about (owner, 2026-12-24): what they got says nothing about a repayment


@pytest.fixture
def friend(page: TestClient) -> dict[str, Any]:
    """An invented friend. People are asked about each time."""
    friend = add_payee(page, "Invented Friend", text("invented friend"), kind="person")
    assert friend["ask_each_time"]
    return friend


SENT, REPAID = "INVENTED FRIEND 1", "INVENTED FRIEND 2"


def nothing_about_purchases(one: dict[str, Any]) -> bool:
    return (one["as_refund"], one["earlier_purchases"], one["purchases_in_review"]) == (
        None,
        [],
        None,
    )


def test_a_gift_to_a_friend_is_not_suggested_for_a_repayment(
    page: TestClient, friend: dict[str, Any]
) -> None:
    """FIN-27, FIN-28. The same amount comes back, but for something else."""
    gifts = add_category(page, "Gifts")
    open_unknown(page, (SENT, "-20.00"), (REPAID, "20.00"), ("INVENTED FRIEND 3", "7.00"))
    assert nothing_about_purchases(row(page, REPAID))  # nor that the gift still needs review
    decide(page, [row(page, SENT)], "correct", category_id=gifts)

    for one in (REPAID, "INVENTED FRIEND 3"):
        assert nothing_about_purchases(row(page, one))
        assert suggested(row(page, one)) == ("type_unknown", [])

    # Without the question, the friend is like a store.
    change(page, friend, ask_each_time=False)
    assert row(page, REPAID)["as_refund"]["reason"] == "same_purchase"


def test_a_default_for_money_to_a_friend_says_nothing_about_a_repayment(
    page: TestClient, friend: dict[str, Any]
) -> None:
    choose(page, friend, add_category(page, "Gifts"))
    open_unknown(page, (SENT, "-20.00"), (REPAID, "20.00"))
    assert row(page, SENT)["choice"]["effect"] == "asks_each_time"
    assert nothing_about_purchases(row(page, REPAID))


def test_the_bank_calling_it_a_refund_changes_nothing(
    page: TestClient, friend: dict[str, Any]
) -> None:
    gifts = add_category(page, "Gifts")
    choose(page, friend, gifts)
    sent, back = f"POS MERCHANDISE {SENT}", f"POS REFUND {REPAID}"
    open_amounts(page, (sent, "20.00", ""), (back, "", "20.00"))
    decide(page, [row(page, sent)], "confirm")
    assert suggested(row(page, back)) == ("none_chosen", [])
    assert nothing_about_purchases(row(page, back))


def test_a_default_for_money_from_a_friend_still_works(
    page: TestClient, friend: dict[str, Any], food: str
) -> None:
    """A payment to the friend with another category does not get in its way."""
    choose(page, friend, food, direction="money_in", type="refund", layout_type="unknown")
    open_unknown(page, (SENT, "-20.00"), (REPAID, "20.00"))
    decide(page, [row(page, SENT)], "correct", category_id=add_category(page, "Gifts"))
    repaid = row(page, REPAID)
    assert suggested(repaid) == ("payee_default", ["Food"])
    assert (repaid["state"], repaid["choice"]["effect"]) == ("needs_review", "asks_each_time")


def test_a_payment_service_is_not_a_person(page: TestClient, food: str) -> None:
    add_payee(page, "Invented Pay", text("invented pay"), kind="payment_service")
    open_unknown(page, ("INVENTED PAY 1", "-20.00"), ("INVENTED PAY 2", "20.00"))
    decide(page, [row(page, "INVENTED PAY 1")], "correct", category_id=food)
    assert row(page, "INVENTED PAY 2")["as_refund"]["reason"] == "same_purchase"


@pytest.fixture
def gifts(page: TestClient) -> str:
    """The gift category of the starter list, with another name. Its key stays."""
    assert page.post("/api/v1/starter-categories").status_code == 201
    below = [one for one in page.get("/api/v1/categories").json() if one["parent_id"]]
    (found,) = [one for one in below if one["template_key"] == "gifts.gifts"]
    match = {"If-Match": f'"{found["revision"]}"'}
    renamed = page.patch(
        f"/api/v1/categories/{found['id']}", json={"name": "Presents"}, headers=match
    )
    assert renamed.is_success
    return str(found["id"])


def test_the_gift_category_is_never_suggested_for_money_from_a_friend(
    page: TestClient, gifts: str, friend: dict[str, Any]
) -> None:
    change(page, friend, category_ids=[gifts])
    open_unknown(page, (SENT, "-20.00"), (REPAID, "20.00"))
    # For money that the user sent, it is fine.
    assert suggested(row(page, SENT)) == ("one_possible", ["Presents"])
    assert row(page, REPAID)["as_refund"] is None

    # The user can still choose it, also as a default.
    assert decide(page, [row(page, REPAID)], "correct", category_id=gifts)["rows"] == 1
    undo(page)
    choose(page, friend, gifts, direction="money_in", type="refund", layout_type="unknown")
    assert suggested(row(page, REPAID)) == ("payee_default", ["Presents"])


def test_another_possible_category_of_a_friend_is_still_suggested(
    page: TestClient, gifts: str, friend: dict[str, Any]
) -> None:
    outings, trips = add_category(page, "Outings"), add_category(page, "Trips")
    change(page, friend, category_ids=[gifts, outings])
    open_unknown(page, (SENT, "-20.00"), (REPAID, "20.00"))
    refund = row(page, REPAID)["as_refund"]
    assert (refund["reason"], refund["candidates"][0]["id"]) == ("one_possible", outings)

    (friend,) = [one for one in page.get("/api/v1/payees").json() if one["id"] == friend["id"]]
    change(page, friend, category_ids=[gifts, outings, trips])
    assert row(page, REPAID)["as_refund"] is None


def test_a_refund_from_a_friend_names_the_other_categories_only(
    page: TestClient, gifts: str, friend: dict[str, Any]
) -> None:
    change(page, friend, category_ids=[gifts])
    open_amounts(page, (f"POS REFUND {REPAID}", "", "20.00"))
    assert suggested(row(page, f"POS REFUND {REPAID}")) == ("none_suitable", [])


def test_the_bank_does_not_bring_the_gift_category_back(
    page: TestClient, gifts: str, friend: dict[str, Any]
) -> None:
    mapping = {"institution": "USAA", "bank_category": "Gift", "category_id": gifts}
    match = {"If-Match": page.get(MAPPINGS).headers["etag"]}
    assert page.put(MAPPINGS, json={"mappings": [mapping]}, headers=match).is_success
    open_unknown(page, (SENT, "-20.00"), (REPAID, "20.00"), bank_category="Gift")
    assert suggested(row(page, SENT)) == ("bank_category", ["Presents"])
    repaid = row(page, REPAID)
    # Nor is it called archived.
    assert (repaid["as_refund"], repaid["category"]["archived_match"]) == (None, None)

    change(page, friend, ask_each_time=False)
    assert row(page, REPAID)["as_refund"]["reason"] == "bank_category"
