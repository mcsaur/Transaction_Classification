"""The export check: FIN-12, 32 and 33, and TGT-02, TGT-04 and API-07 for the entries.

All rows and budget programs are invented.
"""

from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.profile_files import load_target_profiles
from transaction_classification.application import session as session_module
from transaction_classification.application.export import (
    ExportCheck,
    ExportChoice,
    Loss,
    StopReason,
)
from transaction_classification.application.export_file import Entry
from transaction_classification.application.session import Session
from transaction_classification.application.settings import AccountNotFoundError
from transaction_classification.application.targets import TargetProfile
from transaction_classification.core.numbers import row_number
from transaction_classification.main import PACKS_FOLDER

from .test_always import choose
from .test_decisions import decide, row, undo
from .test_review import add_category, find, revision
from .test_row_payees import add_payee, text
from .test_targets import SECOND, changed
from .test_transfer_decisions import (
    CARD,
    HEADER,
    MOVE_IN,
    MOVE_OUT,
    open_file,
    open_pair,
    set_changeover,
    settled,
)

SESSION = "/api/v1/session"
Ids = dict[str, str]
SHIPPED = {one.key: one for one in load_target_profiles(PACKS_FOLDER)}
LEFT, ARRIVED = date(2026, 12, 8), date(2026, 12, 10)
LINKS, ONE_ACCOUNT, NO_LINKS = SHIPPED["mmex-qif"], SHIPPED["mmex-csv"], SHIPPED["general-csv"]


def preview(page: TestClient, target: str = "mmex-qif", **wanted: object) -> dict[str, Any]:
    answer = page.post(f"{SESSION}/export-preview", json={"target_profile": target, **wanted})
    assert answer.status_code == 200, answer.json()
    assert answer.headers["etag"] == f'"{answer.json()["revision"]}"'
    return cast("dict[str, Any]", answer.json())


def of(answer: dict[str, Any], account_id: str) -> dict[str, tuple[int, str]]:
    """Return the number of rows and the total of each part of an account that is not empty."""
    (one,) = [one for one in answer["accounts"] if one["account_id"] == account_id]
    parts = ("written", "undecided", "left_out", "before_changeover")
    return {
        name: (one[name]["transactions"], one[name]["total"])
        for name in parts
        if one[name]["transactions"]
    }


def confirm(page: TestClient, *texts: str) -> None:
    """Give rows a payee and a category."""
    if not (food := [one for one in page.get("/api/v1/categories").json() if one["name"] == "Eat"]):
        food = [{"id": add_category(page, "Eat")}]
    for one in texts:
        values = {"payee": {"name": f"Shop {one}"}, "category_id": food[0]["id"]}
        decide(page, [row(page, one)], "correct", **values)


def check(session: Session, target: TargetProfile = LINKS, **wanted: Any) -> ExportCheck:  # noqa: ANN401
    return session.check_export(ExportChoice(target, **wanted))


def short(entry: Entry) -> tuple[str, str, str, str | None]:
    return entry.account_id, str(entry.amount), entry.payee, entry.to_account_id


# --- What is written


def test_a_decided_row_becomes_an_entry(page: TestClient, session: Session, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-4.50"), (9, "SHOP 2", "-5.50"))
    confirm(page, "SHOP 1", "SHOP 2")

    found = check(session)

    assert found.stopped_by == ()
    first, _ = found.entries
    assert (first.row_ids, first.account_id) == ((row(page, "SHOP 1")["id"],), accounts["chequing"])
    assert (str(first.date), str(first.amount), first.currency_code) == (
        "2026-12-08",
        "-4.50",
        "CAD",
    )
    assert (first.payee, first.original_text) == ("Shop SHOP 1", "SHOP 1")
    assert first.category_id == row(page, "SHOP 1")["decision"]["category"]["id"]
    assert [one.number for one in found.entries] == [one.number for one in session.numbered_rows()]
    answer = preview(page)
    assert (answer["entries"], answer["linked_transfers"]) == (2, 0)
    assert of(answer, accounts["chequing"]) == {"written": (2, "-10.00")}
    assert answer["revision"] == revision(page)


def test_a_ready_row_is_written_with_its_saved_payee(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    store = add_payee(page, "Store", text("store"))
    choose(page, store, add_category(page, "Food"))
    open_file(page, accounts["chequing"], (8, "STORE", "-4.50"))
    assert row(page, "STORE")["state"] == "ready"

    (entry,) = check(session).entries

    assert (entry.payee, entry.category_id) == (
        "Store",
        row(page, "STORE")["choice"]["category"]["id"],
    )


def test_the_same_bank_row_in_two_open_files_is_written_once(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    """It is no conflict. Two equal purchases in one file are both written."""
    coffee = (8, "COFFEE", "-3.50")
    open_file(page, accounts["chequing"], coffee, coffee)
    open_file(page, accounts["chequing"], coffee, coffee, (9, "LUNCH", "-12.00"))
    rows = find(page)["rows"]
    values = {"payee": {"name": "Shop"}, "category_id": add_category(page, "Food")}
    decide(page, rows, "correct", **values)

    found = check(session)

    assert (found.stopped_by, found.same_numbers) == ((), ())
    assert [str(one.amount) for one in found.entries] == ["-3.50", "-3.50", "-12.00"]
    assert len({one.number for one in found.entries}) == 3


# --- What stops the export


def test_undecided_rows_stop_the_export_or_are_left_out(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP", "-1.00"), (9, "OPEN", "-2.00"))
    open_file(page, accounts["dollars"], (9, "STRANGE", "-40.00"), (9, "PAID", "15.00"))
    confirm(page, "SHOP")
    decide(page, [row(page, "STRANGE")], "unknown")

    stopped = preview(page)
    without = preview(page, leave_out_undecided=True)

    assert (stopped["stopped_by"], without["stopped_by"]) == (["undecided"], [])
    for answer in (stopped, without):
        assert answer["entries"] == 1
        assert answer["undecided"] == [
            {
                "reason": "needs_review",
                "rows": 2,
                "row_ids": [row(page, one)["id"] for one in ("OPEN", "PAID")],
            },
            {"reason": "marked_unknown", "rows": 1, "row_ids": [row(page, "STRANGE")["id"]]},
        ]
        # For each account, because the currencies are different.
        assert of(answer, accounts["chequing"]) == {
            "written": (1, "-1.00"),
            "undecided": (1, "-2.00"),
        }
        assert of(answer, accounts["dollars"]) == {"undecided": (2, "-25.00")}
    # Whatever the user agreed to, no undecided row is an entry.
    assert [one.payee for one in check(session, leave_out_undecided=True).entries] == ["Shop SHOP"]


def test_an_export_without_anything_is_stopped(page: TestClient, accounts: Ids) -> None:
    assert preview(page)["stopped_by"] == ["nothing_to_export"]
    open_file(page, accounts["chequing"], (8, "SHOP", "-1.00"))
    assert preview(page)["stopped_by"] == ["undecided"]
    assert preview(page, leave_out_undecided=True)["stopped_by"] == ["nothing_to_export"]


def test_a_file_that_is_not_ready_stops_the_export(page: TestClient, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP", "-1.00"))
    confirm(page, "SHOP")
    content = f"{HEADER}\n12/08/2026,OTHER,1.00,"
    state = page.post(f"{SESSION}/files", content=content, headers={"X-File-Name": "b.csv"}).json()

    answer = preview(page, account_ids=[accounts["chequing"]])

    assert answer["stopped_by"] == ["file_not_ready"]
    assert answer["files_not_ready"] == [state["files"][-1]["id"]]


def test_two_rows_with_the_same_number_are_named(
    page: TestClient, monkeypatch: pytest.MonkeyPatch, accounts: Ids
) -> None:
    """FIN-33. It cannot happen by itself, so the test forces it."""
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"), (9, "SHOP 2", "-2.00"))
    open_file(page, accounts["savings"], (9, "SHOP 3", "-3.00"))
    confirm(page, "SHOP 1", "SHOP 2", "SHOP 3")
    monkeypatch.setattr(
        session_module,
        "row_number",
        lambda key, content: (
            "TC1-SAME" if "SHOP 3" not in str(content) else row_number(key, content)
        ),
    )

    answer = preview(page, leave_out_undecided=True)

    assert answer["stopped_by"] == ["same_number"]
    (group,) = answer["same_numbers"]
    assert [(one["date"], one["amount"], one["payee"]) for one in group] == [
        ("2026-12-08", "-1.00", "Shop SHOP 1"),
        ("2026-12-09", "-2.00", "Shop SHOP 2"),
    ]
    assert group[0]["row_ids"] == [row(page, "SHOP 1")["id"]]
    assert (group[0]["account_id"], group[0]["currency_code"]) == (accounts["chequing"], "CAD")

    # The user can leave one of them out.
    decide(page, [row(page, "SHOP 2")], "leave_out")
    assert preview(page)["stopped_by"] == []
    undo(page)
    # Outside of what is exported, it does not matter.
    assert preview(page, to_date="2026-12-08")["stopped_by"] == []


def test_a_file_for_one_account_takes_only_one(page: TestClient, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"))
    open_file(page, accounts["savings"], (8, "SHOP 2", "-1.00"))
    confirm(page, "SHOP 1", "SHOP 2")

    assert preview(page, "mmex-csv")["stopped_by"] == ["several_accounts"]
    assert preview(page, "general-csv")["stopped_by"] == []
    answer = preview(page, "mmex-csv", account_ids=[accounts["savings"]])
    assert (answer["stopped_by"], answer["entries"], answer["not_chosen"]) == ([], 1, 1)


# --- Accounts and days


def test_only_rows_of_the_chosen_accounts_and_days_count(page: TestClient, accounts: Ids) -> None:
    days = (
        (7, "EARLY", "-1.00"),
        (8, "FIRST", "-2.00"),
        (9, "LAST", "-4.00"),
        (10, "LATE", "-8.00"),
    )
    open_file(page, accounts["chequing"], *days)
    open_file(page, accounts["savings"], (8, "OTHER", "-16.00"))
    confirm(page, "FIRST", "LAST")
    chosen: dict[str, Any] = {"account_ids": [accounts["chequing"]]}

    answer = preview(page, **chosen, from_date="2026-12-08", to_date="2026-12-09")

    # Everything else is undecided, but not part of this export.
    assert (answer["stopped_by"], answer["entries"], answer["not_chosen"]) == ([], 2, 3)
    assert [one["account_id"] for one in answer["accounts"]] == [accounts["chequing"]]
    assert of(answer, accounts["chequing"]) == {"written": (2, "-6.00")}
    assert preview(page, **chosen, from_date="2026-12-08")["stopped_by"] == ["undecided"]
    assert preview(page, **chosen, to_date="2026-12-09")["stopped_by"] == ["undecided"]


def test_rows_before_the_changeover_and_left_out_are_counted(
    page: TestClient, accounts: Ids
) -> None:
    """FIN-32. A confirmed row before a date that was set later is not exported either."""
    rows = ((6, "OPEN", "-1.00"), (7, "CONFIRMED", "-2.00"), (7, "OUT EARLY", "-4.00"))
    open_file(page, accounts["chequing"], *rows, (8, "SHOP", "-8.00"), (9, "OUT", "-16.00"))
    confirm(page, "CONFIRMED", "SHOP")
    decide(page, [row(page, "OUT"), row(page, "OUT EARLY")], "leave_out")
    set_changeover(page, accounts["chequing"], "2026-12-08")

    # A day before the changeover changes nothing about that.
    for answer in (preview(page), preview(page, from_date="2026-12-01")):
        assert answer["stopped_by"] == []
        assert of(answer, accounts["chequing"]) == {
            "written": (1, "-8.00"),
            "left_out": (1, "-16.00"),
            "before_changeover": (3, "-7.00"),
        }


@pytest.mark.parametrize(("pending", "invalid"), [(1, 2), (1, 0), (0, 1), (0, 0)])
def test_rows_that_nobody_can_export_are_counted(
    page: TestClient, accounts: Ids, pending: int, invalid: int
) -> None:
    lines = [
        "Date,Description,Original Description,Category,Amount,Status",
        "2026-12-08,Shop,SHOP,Food,-1.00,Posted",
        *["2026-12-08,Shop,SOON,Food,-2.00,Pending"] * pending,
        *["wrong,Shop,WRONG,Food,-3.00,Posted"] * invalid,
    ]
    state = page.post(
        f"{SESSION}/files", content="\n".join(lines), headers={"X-File-Name": "a.csv"}
    ).json()
    file_id = state["files"][0]["id"]
    match = {"If-Match": f'"{state["revision"]}"'}
    chosen = {"account_id": accounts["dollars"]}
    assert page.patch(f"{SESSION}/files/{file_id}", json=chosen, headers=match).is_success
    open_file(page, accounts["chequing"], (8, "MORE", "-1.00"))
    confirm(page, "SHOP", "MORE")

    unread = [{"file_id": file_id, "pending": pending, "invalid": invalid}]
    answer = preview(page)
    assert answer["stopped_by"] == []
    assert answer["unread_rows"] == (unread if pending or invalid else [])
    assert preview(page, account_ids=[accounts["chequing"]])["unread_rows"] == []


# --- Transfers


def test_a_linked_transfer_is_one_entry_and_otherwise_two(
    page: TestClient, session: Session, accounts: Ids, own: str
) -> None:
    """TGT-04: the same money, but linked transfers have a number of their own."""
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"), (9, "SHOP", "-1.00"))
    open_file(page, accounts["savings"], (8, MOVE_IN, "200.00"))
    confirm(page, "SHOP")
    decide(page, [row(page, MOVE_IN)], "confirm")
    chequing, savings = accounts["chequing"], accounts["savings"]

    linked, ordinary = check(session), check(session, NO_LINKS)

    assert [short(one) for one in linked.entries] == [
        (chequing, "-200.00", "savings", savings),
        (chequing, "-1.00", "Shop SHOP", None),
    ]
    assert linked.entries[0].row_ids == (row(page, MOVE_OUT)["id"], row(page, MOVE_IN)["id"])
    assert linked.entries[0].number == session.numbered_transfers()[0].number
    assert [short(one) for one in ordinary.entries] == [
        (chequing, "-200.00", "savings", None),
        (savings, "200.00", "chequing", None),
        (chequing, "-1.00", "Shop SHOP", None),
    ]
    numbers = {one.row_id: one.number for one in session.numbered_rows()}
    assert [one.number for one in ordinary.entries] == [
        numbers[one.row_ids[0]] for one in ordinary.entries
    ]
    assert {one.category_id for one in ordinary.entries[:2]} == {own}
    # Everything else is the same, also what changes in each account.
    assert linked.entries[1] == ordinary.entries[2]
    assert linked.accounts == ordinary.accounts
    assert [str(one.written.money_in) for one in linked.accounts] == ["0.00", "200.00"]
    assert (linked.losses, ordinary.losses) == (
        (),
        (Loss.LINKED_TRANSFERS, Loss.DUPLICATE_CHECK),
    )
    assert preview(page)["linked_transfers"] == 1


@pytest.mark.parametrize("name", ["chequing", "savings"])
def test_a_linked_transfer_is_written_if_one_account_is_chosen(
    page: TestClient, session: Session, accounts: Ids, name: str
) -> None:
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_IN)], "confirm")
    chosen = frozenset({accounts[name]})

    (entry,) = check(session, account_ids=chosen).entries
    assert short(entry) == (accounts["chequing"], "-200.00", "savings", accounts["savings"])
    answer = preview(page, account_ids=[accounts[name]])
    assert {one["account_id"]: one["is_chosen"] for one in answer["accounts"]} == {
        accounts["chequing"]: name == "chequing",
        accounts["savings"]: name == "savings",
    }
    # A program that does not link them gets only the side of its account.
    (entry,) = check(session, NO_LINKS, account_ids=chosen).entries
    assert entry.account_id == accounts[name]
    assert check(session, NO_LINKS, account_ids=chosen).not_chosen == 1


@pytest.mark.parametrize("target", [LINKS, NO_LINKS], ids=["linked", "ordinary"])
def test_the_day_on_which_the_money_left_decides_for_both_sides(
    page: TestClient, session: Session, accounts: Ids, target: TargetProfile
) -> None:
    open_pair(page, accounts, day_in=10)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    until, after = (
        check(session, target, last_date=LEFT),
        check(session, target, first_date=ARRIVED),
    )
    assert sum(len(one.row_ids) for one in until.entries) == 2
    assert (after.entries, after.not_chosen) == ((), 2)


def test_a_transfer_with_one_side_is_written_from_the_account_that_it_leaves(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    open_file(page, accounts["savings"], (8, MOVE_IN, "200.00"))
    settled(page, "write", CARD, other_account_id=accounts["card"])
    settled(page, "write", MOVE_IN, other_account_id=accounts["chequing"])
    chequing, savings, card = accounts["chequing"], accounts["savings"], accounts["card"]

    found = check(session)
    assert [short(one) for one in found.entries] == [
        (chequing, "-75.00", "card", card),
        (chequing, "-200.00", "chequing", savings),
    ]
    assert [one.number for one in found.entries] == [
        one.number for one in session.numbered_transfers()
    ]
    assert {one.account_id: str(one.written.money_in) for one in found.accounts} == {
        chequing: "0.00",
        savings: "200.00",
        card: "75.00",
    }
    assert [short(one) for one in check(session, NO_LINKS).entries] == [
        (chequing, "-75.00", "card", None),
        (savings, "200.00", "chequing", None),
    ]
    # Also if only the other account is chosen.
    assert len(check(session, account_ids=frozenset({card})).entries) == 1
    assert check(session, NO_LINKS, account_ids=frozenset({card})).entries == ()


def test_all_waiting_transfers_are_listed(page: TestClient, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"), (9, CARD, "-75.00"))
    open_file(page, accounts["dollars"], (8, "INTERAC E-TRANSFER USD", "-30.00"))
    open_file(page, accounts["savings"], (9, "SHOP", "-1.00"))
    confirm(page, "SHOP")

    for wanted in ({}, {"account_ids": [accounts["savings"]]}, {"from_date": "2026-12-09"}):
        waiting = preview(page, leave_out_undecided=True, **wanted)["waiting_transfers"]
        assert waiting["rows"] == 3
        assert waiting["row_ids"][0] == row(page, MOVE_OUT)["id"]
        assert [(one["currency_code"], one["total"]) for one in waiting["totals"]] == [
            ("CAD", "-275.00"),
            ("USD", "-30.00"),
        ]
    # They stop only the export that they belong to.
    assert preview(page, account_ids=[accounts["savings"]])["stopped_by"] == []
    (one,) = preview(page)["undecided"]
    assert (one["reason"], one["rows"]) == ("transfer", 3)
    set_changeover(page, accounts["dollars"], "2026-12-09")
    assert preview(page)["waiting_transfers"]["rows"] == 2


def test_a_possible_other_side_keeps_a_written_transfer_out(
    page: TestClient, accounts: Ids
) -> None:
    """Otherwise the pair could be found later with another number: the same money twice."""
    open_file(page, accounts["savings"], (9, MOVE_IN, "200.00"))
    settled(page, "write", MOVE_IN, other_account_id=accounts["chequing"])
    assert preview(page)["stopped_by"] == []
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    assert row(page, MOVE_IN)["state"] == "confirmed"

    answer = preview(page, leave_out_undecided=True)
    assert (answer["entries"], answer["undecided"][0]["rows"]) == (0, 2)

    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert (preview(page)["stopped_by"], preview(page)["entries"]) == ([], 1)


def test_a_pair_that_is_not_confirmed_is_undecided_on_both_sides(
    page: TestClient, accounts: Ids
) -> None:
    open_pair(page, accounts)
    answer = preview(page, account_ids=[accounts["savings"]])
    (one,) = answer["undecided"]
    assert (one["reason"], one["rows"]) == ("needs_review", 2)
    assert of(answer, accounts["chequing"]) == {"undecided": (1, "-200.00")}


# --- What the program loses


def test_what_the_program_does_not_keep_is_said(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP", "-1.00"))
    confirm(page, "SHOP")
    without = changed(
        SECOND,
        options={
            "category_style": None,
            "columns": [
                one for one in SECOND["options"]["columns"] if one["content"] != "category"
            ],
        },
        can={"categories": False},
    )
    found = {
        target.key: check(session, target).losses
        for target in (LINKS, ONE_ACCOUNT, NO_LINKS, TargetProfile.model_validate(SECOND))
    }

    assert found == {
        "mmex-qif": (),
        "mmex-csv": (Loss.DUPLICATE_CHECK,),
        "general-csv": (Loss.DUPLICATE_CHECK,),
        "example-budget": (),
    }
    target = TargetProfile.model_validate(without)
    assert check(session, target).losses == (Loss.CATEGORIES,)


def test_a_missing_category_is_counted_where_it_is_missed(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    """FIN-12: a transfer without a category is written, but the user knows about it."""
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_IN)], "confirm")

    # A linked transfer names the other account instead.
    assert check(session).without_category == ()
    ids = tuple(one["id"] for one in find(page)["rows"])
    assert check(session, NO_LINKS).without_category == ids
    assert check(session, NO_LINKS).stopped_by == ()
    assert preview(page, "general-csv")["without_category"] == {"rows": 2, "row_ids": list(ids)}


@pytest.mark.parametrize("ending", ["the other file is closed", "it is no transfer"])
def test_only_a_transfer_between_own_accounts_can_be_written_without_a_category(
    page: TestClient, session: Session, accounts: Ids, ending: str
) -> None:
    file = open_pair(page, accounts)
    decide(page, [row(page, MOVE_IN)], "confirm")
    assert len(check(session, NO_LINKS).without_category) == 2

    if ending == "it is no transfer":
        settled(page, "separate", MOVE_OUT, MOVE_IN)
    else:
        match = {"If-Match": f'"{revision(page)}"'}
        assert page.delete(file, headers=match).is_success

    # As an ordinary row, it needs a category first.
    found = check(session, NO_LINKS, leave_out_undecided=True)
    assert (found.entries, found.without_category) == ((), ())
    assert find(page)["rows"][0]["state"] == "needs_review"


def test_equal_entries_are_counted_if_the_program_compares_the_content(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    coffee = (8, "COFFEE", "-3.50")
    open_file(
        page, accounts["chequing"], coffee, coffee, (9, "COFFEE", "-3.50"), (8, "TEA", "-3.50")
    )
    open_file(page, accounts["savings"], coffee)
    food = add_category(page, "Food")
    for one in find(page)["rows"]:
        name = one["original_text"]
        decide(page, [one], "correct", payee={"name": name}, category_id=food)

    assert check(session, TargetProfile.model_validate(SECOND)).entries_alike == 2
    assert check(session).entries_alike == 0


# --- Every row, once


def test_every_open_row_is_in_exactly_one_part(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    rows = [(day, f"SHOP {day}", f"-{day}.01") for day in range(1, 13)]
    open_file(page, accounts["chequing"], *rows, (8, MOVE_OUT, "-200.00"))
    open_file(page, accounts["savings"], (9, MOVE_IN, "200.00"), (9, "SHOP S", "-0.05"))
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    confirm(page, "SHOP 1", "SHOP 5", "SHOP 6", "SHOP 12", "SHOP S")
    decide(page, [row(page, "SHOP 7")], "leave_out")
    decide(page, [row(page, "SHOP 8")], "unknown")
    set_changeover(page, accounts["chequing"], "2026-12-03")

    for target in (LINKS, NO_LINKS):
        for chosen in (None, frozenset({accounts["chequing"]}), frozenset({accounts["savings"]})):
            found = check(session, target, account_ids=chosen, last_date=ARRIVED)
            count, money = Counter[str](), Decimal(0)
            for one in found.accounts:
                for name in ("written", "undecided", "left_out", "before_changeover"):
                    totals = getattr(one, name)
                    count[name] += totals.transactions
                    money += totals.money_in + totals.money_out
            assert count.total() + found.not_chosen == len(find(page)["rows"]) == 15
            assert (
                len({row_id for one in found.entries for row_id in one.row_ids})
                == (count["written"])
            )
            if chosen is None:
                late = Decimal("-11.01") + Decimal("-12.01")
                bank = sum(Decimal(one["amount"]) for one in find(page)["rows"])
                assert (money, found.not_chosen) == (bank - late, 2)


def test_each_file_says_how_many_of_its_rows_would_stop_the_export(
    page: TestClient, accounts: Ids
) -> None:
    """A row in several files counts for each of them."""

    def counts() -> tuple[list[int], int, int]:
        state = page.get(SESSION).json()
        files = [one["reading"]["undecided"] for one in state["files"]]
        return files, state["rows"]["undecided"], state["rows"]["in_several_files"]

    one, other = accounts["chequing"], accounts["savings"]
    shops = [(day, f"SHOP {day}", f"-{day}.01") for day in (1, 2, 3)]
    open_file(page, one, *shops)
    assert counts() == ([3], 3, 0)
    open_file(page, one, *shops[1:])
    assert counts() == ([3, 2], 3, 2)
    open_file(page, one, shops[2])
    # The same content in another account is another row.
    open_file(page, other, shops[2])
    assert counts() == ([3, 2, 1, 1], 4, 2)

    decide(page, find(page, account_id=one)["rows"][-1:], "leave_out")
    assert counts()[2] == 2
    assert sum(counts()[0]) < 7
    others = [one for one in find(page)["rows"] if one["state"] != "left_out"]
    decide(page, others, "leave_out")
    assert counts() == ([0, 0, 0, 0], 0, 2)


def test_the_open_files_say_how_many_rows_would_stop_the_export(
    page: TestClient, accounts: Ids
) -> None:
    """Exactly those of the export check, whatever is undecided about them."""

    def counts() -> tuple[int, int]:
        state = page.get(SESSION).json()
        assert state["revision"] == revision(page)
        for target in ("mmex-qif", "general-csv"):
            answer = preview(page, target)
            undecided = sum(one["rows"] for one in answer["undecided"])
            written = answer["entries"] + answer["linked_transfers"]
            assert (state["rows"]["undecided"], state["rows"]["decided"]) == (undecided, written)
        return state["rows"]["undecided"], state["rows"]["decided"]

    assert counts() == (0, 0)
    shop = (9, "SHOP", "-1.00")
    others = [(day, f"SHOP {day}", f"-{day}.01") for day in (1, 2, 3)]
    open_file(page, accounts["chequing"], shop, *others, (8, MOVE_OUT, "-200.00"))
    assert counts() == (5, 0)
    # The same row in another file of the account counts once.
    open_file(page, accounts["chequing"], shop)
    assert counts() == (5, 0)
    confirm(page, "SHOP", "SHOP 1")
    assert counts() == (3, 2)
    decide(page, [row(page, "SHOP 2")], "unknown")
    assert counts() == (3, 2)
    decide(page, [row(page, "SHOP 3")], "leave_out")
    assert counts() == (2, 2)
    # A transfer that waits for its other side, and then both sides of it.
    open_file(page, accounts["savings"], (10, MOVE_IN, "200.00"))
    assert counts() == (3, 2)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert counts() == (1, 4)
    # A changed setting too, without a decision.
    set_changeover(page, accounts["chequing"], "2026-12-03")
    assert counts() == (0, 3)


# --- The address


def test_the_budget_programs_are_listed(page: TestClient) -> None:
    found = page.get("/api/v1/target-profiles").json()
    assert [one["key"] for one in found] == ["general-csv", "mmex-csv", "mmex-qif"]
    definition = found[2].pop("definition")
    assert found[2] == {
        "key": "mmex-qif",
        "program": "Money Manager Ex",
        "format": "qif",
        "version": 1,
        "is_builtin": True,
        "is_active": True,
        "revision": None,
    }
    assert definition == SHIPPED["mmex-qif"].model_dump(mode="json")
    assert definition["tested_versions"] == ["1.9.5"]


@pytest.mark.parametrize(
    ("wanted", "status"),
    [
        ({"target_profile": "unknown"}, 404),
        ({"account_ids": ["unknown"]}, 404),
        ({"account_ids": []}, 422),
        ({"from_date": "2026-12-09", "to_date": "2026-12-08"}, 422),
        ({"leave_out_undecided": "yes"}, 422),
        ({"include_unresolved": True}, 422),
    ],
)
def test_a_wrong_wish_is_refused(page: TestClient, wanted: dict[str, Any], status: int) -> None:
    answer = page.post(f"{SESSION}/export-preview", json={"target_profile": "mmex-qif", **wanted})
    assert answer.status_code == status


def test_one_day_is_a_period(page: TestClient) -> None:
    assert preview(page, from_date="2026-12-08", to_date="2026-12-08")["entries"] == 0


def test_the_check_changes_nothing(page: TestClient, session: Session, accounts: Ids) -> None:
    open_pair(page, accounts)
    before = (find(page), revision(page))
    first = check(session, leave_out_undecided=True)
    assert check(session, leave_out_undecided=True) == first
    assert (find(page), revision(page)) == before
    assert first.stopped_by == (StopReason.NOTHING_TO_EXPORT,)


def test_many_rows_are_counted_but_not_all_named(page: TestClient, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], *((8, f"SHOP {one}", "-1.00") for one in range(201)))
    (one,) = preview(page)["undecided"]
    assert (one["rows"], len(one["row_ids"])) == (201, 200)


def test_an_unknown_account_has_no_export(session: Session) -> None:
    with pytest.raises(AccountNotFoundError):
        check(session, account_ids=frozenset({"unknown"}))


def test_nothing_of_an_entry_is_in_its_text_for_errors(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], (8, "MARKER", "-64738.91"))
    confirm(page, "MARKER")
    found = check(session)
    for shown in (repr(found), repr(found.entries), repr(found.accounts)):
        assert "MARKER" not in shown
        assert "64738" not in shown
