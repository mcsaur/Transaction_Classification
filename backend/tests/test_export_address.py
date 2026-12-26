"""The export itself: API-07 for the file, and the names that it changes (Export Design, 2.2).

All rows, names and budget programs are invented.
"""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.application import session as session_module
from transaction_classification.application.export import (
    ExportCheck,
    ExportChoice,
    StopReason,
)
from transaction_classification.application.export_file import Entry, write_file
from transaction_classification.application.export_names import (
    BudgetExport,
    ChangedName,
    NameKind,
    SameCategory,
    check_names,
)
from transaction_classification.application.session import Session
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.application.targets import AccountNames, TargetProfile

from .test_decisions import decide, row
from .test_export import LINKS, NO_LINKS, ONE_ACCOUNT, SESSION, SHIPPED, preview
from .test_history import EXPORTS, open_history
from .test_review import add_category, find, revision
from .test_targets import SECOND, changed, load
from .test_transfer_decisions import MOVE_IN, MOVE_OUT, open_file, open_pair, settled

Ids = dict[str, str]


def export(page: TestClient, target: str = "mmex-qif", **wanted: object) -> httpx2.Response:
    match = {"If-Match": f'"{wanted.pop("revision", None) or revision(page)}"'}
    body = {"target_profile": target, **wanted}
    return page.post(f"{SESSION}/export", json=body, headers=match)


def new_account(page: TestClient, name: str) -> str:
    """Add an account with a name that its reference key cannot have."""
    body = {"reference_key": "example-new", "name": name, "currency_code": "CAD"}
    answer = page.post("/api/v1/accounts", json=body)
    assert answer.status_code == 201, answer.json()
    return str(answer.json()["id"])


def file_name(page: TestClient, target: str = "mmex-qif", **wanted: object) -> str:
    answer = export(page, target, **wanted)
    assert answer.status_code == 200, answer.json()
    start, name, end = answer.headers["content-disposition"].split('"')
    assert (start, end) == ("attachment; filename=", "")
    return name


def stopped(answer: httpx2.Response) -> list[str]:
    """Return the rows that the refusal names."""
    assert (answer.status_code, answer.json()["code"]) == (409, "EXPORT_STOPPED")
    assert "content-disposition" not in answer.headers
    ids = answer.json().get("row_ids", [])
    assert isinstance(ids, list)
    return ids


def confirm(page: TestClient, what: str, category_id: str, payee: str = "Shop") -> str:
    """Confirm a row. Return its ID."""
    decide(page, [row(page, what)], "correct", payee={"name": payee}, category_id=category_id)
    return str(row(page, what)["id"])


def one_shop(page: TestClient, account_id: str, category: str = "Food") -> str:
    open_file(page, account_id, (9, "SHOP", "-1.00"))
    return confirm(page, "SHOP", add_category(page, category))


def names(session: Session, target: TargetProfile) -> list[tuple[str, str, str]]:
    found = check(session, target).names.changed
    return [(one.kind.value, one.name, one.written) for one in found]


def check(session: Session, target: TargetProfile = LINKS) -> ExportCheck:
    return session.check_export(ExportChoice(target))


# --- The file


def test_the_file_is_what_was_checked(page: TestClient, accounts: Ids) -> None:
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_IN)], "confirm")
    one_shop(page, accounts["dollars"])
    checked = preview(page)

    answer = export(page, revision=checked["revision"])

    assert answer.status_code == 200
    assert answer.headers["content-type"] == "application/octet-stream"
    assert answer.headers["cache-control"] == "no-store"
    assert (answer.headers["x-tc-transactions"], answer.headers["x-tc-transfers"]) == ("2", "1")
    assert (checked["entries"], checked["linked_transfers"]) == (2, 1)
    text = answer.content.decode("utf-8")
    assert text.count("\r\nT-") == 2
    assert "L[savings]\r\n" in text


def test_a_second_export_is_the_same_file(page: TestClient, accounts: Ids) -> None:
    one_shop(page, accounts["chequing"])
    before = find(page)
    first, second = export(page), export(page)
    assert first.content == second.content
    assert first.status_code == 200
    assert find(page) == before


def test_undecided_rows_are_not_in_the_file(page: TestClient, accounts: Ids) -> None:
    one_shop(page, accounts["chequing"])
    open_file(page, accounts["savings"], (9, "SECRET SHOP", "-7.00"))
    other = row(page, "SECRET SHOP")["id"]

    assert stopped(export(page)) == [other]
    answer = export(page, leave_out_undecided=True)

    assert (answer.status_code, answer.headers["x-tc-transactions"]) == (200, "1")
    assert b"SECRET" not in answer.content


@pytest.mark.parametrize(
    ("target", "wanted", "name"),
    [
        ("mmex-qif", {}, "mmex-qif_2026-12-08_2026-12-10.qif"),
        ("general-csv", {"from_date": "2026-12-01"}, "general-csv_2026-12-01_2026-12-10.csv"),
        (
            "general-csv",
            {"from_date": "2026-12-01", "to_date": "2026-12-31"},
            "general-csv_2026-12-01_2026-12-31.csv",
        ),
        ("mmex-csv", {"account_ids": ["chequing"]}, None),
    ],
)
def test_the_name_of_the_file(
    page: TestClient, accounts: Ids, target: str, wanted: dict[str, Any], name: str | None
) -> None:
    food = add_category(page, "Food")
    open_file(page, accounts["chequing"], (10, "SHOP 1", "-1.00"), (9, "SHOP 2", "-1.00"))
    open_file(page, accounts["savings"], (8, "SHOP 3", "-1.00"))
    for number in (1, 2, 3):
        confirm(page, f"SHOP {number}", food)
    if "account_ids" in wanted:
        wanted = {"account_ids": [accounts[one] for one in wanted["account_ids"]]}
        name = "mmex-csv_example-chequing_2026-12-09_2026-12-10.csv"
    assert file_name(page, target, **wanted) == name


def test_the_only_open_account_is_in_the_name(page: TestClient, accounts: Ids) -> None:
    one_shop(page, accounts["chequing"])
    assert file_name(page) == "mmex-qif_example-chequing_2026-12-09_2026-12-09.qif"


def test_an_account_that_only_gets_a_transfer_is_not_in_the_name(
    page: TestClient, accounts: Ids
) -> None:
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_IN)], "confirm")
    name = file_name(page, account_ids=[accounts["chequing"]])
    assert name == "mmex-qif_example-chequing_2026-12-08_2026-12-08.qif"


# --- When there is no file


def test_an_old_revision_gives_no_file(page: TestClient, accounts: Ids) -> None:
    one_shop(page, accounts["chequing"])
    checked = revision(page)
    decide(page, [row(page, "SHOP")], "correct", payee={"name": "Other"})

    answer = export(page, revision=checked)

    assert (answer.status_code, answer.json()["code"]) == (412, "OLD_REVISION")
    # Also if something stops the export now. The page has to load the check again first.
    open_file(page, accounts["savings"], (9, "SHOP 2", "-1.00"))
    assert export(page, revision=checked).status_code == 412


def test_the_revision_is_needed(page: TestClient, accounts: Ids) -> None:
    one_shop(page, accounts["chequing"])
    answer = page.post(f"{SESSION}/export", json={"target_profile": "mmex-qif"})
    assert (answer.status_code, answer.json()["code"]) == (428, "MISSING_REVISION")


@pytest.mark.parametrize("kind", ["accounts", "categories"])
def test_another_name_in_the_settings_makes_the_check_old(
    page: TestClient, accounts: Ids, kind: str
) -> None:
    one_shop(page, accounts["chequing"])
    checked = revision(page)
    (one,) = [
        one for one in page.get(f"/api/v1/{kind}").json() if one["name"] in ("chequing", "Food")
    ]
    match = {"If-Match": f'"{one["revision"]}"'}
    path = f"/api/v1/{kind}/{one['id']}"
    assert page.patch(path, json={"name": "New name"}, headers=match).is_success

    assert export(page, revision=checked).status_code == 412


def test_a_name_that_changes_while_the_file_is_written_gives_no_file(
    page: TestClient, session: Session, accounts: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    one_shop(page, accounts["chequing"])
    checked = revision(page)

    def slowly(*values: Any) -> bytes:  # noqa: ANN401
        add_category(page, "From another tab")
        return write_file(*values)

    monkeypatch.setattr(session_module, "write_file", slowly)
    with pytest.raises(OldRevisionError):
        session.export(ExportChoice(LINKS), checked)


def test_nothing_to_export_is_no_empty_file(page: TestClient) -> None:
    assert stopped(export(page)) == []


@pytest.mark.parametrize(
    ("wanted", "status"),
    [({"target_profile": "unknown"}, 404), ({"account_ids": ["unknown"]}, 404), ({"more": 1}, 422)],
)
def test_a_wrong_wish_gives_no_file(
    page: TestClient, accounts: Ids, wanted: dict[str, Any], status: int
) -> None:
    one_shop(page, accounts["chequing"])
    assert export(page, **wanted).status_code == status


def test_a_refusal_names_only_as_many_rows_as_the_page_can_show(
    page: TestClient, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], *((8, f"SHOP {n}", "-1.00") for n in range(201)))
    assert len(stopped(export(page))) == 200


def test_rows_with_the_same_number_are_named(
    page: TestClient, session: Session, accounts: Ids, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = [one_shop(page, accounts["chequing"])]
    open_file(page, accounts["chequing"], (9, "SHOP 2", "-2.00"))
    ids.append(confirm(page, "SHOP 2", row(page, "SHOP")["decision"]["category"]["id"]))
    monkeypatch.setattr(session_module, "row_number", lambda *_: "TC1-SAME")

    assert check(session).stopped_by == (StopReason.SAME_NUMBER,)
    assert sorted(stopped(export(page))) == sorted(ids)


# --- Names that the file changes


def test_every_changed_name_is_named_once(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    account = new_account(page, "=Main")
    parent = add_category(page, "Food/Drinks")
    child = add_category(page, "Out", parent=parent)
    plus = add_category(page, "+Fun")
    open_file(
        page,
        account,
        (8, "SHOP 1", "-1.00"),
        (9, "SHOP 2", "-1.00"),
        (9, "SHOP 3", "-1.00"),
        (9, "SHOP 4", "-1.00"),
    )
    open_file(page, accounts["chequing"], (9, "SHOP 5", "-1.00"))
    confirm(page, "SHOP 1", parent, "@Home")
    confirm(page, "SHOP 2", child, "@Home")
    confirm(page, "SHOP 3", child, "A-B")
    confirm(page, "SHOP 4", plus, "-5.00")
    confirm(page, "SHOP 5", plus, "Shop")

    assert names(session, LINKS) == [
        ("category", "Food/Drinks", "Food-Drinks"),
    ]
    in_csv = [
        ("payee", "-5.00", "'-5.00"),
        ("payee", "@Home", "'@Home"),
        ("category", "+Fun", "'+Fun"),
    ]
    assert names(session, NO_LINKS) == [("account", "=Main", "'=Main"), *in_csv]
    # This file has no column for the account.
    chosen = ExportChoice(ONE_ACCOUNT, frozenset({account}))
    found = session.check_export(chosen)
    assert [one.kind for one in found.names.changed] == [NameKind.PAYEE] * 2 + [NameKind.CATEGORY]
    # None of them stops the export, and the file has what the check says.
    assert found.stopped_by == ()
    text = export(page, "general-csv").content.decode("utf-8")
    assert all(f",{written}," in text for _, _, written in in_csv)
    shown = preview(page)["changed_names"]
    assert shown[0] == {
        "kind": "category",
        "name": "Food/Drinks",
        "written": "Food-Drinks",
        "below": 1,
    }


def test_only_the_categories_to_rename_are_named(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    """One line for the one above, and one for each that also changes by itself."""
    food, home = add_category(page, "Food/Drinks"), add_category(page, "Home")
    below = [
        add_category(page, name, parent=parent)
        for name, parent in (("Out", food), ("In", food), ("Take/out", food), ("A/C", home))
    ]
    add_category(page, "Not used", parent=food)
    texts = [f"SHOP {number}" for number in range(5)]
    open_file(page, accounts["chequing"], *((8, one, "-1.00") for one in texts))
    for what, category in zip(texts, [*below, below[0]], strict=True):
        confirm(page, what, category)

    assert [(one.name, one.written, one.below) for one in check(session).names.changed] == [
        ("Food/Drinks", "Food-Drinks", 3),
        ("Food/Drinks:Take/out", "Food-Drinks:Take-out", 0),
        ("Home:A/C", "Home:A-C", 0),
    ]


def test_a_name_that_could_be_a_formula_changes_those_below_it(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    parent = add_category(page, "+Fun")
    open_file(page, accounts["chequing"], (9, "SHOP", "-1.00"))
    confirm(page, "SHOP", add_category(page, "=Out", parent=parent))
    found = check(session, NO_LINKS).names.changed
    # Only the first sign in the cell could start a formula.
    assert [(one.name, one.written, one.below) for one in found] == [("+Fun", "'+Fun", 1)]


def test_only_names_in_this_file_are_named(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    add_category(page, "Not/used")
    new_account(page, "=Not used")
    one_shop(page, accounts["chequing"])
    open_file(page, accounts["savings"], (9, "SHOP 2", "-1.00"))
    confirm(page, "SHOP 2", add_category(page, "Left/out"), "=Left out")
    decide(page, [row(page, "SHOP 2")], "leave_out")

    assert names(session, LINKS) == names(session, NO_LINKS) == []


def test_the_names_of_a_transfer(page: TestClient, session: Session, accounts: Ids) -> None:
    """The other account takes the place of the payee, and is still an account."""
    other = new_account(page, "=Other")
    transfers = add_category(page, "Own/Moves", "transfer")
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    open_file(page, other, (8, MOVE_IN, "200.00"))
    decide(page, [row(page, MOVE_IN)], "correct", category_id=transfers)
    decide(page, [row(page, MOVE_OUT)], "correct", category_id=transfers)
    assert {one.category_id for one in check(session).entries} == {transfers}

    # A linked transfer names the account instead of the category.
    assert names(session, LINKS) == []
    assert names(session, NO_LINKS) == [("account", "=Other", "'=Other")]
    chosen = ExportChoice(ONE_ACCOUNT, frozenset({accounts["chequing"]}))
    assert session.check_export(chosen).names.changed == (
        ChangedName(NameKind.ACCOUNT, "=Other", "'=Other"),
    )


TRANSFER = Entry(
    row_ids=("1",),
    account_id="a",
    date=date(2026, 12, 8),
    amount=Decimal("-1.00"),
    currency_code="CAD",
    number="TC1-EXAMPLE",
    payee="Shop",
    category_id=None,
    original_text="SHOP",
    to_account_id="b",
)


def test_every_account_name_in_a_qif_file_is_compared() -> None:
    """No page can save such a name, but the check does not rely on it."""
    accounts = {"a": "Main\tone", "b": "Other\tone"}
    found = check_names([TRANSFER], accounts, {}, LINKS, WRITERS[LINKS.format])
    assert [(one.kind, one.written) for one in found.changed] == [
        (NameKind.ACCOUNT, "Main one"),
        (NameKind.ACCOUNT, "Other one"),
    ]


def test_changed_notes_are_only_counted(page: TestClient, session: Session, accounts: Ids) -> None:
    food = add_category(page, "Food")
    open_file(page, accounts["chequing"], (8, "=1+1", "-1.00"), (9, "SHOP", "-1.00"))
    confirm(page, "=1+1", food)
    confirm(page, "SHOP", food)

    assert check(session, NO_LINKS).names.changed_notes == 1
    assert check(session, LINKS).names.changed_notes == 0
    assert preview(page, "general-csv")["changed_notes"] == 1
    assert preview(page, "general-csv")["changed_names"] == []


def test_a_program_without_notes_has_no_changed_ones(
    tmp_path: Path, page: TestClient, session: Session, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], (8, "=1+1", "-1.00"))
    confirm(page, "=1+1", add_category(page, "Food"))
    assert check(session, load(tmp_path, SECOND)).names.changed_notes == 0


# --- Two categories with one name


@pytest.mark.parametrize("second", ["Food-Drinks", "food-drinks"])
def test_two_categories_that_become_one_stop_the_export(
    page: TestClient, session: Session, accounts: Ids, second: str
) -> None:
    open_file(
        page,
        accounts["chequing"],
        (8, "SHOP 1", "-1.00"),
        (9, "SHOP 2", "-1.00"),
        (9, "SHOP 3", "-1.00"),
    )
    ids = [
        confirm(page, "SHOP 1", add_category(page, "Food/Drinks")),
        confirm(page, "SHOP 2", add_category(page, second)),
    ]
    confirm(page, "SHOP 3", add_category(page, "Other"))

    assert check(session).stopped_by == (StopReason.SAME_CATEGORY,)
    (found,) = preview(page)["same_categories"]
    assert sorted(found["names"]) == sorted(["Food/Drinks", second])
    assert sorted(stopped(export(page))) == sorted(ids)
    # Rows that the user leaves out are not the reason.
    open_file(page, accounts["savings"], (9, "SHOP 4", "-1.00"))
    assert sorted(stopped(export(page, leave_out_undecided=True))) == sorted(ids)
    decide(page, [row(page, "SHOP 4")], "leave_out")
    # Another program keeps the slash.
    assert check(session, NO_LINKS).stopped_by == ()


def test_only_categories_in_this_export_count(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    add_category(page, "Food-Drinks")
    one_shop(page, accounts["chequing"], "Food/Drinks")
    assert check(session).stopped_by == ()
    assert check(session).names.same_categories == ()


@pytest.mark.parametrize("second", ["Out", "In"])
def test_categories_that_become_one_with_others_below_stop_the_export(
    page: TestClient, session: Session, accounts: Ids, second: str
) -> None:
    """Also if none of those below has the name of another one. The ones above are named."""
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"), (9, "SHOP 2", "-1.00"))
    ids = []
    for number, name, child in ((1, "Food/Drinks", "Out"), (2, "Food-Drinks", second)):
        parent = add_category(page, name)
        ids.append(confirm(page, f"SHOP {number}", add_category(page, child, parent=parent)))

    (found,) = check(session).names.same_categories
    assert (found.written.casefold(), found.names) == (
        "food-drinks",
        ("Food-Drinks", "Food/Drinks"),
    )
    assert sorted(stopped(export(page))) == sorted(ids)


@pytest.mark.parametrize("other", [("A-B",), ("A", "B-C")])
def test_the_separator_can_make_two_categories_one(
    tmp_path: Path, page: TestClient, session: Session, accounts: Ids, other: tuple[str, ...]
) -> None:
    """The ones above stay different, so these are named themselves."""
    style = {"separator": "-", "replace": {}}
    target = load(tmp_path, changed(SECOND, options={"category_style": style}))
    first = ("A", "B") if len(other) == 1 else ("A-B", "C")
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"), (9, "SHOP 2", "-1.00"))
    for number, levels in enumerate((first, other), 1):
        category = ""
        for name in levels:
            category = add_category(page, name, parent=category)
        confirm(page, f"SHOP {number}", category)

    (found,) = check(session, target).names.same_categories
    assert found.names == ("-".join(first),) * 2


def test_two_below_the_same_category_can_become_one(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    parent = add_category(page, "Food/Drinks")
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"), (9, "SHOP 2", "-1.00"))
    confirm(page, "SHOP 1", add_category(page, "Take/out", parent=parent))
    confirm(page, "SHOP 2", add_category(page, "Take-out", parent=parent))
    (found,) = check(session).names.same_categories
    assert found.names == ("Food/Drinks:Take-out", "Food/Drinks:Take/out")


def test_the_same_name_below_different_categories_is_no_conflict(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    open_file(page, accounts["chequing"], (8, "SHOP 1", "-1.00"), (9, "SHOP 2", "-1.00"))
    for number, name in ((1, "Car"), (2, "Home")):
        parent = add_category(page, name)
        confirm(page, f"SHOP {number}", add_category(page, "In/surance", parent=parent))
    assert check(session).stopped_by == ()


# --- An account that a transfer cannot name


@pytest.mark.parametrize("name", ["Main [old]", "Main]"])
def test_an_account_with_a_square_bracket_stops_a_linked_transfer(
    page: TestClient, session: Session, accounts: Ids, name: str
) -> None:
    other = new_account(page, name)
    one_shop(page, other)
    # On its own, or as the account that the money leaves, the name is no danger.
    assert check(session).stopped_by == ()
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    open_file(page, other, (8, MOVE_IN, "200.00"))
    decide(page, [row(page, MOVE_IN)], "confirm")

    assert check(session).stopped_by == (StopReason.ACCOUNT_NAME,)
    assert preview(page)["accounts_not_writable"] == [other]
    ids = {row(page, MOVE_OUT)["id"], row(page, MOVE_IN)["id"]}
    assert set(stopped(export(page))) == ids
    assert check(session, NO_LINKS).stopped_by == ()


def test_the_account_that_the_money_leaves_can_have_a_bracket(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    other = new_account(page, "Main [old]")
    open_file(page, other, (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=accounts["card"])
    assert check(session).stopped_by == ()
    assert "NMain [old]\r\n" in export(page).content.decode("utf-8")


def test_two_accounts_that_become_one_stop_the_export(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    """The second one is only the other side of a transfer."""
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    names = {one["id"]: one["name"] for one in page.get("/api/v1/accounts").json()}
    other = new_account(page, names[accounts["chequing"]].upper())
    settled(page, "write", MOVE_OUT, other_account_id=other)

    found = preview(page)
    assert found["stopped_by"] == ["same_account"]
    assert set(found["same_accounts"][0]) == {accounts["chequing"], other}
    assert len(found["same_accounts"]) == 1
    # Both accounts have to be renamed, not certain rows changed.
    assert stopped(export(page)) == []
    # This program counts capitals.
    exact = check(session, with_names(LINKS, AccountNames.EXACT))
    assert (exact.stopped_by, exact.names.same_accounts) == ((), ())


def with_names(target: TargetProfile, names: AccountNames) -> TargetProfile:
    capabilities = target.capabilities.model_copy(update={"account_names": names})
    return target.model_copy(update={"capabilities": capabilities})


@pytest.mark.parametrize("target", ["mmex-qif", "general-csv", "mmex-csv"])
def test_two_accounts_with_entries_that_become_one(
    page: TestClient, accounts: Ids, target: str
) -> None:
    names = {one["id"]: one["name"] for one in page.get("/api/v1/accounts").json()}
    other = new_account(page, names[accounts["chequing"]].upper())
    category = add_category(page, "Food")
    for account_id, shop in ((accounts["chequing"], "SHOP"), (other, "MARKET")):
        open_file(page, account_id, (9, shop, "-1.00"))
        confirm(page, shop, category)
    stops = {"mmex-qif": ["same_account"], "general-csv": [], "mmex-csv": ["several_accounts"]}
    assert preview(page, target)["stopped_by"] == stops[target]
    # With only one of them in the file, there is nothing to mix.
    assert preview(page, target, account_ids=[other])["stopped_by"] == []


def test_only_a_to_z_makes_two_accounts_one() -> None:
    def same(*names: str) -> tuple[tuple[str, ...], ...]:
        accounts = dict(zip("ab", names, strict=True))
        qif = SHIPPED["mmex-qif"]
        return check_names([TRANSFER], accounts, {}, qif, WRITERS[qif.format]).same_accounts

    assert same("Épargne", "ÉPARGNE") == (("b", "a"),)
    assert same("Épargne", "épargne") == ()
    # What the file has counts, not what is saved here.
    assert same("Main\tone", "Main one") == (("a", "b"),)


def test_a_file_without_accounts_can_have_any_names() -> None:
    accounts = {"a": "Savings", "b": "SAVINGS"}
    one_account = with_names(SHIPPED["mmex-csv"], AccountNames.ANY_CASE_A_TO_Z)
    writer = WRITERS[one_account.format]
    assert check_names([TRANSFER], accounts, {}, one_account, writer).same_accounts == ()


# --- Every included program


@pytest.mark.parametrize("target", sorted(SHIPPED))
def test_every_included_program_gets_a_file(page: TestClient, accounts: Ids, target: str) -> None:
    one_shop(page, accounts["chequing"])
    assert file_name(page, target).startswith(f"{target}_example-chequing_")


def test_nothing_of_the_file_is_in_its_text_for_errors(
    page: TestClient, session: Session, accounts: Ids
) -> None:
    one_shop(page, accounts["chequing"], "Food/Drinks")
    same = SameCategory("Food-Drinks", ("Food-Drinks", "Food/Drinks"), ("1",))
    shown = (
        repr(same)
        + repr(session.export(ExportChoice(LINKS), revision(page)))
        + repr(check(session).names)
    )
    assert "SHOP" not in shown
    assert "Food" not in shown


# --- Accounts that the open export of the budget does not have


def missing(page: TestClient, target: str = "mmex-qif", **wanted: object) -> object:
    """Return the accounts that the open export does not have, or None without a comparison."""
    found = preview(page, target, **wanted)["accounts_not_in_budget"]
    if found is None:
        return None
    assert found["layout_name"] == "Money Manager Ex"
    return found["accounts"]


def open_budget(page: TestClient, *names: str) -> None:
    """Open an invented export with one entry for each of these accounts."""
    lines = (EXPORTS / "mmex-csv-export.csv").read_text(encoding="utf-8").splitlines()
    column = lines[0].split(",").index("Account")
    rows = []
    for number, name in enumerate(names):
        cells = next(csv.reader([lines[1]]))
        cells[0], cells[column] = str(number + 1), name
        rows.append(",".join(f'"{one}"' for one in cells))
    answer = open_history(page, "\n".join([lines[0], *rows]).encode())
    assert (answer.status_code, answer.json()["layout_key"]) == (201, "mmex-csv-export")


def test_accounts_that_the_budget_does_not_have(page: TestClient, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], (9, "SHOP", "-1.00"))
    open_pair(page, accounts)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    confirm(page, "SHOP", add_category(page, "Food/Out"))
    names = {one["id"]: one["name"] for one in page.get("/api/v1/accounts").json()}
    chequing, savings = names[accounts["chequing"]], names[accounts["savings"]]
    # Without an export there is nothing to compare.
    assert missing(page) is None

    open_budget(page, chequing.upper(), "Another account")
    # Also the one that is only the other side of a transfer. Capitals do not count there.
    assert missing(page, account_ids=[accounts["chequing"]]) == [
        {"written": savings, "similar": None}
    ]
    # Other programs may count them.
    assert missing(page, "general-csv") == [
        {"written": chequing, "similar": chequing.upper()},
        {"written": savings, "similar": None},
    ]
    # This file does not name the account of an entry.
    assert missing(page, "mmex-csv", account_ids=[accounts["chequing"]]) is None
    # It only warns.
    assert preview(page)["stopped_by"] == []
    assert export(page).status_code == 200


def test_every_account_is_in_the_budget(page: TestClient, accounts: Ids) -> None:
    confirm_one = add_category(page, "Food/Out")
    open_file(page, accounts["chequing"], (9, "SHOP", "-1.00"))
    confirm(page, "SHOP", confirm_one)
    old = revision(page)
    name = next(
        one["name"]
        for one in page.get("/api/v1/accounts").json()
        if one["id"] == accounts["chequing"]
    )
    open_budget(page, name)
    assert missing(page) == []
    # What the page showed before was another answer.
    assert export(page, revision=old).status_code == 412


def not_in_budget(
    target: TargetProfile, here: tuple[str, str], there: tuple[str, ...]
) -> list[tuple[str, str | None]]:
    """Compare a transfer between these two accounts with these names in the budget."""
    budget = BudgetExport("Example", there)
    accounts = dict(zip("ab", here, strict=True))
    found = check_names([TRANSFER], accounts, {}, target, WRITERS[target.format], budget)
    assert found.accounts_not_in_budget is not None
    return [(one.written, one.similar) for one in found.accounts_not_in_budget.accounts]


@pytest.mark.parametrize(
    ("there", "any_case", "exact"),
    [
        ("Épargne A", [], []),
        ("ÉPARGNE a", [], [("Épargne A", "ÉPARGNE a")]),
        # Only A to Z, so this is another account there too.
        ("épargne A", [("Épargne A", "épargne A")], [("Épargne A", "épargne A")]),
        ("Épargne  A", [("Épargne A", "Épargne  A")], [("Épargne A", "Épargne  A")]),
        ("Épargne", [("Épargne A", None)], [("Épargne A", None)]),
    ],
)
def test_the_profile_says_whether_capitals_count(
    there: str, any_case: list[tuple[str, str]], exact: list[tuple[str, str]]
) -> None:
    strict = with_names(LINKS, AccountNames.EXACT)
    here, budget = ("Épargne A", "Other"), (there, "Other")
    assert not_in_budget(SHIPPED["mmex-qif"], here, budget) == any_case
    assert not_in_budget(strict, here, budget) == exact


def test_an_export_without_a_layout_is_not_compared(page: TestClient, accounts: Ids) -> None:
    open_file(page, accounts["chequing"], (9, "SHOP", "-1.00"))
    answer = open_history(page, b"What,Is,This\n1,2,3\n")
    assert answer.json()["layout_key"] is None
    assert missing(page) is None
