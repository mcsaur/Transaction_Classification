"""What saved rules do to open rows and in the replay: CE-10, CE-23, CE-27. All is invented."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.rules import RulesInUse
from transaction_classification.application.session import Session
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.review import PossibleCategory

from .conftest import add_account
from .test_always import choose, shown
from .test_decisions import decide, open_amounts, row, undo
from .test_history_categories import CATEGORIES
from .test_history_proposals import learn, use
from .test_refunds import BUY, REFUND, suggested
from .test_replay import counts, replayed, wrong_payees
from .test_review import add_category, find
from .test_row_payees import add_payee, change, text

RULES = "/api/v1/rules"
TRANSFER = "INTERAC E-TRANSFER SEND STORE"


def add_rule(page: TestClient, category: str, *conditions: object, **other: object) -> Any:  # noqa: ANN401
    """Save an automatic rule for all accounts, unless something else is said."""
    new = {
        "name": "Rule",
        "account_id": None,
        "conditions": conditions or [{"field": "currency", "values": ["CAD"]}],
        "category_id": category,
        "mode": "automatic",
    }
    answer = page.post(RULES, json=new | other)
    assert answer.status_code == 201, answer.json()
    return answer.json()


def less_than(value: str) -> dict[str, str]:
    return {"field": "expense_amount", "op": "lt", "currency": "CAD", "value": value}


def patch(page: TestClient, path: str, revision: int, **values: object) -> None:
    match = {"If-Match": f'"{revision}"'}
    assert page.patch(f"/api/v1/{path}", json=values, headers=match).is_success


def ruled(one: dict[str, Any]) -> tuple[str, str | None]:
    """Return the state, and what the rules do."""
    return one["state"], one["rule"] and one["rule"]["effect"]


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
    """A gas station that also has rows that look like transfers."""
    payee = add_payee(page, "Store", text("store"), text("interac e-transfer send store"))
    change(page, payee, kind="merchant", merchant_type="gas_station")
    return payee


# --- In the review


def test_a_rule_wins_over_an_always_choice(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """CE-23: the gas station example. Without the rule, the choice counts again at once."""
    open_amounts(page, ("STORE 1", "8.75", ""), ("STORE 2", "60.00", ""))
    choose(page, store, fun)
    station = {"field": "merchant_type", "values": ["gas_station"]}
    rule = add_rule(page, food, station, less_than("15.00"), name="Snacks")

    small, large = row(page, "STORE 1"), row(page, "STORE 2")
    assert (ruled(small), small["choice"]) == (("ready", "ready"), None)
    assert suggested(small) == ("rule", ["Food"])
    assert small["type"] == "expense"
    assert small["rule"]["rules"] == [
        {
            "id": rule["id"],
            "name": "Snacks",
            "category": {"id": food, "name": "Food", "parent_name": None},
        }
    ]
    assert (large["rule"], shown(large)) == (None, ("ready", "ready"))
    assert suggested(large) == ("payee_default", ["Fun"])

    # A rule that only suggests comes first too, so the row goes back to review.
    patch(page, f"rules/{rule['id']}", 1, mode="suggest")
    assert ruled(row(page, "STORE 1")) == ("needs_review", "suggested")
    assert row(page, "STORE 1")["can_be_confirmed"]
    patch(page, f"rules/{rule['id']}", 2, is_active=False)
    assert row(page, "STORE 1")["rule"] is None
    assert shown(row(page, "STORE 1")) == ("ready", "ready")


def test_a_rule_needs_no_payee(page: TestClient, food: str) -> None:
    """The category is known then, but not everything that a budget needs."""
    open_amounts(page, ("ELSE", "5.00", ""))
    add_rule(page, food)
    one = row(page, "ELSE")
    assert suggested(one) == ("rule", ["Food"])
    assert one["payee"]["reason"] == "no_match"


def test_payees_that_are_asked_about_are_only_filled_in(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    patch(page, f"payees/{store['id']}", 2, ask_each_time=True)
    open_amounts(page, ("STORE 1", "5.00", ""))
    add_rule(page, food)
    one = row(page, "STORE 1")
    assert ruled(one) == ("needs_review", "asks_each_time")
    assert suggested(one) == ("rule", ["Food"])


def test_rules_that_disagree_leave_the_choice_to_the_user(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """CE-10. Also with an "always" choice, which would be the easy way out."""
    choose(page, store, food)
    open_amounts(page, ("STORE 1", "5.00", ""))
    add_rule(page, fun, name="B")
    add_rule(page, food, name="A")
    one = row(page, "STORE 1")
    assert ruled(one) == ("needs_review", "disagree")
    assert suggested(one) == ("several_rules", ["Food", "Fun"])
    assert [some["name"] for some in one["rule"]["rules"]] == ["A", "B"]
    assert not one["can_be_confirmed"]


def test_an_archived_category_of_a_rule_keeps_the_row_in_review(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """No lower rule and no "always" choice takes its place."""
    choose(page, store, food)
    add_rule(page, food, name="Lower", priority="low")
    add_rule(page, fun, name="Higher")
    open_amounts(page, ("STORE 1", "5.00", ""))
    patch(page, f"categories/{fun}", 1, is_active=False)
    one = row(page, "STORE 1")
    assert (ruled(one), one["choice"]) == (("needs_review", "archived"), None)
    assert suggested(one) == ("rule_archived", [])
    (rule,) = one["rule"]["rules"]
    assert (rule["name"], rule["category"]["name"]) == ("Higher", "Fun")


def test_a_rule_for_the_account_comes_first(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    assert store
    open_amounts(page, ("STORE 1", "5.00", ""))
    account = row(page, "STORE 1")["account_id"]
    add_rule(page, food, name="All", priority="high")
    add_rule(page, fun, name="One", account_id=account, priority="low")
    assert suggested(row(page, "STORE 1")) == ("rule", ["Fun"])


def test_a_possible_transfer_never_becomes_spending(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    """Neither one that the layout finds, nor one that the user chose for the payee."""
    open_amounts(page, (TRANSFER, "5.00", ""), ("STORE 1", "5.00", ""))
    add_rule(page, food)
    found = row(page, TRANSFER)
    assert (found["type"], found["rule"]) == ("transfer_candidate", None)
    assert ruled(row(page, "STORE 1")) == ("ready", "ready")

    moved = add_category(page, "Moved", "transfer")
    choose(page, store, moved, type="transfer_candidate")
    one = row(page, "STORE 1")
    assert (one["rule"], one["choice"]["type"]) == (None, "transfer_candidate")
    assert suggested(one)[0] != "rule"


def test_a_confirmed_row_stays_and_a_returned_one_is_seen(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """Nothing automatic changes what the user confirmed."""
    assert store
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    decide(page, [row(page, "STORE 1")], "correct", category_id=fun)
    decide(page, [row(page, "STORE 2")], "leave_out")
    add_rule(page, food)
    one = row(page, "STORE 1")
    assert (one["state"], one["decision"]["category"]["name"]) == ("confirmed", "Fun")
    assert row(page, "STORE 2")["state"] == "left_out"
    undo(page)
    undo(page)
    assert [ruled(some) for some in find(page)["rows"]] == [("ready", "ready")] * 2


def test_rows_before_the_changeover_are_never_ready(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    assert store
    open_amounts(page, ("STORE 1", "5.00", ""))
    add_rule(page, food)
    account = row(page, "STORE 1")["account_id"]
    patch(page, f"accounts/{account}", 1, changeover_date="2026-11-01")
    assert row(page, "STORE 1")["state"] == "before_changeover"


def test_a_merged_category_counts_at_once(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    assert store
    open_amounts(page, ("STORE 1", "5.00", ""))
    add_rule(page, food)
    before = find(page)["revision"]
    match = {"If-Match": '"1"'}
    merged = page.post(
        f"/api/v1/categories/{food}/merge", json={"into_id": fun}, headers=match
    ).json()
    assert merged["rules"] == 1
    assert suggested(row(page, "STORE 1")) == ("rule", ["Fun"])
    assert find(page)["revision"] > before


# --- Refunds


def test_a_refund_follows_a_rule_if_no_purchase_fits(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """The rule comes before the choice for purchases. It never makes income of a refund."""
    choose(page, store, fun)
    add_rule(page, food)
    income = add_category(page, "Pay", "income")
    add_rule(page, income, name="Income", priority="high")
    open_amounts(page, (REFUND, "", "5.00"))
    one = row(page, REFUND)
    assert (one["type"], ruled(one)) == ("refund", ("ready", "ready"))
    assert suggested(one) == ("rule", ["Food"])


@pytest.mark.parametrize("mode", ["automatic", "suggest"])
def test_the_purchase_of_a_refund_comes_before_a_rule(
    page: TestClient, store: dict[str, Any], food: str, fun: str, mode: str
) -> None:
    """The user decides, and the answer says how many refunds went back to review."""
    assert store
    add_rule(page, food, {"field": "transaction_type", "values": ["refund"]}, mode=mode)
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    was_ready = mode == "automatic"
    assert row(page, REFUND)["state"] == ("ready" if was_ready else "needs_review")

    done = decide(page, [row(page, BUY)], "correct", category_id=fun)
    assert done["refunds_back"] == int(was_ready)
    refund = row(page, REFUND)
    assert ruled(refund) == ("needs_review", "other_purchase")
    assert suggested(refund) == ("same_purchase", ["Fun"])
    assert refund["rule"]["rules"][0]["category"]["name"] == "Food"

    # With the same category, there is nothing to decide.
    decide(page, [row(page, BUY)], "correct", category_id=food)
    assert suggested(row(page, REFUND)) == ("rule", ["Food"])
    assert row(page, REFUND)["state"] == ("ready" if was_ready else "needs_review")


@pytest.mark.parametrize("is_archived", [True, False])
def test_a_purchase_also_helps_where_the_rules_give_nothing(
    page: TestClient, store: dict[str, Any], food: str, fun: str, *, is_archived: bool
) -> None:
    assert store
    of_refunds = {"field": "transaction_type", "values": ["refund"]}
    add_rule(page, fun, of_refunds)
    if is_archived:
        patch(page, f"categories/{fun}", 1, is_active=False)
    else:
        add_rule(page, food, of_refunds, name="Other")
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    decide(page, [row(page, BUY)], "correct", category_id=food)
    refund = row(page, REFUND)
    assert ruled(refund) == ("needs_review", "other_purchase")
    assert suggested(refund) == ("same_purchase", ["Food"])


def test_a_purchase_that_a_rule_made_ready_counts(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    assert store
    add_rule(page, food, less_than("15.00"))
    open_amounts(page, (BUY, "5.00", ""), (REFUND, "", "5.00"))
    assert suggested(row(page, REFUND)) == ("same_purchase", ["Food"])
    assert row(page, REFUND)["state"] == "needs_review"


def test_a_rule_does_not_make_income_of_what_the_user_calls_a_refund(
    page: TestClient, store: dict[str, Any], food: str
) -> None:
    income = add_category(page, "Pay", "income")
    open_amounts(page, ("STORE 1", "", "5.00"))
    choose(page, store, food, direction="money_in", type="refund", layout_type="unknown")
    add_rule(page, income)
    one = row(page, "STORE 1")
    assert (one["rule"], one["choice"]["type"]) == (None, "refund")


def test_a_choice_for_refunds_does_not_stop_a_rule_for_them(
    page: TestClient, store: dict[str, Any], food: str, fun: str
) -> None:
    """The layout and the user agree on the type, so the rule comes first."""
    open_amounts(page, (REFUND, "", "5.00"))
    choose(page, store, fun, direction="money_in", type="refund", layout_type="refund")
    assert shown(row(page, REFUND)) == ("ready", "ready")
    add_rule(page, food)
    assert suggested(row(page, REFUND)) == ("rule", ["Food"])


def test_a_rule_whose_category_was_deleted_a_moment_ago_does_nothing(
    page: TestClient, session: Session, local_settings: UserSettings, food: str
) -> None:
    open_amounts(page, ("ELSE", "5.00", ""))
    add_rule(page, food)
    (one,) = session.review().rows
    for categories in ({food: PossibleCategory(food, CategoryKind.EXPENSE, is_active=True)}, {}):
        found = RulesInUse(local_settings.rules(), categories, {}).of(
            one.account_id, one.transaction, None, asks_each_time=False
        )
        assert (found is None) == (not categories)


# --- In the replay


def ids(page: TestClient) -> dict[str, str]:
    return {one["name"]: one["id"] for one in page.get(CATEGORIES).json()}


def wrong_rules(page: TestClient) -> list[tuple[str, int]]:
    return [(one["name"], one["rows"]) for one in replayed(page)["wrong_rules"]]


def test_the_replay_shows_what_a_rule_would_have_done(page: TestClient) -> None:
    """CE-27: small amounts are food and large ones clothes, which one choice cannot say."""
    categories = ("Food", "Food", "Food", "Clothes", "Clothes", "Clothes")
    learn(page, *(("BIG STORE", "Big Store", one) for one in categories))
    use(page, "Food", "Clothes")
    assert counts(page) == (1, 3, 1, 0, 1)
    assert (wrong_payees(page), wrong_rules(page)) == ([("Big Store", 3, "proposed")], [])

    large = less_than("4.00") | {"op": "gte"}
    rule = add_rule(page, ids(page)["Clothes"], large, name="Large")
    assert counts(page) == (4, 0, 1, 0, 1)
    assert (wrong_payees(page), wrong_rules(page)) == ([], [])

    # A wrong rule is named itself, and not the payee, whose choice did nothing.
    patch(page, f"rules/{rule['id']}", 1, category_id=ids(page)["Food"])
    assert counts(page) == (1, 3, 1, 0, 1)
    assert (wrong_payees(page), wrong_rules(page)) == ([], [("Large", 3)])
    add_rule(page, ids(page)["Food"], large, name="Also")
    assert wrong_rules(page) == [("Also", 3), ("Large", 3)]


@pytest.mark.parametrize("about", ["payee", "merchant_type"])
def test_a_rule_about_a_payee_means_the_saved_one(page: TestClient, about: str) -> None:
    """It applies only once the days before taught the payee."""
    learn(page, *[("KIOSK", "Kiosk", "Food")] * 3, ("OTHER", "Other", "Food"))
    use(page, "Food")
    without = counts(page)
    assert without == (1, 0, 1, 0, 2)
    kiosk = add_payee(page, "KIOSK", kind="merchant")
    change(page, kiosk, merchant_type="convenience_store")
    value = kiosk["id"] if about == "payee" else "convenience_store"
    add_rule(page, ids(page)["Food"], {"field": about, "values": [value]})
    # The second row had only a possible category before. The first one is still unknown.
    assert counts(page) == (2, 0, 0, 0, 2)


def test_a_rule_for_another_account_does_nothing_in_the_replay(page: TestClient) -> None:
    learn(page, *[("KIOSK", "Kiosk", "Food")] * 3)
    use(page, "Food")
    before = replayed(page)
    other = add_account(page, "other")
    add_rule(page, ids(page)["Food"], account_id=other)
    after = replayed(page)
    assert after["months"] == before["months"]


def test_names_of_wrong_rules_are_not_logged(
    page: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    learn(page, *[("KIOSK", "Kiosk", "Food")] * 2)
    use(page, "Food")
    with caplog.at_level("DEBUG"):
        add_rule(page, add_category(page, "Wrong"), name="Private name")
        assert wrong_rules(page) == [("Private name", 2)]
        find(page)
    assert "Private name" not in caplog.text
