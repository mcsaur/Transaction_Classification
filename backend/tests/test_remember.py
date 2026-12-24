"""Saving payee, text and choice with a correction, and undo: DB-05, CE-14, CE-23. Invented rows."""

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters import payee_default_table
from transaction_classification.adapters.payee_default_table import PayeeDefaultTable
from transaction_classification.application.payees import NewAlias
from transaction_classification.application.remember import Remember
from transaction_classification.core.payees import TextMatch

from .test_always import DEFAULTS, choose, rows, shown
from .test_decisions import decide, delete, open_amounts, refused, row, send, states, undo
from .test_refunds import open_unknown
from .test_review import CATEGORIES, SESSION, add_category, find, revision
from .test_row_payees import PAYEES, add_account, add_payee, change, open_rows, text


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The day of the test. A test can change it."""
    day = ["2026-12-15"]
    monkeypatch.setattr(payee_default_table, "_today", lambda: day[0])
    return day


@pytest.fixture
def food(page: TestClient) -> str:
    """A category."""
    return add_category(page, "Food")


def saved(page: TestClient) -> tuple[Any, Any]:
    """Return all payees and choices."""
    return page.get(PAYEES).json(), page.get(DEFAULTS).json()


def undo_choice(page: TestClient) -> Any:  # noqa: ANN401
    return send(page, "undo-choice", None)


def new_store(food: str, *, kind: str = "merchant", match: str = "prefix") -> dict[str, Any]:
    """Return a correction with a new payee that is saved together with its text."""
    return {
        "payee": {"name": "Store"},
        "category_id": food,
        "remember": {"kind": kind, "text": text("store", match)},
    }


# --- Saving together


def test_payee_text_and_choice_are_saved_with_the_correction(page: TestClient, food: str) -> None:
    """CE-23: the other open rows of the store are ready at once."""
    open_amounts(
        page,
        ("STORE 1", "5.00", ""),
        ("STORE 2", "6.00", ""),
        ("STORE 3", "", "7.00"),
        ("OTHER", "8.00", ""),
    )
    before = revision(page)

    done = decide(page, [row(page, "STORE 1")], "correct", **new_store(food))

    assert (done["rows"], done["undo_steps"], done["became_ready"]) == (1, 1, 1)
    assert done["revision"] == revision(page) > before
    (payee,), (choice,) = saved(page)
    assert (payee["name"], payee["kind"], payee["ask_each_time"]) == ("Store", "merchant", False)
    assert [(one["match"], one["text"]) for one in payee["aliases"]] == [("prefix", "store")]
    assert {
        "payee_id": payee["id"],
        "direction": "money_out",
        "account_id": None,
        "type": "expense",
        "category_id": food,
        "layout_type": "expense",
        "is_active": True,
        "created_on": "2026-12-15",
    }.items() <= choice.items()
    assert states(page) == ["confirmed", "ready", "needs_review", "needs_review"]
    # The row has the saved payee now, not only a name.
    assert row(page, "STORE 1")["decision"]["payee"] == {"id": payee["id"], "name": "Store"}


def test_without_remember_nothing_is_saved(page: TestClient, food: str) -> None:
    """ "Just this one"."""
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    done = decide(
        page, rows(page)[:1], "correct", payee={"name": "Store"}, category_id=food, type="expense"
    )
    assert (done["became_ready"], saved(page)) == (0, ([], []))
    assert states(page) == ["confirmed", "needs_review"]


def test_a_new_person_gets_only_a_default(page: TestClient, food: str) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    done = decide(page, rows(page)[:1], "correct", **new_store(food, kind="person"))
    assert done["became_ready"] == 0
    assert shown(row(page, "STORE 2")) == ("needs_review", "asks_each_time")


@pytest.mark.parametrize(
    ("kind", "wish", "asks"),
    [
        ("other", {}, True),
        ("other", {"ask_each_time": False}, False),
        ("person", {"ask_each_time": False}, False),
        ("merchant", {"ask_each_time": True}, True),
    ],
)
def test_the_layout_suggests_to_ask_and_the_user_decides(
    page: TestClient, food: str, kind: str, wish: dict[str, bool], *, asks: bool
) -> None:
    """OD-37: checks deposited by phone. The later one is ready only if the user turned it off."""
    open_unknown(page, ("DEPOSIT@MOBILE", "20.00"), ("DEPOSIT@MOBILE", "30.00"))
    remember = {"kind": kind, "text": text("deposit@mobile"), **wish}
    done = decide(
        page,
        rows(page)[:1],
        "correct",
        payee={"name": "Checks"},
        type="refund",
        category_id=food,
        remember=remember,
    )
    ((payee,), _) = saved(page)
    assert (payee["ask_each_time"], done["became_ready"]) == (asks, 0 if asks else 1)


def test_one_row_that_the_layout_asks_about_is_enough(page: TestClient, food: str) -> None:
    """Whatever the order of the rows."""
    open_unknown(page, ("SAM SAMPLE", "-5.00"), ("Zelle: SAM SAMPLE", "-6.00"))
    decide(
        page,
        rows(page),
        "correct",
        payee={"name": "Sam"},
        type="expense",
        category_id=food,
        remember={"kind": "merchant", "text": text("sam sample")},
    )
    assert saved(page)[0][0]["ask_each_time"] is True


def test_the_program_does_not_fill_in_the_suggested_kind(page: TestClient, food: str) -> None:
    """Only the form suggests it. A new payee is never saved with a kind that nobody sent."""
    open_unknown(page, ("Zelle: SAM SAMPLE", "-6.00"))
    values = {"payee": {"name": "Sam"}, "type": "expense", "category_id": food}
    wish: dict[str, Any] = {"text": text("sam sample")}
    assert refused(page, rows(page), "correct", remember=wish, **values) == "PAYEE_KIND_MISSING"

    # A landlord is no person to ask about.
    wish |= {"kind": "other", "ask_each_time": False}
    decide(page, rows(page), "correct", remember=wish, **values)
    (payee,), _ = saved(page)
    assert (payee["kind"], payee["ask_each_time"]) == ("other", False)


def test_a_saved_payee_does_not_follow_the_layout(page: TestClient, food: str) -> None:
    checks = add_payee(page, "Checks", text("deposit@mobile"))
    open_unknown(page, ("DEPOSIT@MOBILE", "20.00"), ("DEPOSIT@MOBILE", "30.00"))
    wish = {"ask_each_time": True}  # ignored, as the kind is
    done = decide(page, rows(page)[:1], "correct", type="refund", category_id=food, remember=wish)
    (payee,), _ = saved(page)
    assert (payee["id"], payee["ask_each_time"]) == (checks["id"], False)
    assert done["became_ready"] == 1


def test_a_saved_payee_gets_the_text_that_it_lacks(page: TestClient, food: str) -> None:
    store = add_payee(page, "Store", text("other shop"))
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    values = {"payee": {"id": store["id"]}, "category_id": food}
    first = rows(page)[:1]

    # Saved like this, the choice would never do anything.
    assert refused(page, first, "correct", remember={}, **values) == "PAYEE_NOT_RECOGNIZED"
    other = {"text": text("something")}
    assert refused(page, first, "correct", remember=other, **values) == "PAYEE_NOT_RECOGNIZED"
    assert saved(page) == ([store], [])

    decide(page, first, "correct", remember={"text": text("store")}, **values)

    (payee,), _ = saved(page)
    assert [one["text"] for one in payee["aliases"]] == ["other shop", "store"]
    assert states(page) == ["confirmed", "ready"]


def test_what_is_shown_can_be_remembered_without_a_change(page: TestClient, food: str) -> None:
    store = add_payee(page, "Store", text("store"))
    change(page, store, category_ids=[food])
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    decide(page, rows(page)[:1], "confirm")

    done = decide(page, rows(page)[:1], "correct", remember={})

    assert (done["rows"], done["became_ready"], done["undo_steps"]) == (0, 1, 2)
    # It is a step of its own, although the row was confirmed like this already.
    undone = undo(page)
    assert (undone["rows"], undone["choice"]["replaced"]) == (1, None)
    assert undo_choice(page).status_code == 200
    assert states(page) == ["confirmed", "needs_review"]


def test_cash_needs_no_text(page: TestClient, food: str) -> None:
    open_amounts(page, ("ABM WITHDRAWAL 12", "5.00", ""), ("ABM WITHDRAWAL 13", "6.00", ""))
    values = {"payee": {"name": "Cash"}, "category_id": food}
    decide(page, rows(page)[:1], "correct", remember={"kind": "cash"}, **values)
    (payee,), (choice,) = saved(page)
    assert (payee["aliases"], choice["layout_type"]) == ([], "transfer_candidate")
    assert states(page) == ["confirmed", "ready"]


def test_a_new_payee_needs_its_kind(page: TestClient, food: str) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""))
    values = {"payee": {"name": "Store"}, "category_id": food}
    remember = {"text": text("store")}
    assert refused(page, rows(page), "correct", remember=remember, **values) == "PAYEE_KIND_MISSING"
    # A name that was only for this row can be saved later.
    decide(page, rows(page), "correct", **values)
    decide(page, rows(page), "correct", remember={**remember, "kind": "merchant"})
    assert [one["name"] for one in saved(page)[0]] == ["Store"]


# --- Several rows


def test_several_rows_need_the_same_of_everything(page: TestClient, food: str) -> None:
    fun, moved = add_category(page, "Fun"), add_category(page, "Moved", "transfer")
    store = add_payee(page, "Store", text("store"))
    other = add_payee(page, "Other", text("other"))
    change(page, store, category_ids=[food])
    change(page, other, category_ids=[fun])
    open_amounts(
        page,
        ("STORE 1", "5.00", ""),
        ("STORE 2", "6.00", ""),
        ("STORE 3", "", "7.00"),
        ("OTHER", "8.00", ""),
        ("NSF FEE STORE", "9.00", ""),
    )
    first, second, third, fourth, fee = rows(page)
    for others, values in (
        ([third], {"category_id": moved, "type": "transfer_candidate"}),  # the other direction
        ([fourth], {"category_id": food}),  # another payee
        ([fee], {"category_id": food, "payee": {"id": store["id"]}}),  # another type
    ):
        assert refused(page, [first, *others], "correct", remember={}, **values) == "ROWS_NOT_ALIKE"
    decide(page, [first], "correct", category_id=fun)
    assert refused(page, [first, second], "correct", remember={}) == "ROWS_NOT_ALIKE"  # category

    done = decide(page, [first, second], "correct", category_id=food, remember={})
    assert (done["rows"], len(saved(page)[1])) == (2, 1)


def test_one_account_only(page: TestClient, food: str) -> None:
    store = add_payee(page, "Store", text("store"))
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    first = rows(page)[0]
    other = page.post(
        "/api/v1/accounts",
        json={"reference_key": "example-two", "name": "Two", "currency_code": "CAD"},
    ).json()["id"]
    state = page.post(
        f"{SESSION}/files",
        content="Date,Transaction Details,Funds Out,Funds In\n11/02/2026,STORE 9,5.00,",
        headers={"X-File-Name": "b.csv"},
    ).json()
    match = {"If-Match": f'"{state["revision"]}"'}
    path = f"{SESSION}/files/{state['files'][-1]['id']}"
    assert page.patch(path, json={"account_id": other}, headers=match).is_success
    far = row(page, "STORE 9")
    values = {"category_id": food, "remember": {"only_this_account": True}}
    assert refused(page, [first, far], "correct", **values) == "ROWS_NOT_ALIKE"

    decide(page, [first], "correct", **values)

    assert saved(page)[1][0]["account_id"] == first["account_id"]
    assert row(page, "STORE 2")["choice"]["is_for_account"] is True
    assert [one["state"] for one in rows(page)] == ["confirmed", "ready", "needs_review"]
    assert store["id"] == saved(page)[1][0]["payee_id"]


def test_a_store_at_two_banks_gets_a_text_for_each(page: TestClient, food: str) -> None:
    """What the form suggests: first the rows of one bank, then those of the other."""
    here, there = "Example Bank", "Second Bank"
    open_rows(page, ["INVENTED HARDWA"] * 2, add_account(page, "one", here))
    open_rows(page, ["INVENTED HARDWARE", "INVENTED HARDWARE"], add_account(page, "two", there))
    open_rows(page, ["INVENTED TOYS"], add_account(page, "three", there))
    (cut, _, whole, *_) = rows(page)
    first = {"kind": "merchant", "text": text("invented hardwa", "exact", here)}
    second = {"text": text("invented hardware", "exact", there)}

    decide(page, [cut], "correct", payee={"name": "Tools"}, category_id=food, remember=first)
    assert states(page) == ["confirmed", "ready", *["needs_review"] * 3]
    (tools,), _ = saved(page)
    # Both banks at once: only the row that is not recognized yet needs the text.
    values = {"payee": {"id": tools["id"]}, "category_id": food, "remember": second}
    decide(page, [cut, whole], "correct", **values)

    assert states(page) == ["confirmed", "ready", "confirmed", "ready", "needs_review"]
    ((payee,), (choice,)) = saved(page)
    assert len(payee["aliases"]) == 2
    assert choice["account_id"] is None


def test_the_choice_keeps_what_the_layout_said(page: TestClient, food: str) -> None:
    """Rent by e-transfer: the next one is ready, because this choice was made for such a row."""
    wish = new_store(food)
    # The layout suggests to ask each time, but this payee is a store.
    wish["remember"]["ask_each_time"] = False
    names = [f"INTERAC E-TRANSFER SEND STORE {number}" for number in (1, 2)]
    open_amounts(page, ("STORE 0", "4.00", ""), *((one, "5.00", "") for one in names))
    assumed, first, second = rows(page)
    values = {**wish, "type": "expense"}

    # The assumed type of the other row says nothing, although it comes first.
    decide(page, [assumed, first], "correct", **values)

    assert saved(page)[1][0]["layout_type"] == "transfer_candidate"
    assert shown(row(page, second["original_text"])) == ("ready", "ready")


@pytest.mark.parametrize("chosen", ["fee", "expense"])
def test_only_what_the_layout_really_said_counts(page: TestClient, food: str, chosen: str) -> None:
    """An assumed type and the chosen one need no exception, wherever they are in the list."""
    open_amounts(
        page,
        ("STORE 0", "4.00", ""),
        ("NSF FEE", "3.00", ""),
        ("INTERAC E-TRANSFER SEND STORE", "5.00", ""),
    )
    several = rows(page)
    assert [one["type"] for one in several] == ["expense", "fee", "transfer_candidate"]
    texts = {one["cleaned_text"] for one in several}
    store = add_payee(page, "Store", *(text(one, "exact") for one in sorted(texts)))
    if chosen == "expense":
        del several[1]  # the layout said "fee" about it, and that would come first
    values = {"payee": {"id": store["id"]}, "category_id": food, "type": chosen}

    decide(page, several, "correct", remember={}, **values)

    assert saved(page)[1][0]["layout_type"] == "transfer_candidate"


@pytest.mark.parametrize("backwards", [False, True])
def test_the_type_does_not_depend_on_the_order_of_the_selection(
    page: TestClient, food: str, *, backwards: bool
) -> None:
    """The first one in the list counts (owner, 2026-12-24)."""
    open_amounts(
        page,
        ("INTERAC E-TRANSFER SEND STORE", "5.00", ""),
        ("NSF FEE", "3.00", ""),
        ("NSF FEE", "4.00", ""),
    )
    transfer, fee, later = rows(page)
    texts = {one["cleaned_text"] for one in (transfer, fee)}
    store = add_payee(page, "Store", *(text(one, "exact") for one in sorted(texts)))
    values = {"payee": {"id": store["id"]}, "category_id": food, "type": "expense"}
    selected = [fee, transfer] if backwards else [transfer, fee]

    decide(page, selected, "correct", remember={}, **values)

    assert saved(page)[1][0]["layout_type"] == "transfer_candidate"
    # As the page says before saving: later rows of the other type stay in review.
    found = next(one for one in rows(page) if one["id"] == later["id"])
    assert shown(found) == ("needs_review", "other_type")


def test_the_refusal_names_the_rows_that_would_not_be_recognized(
    page: TestClient, food: str
) -> None:
    open_amounts(page, *((one, "5.00", "") for one in ("OTHER 1", "STORE 1", "ELSEWHERE 1")))
    other, store, elsewhere = rows(page)
    answer = send(
        page,
        "decisions",
        {
            "row_ids": [elsewhere["id"], store["id"], other["id"]],
            "action": "correct",
            **new_store(food),
        },
    )
    assert (answer.status_code, answer.json()["code"]) == (409, "PAYEE_NOT_RECOGNIZED")
    assert answer.json()["row_ids"] == [other["id"], elsewhere["id"]]
    assert "OTHER" not in answer.text
    assert (saved(page), set(states(page))) == (([], []), {"needs_review"})


def test_only_rows_that_were_not_ready_before_are_counted(page: TestClient, food: str) -> None:
    open_amounts(page, *((one, "5.00", "") for one in ("STORE 1", "STORE 2", "OTHER 1", "OTHER 2")))
    decide(page, rows(page)[:1], "correct", **new_store(food))
    other = {
        "payee": {"name": "Other"},
        "category_id": food,
        "remember": {"kind": "merchant", "text": text("other")},
    }
    done = decide(page, [row(page, "OTHER 1")], "correct", **other)
    assert states(page) == ["confirmed", "ready", "confirmed", "ready"]
    assert done["became_ready"] == 1


def test_a_row_without_money_has_no_choice(page: TestClient, food: str) -> None:
    open_amounts(page, ("STORE 1", "0.00", ""))
    values = {**new_store(food), "type": "expense"}
    assert refused(page, rows(page), "correct", **values) == "ROWS_NOT_ALIKE"


# --- All or nothing


def test_a_refused_choice_saves_and_decides_nothing(page: TestClient, food: str) -> None:
    taken = add_payee(page, "Other", text("store"))
    open_amounts(page, ("STORE 1", "5.00", ""))
    assert refused(page, rows(page), "correct", **new_store(food)) == "TEXT_TAKEN"
    assert saved(page) == ([taken], [])
    change(page, taken, is_active=False)
    before = saved(page)
    code = refused(page, rows(page), "correct", **new_store(food))
    assert code == "TEXT_TAKEN_BY_SWITCHED_OFF"
    short = {**new_store(food), "remember": {"kind": "merchant", "text": text("s")}}
    assert refused(page, rows(page), "correct", **short) == "TEXT_TOO_SHORT"
    assert saved(page) == before


@pytest.mark.parametrize("is_new", [True, False])
def test_an_error_while_saving_leaves_nothing_behind(
    page: TestClient, food: str, monkeypatch: pytest.MonkeyPatch, *, is_new: bool
) -> None:
    """DB-05: the choice is the last part, so payee and text were written before it fails."""
    values = new_store(food)
    if not is_new:
        values["payee"] = {"id": add_payee(page, "Store")["id"]}
    open_amounts(page, ("STORE 1", "5.00", ""))
    before, seen = saved(page), rows(page)

    def fail(*_: object) -> str:
        message = "example"
        raise OSError(message)

    with monkeypatch.context() as patched:
        patched.setattr(PayeeDefaultTable, "save", fail)
        body = {"row_ids": [one["id"] for one in seen], "action": "correct", **values}
        assert send(page, "decisions", body).status_code == 500

    assert (saved(page), rows(page), find(page)["undo_steps"]) == (before, seen, 0)


def test_only_a_correction_can_remember(page: TestClient) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""))
    assert refused(page, rows(page), "confirm", remember={}) == "INVALID_INPUT"


def test_several_choices_in_a_row_are_never_refused(page: TestClient, food: str) -> None:
    """The page needs only the revision of the last answer, also for the same payee."""
    fun = add_category(page, "Fun")
    open_amounts(page, *((f"STORE {number}", "5.00", "") for number in range(4)))
    number = revision(page)
    for index, category in enumerate((food, fun, food)):
        values = new_store(category) if index == 0 else {"category_id": category, "remember": {}}
        body = {"row_ids": [rows(page)[index]["id"]], "action": "correct", **values}
        answer = send(page, "decisions", body, at=number)
        assert answer.status_code == 200
        number = answer.json()["revision"]
    assert [one["category_id"] for one in saved(page)[1]] == [food]


# --- Undo


def test_undo_restores_the_rows_and_offers_the_choice(page: TestClient, food: str) -> None:
    """CE-14. The payee and its text stay."""
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    decide(page, rows(page)[:1], "correct", **new_store(food))
    (payee,), choices = saved(page)

    done = undo(page)

    assert done["choice"] == {
        "payee": {"id": payee["id"], "name": "Store"},
        "type": "expense",
        "category": {"id": food, "name": "Food", "parent_name": None},
        "is_for_account": False,
        "replaced": None,
        "is_new_payee": True,
        "has_new_text": True,
    }
    assert states(page) == ["ready", "ready"]  # the choice is still there
    assert saved(page)[1] == choices

    answer = undo_choice(page)

    assert answer.json() == {"revision": revision(page)}
    assert answer.headers["ETag"] == f'"{revision(page)}"'
    assert states(page) == ["needs_review", "needs_review"]
    (still,), none = saved(page)
    assert (still["aliases"], none) == (payee["aliases"], [])
    assert undo_choice(page).json()["code"] == "NOTHING_TO_UNDO"


def test_undo_brings_a_replaced_choice_back_exactly_as_it_was(
    page: TestClient, food: str, today: list[str]
) -> None:
    """Also switched off (owner, 2026-12-24)."""
    fun = add_category(page, "Fun")
    store = add_payee(page, "Store", text("store"))
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    account = rows(page)[0]["account_id"]
    today[0] = "2026-03-01"
    old = choose(page, store, fun, type="fee", layout_type="refund", account_id=account)
    match = {"If-Match": f'"{old["payee_revision"]}"'}
    page.patch(f"{DEFAULTS}/{old['id']}", json={"is_active": False}, headers=match)
    ((before,), (off,)) = saved(page)
    today[0] = "2026-12-15"

    remember = {"only_this_account": True}
    decide(page, rows(page)[:1], "correct", category_id=food, remember=remember)
    assert states(page) == ["confirmed", "ready"]
    done = undo(page)
    assert done["choice"]["replaced"] == {
        "type": "fee",
        "category": {"id": fun, "name": "Fun", "parent_name": None},
        "is_active": False,
    }
    assert (done["choice"]["is_new_payee"], done["choice"]["has_new_text"]) == (False, False)
    assert undo_choice(page).status_code == 200

    ((payee,), (back,)) = saved(page)
    assert off["is_active"] is False
    # Only the revision of the payee grows, so that another tab notices the change.
    assert back == {**off, "payee_revision": payee["revision"]}
    assert payee["revision"] == before["revision"] + 2
    assert states(page) == ["needs_review", "needs_review"]


def test_each_step_takes_back_its_own_choice(page: TestClient, food: str) -> None:
    fun = add_category(page, "Fun")
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    decide(page, rows(page)[:1], "correct", **new_store(food))
    decide(page, rows(page)[1:], "correct", category_id=fun, remember={})

    seen = []
    for _ in range(2):
        offered = undo(page)["choice"]
        assert undo_choice(page).status_code == 200
        names = [one["category_id"] for one in saved(page)[1]]
        seen.append((offered["category"]["id"], names))

    assert seen == [(fun, [food]), (food, [])]


def test_a_choice_that_is_kept_ends_the_offers_of_the_one_before(
    page: TestClient, food: str
) -> None:
    fun = add_category(page, "Fun")
    open_amounts(page, ("STORE 1", "5.00", ""), ("STORE 2", "6.00", ""))
    decide(page, rows(page)[:1], "correct", **new_store(food))
    decide(page, rows(page)[1:], "correct", category_id=fun, remember={})
    assert undo(page)["choice"] is not None
    assert undo(page)["choice"] is None  # the first choice does not exist any more
    assert undo_choice(page).json()["code"] == "NOTHING_TO_UNDO"
    assert [one["category_id"] for one in saved(page)[1]] == [fun]


def test_the_offer_survives_other_files_and_shows_the_choice_of_today(
    page: TestClient, food: str
) -> None:
    stays = add_category(page, "Stays")
    open_amounts(page, ("STORE 1", "5.00", ""))
    decide(page, rows(page), "correct", **new_store(food))
    page.post(
        f"{SESSION}/files",
        content="Date,Transaction Details,Funds Out,Funds In\n11/02/2026,OTHER,5.00,",
        headers={"X-File-Name": "b.csv"},
    )
    match = {"If-Match": '"1"'}
    path = f"{CATEGORIES}/{food}/merge"
    assert page.post(path, json={"into_id": stays}, headers=match).is_success

    assert undo(page)["choice"]["category"]["name"] == "Stays"


@pytest.mark.parametrize("how", ["decision", "finish"])
def test_the_offer_ends_with_the_next_step(page: TestClient, food: str, how: str) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""), ("OTHER", "6.00", ""))
    decide(page, rows(page)[:1], "correct", **new_store(food))
    undo(page)
    if how == "decision":
        decide(page, [row(page, "OTHER")], "leave_out")
    else:
        page.delete(SESSION, headers={"If-Match": f'"{revision(page)}"'})
    assert undo_choice(page).json()["code"] == "NOTHING_TO_UNDO"
    assert len(saved(page)[1]) == 1


def test_an_old_page_cannot_take_back_a_choice(page: TestClient, food: str) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""))
    decide(page, rows(page), "correct", **new_store(food))
    number = undo(page)["revision"]
    add_category(page, "Fun")  # in another tab
    assert send(page, "undo-choice", None, at=number).status_code == 412
    assert undo_choice(page).status_code == 200  # the offer is still there


@pytest.mark.parametrize("when", ["before undo", "after undo"])
@pytest.mark.parametrize("what", ["merged", "deleted", "archived"])
def test_the_category_of_a_replaced_choice_can_change(
    page: TestClient, food: str, what: str, when: str
) -> None:
    """After a merge, it comes back with the category that stays. A deleted one cannot."""
    fun, stays = add_category(page, "Fun"), add_category(page, "Stays")
    choose(page, add_payee(page, "Store", text("store")), fun)
    open_amounts(page, ("STORE 1", "5.00", ""))
    decide(page, rows(page), "correct", category_id=food, remember={})
    if when == "after undo":
        undo(page)
    match = {"If-Match": '"1"'}
    path = f"{CATEGORIES}/{fun}"
    if what == "merged":
        assert page.post(f"{path}/merge", json={"into_id": stays}, headers=match).is_success
    elif what == "deleted":
        assert page.delete(path, headers=match).is_success
    else:
        assert page.patch(path, json={"is_active": False}, headers=match).is_success
    if when == "before undo":
        replaced = undo(page)["choice"]["replaced"]
        expected = {"merged": "Stays", "deleted": None, "archived": "Fun"}[what]
        assert (replaced and replaced["category"]["name"]) == expected

    assert undo_choice(page).status_code == 200

    left = {"merged": [stays], "deleted": [], "archived": [fun]}[what]
    assert [one["category_id"] for one in saved(page)[1]] == left


@pytest.mark.parametrize("when", ["before undo", "after undo"])
def test_a_deleted_payee_ends_the_offer(page: TestClient, food: str, when: str) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""))
    decide(page, rows(page), "correct", **new_store(food))
    if when == "before undo":
        decide(page, rows(page), "leave_out")  # a confirmed row would protect the payee
    else:
        undo(page)
    ((payee,), _) = saved(page)
    assert delete(page, f"payees/{payee['id']}", payee["revision"]).status_code == 204
    if when == "before undo":
        undo(page)
        assert undo(page)["choice"] is None
    assert undo_choice(page).json()["code"] == "NOTHING_TO_UNDO"


def test_undo_without_a_choice_offers_nothing(page: TestClient, food: str) -> None:
    open_amounts(page, ("STORE 1", "5.00", ""))
    decide(page, rows(page), "correct", payee={"name": "Someone"}, category_id=food)
    assert undo(page)["choice"] is None


def test_repr_shows_no_text() -> None:
    """An error message can contain repr()."""
    wish = Remember(text=NewAlias(TextMatch.PREFIX, "PRIVATE"))
    assert not re.search("private", repr(wish), re.IGNORECASE)
