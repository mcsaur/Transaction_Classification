"""What rows would show with another payee, before the user chooses it: ADR-006. Invented rows."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from .test_always import choose
from .test_bank_categories import MAPPINGS
from .test_decisions import decide, row
from .test_refunds import open_unknown, suggested
from .test_review import add_category, find, revision
from .test_row_payees import PAYEES, add_payee, change, text
from .test_rules_in_review import add_rule

TRY = "/api/v1/session/try-payee"
PARTS = ("category", "as_refund", "choice", "rule", "type_with_category")


@pytest.fixture
def food(page: TestClient) -> str:
    """A category."""
    return add_category(page, "Food")


@pytest.fixture
def fun(page: TestClient) -> str:
    """Another one."""
    return add_category(page, "Fun")


@pytest.fixture
def store(page: TestClient) -> dict[str, Any]:
    """A store that recognizes its rows."""
    return add_payee(page, "Store", text("store"), kind="merchant")


def now(page: TestClient, payee: dict[str, Any]) -> dict[str, Any]:
    """Return the payee with its revision of now."""
    saved: list[dict[str, Any]] = page.get(PAYEES).json()
    return next(one for one in saved if one["id"] == payee["id"])


def tried(page: TestClient, payee_id: str | None, *rows: dict[str, Any]) -> list[dict[str, Any]]:
    body = {"row_ids": [one["id"] for one in rows], "payee_id": payee_id}
    answer = page.post(TRY, json=body)
    assert answer.status_code == 200
    found: list[dict[str, Any]] = answer.json()
    return found


def map_bank_category(page: TestClient, category: str) -> None:
    mapping = {"institution": "USAA", "bank_category": "Shops", "category_id": category}
    match = {"If-Match": '"1"'}
    assert page.put(MAPPINGS, json={"mappings": [mapping]}, headers=match).is_success


type Setting = Callable[[TestClient, dict[str, Any], str, str], object]


def _nothing(_page: TestClient, _store: dict[str, Any], _food: str, _fun: str) -> None:
    pass


def _one_possible(page: TestClient, store: dict[str, Any], food: str, _fun: str) -> None:
    change(page, now(page, store), category_ids=[food])


def _several_possible(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    change(page, now(page, store), category_ids=[food, fun])


def _bank(page: TestClient, _store: dict[str, Any], _food: str, fun: str) -> None:
    map_bank_category(page, fun)


def _bank_and_possible(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    _bank(page, store, food, fun)
    _one_possible(page, store, food, fun)


def _always(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    _one_possible(page, store, food, fun)
    choose(page, store, fun)


def _rule(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    _always(page, store, food, fun)
    add_rule(page, food, {"field": "payee", "values": [store["id"]]})


def _rule_for_the_account(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    _rule(page, store, food, fun)
    account = find(page)["rows"][0]["account_id"]
    condition = {"field": "payee", "values": [store["id"]]}
    add_rule(page, fun, condition, name="Account", account_id=account)


def _rules_disagree(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    _rule(page, store, food, fun)
    add_rule(page, fun, {"field": "payee", "values": [store["id"]]}, name="Other")


def _person_with_default(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    change(page, now(page, store), kind="person", ask_each_time=True)
    _always(page, store, food, fun)


def _refund_by_choice(page: TestClient, store: dict[str, Any], food: str, _fun: str) -> None:
    other = {"direction": "money_in", "type": "refund", "layout_type": "unknown"}
    choose(page, store, food, **other)


def _purchase(page: TestClient, store: dict[str, Any], food: str, fun: str) -> None:
    """The refund pays back a purchase of another category than the choice."""
    _refund_by_choice(page, store, food, fun)
    bought = [row(page, "STORE 1")]
    decide(page, bought, "correct", payee={"id": store["id"]}, category_id=fun)


@pytest.mark.parametrize(
    ("setting", "spent", "received"),
    [
        (_nothing, ("none_chosen", []), ("type_unknown", [])),
        (_one_possible, ("one_possible", ["Food"]), ("type_unknown", [])),
        (_several_possible, ("several_possible", ["Food", "Fun"]), ("type_unknown", [])),
        (_bank, ("bank_category", ["Fun"]), ("type_unknown", [])),
        (_bank_and_possible, ("one_possible", ["Food"]), ("type_unknown", [])),
        (_always, ("payee_default", ["Fun"]), ("type_unknown", [])),
        (_rule, ("rule", ["Food"]), ("type_unknown", [])),
        (_rule_for_the_account, ("rule", ["Fun"]), ("type_unknown", [])),
        (_rules_disagree, ("several_rules", ["Fun", "Food"]), ("type_unknown", [])),
        (_person_with_default, ("payee_default", ["Fun"]), ("type_unknown", [])),
        (_refund_by_choice, ("none_chosen", []), ("payee_default", ["Food"])),
        (_purchase, ("none_chosen", []), ("same_purchase", ["Fun"])),
    ],
)
def test_it_is_the_same_as_for_a_row_that_the_payee_recognizes(
    page: TestClient,
    store: dict[str, Any],
    food: str,
    fun: str,
    setting: Setting,
    spent: tuple[str, list[str]],
    received: tuple[str, list[str]],
) -> None:
    """Each step of ADR-006, and the type that an "always" choice gives."""
    open_unknown(page, ("STORE 1", "-5.00"), ("STORE 2", "5.00"), bank_category="Shops")
    setting(page, store, food, fun)
    recognized = find(page)["rows"]
    (alias,) = now(page, store)["aliases"]
    match = {"If-Match": f'"{now(page, store)["revision"]}"'}
    path = f"{PAYEES}/{store['id']}/aliases/{alias['id']}"
    assert page.delete(path, headers=match).is_success
    rows = find(page)["rows"]
    assert rows[1]["payee"]["reason"] == "no_match"

    found = tried(page, store["id"], *rows)

    assert [one["row_id"] for one in found] == [one["id"] for one in rows]
    assert [suggested(one) for one in found] == [spent, received]
    for one, before in zip(found, recognized, strict=True):
        assert {part: one[part] for part in PARTS} == {part: before[part] for part in PARTS}


def test_trying_changes_nothing(page: TestClient, store: dict[str, Any], food: str) -> None:
    other = add_payee(page, "Other")
    change(page, other, category_ids=[food])
    open_unknown(page, ("STORE 1", "-5.00"), ("STORE 2", "-6.00"))
    before = find(page)

    (found,) = tried(page, other["id"], before["rows"][0])

    assert suggested(found) == ("one_possible", ["Food"])
    assert find(page) == before
    assert before["rows"][0]["payee"]["candidates"][0]["id"] == store["id"]


def test_a_new_payee_gets_nothing_from_the_old_one(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """Its "always" choice and type go too. The bank's category and a rule for the text stay."""
    open_unknown(page, ("STORE 1", "-5.00"), bank_category="Shops")
    one = row(page, "STORE 1")
    choose(page, store, food, type="fee", layout_type="expense")
    assert row(page, "STORE 1")["type_with_category"]["expense"] == "fee"

    (found,) = tried(page, None, one)
    assert suggested(found) == ("no_payee", [])
    assert (found["choice"], found["type_with_category"]["expense"]) == (None, "expense")

    map_bank_category(page, fun)
    assert suggested(*tried(page, None, one)) == ("bank_category", ["Fun"])
    add_rule(page, food, {"field": "cleaned_text", "op": "contains", "values": ["store"]})
    assert suggested(*tried(page, None, one)) == ("rule", ["Food"])


def test_rows_that_are_not_open_are_left_out(page: TestClient, store: dict[str, Any]) -> None:
    open_unknown(page, ("STORE 1", "-5.00"))
    found = tried(page, store["id"], row(page, "STORE 1"), {"id": "gone"})
    assert [one["row_id"] for one in found] == [row(page, "STORE 1")["id"]]


def test_what_cannot_be_tried_is_refused(page: TestClient, store: dict[str, Any]) -> None:
    open_unknown(page, ("STORE 1", "-5.00"))
    ids = [row(page, "STORE 1")["id"]]
    for body, status in (
        ({"row_ids": ids, "payee_id": "SECRET"}, 404),
        ({"row_ids": [], "payee_id": store["id"]}, 422),
        ({"row_ids": ids, "payee_id": store["id"], "other": "SECRET"}, 422),
    ):
        answer = page.post(TRY, json=body)
        assert (answer.status_code, "SECRET" in answer.text) == (status, False)
    assert revision(page) == find(page)["revision"]
