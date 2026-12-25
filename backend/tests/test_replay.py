"""Testing the program with the past of a budget: CE-27. All names are invented."""

from collections import Counter
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from transaction_classification.application.categories import Category
from transaction_classification.application.history import EntryKind, HistoryEntry, name_key
from transaction_classification.application.history_categories import NameAction, NameChoice
from transaction_classification.application.history_matches import match_history
from transaction_classification.application.history_proposals import (
    KnownSettings,
    Proposal,
    Proposals,
    ProposedChoice,
    as_ticked_at_first,
    check_approval,
    propose,
)
from transaction_classification.application.payees import PayeeKind
from transaction_classification.application.replay import (
    NotCompared,
    Outcome,
    PlaceNow,
    Replay,
    WrongPayee,
    _Past,
    find_payees,
    replay,
)
from transaction_classification.application.review import OpenRow
from transaction_classification.application.row_payees import RowGroup
from transaction_classification.application.settings import Account
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import (
    Direction,
    PatternField,
    PatternTest,
    TransactionType,
    TypeDecision,
    TypePattern,
    TypeSource,
)

from .test_decisions import decide
from .test_history import HISTORY
from .test_history_categories import CATEGORIES, choose
from .test_history_matches import BANK, BUDGET, entry
from .test_history_proposals import (
    DEFAULTS,
    PAYEES,
    Row,
    amount,
    approve,
    as_proposed,
    by_payee,
    found,
    learn,
    use,
)
from .test_review import find
from .test_session_api import FILES, PATH, at, new_account, open_file

REPLAY = f"{HISTORY}/replay"
OUTCOMES = ("ready_right", "ready_wrong", "suggested_right", "suggested_wrong", "left_to_user")


def replayed(page: TestClient) -> dict[str, Any]:
    answer = page.get(REPLAY)
    assert answer.status_code == 200
    body: dict[str, Any] = answer.json()
    return body


def counts(page: TestClient) -> tuple[int, ...]:
    """Return the outcomes of all months together, in the order of OUTCOMES."""
    months = replayed(page)["months"]
    return tuple(sum(one[name] for one in months) for name in OUTCOMES)


def not_compared(page: TestClient) -> dict[str, tuple[int, int]]:
    return {one["reason"]: (one["rows"], one["ready"]) for one in replayed(page)["not_compared"]}


def open_months(page: TestClient, *rows: tuple[str, str, str, str]) -> None:
    """Open rows of any day, each with its day, text, payee and category."""
    account_id = new_account(page, name="One", institution="Example Bank")
    bank = "".join(
        f"{day[5:7]}/{day[8:]}/{day[:4]},{text},{number}.00,\n"
        for number, (day, text, _, _) in enumerate(rows, 1)
    )
    state = open_file(page, BANK + bank).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    budget = "".join(
        f"{number},{day},,Withdrawal,One,{payee},{category},-{number}.00,CAD,,\n"
        for number, (day, _, payee, category) in enumerate(rows, 1)
    )
    headers = {"X-File-Name": "budget.csv"}
    assert page.post(HISTORY, content=BUDGET + budget, headers=headers).status_code == 201


# --- Only earlier rows


def test_each_row_is_tested_with_the_days_before_it(page: TestClient) -> None:
    learn(page, *[("GROCER", "Grocer", "Food")] * 5)
    use(page, "Food")
    # Unknown, then one entry gives a possible category, then two are enough for "always".
    assert counts(page) == (3, 0, 1, 0, 1)
    assert replayed(page)["not_compared"] == []


def test_rows_of_the_same_day_teach_each_other_nothing(page: TestClient) -> None:
    day = "2026-10-05"
    open_months(page, *[(day, "GROCER", "Grocer", "Food")] * 4)
    use(page, "Food")
    assert counts(page) == (0, 0, 0, 0, 4)


def test_an_always_choice_stays_and_later_rows_are_ready_and_wrong(page: TestClient) -> None:
    categories = ("Food", "Food", "Food", "Clothes", "Food", "Clothes", "Clothes", "Food")
    learn(page, *(("BIG STORE", "Big Store", one) for one in categories))
    use(page, "Food", "Clothes")
    assert counts(page) == (3, 3, 1, 0, 1)


def test_learning_from_later_rows_would_look_better(page: TestClient) -> None:
    """The wrong method is the program itself after it learned from the whole export."""
    rows: list[Row] = [
        ("BIG STORE", "Big Store", "Food"),
        ("BIG STORE", "Big Store", "Food"),
        ("BIG STORE", "Big Store", "Clothes"),
        ("KIOSK", "Kiosk", "Food"),
        ("KIOSK", "Kiosk", "Food"),
        ("BAKER", "Baker", "Food"),
        ("BAKER", "Baker", "Food"),
    ]
    learn(page, *rows)
    ids = use(page, "Food", "Clothes")
    right_method = counts(page)
    assert right_method == (0, 1, 3, 0, 3)

    done = approve(page, *(as_proposed(one) for one in found(page)["payees"]))
    assert done.status_code == 200
    shown = find(page)["rows"]
    wrong_method = Counter[str]()
    for row, (_, _, category) in zip(shown, rows, strict=True):
        candidates = [one["id"] for one in row["category"]["candidates"]]
        is_right = candidates == [ids[category]]
        wrong_method[f"{row['state']} {'right' if is_right else 'wrong'}"] += 1
    # The mixed store gets no choice, so its mistake is not visible. The others are ready at once.
    assert wrong_method["ready wrong"] == 0 < right_method[1]
    assert wrong_method["ready right"] == 4 > right_method[0]

    # What was saved came from later rows too, so it does not count.
    assert counts(page) == right_method


# --- The same with any rows, without files or settings

ACCOUNT = Account(
    reference_key="one", name="One", institution="Bank", currency_code="CAD", id="account"
)
USED = {
    name: Category(name, name, "", CategoryKind.EXPENSE, None, None, is_active=True, revision=1)
    for name in ("Food", "Clothes")
}
USED["Wages"] = replace(USED["Food"], id="Wages", name="Wages", kind=CategoryKind.INCOME)
CASH = TypePattern(
    PatternField.ORIGINAL_DESCRIPTION,
    PatternTest.STARTS_WITH,
    "STORES ATM",
    TransactionType.EXPENSE,
    is_cash=True,
)
# The month, the text of the bank, and the payee and category of the budget. Money comes in with a
# "+" before the text. Without a text
# or a payee, only one side has it.
type Past = tuple[int, str, str, str]
SOME_ROWS = st.lists(
    st.tuples(
        st.integers(1, 9),
        st.sampled_from(
            [
                "STORES NORTH",
                "STORES SOUTH",
                "STORES EAST",
                "STORES ATM",
                "KIOSK",
                "+KIOSK",
                "+STORES EAST",
                "",
            ]
        ),
        st.sampled_from(["Store", "Kiosk", "Other", ""]),
        st.sampled_from([*sorted(USED), "Unknown"]),
    ),
    max_size=24,
)


def past_of(past: list[Past], *, equal: bool = False) -> Replay:
    """Test these rows. Each has its own amount, or the equal ones of a month have the same."""
    rows, entries = [], []
    for number, (month, text, payee, category) in enumerate(past):
        day, is_in = date(2026, month, 5), text.startswith("+")
        # Another month is another day, so only rows of the same month can be equal.
        size = Decimal(1 + (past.index((month, text, payee, category)) if equal else number))
        money = size if is_in else -size
        direction = Direction.MONEY_IN if is_in else Direction.MONEY_OUT
        found = TransactionType.UNKNOWN if is_in else TransactionType.EXPENSE
        bank = BankTransaction(
            number,
            day,
            money,
            "CAD",
            text,
            cleaned_text=text.lower().removeprefix("+"),
            type_decision=TypeDecision(
                found, TypeSource.FALLBACK, direction, CASH if text == "STORES ATM" else None
            ),
        )
        if text:
            rows.append(OpenRow(str(number), "file", ACCOUNT.id, bank, None))
        if payee:
            entries.append(
                HistoryEntry(number, ACCOUNT.id, day, money, EntryKind.ORDINARY, payee, category)
            )
    names = {name_key(one): NameChoice(NameAction.USE, one) for one in USED}
    names[name_key("Unknown")] = NameChoice(NameAction.IGNORE)
    matches = match_history(rows, entries)
    return replay(rows, entries, matches, names, [ACCOUNT], list(USED.values()))


@given(SOME_ROWS, SOME_ROWS, st.integers(1, 9))
@settings(max_examples=60, deadline=None)
def test_later_rows_never_change_earlier_months(
    past: list[Past], others: list[Past], last: int
) -> None:
    before = [one for one in past if one[0] <= last]
    later = [one for one in others if one[0] > last]
    whole = past_of([*before, *later]).months
    assert tuple(one for one in whole if one.month.month <= last) == past_of(before).months


class _SimplePast(_Past):
    """The slow way: propose everything of the days before again, each day."""

    def _learn(self, day: date) -> None:
        rows = [one for one in self._rows if one.transaction.date < day]
        found = propose(
            [one for one in self._entries if one.date < day],
            [self._matched[one.id] for one in rows if one.id in self._matched],
            {RowGroup.of(one.account_id, one.transaction) for one in rows},
            self._names,
            KnownSettings(
                self._accounts,
                list(self._learned.payees.values()),
                self._learned.defaults,
                self._categories,
            ),
            self._learned.became,
        )
        wanted = as_ticked_at_first(found)
        for one, new in zip(wanted, check_approval(wanted, found, self._categories), strict=True):
            self._learned.add(simple_text(one.name), new, day)


def slowly(past: list[Past]) -> Replay:
    with patch("transaction_classification.application.replay._Past", _SimplePast):
        return past_of(past)


@given(SOME_ROWS)
@settings(max_examples=300, deadline=None)
def test_the_quick_way_gives_the_same_counts_as_the_simple_one(past: list[Past]) -> None:
    assert past_of(past) == slowly(past)


def test_the_quick_and_the_simple_way_for_a_budget_with_everything() -> None:
    past: list[Past] = []
    for month in range(1, 10):
        past += [
            # Equal rows of one day.
            (month, "KIOSK", "Kiosk", "Food"),
            (month, "KIOSK", "Kiosk", "Food"),
            # Becomes mixed.
            (month, "STORES NORTH", "Store", "Food" if month < 5 else "Clothes"),
            # Money in both directions, the second one later.
            (month, "BAKER", "Baker", "Food"),
            *([(month, "+BAKER", "Baker", "Wages")] if month > 3 else []),
            # Never the same category twice in a row, and a new store.
            (month, "MARKET", "Market", "Food" if month % 2 else "Clothes"),
            *([(month, "NEW STORE", "New", "Food")] if month > 7 else []),
            # Another name of the bank later, and one that is never in the budget.
            (month, "STORES SOUTH" if month > 6 else "STORES NORTH", "Store", "Food"),
            (month, "STORES EAST", "", ""),
            (month, "STORES ATM", "Cash", "Food"),
            (month, "", "Baker", "Clothes" if month == 8 else "Food"),
        ]
    result = past_of(past, equal=True)
    with patch("transaction_classification.application.replay._Past", _SimplePast):
        assert past_of(past, equal=True) == result
    total = sum((Counter(one.outcomes) for one in result.months), Counter[Outcome]())
    assert set(total) == set(Outcome)
    assert {one.reason: one.rows for one in result.not_compared} == {
        NotCompared.NO_ENTRY: 9,
        NotCompared.CASH: 9,
    }


@given(SOME_ROWS)
@settings(max_examples=60, deadline=None)
def test_the_category_of_a_row_only_says_whether_it_is_right(past: list[Past]) -> None:
    past = sorted(past, key=lambda one: one[0])
    if not past:
        return
    month, text, payee, category = past[-1]
    if text in ("", "STORES ATM") or not payee or category not in ("Food", "Clothes"):
        return
    other = "Food" if category == "Clothes" else "Clothes"
    results = [
        Counter(past_of([*past[:-1], (month, text, payee, one)]).months[-1].outcomes)
        for one in (category, other)
    ]
    ready = [one[Outcome.READY_RIGHT] + one[Outcome.READY_WRONG] for one in results]
    left = [one[Outcome.LEFT_TO_USER] for one in results]
    assert (ready[0], left[0]) == (ready[1], left[1])


def test_a_start_that_fits_other_names_waits_until_they_have_a_payee() -> None:
    both: list[Past] = [(1, "STORES NORTH", "Store", "Food"), (1, "STORES SOUTH", "Store", "Food")]
    # Nobody knows whose this one is, so nothing is ticked.
    unknown: Past = (1, "STORES EAST", "", "")
    ready = [Outcome.READY_RIGHT, Outcome.LEFT_TO_USER]
    later: Past = (3, "STORES NORTH", "Store", "Food")
    march = past_of([*both, unknown, later]).months[-1].outcomes
    assert [march.get(one, 0) for one in ready] == [0, 1]
    # In February it gets a payee of its own, so the two names are proposed as they are.
    last = past_of([*both, unknown, (2, "STORES EAST", "Other", "Food"), later]).months[-1]
    assert [last.outcomes.get(one, 0) for one in ready] == [1, 0]


def test_a_start_stays_open_only_for_names_that_could_get_a_payee() -> None:
    """The names of a start that is not proposed are proposed as they are."""
    both: list[Past] = [(2, "STORES NORTH", "Store", "Food"), (2, "STORES SOUTH", "Store", "Food")]
    later: Past = (3, "STORES NORTH", "Store", "Food")
    # The budget has two payees for this name, so it gets none, but it is not of the store.
    mixed: list[Past] = [(1, "STORES EAST", one, "Food") for one in ("Other", "Kiosk")]
    assert past_of([*mixed, *both, later]).months[-1].outcomes == {Outcome.READY_RIGHT: 1}
    # Cash gets no text, so the user has to look at the start.
    cash: Past = (1, "STORES ATM", "Other", "Food")
    assert past_of([cash, *both, later]).months[-1].outcomes == {Outcome.LEFT_TO_USER: 1}


def test_a_new_name_of_the_bank_is_added_to_a_payee_with_a_choice() -> None:
    past: list[Past] = [(month, "KIOSK", "Kiosk", "Food") for month in (1, 2)]
    past += [(month, "STORES EAST", "Kiosk", "Food") for month in (3, 4)]
    assert [set(one.outcomes) for one in past_of(past).months] == [
        {Outcome.LEFT_TO_USER},
        {Outcome.SUGGESTED_RIGHT},
        {Outcome.LEFT_TO_USER},
        {Outcome.READY_RIGHT},
    ]


def test_a_mixed_payee_gets_more_possible_categories() -> None:
    # A category for income does not suit a purchase, so only one is left at first.
    used = ("Food", "Wages", "Food", "Clothes", "Food")
    past: list[Past] = [(month, "KIOSK", "Kiosk", one) for month, one in enumerate(used, 1)]
    months = [set(one.outcomes) for one in past_of(past).months]
    assert months[2] == {Outcome.SUGGESTED_RIGHT}
    assert months[4] == {Outcome.LEFT_TO_USER}


def test_money_in_gets_its_own_choice_later() -> None:
    past: list[Past] = [(month, "KIOSK", "Kiosk", "Food") for month in (1, 2)]
    past += [(month, "+KIOSK", "Kiosk", "Wages") for month in (3, 4, 5)]
    months = past_of(past).months
    assert [one.outcomes.get(Outcome.READY_RIGHT, 0) for one in months] == [0, 0, 0, 0, 1]


# --- What is counted


def test_every_row_is_in_one_place(page: TestClient) -> None:
    learn(
        page,
        *[("GROCER", "Grocer", "Food")] * 3,
        ("GROCER", "Grocer", "Unknown"),
        ("GROCER", "Grocer", "Vague"),
        ("GROCER", "Grocer", "Open"),
        ("GROCER", "Grocer", "Old"),
        ("GROCER", "Grocer", ""),
        ("GROCER", "Grocer", "Food"),
    )
    answer = choose(
        page,
        {"name": "Food", "action": "add", "kind": "expense"},
        {"name": "Old", "action": "add", "kind": "expense"},
        {"name": "Unknown", "action": "ignore"},
        {"name": "Vague", "action": "per_payee"},
    )
    old = next(one for one in answer.json()["names"] if one["name"] == "Old")
    path = f"{CATEGORIES}/{old['choice']['category_id']}"
    assert page.patch(path, json={"is_active": False}, headers=at(1)).status_code == 200

    assert counts(page) == (2, 0, 1, 0, 1)
    # All of them would have been ready, so the user would not have seen them.
    assert not_compared(page) == dict.fromkeys(
        ("no_category", "ignored_name", "vague_name", "name_not_decided", "archived"), (1, 1)
    )


def test_transfers_split_entries_and_rows_without_a_clear_entry(page: TestClient) -> None:
    account_id = new_account(page, name="One", institution="Example Bank")
    texts = ["GROCER", "GROCER", "GROCER", "GROCER", "GROCER", "KIOSK", "GROCER"]
    days = [1, 2, 3, 4, 5, 5, 6]
    bank = "".join(
        f"10/{day:02}/2026,{text},{day}.00,\n" for day, text in zip(days, texts, strict=True)
    )
    state = open_file(page, BANK + bank).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    budget = (
        entry(1, "01", "Grocer", "-1.00")
        + entry(2, "02", "Grocer", "-2.00")
        + entry(3, "03", "Two", "-3.00", kind="Transfer")
        + entry(4, "04", "Grocer", "-1.00")
        + entry(4, "04", "Grocer", "-3.00", category="Clothes")
        # Nobody can tell which of these two belongs to which row.
        + entry(5, "05", "Grocer", "-5.00")
        + entry(6, "05", "Kiosk", "-5.00", category="Clothes")
        # There is none for the last row.
        + entry(7, "07", "Grocer", "-7.00")
    )
    page.post(HISTORY, content=BUDGET + budget, headers={"X-File-Name": "budget.csv"})
    use(page, "Food", "Clothes")
    assert not_compared(page) == {
        "transfer": (1, 1),
        "split": (1, 1),
        "not_clear": (2, 1),
        "no_entry": (1, 1),
    }
    assert counts(page) == (0, 0, 1, 0, 1)


def test_an_ordinary_entry_with_a_transfer_category_counts(page: TestClient) -> None:
    learn(page, *[("CARD", "Card", "Food")] * 2, ("CARD", "Card", "Card payment"))
    use(page, "Food")
    answer = choose(
        page,
        *(
            {"name": one["name"], "action": "use", "category_id": one["choice"]["category_id"]}
            for one in page.get(f"{HISTORY}/category-map").json()["names"]
            if one["choice"]
        ),
        {"name": "Card payment", "action": "add", "kind": "transfer"},
    )
    assert answer.status_code == 200
    assert counts(page) == (0, 1, 1, 0, 1)


def test_a_refund_gets_the_category_of_an_earlier_purchase(page: TestClient) -> None:
    account_id = new_account(page, name="One", institution="Example Bank")
    bank = (
        "10/01/2026,BIG STORE,1.00,\n"
        "10/02/2026,BIG STORE,2.00,\n"
        "10/03/2026,POS REFUND BIG STORE,,1.00\n"
        "10/04/2026,POS REFUND BIG STORE,,9.00\n"
        "10/05/2026,BIG STORE,9.00,\n"
    )
    state = open_file(page, BANK + bank).json()
    path = f"{FILES}/{state['files'][0]['id']}"
    page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    budget = (
        entry(1, "01", "Big Store", "-1.00", category="Clothes")
        + entry(2, "02", "Big Store", "-2.00")
        + entry(3, "03", "Big Store", "1.00", category="Clothes")
        # Its purchase comes later, so it is not known yet.
        + entry(4, "04", "Big Store", "9.00", category="Clothes")
        + entry(5, "05", "Big Store", "-9.00", category="Clothes")
    )
    page.post(HISTORY, content=BUDGET + budget, headers={"X-File-Name": "budget.csv"})
    use(page, "Food", "Clothes")
    # The second row is suggested wrongly, because the first one was for clothes.
    assert counts(page) == (0, 0, 1, 1, 3)


def test_people_are_left_to_the_user(page: TestClient) -> None:
    learn(page, *[("INTERAC E-TRANSFER SEND ALEX", "Alex Example", "Food")] * 4)
    use(page, "Food")
    assert counts(page) == (0, 0, 0, 0, 4)


def test_the_months_are_in_order_and_count_for_themselves(page: TestClient) -> None:
    open_months(
        page,
        ("2026-12-01", "GROCER", "Grocer", "Food"),
        ("2026-09-30", "GROCER", "Grocer", "Food"),
        ("2026-10-01", "GROCER", "Grocer", "Food"),
        ("2026-12-02", "GROCER", "Grocer", "Clothes"),
    )
    use(page, "Food", "Clothes")
    nothing = dict.fromkeys(OUTCOMES, 0)
    assert replayed(page)["months"] == [
        {"month": "2026-09", **nothing, "left_to_user": 1},
        {"month": "2026-10", **nothing, "suggested_right": 1},
        {"month": "2026-12", **nothing, "ready_right": 1, "ready_wrong": 1},
    ]


# --- Nothing is saved


def test_a_changeover_date_and_decisions_do_not_matter(page: TestClient) -> None:
    learn(page, *[("GROCER", "Grocer", "Food")] * 4)
    use(page, "Food")
    before = replayed(page)
    account = page.get("/api/v1/accounts").json()[0]
    path = f"/api/v1/accounts/{account['id']}"
    change = {"changeover_date": "2027-01-01"}
    assert page.patch(path, json=change, headers=at(account["revision"])).status_code == 200
    assert replayed(page)["months"] == before["months"]
    # Now they are confirmed, which the past could not know.
    account = page.get("/api/v1/accounts").json()[0]
    page.patch(path, json={"changeover_date": None}, headers=at(account["revision"]))
    food = page.get(CATEGORIES).json()[0]["id"]
    payee = page.post(PAYEES, json={"name": "Someone", "kind": "merchant"}).json()["id"]
    decide(page, find(page)["rows"], "correct", payee={"id": payee}, category_id=food)
    assert {one["state"] for one in find(page)["rows"]} == {"confirmed"}
    assert replayed(page)["months"] == before["months"]


def wrong_payees(page: TestClient) -> list[tuple[str, int, str]]:
    return [(one["name"], one["rows"], one["place"]) for one in replayed(page)["wrong_payees"]]


def test_the_payees_that_caused_wrong_rows(page: TestClient) -> None:
    def store(bank: str, name: str, *categories: str) -> list[tuple[str, str, str]]:
        return [(bank, name, one) for one in categories]

    learn(
        page,
        # The second payee takes the name away from both.
        *store("KIOSK", "Kiosk", "Food", "Food"),
        *store("KIOSK", "Other", "Clothes"),
        *store("GROCER", "Grocer", "Food", "Food", "Clothes"),
        *store("MARKET", "Market", "Food", "Food", "Clothes", "Clothes"),
        *store("BAKER", "Baker", "Food", "Food", "Food"),
    )
    use(page, "Food", "Clothes")
    assert wrong_payees(page) == [
        ("Market", 2, "proposed"),
        ("Grocer", 1, "proposed"),
        ("Kiosk", 1, "nowhere"),
    ]
    # Once it is saved, the user finds it on another page, under its new name.
    approve(page, as_proposed(by_payee(page)["Grocer"], new_name="Corner Shop"))
    assert ("Corner Shop", 1, "saved") in wrong_payees(page)
    names = {one["budget_name"] for one in replayed(page)["wrong_payees"]}
    assert names == {"Market", "Grocer", "Kiosk"}

    # A payee that the user added counts as saved too, and a deleted one is proposed again.
    page.post(PAYEES, json={"name": "MARKET", "kind": "merchant"})
    saved = {one["name"]: one["id"] for one in page.get(PAYEES).json()}
    page.delete(f"{PAYEES}/{saved['Corner Shop']}", headers=at(1))
    assert wrong_payees(page) == [
        ("MARKET", 2, "saved"),
        ("Grocer", 1, "proposed"),
        ("Kiosk", 1, "nowhere"),
    ]


def test_a_choice_that_is_still_proposed_counts_only_in_its_direction() -> None:
    out, into = Direction.MONEY_OUT, Direction.MONEY_IN
    category = next(iter(USED.values()))
    choice = ProposedChoice(out, 3, TransactionType.EXPENSE, category.id)
    one = Proposal(
        budget_name="Store",
        name="Store",
        payee=None,
        kind=PayeeKind.MERCHANT,
        ask_each_time=False,
        rows=3,
        texts=(),
        choices=(choice,),
        categories=(),
        is_recognized=False,
        found={},
    )
    now = Proposals((one,), (), 0, cash_payee_missing=False, taken_names=frozenset())
    wrong = [WrongPayee("STORE", 1, frozenset({some})) for some in (out, into)]
    found = find_payees(wrong, now, {})
    assert [some.place for some in found] == [PlaceNow.ALWAYS, PlaceNow.PROPOSED]
    # The page looks for the proposal by this name.
    assert found[0].budget_name == "Store"


def test_wrong_payees_come_without_details_and_are_not_logged(
    page: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    learn(page, *[("GROCER 77", "Shop", one) for one in ("Food", "Food", "Clothes")])
    use(page, "Food", "Clothes")
    with caplog.at_level("DEBUG"):
        answer = page.get(REPLAY)
    assert [one["name"] for one in answer.json()["wrong_payees"]] == ["Shop"]
    assert "Shop" not in caplog.text
    for text in ("GROCER", "Food", "Clothes", amount(2, "GROCER 77")):
        assert text.lower() not in answer.text.lower()


def test_names_of_wrong_payees_are_not_in_what_a_log_could_show() -> None:
    past: list[Past] = [(month, "KIOSK", "Kiosk", "Food") for month in (1, 2)]
    result = past_of([*past, (3, "KIOSK", "Kiosk", "Clothes")])
    assert [one.name for one in result.wrong_payees] == ["Kiosk"]
    assert "Kiosk" not in repr(result)


def test_it_changes_nothing_and_names_nobody_without_a_wrong_row(page: TestClient) -> None:
    learn(page, *[("GROCER", "Grocer", "Food")] * 4)
    use(page, "Food")
    places = (PATH, PAYEES, DEFAULTS, CATEGORIES, f"{HISTORY}/proposals")
    before = [page.get(one).json() for one in places], find(page)
    answer = page.get(REPLAY)
    assert answer.headers["ETag"] == f'"{answer.json()["revision"]}"'
    assert ([page.get(one).json() for one in places], find(page)) == before
    for name in ("GROCER", "Grocer", "Food", "4.00", amount(4, "GROCER"), "Example Bank"):
        assert name.lower() not in answer.text.lower()


def test_files_that_are_not_counted_and_no_export(page: TestClient) -> None:
    assert page.get(REPLAY).status_code == 404
    learn(page, ("GROCER", "Grocer", "Food"))
    open_file(page, BANK + "10/01/2026,OTHER,1.00,\n")
    assert replayed(page)["files_not_counted"] == 1
    assert not_compared(page) == {"name_not_decided": (1, 0)}
