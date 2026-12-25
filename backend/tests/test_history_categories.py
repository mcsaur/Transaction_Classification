"""The category names of a budget (Export Design, section 6). All names are invented."""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from .test_history import HISTORY
from .test_history_matches import BUDGET, entry, open_both
from .test_session_api import PATH, at, new_account

NAMES = f"{HISTORY}/category-map"
CATEGORIES = "/api/v1/categories"
OUT, IN = "-1.00", "1.00"


def open_budget(page: TestClient, *names: str, more: str = "") -> dict[str, Any]:
    """Open an export with one row of money out for each of these names."""
    new_account(page, name="One")
    rows = "".join(
        entry(number, "02", "Shop", OUT, category=name) for number, name in enumerate(names, 100)
    )
    headers = {"X-File-Name": "budget.csv"}
    answer = page.post(HISTORY, content=(BUDGET + rows + more).encode(), headers=headers)
    assert answer.status_code == 201
    return by_name(page)


def by_name(page: TestClient) -> dict[str, Any]:
    return {one["name"]: one for one in page.get(NAMES).json()["names"]}


def add(page: TestClient, name: str, **other: str) -> dict[str, Any]:
    body = {"name": name, **({} if "parent_id" in other else {"kind": "expense"}), **other}
    answer = page.post(CATEGORIES, json=body)
    assert answer.status_code == 201
    found: dict[str, Any] = answer.json()
    return found


def choose(page: TestClient, *choices: dict[str, str], revision: int = 0) -> httpx2.Response:
    now = revision or page.get(NAMES).json()["revision"]
    return page.put(NAMES, json={"choices": list(choices)}, headers=at(now))


def saved(page: TestClient) -> list[tuple[str, str, bool]]:
    return [
        (one["name"], one["kind"], one["parent_id"] is not None)
        for one in page.get(CATEGORIES).json()
    ]


# --- The list


def test_the_names_are_listed_with_their_rows_the_most_frequent_first(page: TestClient) -> None:
    more = (
        entry(1, "03", "Two", OUT, kind="Transfer", category="Moved")
        + entry(1, "03", "One", IN, kind="Transfer", category="Moved", account="Two")
        + entry(2, "03", "Shop", OUT, category="Food:Snacks")
        + entry(2, "03", "Shop", OUT, category="clothes")
        + entry(3, "33", "Shop", OUT, category="Only in an invalid row")
        + entry(4, "03", "Shop", OUT, category="")
    )
    open_budget(page, "Miscellaneous", "Clothes", "Miscellaneous", "CLOTHES", more=more)
    answer = page.get(NAMES)

    # Each part of a split entry counts. The account "Two" is not known here.
    assert [(one["name"], one["rows"]) for one in answer.json()["names"]] == [
        ("Clothes", 3),
        ("Miscellaneous", 2),
        ("Food:Snacks", 1),
        ("Moved", 1),
    ]
    assert answer.headers["etag"] == '"2"'
    assert answer.json()["names_not_shown"] == 0


def test_only_the_same_name_and_a_placeholder_have_a_suggestion(page: TestClient) -> None:
    food = add(page, "Food")
    snacks = add(page, "Snacks", parent_id=food["id"])
    add(page, "Unknown")
    names = open_budget(page, "food", "FOOD : snacks", "Snacks", "unknown", "Miscellaneous")

    assert {name: one["suggested"] for name, one in names.items()} == {
        "food": {"action": "use", "category_id": food["id"]},
        "FOOD : snacks": {"action": "use", "category_id": snacks["id"]},
        "Snacks": None,  # a main category of this name is another one
        "unknown": {"action": "ignore", "category_id": None},
        "Miscellaneous": None,
    }
    assert {one["choice"] for one in names.values()} == {None}


def test_it_says_why_a_name_cannot_be_added(page: TestClient) -> None:
    add(page, "Food")
    old, closed = add(page, "Old"), add(page, "Closed")
    for one in (old, closed):
        path = f"{CATEGORIES}/{one['id']}"
        assert page.patch(path, json={"is_active": False}, headers=at(1)).status_code == 200
    long = "x" * 80
    names = open_budget(
        page,
        "Food",
        "Old",
        "Closed:New",
        "Food:",
        ":Food",
        "Food::Snacks",
        "Food:Snacks:Sweet",
        "Bank [one]",
        long,
        f"{long}y",
        f"Food:{long}",
        "Food:New",
    )

    assert {name: one["cannot_add"] for name, one in names.items()} == {
        "Food": "exists",
        "Old": "archived",
        "Closed:New": "archived",
        "Food:": "misplaced_colon",
        ":Food": "misplaced_colon",
        "Food::Snacks": "misplaced_colon",
        "Food:Snacks:Sweet": "too_many_levels",
        "Bank [one]": "forbidden_character",
        long: None,
        f"{long}y": "too_long",
        f"Food:{long}": None,
        "Food:New": None,
    }
    assert names["Old"]["suggested"] is None  # an archived category cannot be chosen
    # What it says can be added, can be added.
    can = [name for name, one in names.items() if one["cannot_add"] is None]
    answer = choose(page, *({"name": name, "action": "add", "kind": "expense"} for name in can))
    assert answer.status_code == 200
    for name in set(names) - set(can):
        answer = choose(page, {"name": name, "action": "add", "kind": "expense"})
        assert (answer.status_code, answer.json()["code"]) == (409, "NAME_CANNOT_BE_ADDED")


def test_the_kind_is_suggested_for_a_main_category_and_all_below_it(page: TestClient) -> None:
    add(page, "Savings", kind="transfer")
    more = (
        entry(1, "03", "Work", IN, category="Income:Salary")
        + entry(2, "03", "Work", IN, category="Income:Salary")
        + entry(3, "03", "Two", OUT, kind="Transfer", category="Moved")
        + entry(4, "03", "Work", IN, category="Income:Salary")
    )
    names = open_budget(page, "Income:Correction", "Food:Snacks", "Savings:House", more=more)

    assert {
        name: (one["kind"], one["kind_is_fixed"], one["also_adds"]) for name, one in names.items()
    } == {
        "Income:Salary": ("income", False, "Income"),
        "Income:Correction": ("income", False, "Income"),
        "Food:Snacks": ("expense", False, "Food"),
        "Moved": ("transfer", False, None),
        "Savings:House": ("transfer", True, None),
    }


# --- Choosing


def test_the_three_choices_and_deciding_per_payee(page: TestClient) -> None:
    food = add(page, "Food")
    open_budget(page, "Eating", "Food:Snacks", "Pets", "Pets:Food", "Junk", "Miscellaneous", "Open")
    answer = choose(
        page,
        {"name": "eating", "action": "use", "category_id": food["id"]},
        {"name": "Food:Snacks", "action": "add", "kind": "expense"},
        {"name": "Pets:Food", "action": "add", "kind": "expense"},
        {"name": "Pets", "action": "add", "kind": "expense"},
        {"name": "Junk", "action": "ignore"},
        {"name": "Miscellaneous", "action": "per_payee"},
    )
    assert answer.status_code == 200

    ids = {(one["name"], one["parent_id"]): one["id"] for one in page.get(CATEGORIES).json()}
    pets = ids["Pets", None]
    assert set(ids) == {("Food", None), ("Snacks", food["id"]), ("Pets", None), ("Food", pets)}
    choices = {one["name"]: one["choice"] for one in answer.json()["names"]}
    assert choices == {
        "Eating": {"action": "use", "category_id": food["id"]},
        "Food:Snacks": {"action": "use", "category_id": ids["Snacks", food["id"]]},
        "Pets": {"action": "use", "category_id": pets},
        "Pets:Food": {"action": "use", "category_id": ids["Food", pets]},
        "Junk": {"action": "ignore", "category_id": None},
        "Miscellaneous": {"action": "per_payee", "category_id": None},
        "Open": None,
    }
    assert page.get(NAMES).json() == answer.json()

    # The new choices replace the old ones. A category that was added stays.
    before = saved(page)
    answer = choose(page, {"name": "Open", "action": "ignore"})
    assert [one["name"] for one in answer.json()["names"] if one["choice"]] == ["Open"]
    assert saved(page) == before


def test_a_category_below_another_one_is_no_main_category(page: TestClient) -> None:
    add(page, "Food", parent_id=add(page, "Pets")["id"])
    names = open_budget(page, "Food:Snacks")
    assert names["Food:Snacks"]["also_adds"] == "Food"

    answer = choose(page, {"name": "Food:Snacks", "action": "add", "kind": "expense"})
    assert answer.status_code == 200
    assert saved(page) == [
        ("Food", "expense", False),
        ("Snacks", "expense", True),
        ("Pets", "expense", False),
        ("Food", "expense", True),
    ]


@pytest.mark.parametrize(
    ("money_in", "money_out", "kind"),
    [
        (0, 1, "expense"),
        (3, 7, "expense"),
        (4, 7, None),
        (5, 5, None),
        (7, 4, None),
        (7, 3, "income"),
    ],
)
def test_the_kind_needs_a_clear_direction(
    page: TestClient, money_in: int, money_out: int, kind: str | None
) -> None:
    rows = [IN] * money_in + [OUT] * money_out
    more = "".join(
        # The direction counts for a main category together with those below it.
        entry(number, "03", "Shop", amount, category=("Clothes", "Clothes:Shoes")[number % 2])
        for number, amount in enumerate(rows)
    )
    names = open_budget(page, more=more)

    assert {one["kind"] for one in names.values()} == {kind}
    assert not any(one["kind_is_fixed"] for one in names.values())


E_TRANSFER, SHOP = "INTERAC E-TRANSFER", "INVENTED SHOP"


@pytest.mark.parametrize(
    ("texts", "kind"),
    [
        # The budget calls all of them ordinary, and most bring money in.
        ([E_TRANSFER, E_TRANSFER, E_TRANSFER], "transfer"),
        ([E_TRANSFER, E_TRANSFER, SHOP], "transfer"),
        ([E_TRANSFER, SHOP, SHOP], "income"),
        ([E_TRANSFER, SHOP], "income"),  # half of them is not most
        # Only matched bank rows count, not all rows of the export.
        ([E_TRANSFER], "transfer"),
        ([], "income"),
    ],
)
def test_possible_transfers_of_the_bank_count_too(
    page: TestClient, texts: list[str], kind: str
) -> None:
    amounts = ["-20.00", "30.00", "40.00", "50.00"]
    budget = "".join(
        entry(number, "04", "Two", amount, category=("Moved", "Moved:House")[number % 2])
        for number, amount in enumerate(amounts)
    )
    bank = "".join(
        f"10/04/2026,{text},{amount[1:]},\n"
        if amount[0] == "-"
        else f"10/04/2026,{text},,{amount}\n"
        for text, amount in zip(texts, amounts, strict=False)
    )
    # A bank row that the budget does not have changes nothing.
    bank += f"10/04/2026,{E_TRANSFER},,99.00\n"
    (found,) = open_both(page, bank, budget + entry(9, "04", "Shop", "-7.00", category="Food"))[
        "matches"
    ]
    assert found["matched"] == len(texts)

    names = by_name(page)
    assert (names["Moved"]["kind"], names["Moved:House"]["kind"]) == (kind, kind)
    assert names["Food"]["kind"] == "expense"


def test_a_missing_category_above_is_added_once(page: TestClient) -> None:
    open_budget(page, "Pets:Food", "Pets:Toys")
    choose(
        page,
        *({"name": f"Pets:{one}", "action": "add", "kind": "expense"} for one in ("Food", "Toys")),
    )

    assert saved(page) == [
        ("Pets", "expense", False),
        ("Food", "expense", True),
        ("Toys", "expense", True),
    ]


@pytest.mark.parametrize(
    ("second", "code"),
    [
        ({"name": "Pets", "action": "add", "kind": "income"}, "WRONG_PARENT"),
        ({"name": "Pets", "action": "use", "category_id": "unknown"}, "UNKNOWN_CATEGORY"),
        ({"name": "Not in the export", "action": "ignore"}, "WRONG_CATEGORY_NAME"),
        ({"name": "pets:food", "action": "ignore"}, "WRONG_CATEGORY_NAME"),
        ({"name": "Pets", "action": "use"}, "WRONG_CATEGORY_NAME"),
        ({"name": "Pets", "action": "add"}, "WRONG_CATEGORY_NAME"),
        ({"name": "Pets", "action": "ignore", "kind": "expense"}, "WRONG_CATEGORY_NAME"),
        ({"name": "Pets", "action": "ignore", "category_id": "x"}, "WRONG_CATEGORY_NAME"),
        ({"name": "Pets", "action": "other"}, "INVALID_INPUT"),
        ({"name": "Pets", "action": "ignore", "rows": "1"}, "INVALID_INPUT"),
    ],
)
def test_everything_is_saved_or_nothing(
    page: TestClient, second: dict[str, str], code: str
) -> None:
    open_budget(page, "Pets:Food", "Pets")
    before = page.get(NAMES).json()
    answer = choose(page, {"name": "Pets:Food", "action": "add", "kind": "expense"}, second)

    assert (answer.status_code in (409, 422), answer.json()["code"]) == (True, code)
    assert saved(page) == []
    assert page.get(NAMES).json() == before


def test_an_archived_category_cannot_be_chosen(page: TestClient) -> None:
    old = add(page, "Old")
    page.patch(f"{CATEGORIES}/{old['id']}", json={"is_active": False}, headers=at(1))
    open_budget(page, "Eating")

    answer = choose(page, {"name": "Eating", "action": "use", "category_id": old["id"]})
    assert answer.json()["code"] == "ARCHIVED_CATEGORY"


def test_a_choice_based_on_an_old_state_is_refused(page: TestClient) -> None:
    open_budget(page, "Pets")
    now = page.get(NAMES).json()["revision"]
    add(page, "Pets")  # in another tab

    wish = {"name": "Pets", "action": "add", "kind": "expense"}
    assert choose(page, wish, revision=now).status_code == 412
    assert page.put(NAMES, json={"choices": []}).status_code == 428
    # The answer has the revision for the next choice.
    first = choose(page, {"name": "Pets", "action": "ignore"})
    assert choose(page, revision=first.json()["revision"]).status_code == 200


# --- What happens later


def test_choices_follow_a_merge_and_forget_a_deleted_category(page: TestClient) -> None:
    food, eating, pets = add(page, "Food"), add(page, "Eating"), add(page, "Pets")
    open_budget(page, "One", "Two")
    choose(
        page,
        {"name": "One", "action": "use", "category_id": eating["id"]},
        {"name": "Two", "action": "use", "category_id": pets["id"]},
    )
    path = f"{CATEGORIES}/{eating['id']}/merge"
    assert page.post(path, json={"into_id": food["id"]}, headers=at(1)).status_code == 200
    assert page.delete(f"{CATEGORIES}/{pets['id']}", headers=at(1)).status_code == 204

    names = by_name(page)
    assert names["One"]["choice"] == {"action": "use", "category_id": food["id"]}
    assert names["Two"]["choice"] is None


@pytest.mark.parametrize("path", [HISTORY, PATH])
def test_closing_the_export_forgets_the_choices(page: TestClient, path: str) -> None:
    open_budget(page, "Junk")
    assert page.get(HISTORY).json()["category_names_decided"] == 0
    revision = choose(page, {"name": "Junk", "action": "ignore"}).json()["revision"]
    assert page.get(HISTORY).json()["category_names_decided"] == 1
    assert page.delete(path, headers=at(revision)).status_code == 200
    assert page.get(NAMES).status_code == 404
    assert page.put(NAMES, json={"choices": []}, headers=at(revision + 1)).status_code == 404

    page.post(
        HISTORY,
        content=BUDGET + entry(1, "02", "Shop", OUT, category="Junk"),
        headers={"X-File-Name": "budget.csv"},
    )
    assert by_name(page)["Junk"]["choice"] is None
    assert page.get(HISTORY).json()["category_names_decided"] == 0
