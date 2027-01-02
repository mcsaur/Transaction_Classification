"""Matching a budget with the bank files: FIN-22. All rows are invented."""

from collections import Counter
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.core.matching import matched_by_count

from .test_history import HISTORY
from .test_session_api import FILES, PATH, at, new_account, open_file

BUDGET = "ID,Date,Status,Type,Account,Payee,Category,Amount,Currency,Number,Notes\n"
BANK = "Date,Transaction Details,Funds Out,Funds In\n"


@pytest.mark.parametrize(
    ("texts", "entries", "expected"),
    [
        ("A", "x", 1),
        ("", "x", 0),
        ("AB", "", 0),
        # Equal on one side: any order is right.
        ("AA", "xx", 2),
        ("AA", "xy", 2),
        ("AB", "xx", 2),
        # One is left, and it does not matter which.
        ("AAA", "xx", 2),
        ("AA", "x", 1),
        ("A", "xx", 1),
        ("AB", "xxx", 2),
        ("AAA", "xy", 2),
        # Not clear:
        ("AB", "xy", None),
        ("AB", "x", None),
        ("A", "xy", None),
        ("AAB", "xx", None),
        ("AA", "xxy", None),
        ("AAB", "xxy", None),
    ],
)
def test_equal_rows_are_matched_by_count(texts: str, entries: str, expected: int | None) -> None:
    assert matched_by_count(list(texts), list(entries)) == expected


@given(st.lists(st.sampled_from("AB"), max_size=5), st.lists(st.sampled_from("xy"), max_size=5))
def test_a_match_never_depends_on_the_order(texts: list[str], entries: list[str]) -> None:
    """Whatever the order, the same pairs of text and entry are found, and the same rest."""

    def found(some: list[str], others: list[str]) -> tuple[Any, ...] | None:
        matched = matched_by_count(some, others)
        if matched is None:
            return None
        pairs = Counter(zip(some[:matched], others[:matched], strict=True))
        return pairs, Counter(some[matched:]), Counter(others[matched:])

    assert found(texts, entries) == found(sorted(texts), sorted(entries))
    assert found(texts, entries) == found(sorted(texts), sorted(entries, reverse=True))


def open_both(page: TestClient, bank: str, budget: str) -> dict[str, Any]:
    account_id = new_account(page, name="One")
    state = open_file(page, BANK + bank).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    answer = page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    assert answer.status_code == 200
    headers = {"X-File-Name": "budget.csv"}
    assert page.post(HISTORY, content=BUDGET + budget, headers=headers).status_code == 201
    found: dict[str, Any] = page.get(HISTORY).json()
    return found


def entry(number: int, day: str, payee: str, amount: str, **other: str) -> str:
    kind, account = other.get("kind", "Withdrawal"), other.get("account", "One")
    category = other.get("category", "Food")
    return f"{number},2026-10-{day},,{kind},{account},{payee},{category},{amount},CAD,,\n"


def test_every_row_and_entry_is_in_exactly_one_place(page: TestClient) -> None:
    bank = (
        "10/01/2026,BEFORE THE BUDGET,1.00,\n"
        "10/02/2026,GROCER,41.23,\n"
        "10/03/2026,COFFEE,3.50,\n10/03/2026,COFFEE,3.50,\n10/03/2026,COFFEE,3.50,\n"
        "10/04/2026,SHOP A,5.00,\n10/04/2026,SHOP B,5.00,\n"
        "10/05/2026,REFUND,,9.00\n"
        "10/06/2026,TO SAVINGS,200.00,\n"
        "10/07/2026,BIG STORE,20.00,\n"
        "10/08/2026,NOT IN THE BUDGET,7.00,\n"
    )
    budget = (
        entry(1, "02", "Grocer", "-41.23")
        + entry(2, "03", "Cafe", "-3.50")
        + entry(3, "03", "Cafe", "-3.50")
        + entry(4, "04", "Shop A", "-5.00")
        + entry(5, "04", "Shop B", "-5.00")
        + entry(6, "05", "Shop A", "-9.00")  # the other direction
        + entry(7, "06", "Two", "-200.00", kind="Transfer", category="Transfer")
        + entry(7, "06", "One", "200.00", kind="Transfer", category="Transfer", account="Two")
        + entry(8, "07", "Big Store", "-5.00")
        + entry(8, "07", "Big Store", "-15.00", category="Clothes")
        + entry(9, "08", "Typed by hand", "-7.01")
        + entry(10, "09", "After the bank file", "-1.00")
    )
    (found,) = open_both(page, bank, budget)["matches"]

    counts = {key: value for key, value in found.items() if isinstance(value, int)}
    assert counts == {
        "matched": 5,  # grocer, two coffees, the transfer, and the split entry by its total
        "rows_not_matched": 3,
        "entries_not_matched": 2,
        "rows_not_clear": 2,
        "entries_not_clear": 2,
        "rows_outside": 1,
        "entries_outside": 1,
    }
    assert sum(counts[key] for key in counts if key == "matched" or key.startswith("rows")) == 11
    assert found["rows"] == [
        {"date": "2026-10-03", "amount": "-3.50", "original_text": "COFFEE"},
        {"date": "2026-10-05", "amount": "9.00", "original_text": "REFUND"},
        {"date": "2026-10-08", "amount": "-7.00", "original_text": "NOT IN THE BUDGET"},
    ]
    assert [(one["line"], one["amount"], one["payee"]) for one in found["entries"]] == [
        (7, "-9.00", "Shop A"),
        (12, "-7.01", "Typed by hand"),
    ]
    (group,) = found["not_clear"]
    assert [one["original_text"] for one in group["rows"]] == ["SHOP A", "SHOP B"]
    assert [one["payee"] for one in group["entries"]] == ["Shop A", "Shop B"]


def test_a_transfer_and_a_split_with_ids_of_their_own(page: TestClient) -> None:
    """Both lines of a transfer have one ID, but each one matches in its own account."""
    budget = (
        entry(7, "06", "Two", "-200.00", kind="Transfer")
        + entry(8, "06", "Big Store", "-5.00")
        + entry(8, "06", "Big Store", "-15.00", category="Clothes")
        + entry(7, "06", "One", "200.00", kind="Transfer", account="Two")
    )
    first = open_both(page, "10/06/2026,TO SAVINGS,200.00,\n10/06/2026,BIG STORE,20.00,\n", budget)
    assert (first["entries"], first["transfers"], first["splits"]) == (2, 1, 1)

    second = new_account(page, name="Two", reference_key="example-two")
    state = open_file(page, BANK + "10/06/2026,FROM CHEQUING,,200.00\n", "b.csv").json()
    path = f"{FILES}/{state['files'][1]['id']}"
    assert page.get(HISTORY).json()["files_not_counted"] == 1
    page.patch(path, json={"account_id": second}, headers=at(state["revision"]))

    found = page.get(HISTORY).json()
    assert (found["entries"], found["transfers"], found["splits"]) == (3, 2, 1)
    assert [one["matched"] for one in found["matches"]] == [2, 1]
    assert found["files_not_counted"] == 0


@pytest.mark.parametrize(
    ("other", "not_clear"),
    [
        ({}, 0),
        ({"payee": "Another Shop"}, 2),
        ({"category": "Clothes"}, 2),
        ({"kind": "Transfer"}, 2),
    ],
)
def test_everything_the_budget_says_has_to_be_the_same(
    page: TestClient, other: dict[str, str], not_clear: int
) -> None:
    second = {"payee": "Shop", **other}
    budget = entry(1, "04", "Shop", "-5.00") + entry(2, "04", amount="-5.00", **second)
    bank = "10/04/2026,SHOP A,5.00,\n10/04/2026,SHOP B,5.00,\n"
    (found,) = open_both(page, bank, budget)["matches"]

    assert (found["rows_not_clear"], found["matched"]) == (not_clear, 2 - not_clear)


def test_the_same_amount_in_another_account_is_no_match(page: TestClient) -> None:
    new_account(page, name="Two", reference_key="example-two")
    budget = entry(1, "02", "Grocer", "-1.00", account="Two")
    first, second = open_both(page, "10/02/2026,GROCER,1.00,\n", budget)["matches"]

    assert (first["matched"], first["rows_outside"]) == (0, 1)
    assert (second["matched"], second["entries_outside"]) == (0, 1)


def test_long_lists_are_cut_but_the_counts_are_complete(page: TestClient) -> None:
    rows = "".join(f"10/02/2026,SHOP {number},{number}.00,\n" for number in range(100, 220))
    budget = entry(1, "02", "Shop", "-0.01")
    (found,) = open_both(page, rows, budget)["matches"]

    assert (found["rows_not_matched"], len(found["rows"])) == (120, 100)


def test_matching_changes_nothing(page: TestClient) -> None:
    # No known brand starts like this name, because a row also comes with suggestions.
    open_both(page, "10/02/2026,ZORBLAT,41.23,\n", entry(1, "02", "Zorblat", "-41.23"))
    before = page.get(PATH).json()
    page.get(HISTORY)

    assert page.get(PATH).json() == before
    # The budget says "Zorblat", but nothing is learned before the user agrees.
    assert "Zorblat" not in page.post(f"{PATH}/rows", json={}).text
    assert "Zorblat" not in page.get("/api/v1/payees").text
