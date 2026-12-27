"""Which rows a saved file has as they are now (M5-06). It is known only in memory.

All rows and names are invented.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.application.session import Session

from .test_decisions import decide, row, undo
from .test_export import SESSION, preview
from .test_export_address import confirm, export, new_account
from .test_review import add_category
from .test_row_payees import add_payee
from .test_transfer_decisions import MOVE_IN, MOVE_OUT, open_file, open_pair, settled

Ids = dict[str, str]


@pytest.fixture
def food(page: TestClient) -> str:
    return add_category(page, "Food")


def counts(page: TestClient) -> tuple[int, int]:
    """Return the undecided and the decided rows."""
    found = page.get(SESSION).json()["rows"]
    return found["undecided"], found["decided"]


def by_account(page: TestClient, *names: str) -> tuple[dict[str, int], ...]:
    found = page.get(SESSION).json()["rows"]
    return tuple({one["account_id"]: one["rows"] for one in found[name]} for name in names)


def missing(page: TestClient) -> tuple[dict[str, int], ...]:
    """Return the rows that were never saved, and those that were changed since."""
    return by_account(page, "not_saved", "changed_after_saving")


def too_much(page: TestClient) -> tuple[dict[str, int], ...]:
    """Return the saved rows that were left out since, and those that were marked as unknown."""
    return by_account(page, "left_out_after_saving", "unknown_after_saving")


def save(page: TestClient, target: str = "mmex-qif", **wanted: object) -> None:
    answer = export(page, target, **wanted)
    assert answer.status_code == 200, answer.json()


def three_shops(page: TestClient, accounts: Ids, food: str) -> tuple[str, str]:
    """Open two decided rows of one account and one of another."""
    one, other = accounts["chequing"], accounts["savings"]
    open_file(page, one, (8, "SHOP 1", "-1.00"), (12, "SHOP 2", "-2.00"))
    open_file(page, other, (9, "SHOP 3", "-3.00"))
    for text in ("SHOP 1", "SHOP 2", "SHOP 3"):
        confirm(page, text, food)
    return one, other


def test_one_of_two_accounts(page: TestClient, accounts: Ids, food: str) -> None:
    one, other = three_shops(page, accounts, food)
    preview(page)
    assert missing(page) == ({one: 2, other: 1}, {})

    save(page, account_ids=[one])
    assert counts(page) == (0, 3)
    assert missing(page) == ({other: 1}, {})

    save(page, account_ids=[other])
    assert missing(page) == ({}, {})


def test_some_days_only(page: TestClient, accounts: Ids, food: str) -> None:
    one, other = three_shops(page, accounts, food)

    save(page, from_date="2026-12-10")
    assert missing(page) == ({one: 1, other: 1}, {})

    save(page, to_date="2026-12-09")
    assert missing(page) == ({}, {})


def test_a_smaller_part_or_another_program_later_changes_nothing(
    page: TestClient, accounts: Ids, food: str
) -> None:
    three_shops(page, accounts, food)
    save(page)

    save(page, account_ids=[accounts["savings"]])
    save(page, "general-csv", from_date="2026-12-10")

    assert missing(page) == ({}, {})


def test_a_row_that_changed_after_saving(page: TestClient, accounts: Ids, food: str) -> None:
    one, _ = three_shops(page, accounts, food)
    save(page)

    confirm(page, "SHOP 2", food, payee="Another Shop")
    assert missing(page) == ({}, {one: 1})
    # The file has the row as it was, so it is right again.
    undo(page)
    assert missing(page) == ({}, {})

    confirm(page, "SHOP 2", add_category(page, "Gifts"))
    assert missing(page) == ({}, {one: 1})
    save(page, account_ids=[one], from_date="2026-12-10")
    assert missing(page) == ({}, {})


@pytest.mark.parametrize("what", ["payees", "categories"])
def test_a_new_name_in_the_settings_is_not_in_the_file(
    page: TestClient, accounts: Ids, food: str, what: str
) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"))
    shop = {"id": add_payee(page, "Shop")["id"]}
    decide(page, [row(page, "SHOP 1")], "correct", payee=shop, category_id=food)
    save(page)
    (one,) = page.get(f"/api/v1/{what}").json()

    body, match = {"name": "New name"}, {"If-Match": f'"{one["revision"]}"'}
    answer = page.patch(f"/api/v1/{what}/{one['id']}", json=body, headers=match)

    assert answer.status_code == 200, answer.json()
    assert missing(page) == ({}, {accounts["chequing"]: 1})


def test_a_file_that_was_added_after_saving(page: TestClient, accounts: Ids, food: str) -> None:
    one, _ = three_shops(page, accounts, food)
    save(page)

    # One row is in the saved file already.
    open_file(page, one, (12, "SHOP 2", "-2.00"), (13, "SHOP 4", "-4.00"))
    assert counts(page)[0] == 1
    assert missing(page) == ({}, {})
    confirm(page, "SHOP 4", food)

    assert counts(page) == (0, 4)
    assert missing(page) == ({one: 1}, {})


def test_rows_that_are_left_out_are_not_missing(page: TestClient, accounts: Ids, food: str) -> None:
    one, other = three_shops(page, accounts, food)
    decide(page, [row(page, "SHOP 1")], "leave_out")
    save(page, account_ids=[one])

    decide(page, [row(page, "SHOP 3")], "leave_out")
    assert counts(page) == (0, 1)
    assert missing(page) == ({}, {})

    decide(page, [row(page, "SHOP 1"), row(page, "SHOP 3")], "put_back")
    for text in ("SHOP 1", "SHOP 3"):
        confirm(page, text, food)
    assert missing(page) == ({one: 1, other: 1}, {})


def test_an_export_that_was_refused_is_not_saved(
    page: TestClient, accounts: Ids, food: str
) -> None:
    one, other = three_shops(page, accounts, food)

    assert export(page, revision=1).status_code == 412
    decide(page, [row(page, "SHOP 3")], "unknown")
    assert export(page).status_code == 409
    assert missing(page) == ({one: 2}, {})

    save(page, leave_out_undecided=True)
    assert counts(page) == (1, 2)
    assert missing(page) == ({}, {})
    confirm(page, "SHOP 3", food)
    assert missing(page) == ({other: 1}, {})


def test_both_sides_of_a_transfer(page: TestClient, accounts: Ids) -> None:
    """A linked transfer is one entry for both rows. Another program gets one for each account."""
    one, other = accounts["chequing"], accounts["savings"]
    open_pair(page, accounts)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert missing(page) == ({one: 1, other: 1}, {})

    save(page, "general-csv", account_ids=[one])
    assert missing(page) == ({other: 1}, {})
    save(page, account_ids=[one])
    assert missing(page) == ({}, {})


@pytest.mark.parametrize("target", ["mmex-qif", "general-csv"])
def test_the_other_side_of_a_saved_transfer(page: TestClient, accounts: Ids, target: str) -> None:
    """A program that links transfers has one entry for both sides, so it has the new row too."""
    one, other = accounts["chequing"], accounts["savings"]
    open_file(page, one, (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=other)
    save(page, target)
    assert missing(page) == ({}, {})

    open_file(page, other, (10, MOVE_IN, "200.00"))
    # Not a pair yet, so there is something to review and nothing is missing.
    assert counts(page)[0] > 0
    assert missing(page) == ({}, {})
    settled(page, "pair", MOVE_OUT, MOVE_IN)

    assert counts(page) == (0, 2)
    assert missing(page) == ({} if target == "mmex-qif" else {other: 1}, {})


def test_the_other_side_after_a_file_for_another_program(page: TestClient, accounts: Ids) -> None:
    one, other = accounts["chequing"], accounts["savings"]
    open_file(page, one, (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=other)
    save(page)
    save(page, "general-csv")

    open_file(page, other, (10, MOVE_IN, "200.00"))
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert missing(page) == ({}, {})

    save(page, "general-csv", account_ids=[one])
    assert missing(page) == ({}, {})


@pytest.mark.parametrize("day_out", [8, 9])
def test_the_side_that_the_money_left_comes_later(
    page: TestClient, accounts: Ids, day_out: int
) -> None:
    """The saved entry has the other payee, and maybe another day and number."""
    one, other = accounts["chequing"], accounts["savings"]
    open_file(page, other, (9, MOVE_IN, "200.00"))
    settled(page, "write", MOVE_IN, other_account_id=one)
    save(page)

    open_file(page, one, (day_out, MOVE_OUT, "-200.00"))
    settled(page, "pair", MOVE_OUT, MOVE_IN)

    assert missing(page) == ({}, {one: 1, other: 1})


def test_another_account_on_the_other_side(page: TestClient, accounts: Ids) -> None:
    one = accounts["chequing"]
    open_file(page, one, (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=accounts["savings"])
    save(page)

    settled(page, "write", MOVE_OUT, other_account_id=new_account(page, "Example New"))

    assert missing(page) == ({}, {one: 1})


def test_never_saved_and_changed_at_the_same_time(
    page: TestClient, accounts: Ids, food: str
) -> None:
    one, other = three_shops(page, accounts, food)
    save(page, account_ids=[one], to_date="2026-12-10")
    assert missing(page) == ({one: 1, other: 1}, {})

    confirm(page, "SHOP 1", food, payee="Another Shop")
    assert missing(page) == ({one: 1, other: 1}, {one: 1})

    save(page)
    assert missing(page) == ({}, {})


def test_every_saved_row_changed(page: TestClient, accounts: Ids, food: str) -> None:
    one, other = three_shops(page, accounts, food)
    save(page)
    for text in ("SHOP 1", "SHOP 2", "SHOP 3"):
        confirm(page, text, food, payee="Another Shop")
    assert missing(page) == ({}, {one: 2, other: 1})


@pytest.mark.parametrize(("action", "place"), [("leave_out", 0), ("unknown", 1)])
def test_a_saved_row_that_is_not_wanted_any_more(
    page: TestClient, accounts: Ids, food: str, action: str, place: int
) -> None:
    one, other = three_shops(page, accounts, food)
    save(page, account_ids=[one])
    assert too_much(page) == ({}, {})

    decide(page, [row(page, "SHOP 1"), row(page, "SHOP 3")], action)
    assert too_much(page)[place] == {one: 1}
    assert too_much(page)[1 - place] == {}
    assert missing(page) == ({}, {})

    # Back as it was.
    undo(page)
    assert too_much(page) == ({}, {})
    assert missing(page) == ({other: 1}, {})


def test_a_row_that_was_put_back(page: TestClient, accounts: Ids, food: str) -> None:
    one, _ = three_shops(page, accounts, food)
    save(page)
    decide(page, [row(page, "SHOP 1")], "leave_out")
    assert too_much(page) == ({one: 1}, {})

    decide(page, [row(page, "SHOP 1")], "put_back")
    assert too_much(page) == ({}, {})
    confirm(page, "SHOP 1", food)
    assert missing(page) == ({}, {})


@pytest.mark.parametrize("target", ["mmex-qif", "general-csv"])
def test_a_new_file_without_the_row(
    page: TestClient, accounts: Ids, food: str, target: str
) -> None:
    one, other = three_shops(page, accounts, food)
    save(page, target)
    decide(page, [row(page, "SHOP 1")], "leave_out")

    # Files for another account or other days do not replace the one with the row.
    save(page, target, account_ids=[other])
    save(page, target, from_date="2026-12-10")
    assert too_much(page) == ({one: 1}, {})

    save(page, target, account_ids=[one])
    assert too_much(page) == ({}, {})
    decide(page, [row(page, "SHOP 1")], "put_back")
    confirm(page, "SHOP 1", food)
    assert missing(page) == ({one: 1}, {})


@pytest.mark.parametrize("day_out", [8, 9])
def test_another_number_is_another_entry(page: TestClient, accounts: Ids, day_out: int) -> None:
    """The number depends on the day on which the money left. The payee is the same here."""
    one, other = accounts["chequing"], accounts["savings"]
    own = add_category(page, "Own accounts", "transfer")
    same: dict[str, Any] = {"payee": {"name": "Example"}, "category_id": own}
    open_file(page, other, (9, MOVE_IN, "200.00"))
    settled(page, "write", MOVE_IN, other_account_id=one)
    decide(page, [row(page, MOVE_IN)], "correct", **same)
    save(page)

    open_file(page, one, (day_out, MOVE_OUT, "-200.00"))
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    decide(page, [row(page, MOVE_OUT)], "correct", **same)

    assert missing(page) == ({}, {} if day_out == 9 else {one: 1, other: 1})


def test_a_new_file_without_the_transfer(page: TestClient, accounts: Ids, food: str) -> None:
    one, other = accounts["chequing"], accounts["savings"]
    open_file(page, one, (8, MOVE_OUT, "-200.00"), (9, "SHOP", "-1.00"))
    confirm(page, "SHOP", food)
    settled(page, "write", MOVE_OUT, other_account_id=other)
    save(page)
    decide(page, [row(page, MOVE_OUT)], "leave_out")
    save(page)

    decide(page, [row(page, MOVE_OUT)], "put_back")
    settled(page, "write", MOVE_OUT, other_account_id=other)

    assert missing(page) == ({one: 1}, {})


def test_a_transfer_that_was_left_out(page: TestClient, accounts: Ids) -> None:
    one, other = accounts["chequing"], accounts["savings"]
    open_pair(page, accounts)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    save(page)

    decide(page, [row(page, MOVE_OUT), row(page, MOVE_IN)], "leave_out")
    assert too_much(page) == ({one: 1, other: 1}, {})
    decide(page, [row(page, MOVE_OUT), row(page, MOVE_IN)], "put_back")
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert (missing(page), too_much(page)) == (({}, {}), ({}, {}))

    # The linked entry is still right for the side that is written alone.
    settled(page, "separate", MOVE_OUT, MOVE_IN)
    decide(page, [row(page, MOVE_IN)], "leave_out")
    assert too_much(page) == ({other: 1}, {})
    settled(page, "write", MOVE_OUT, other_account_id=other)
    assert (missing(page), too_much(page)) == (({}, {}), ({}, {}))


def test_a_change_of_a_linked_transfer(page: TestClient, accounts: Ids) -> None:
    """A linked entry has no category, and the payee of the side that the money left."""
    own = add_category(page, "Own accounts", "transfer")
    one, other = accounts["chequing"], accounts["savings"]
    open_pair(page, accounts)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    save(page)

    decide(page, [row(page, MOVE_OUT)], "correct", category_id=own)
    assert missing(page) == ({}, {})
    decide(page, [row(page, MOVE_IN)], "correct", payee={"name": "Other"}, category_id=own)
    assert missing(page) == ({}, {})
    decide(page, [row(page, MOVE_OUT)], "correct", payee={"name": "Example"}, category_id=own)
    assert missing(page) == ({}, {one: 1, other: 1})


def test_what_was_saved_is_forgotten_with_the_files(
    page: TestClient, session: Session, accounts: Ids, food: str
) -> None:
    one, other = accounts["chequing"], accounts["savings"]
    open_file(page, one, (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=other)
    three_shops(page, accounts, food)
    save(page)
    assert (len(session._saved), len(session._saved._linked)) == (4, 1)
    kept = repr(session._saved._entries) + repr(session._saved._linked)
    assert "Shop" not in kept
    assert "Food" not in kept
    assert "TC1" not in kept

    state = page.get(SESSION).json()
    path = f"{SESSION}/files/{state['files'][1]['id']}"
    match = {"If-Match": f'"{state["revision"]}"'}
    state = page.delete(path, headers=match).json()
    assert len(session._saved) == 2

    page.delete(SESSION, headers={"If-Match": f'"{state["revision"]}"'})
    assert (len(session._saved), len(session._saved._linked)) == (0, 0)
