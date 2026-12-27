"""Transfers in the review: what the user says about the other side (Export Design, section 4).

FIN-21, 24 and 34 with the session and the API. All rows are invented.
"""

import json
from datetime import date
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.application.session import Session

from .conftest import add_account
from .test_always import choose
from .test_decisions import decide, delete, refused, row, send, undo
from .test_review import add_category, find, revision
from .test_row_payees import add_payee, change, text

SESSION = "/api/v1/session"
HEADER = "Date,Transaction Details,Funds Out,Funds In"
Row = dict[str, Any]

# Texts that the layout takes for possible transfers.
MOVE_OUT, MOVE_IN = "INTERAC E-TRANSFER OUT", "INTERAC E-TRANSFER IN"
CARD = "INTERNET BILL PAYMENT VISA EXAMPLE"


def set_changeover(page: TestClient, account_id: str, day: str) -> None:
    (account,) = [one for one in page.get("/api/v1/accounts").json() if one["id"] == account_id]
    path, match = f"/api/v1/accounts/{account_id}", {"If-Match": f'"{account["revision"]}"'}
    assert page.patch(path, json={"changeover_date": day}, headers=match).is_success


def open_file(page: TestClient, account: str, *rows: tuple[int, str, str]) -> str:
    """Open rows with day, text and amount for an account. Return the address of the file."""
    lines = [
        f"12/{day:02}/2026,{what},{amount[1:]}," if amount[0] == "-" else
        f"12/{day:02}/2026,{what},,{amount}"
        for day, what, amount in rows
    ]  # fmt: skip
    state = page.post(
        f"{SESSION}/files", content="\n".join((HEADER, *lines)), headers={"X-File-Name": "a.csv"}
    ).json()
    path = f"{SESSION}/files/{state['files'][-1]['id']}"
    match = {"If-Match": f'"{state["revision"]}"'}
    assert page.patch(path, json={"account_id": account}, headers=match).is_success
    return path


def open_pair(page: TestClient, accounts: dict[str, str], day_in: int = 8) -> str:
    """Open both sides of a transfer. Return the address of the file with money in."""
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    return open_file(page, accounts["savings"], (day_in, MOVE_IN, "200.00"))


def settle(page: TestClient, action: str, *texts: str, **values: str) -> Any:  # noqa: ANN401
    ids = [row(page, one)["id"] for one in texts]
    return send(page, "transfers", {"row_ids": ids, "action": action, **values})


def settled(page: TestClient, action: str, *texts: str, **values: str) -> dict[str, Any]:
    answer = settle(page, action, *texts, **values)
    assert answer.status_code == 200, answer.json()
    return cast("dict[str, Any]", answer.json())


def not_settled(page: TestClient, action: str, *texts: str, **values: str) -> str:
    """Return the code. Nothing may change."""
    before = find(page)
    answer = settle(page, action, *texts, **values)
    assert not answer.is_success
    assert find(page) == before
    return cast("str", answer.json()["code"])


def shown(page: TestClient, *texts: str) -> list[tuple[str, str | None]]:
    """Return the state of each row, and that of its transfer."""
    rows = [row(page, one) for one in texts]
    return [(one["state"], one["transfer"] and one["transfer"]["state"]) for one in rows]


def both(page: TestClient) -> list[tuple[str, str | None]]:
    return shown(page, MOVE_OUT, MOVE_IN)


# --- A pair


def test_a_pair_is_filled_in_and_confirmed_together(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_pair(page, accounts)
    money_out, money_in = row(page, MOVE_OUT), row(page, MOVE_IN)

    assert both(page) == [("needs_review", "paired")] * 2  # not ready by itself
    assert money_out["transfer"] == {
        "state": "paired",
        "others": [
            {
                "row_id": money_in["id"],
                "account_id": accounts["savings"],
                "date": "2026-12-08",
                "original_text": MOVE_IN,
            }
        ],
        "has_more": False,
        "reason": None,
        "may_be_exported": False,
        "other_account_id": None,
        "must_be_settled": False,
    }
    assert money_out["category"]["reason"] == "own_transfer"
    assert [one["id"] for one in money_out["category"]["candidates"]] == [own]
    assert money_out["can_be_confirmed"]
    assert money_in["can_be_confirmed"]
    assert find(page)["transfers"] == [{"state": "paired", "rows": 2}]

    assert decide(page, [money_in], "confirm")["rows"] == 2  # one click for both
    assert both(page) == [("confirmed", "paired")] * 2
    decision = row(page, MOVE_OUT)["decision"]
    assert (decision["payee"], decision["type"]) == (None, "transfer_candidate")
    assert decision["category"]["name"] == "Between us"

    assert undo(page)["rows"] == 2
    assert both(page) == [("needs_review", "paired")] * 2


def test_only_a_transfer_needs_no_payee(page: TestClient, accounts: dict[str, str]) -> None:
    open_pair(page, accounts)
    food = add_category(page, "Meals")
    assert refused(page, [row(page, MOVE_OUT)], "correct", category_id=food) == "ROW_NOT_COMPLETE"
    assert refused(page, find(page)["rows"], "correct", category_id=food) == "ROW_NOT_COMPLETE"
    assert both(page) == [("needs_review", "paired")] * 2


def test_a_pair_can_be_sent_as_one_entry(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(page, accounts["chequing"], (7, "SHOP 1", "-1.00"), (9, MOVE_OUT, "-200.00"))
    open_file(page, accounts["savings"], (8, "SHOP 2", "-1.00"), (9, MOVE_IN, "200.00"))
    open_file(page, accounts["savings"], (10, "SHOP 3", "-1.00"))
    money_in = row(page, MOVE_IN)

    def sent(**wanted: Any) -> tuple[list[str], list[str], int, int, int]:  # noqa: ANN401
        answer = find(page, pairs_as_one=True, **wanted)
        texts = [[one["original_text"] for one in answer[name]] for name in ("rows", "other_sides")]
        return texts[0], texts[1], answer["found"], answer["rows_found"], answer["offset"]

    shops = ["SHOP 1", "SHOP 2"]
    assert sent() == ([*shops, MOVE_OUT, "SHOP 3"], [MOVE_IN], 4, 5, 0)
    # The parts of the list have the same length as what is shown.
    assert sent(offset=2, limit=1) == ([MOVE_OUT], [MOVE_IN], 4, 5, 2)
    assert sent(offset=3, limit=1) == (["SHOP 3"], [], 4, 5, 3)
    # The hidden side is found where its pair is.
    assert sent(from_row_id=money_in["id"], limit=1) == ([MOVE_OUT], [MOVE_IN], 4, 5, 2)
    # A filter that finds only one side shows the whole pair.
    account = accounts["savings"]
    assert sent(account_id=account) == (["SHOP 2", MOVE_IN, "SHOP 3"], [MOVE_OUT], 3, 3, 0)
    assert sent(account_id=accounts["chequing"]) == (["SHOP 1", MOVE_OUT], [MOVE_IN], 2, 2, 0)

    # Without the wish, every row is one of its own.
    answer = find(page)
    assert (answer["found"], answer["rows_found"], answer["other_sides"]) == (5, 5, [])
    # The list continues behind a pair that has left it.
    decide(page, [money_in], "confirm")
    wanted = {"state": "needs_review", "from_row_id": money_in["id"]}
    assert sent(**wanted)[0] == ["SHOP 3"]


def test_a_pair_needs_no_category_that_the_user_does_not_have(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    assert row(page, MOVE_OUT)["category"]["candidates"] == []
    decide(page, find(page)["rows"], "confirm")
    assert [one["decision"]["category"] for one in find(page)["rows"]] == [None, None]


def test_an_archived_category_is_not_filled_in(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    path = f"/api/v1/categories/{own}"
    assert page.patch(path, json={"is_active": False}, headers={"If-Match": '"2"'}).is_success
    open_pair(page, accounts)
    assert row(page, MOVE_OUT)["category"]["candidates"] == []


def test_both_sides_are_left_out_and_put_back_together(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    assert decide(page, [row(page, MOVE_OUT)], "leave_out")["rows"] == 2
    assert both(page) == [("left_out", "paired")] * 2
    assert decide(page, [row(page, MOVE_IN)], "put_back")["rows"] == 2
    assert both(page) == [("needs_review", "paired")] * 2
    decide(page, [row(page, MOVE_IN)], "unknown")
    assert both(page) == [("marked_unknown", "paired")] * 2
    decide(page, [row(page, MOVE_IN)], "confirm")
    assert both(page) == [("confirmed", "paired")] * 2


def test_a_correction_keeps_the_pair_or_ends_it(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_OUT)], "correct", payee={"name": "My savings"})
    assert both(page) == [("confirmed", "paired")] * 2
    assert row(page, MOVE_OUT)["decision"]["payee"]["name"] == "My savings"
    assert row(page, MOVE_IN)["decision"]["payee"] is None
    assert row(page, MOVE_IN)["decision"]["category"]["id"] == own

    food = add_category(page, "Meals")
    decide(page, [row(page, MOVE_OUT)], "correct", category_id=food, payee={"name": "Shop"})
    # The other side is alone now, and has to be decided again.
    assert both(page) == [("confirmed", None), ("needs_review", "waiting")]
    assert row(page, MOVE_OUT)["type"] == "transfer_candidate"  # what the layout says
    assert row(page, MOVE_OUT)["decision"]["type"] == "expense"


def test_money_for_a_friend_is_never_a_pair(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    assert own
    open_file(page, accounts["chequing"], (8, "INTERAC E-TRANSFER SEND SAM", "-200.00"))
    open_file(page, accounts["savings"], (8, MOVE_IN, "200.00"))
    sent = "INTERAC E-TRANSFER SEND SAM"
    # A person is only asked about, and can be confirmed as something else.
    assert shown(page, sent, MOVE_IN) == [("needs_review", "proposed")] * 2
    assert row(page, sent)["transfer"]["reason"] == "ask"
    assert not row(page, sent)["transfer"]["must_be_settled"]
    (friends,) = [
        one["id"] for one in page.get("/api/v1/categories").json() if one["name"] == "Friends"
    ]
    decide(page, [row(page, sent)], "correct", category_id=friends, payee={"name": "Sam"})
    assert shown(page, sent, MOVE_IN) == [("confirmed", None), ("needs_review", "waiting")]
    assert not_settled(page, "pair", sent, MOVE_IN) == "ROW_CANNOT_BE_DECIDED"


# --- The user decides


def test_a_proposal_is_confirmed_only_as_a_pair(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_pair(page, accounts, day_in=10)
    assert both(page) == [("needs_review", "proposed")] * 2
    assert row(page, MOVE_IN)["transfer"]["reason"] == "other_day"
    assert not row(page, MOVE_IN)["can_be_confirmed"]
    values = {"category_id": own, "payee": {"name": "Me"}}
    assert refused(page, [row(page, MOVE_IN)], "correct", **values) == "TRANSFER_NOT_SETTLED"

    assert settled(page, "pair", MOVE_IN, MOVE_OUT)["rows"] == 2
    assert both(page) == [("confirmed", "paired")] * 2
    assert row(page, MOVE_IN)["decision"]["category"]["id"] == own


def test_a_pair_that_the_user_separates_is_not_found_again(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_OUT)], "confirm")
    settled(page, "separate", MOVE_OUT, MOVE_IN)
    assert both(page) == [("needs_review", "waiting")] * 2
    # Another one can still be the other side.
    open_file(page, accounts["savings"], (9, "INTERAC E-TRANSFER LATER", "200.00"))
    assert both(page) == [("needs_review", "proposed"), ("needs_review", "waiting")]
    undo(page)
    assert both(page) == [("confirmed", "paired")] * 2
    settled(page, "separate", MOVE_OUT, MOVE_IN)
    settled(page, "search", MOVE_OUT, MOVE_IN)
    assert both(page) == [("needs_review", "paired")] * 2


def test_the_other_account_is_not_in_this_program(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    assert shown(page, CARD) == [("needs_review", "waiting")]
    values = {"category_id": own, "payee": {"name": "Example Card"}}
    assert refused(page, [row(page, CARD)], "correct", **values) == "TRANSFER_NOT_SETTLED"

    settled(page, "ordinary", CARD)
    assert shown(page, CARD) == [("needs_review", "ordinary")]
    decide(page, [row(page, CARD)], "correct", **values)
    assert shown(page, CARD) == [("confirmed", "ordinary")]
    # It is not offered as another side either.
    open_file(page, accounts["savings"], (8, MOVE_IN, "75.00"))
    assert shown(page, CARD, MOVE_IN) == [("confirmed", "ordinary"), ("needs_review", "waiting")]


def test_a_named_account_is_waited_for(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    other = accounts["savings"]
    settled(page, "wait", MOVE_OUT, other_account_id=other)
    transfer = row(page, MOVE_OUT)["transfer"]
    assert (transfer["state"], transfer["other_account_id"]) == ("waiting", other)
    assert transfer["must_be_settled"]

    third = add_account(page, "third")
    open_file(page, third, (8, "INTERAC E-TRANSFER THIRD", "200.00"))
    assert row(page, MOVE_OUT)["transfer"]["others"] == []
    open_file(page, other, (9, MOVE_IN, "200.00"))
    assert [one["account_id"] for one in row(page, MOVE_OUT)["transfer"]["others"]] == [other]


def test_a_transfer_can_be_written_with_one_side(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    settled(page, "write", CARD, other_account_id=accounts["card"])
    assert shown(page, CARD) == [("confirmed", "written")]
    assert row(page, CARD)["transfer"]["other_account_id"] == accounts["card"]
    assert row(page, CARD)["decision"]["category"]["id"] == own
    settled(page, "search", CARD)
    assert shown(page, CARD) == [("needs_review", "waiting")]


def test_a_correction_keeps_the_other_account(
    page: TestClient, session: Session, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    settled(page, "write", CARD, other_account_id=accounts["card"])
    number = numbers(session)
    for values in ({"payee": {"name": "Example Card"}}, {"category_id": own}):
        decide(page, [row(page, CARD)], "correct", **values)
        assert shown(page, CARD) == [("confirmed", "written")]
        assert row(page, CARD)["transfer"]["other_account_id"] == accounts["card"]
        assert numbers(session) == number

    # As something else, it is no transfer any more, and needs a payee.
    food = add_category(page, "Meals")
    decide(page, [row(page, CARD)], "correct", category_id=food)
    assert shown(page, CARD) == [("confirmed", None)]
    assert numbers(session) == []
    undo(page)
    undo(page)
    assert refused(page, [row(page, CARD)], "correct", category_id=food) == "ROW_NOT_COMPLETE"
    assert numbers(session) == number


def written_to(account_id: str) -> dict[str, str]:
    return {"action": "write", "other_account_id": account_id}


def test_the_other_side_is_said_with_the_correction(
    page: TestClient, session: Session, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    values = {"category_id": own, "payee": {"name": "Example Card"}}

    done = decide(
        page, [row(page, CARD)], "correct", other_side=written_to(accounts["card"]), **values
    )
    assert (done["rows"], done["undo_steps"]) == (1, 1)
    assert shown(page, CARD) == [("confirmed", "written")]
    decided = row(page, CARD)
    assert decided["transfer"]["other_account_id"] == accounts["card"]
    assert decided["decision"]["payee"]["name"] == "Example Card"
    assert decided["decision"]["category"]["id"] == own
    assert len(numbers(session)) == 1

    undo(page)  # both at once
    assert shown(page, CARD) == [("needs_review", "waiting")]
    assert numbers(session) == []

    decide(page, [row(page, CARD)], "correct", other_side={"action": "ordinary"}, **values)
    assert shown(page, CARD) == [("confirmed", "ordinary")]
    assert row(page, CARD)["decision"]["payee"]["name"] == "Example Card"
    assert numbers(session) == []


def test_only_a_transfer_to_an_own_account_needs_no_payee(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    ordinary = {"category_id": own, "other_side": {"action": "ordinary"}}
    assert refused(page, [row(page, CARD)], "correct", **ordinary) == "ROW_NOT_COMPLETE"
    values = {"category_id": own, "other_side": written_to(accounts["card"])}
    # A choice is for a payee, so it needs one.
    assert refused(page, [row(page, CARD)], "correct", remember={}, **values) == "ROW_NOT_COMPLETE"
    decide(page, [row(page, CARD)], "correct", **values)
    assert shown(page, CARD) == [("confirmed", "written")]
    assert row(page, CARD)["decision"]["payee"] is None


def test_one_answer_is_for_all_rows_or_none(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    second = f"{CARD} 2"
    open_file(
        page, accounts["chequing"], (8, CARD, "-75.00"), (9, second, "-80.00"), (10, "SHOP", "-1")
    )
    values = {
        "category_id": own,
        "payee": {"name": "Example Card"},
        "other_side": written_to(accounts["card"]),
    }
    mixed = [row(page, CARD), row(page, "SHOP")]
    assert refused(page, mixed, "correct", **values) == "ROW_CANNOT_BE_DECIDED"
    decide(page, [row(page, CARD), row(page, second)], "correct", **values)
    assert shown(page, CARD, second) == [("confirmed", "written")] * 2
    # The answer is there already. Another one is given in the list.
    third = f"{CARD} 3"
    open_file(page, accounts["chequing"], (11, third, "-85.00"))
    mixed = [row(page, third), row(page, CARD)]
    assert refused(page, mixed, "correct", **values) == "ROW_CANNOT_BE_DECIDED"
    assert refused(page, [row(page, CARD)], "correct", **values) == "ROW_CANNOT_BE_DECIDED"


def test_the_other_side_is_only_for_a_row_that_stays_a_transfer(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    food = add_category(page, "Meals")
    (friends,) = [
        one["id"] for one in page.get("/api/v1/categories").json() if one["name"] == "Friends"
    ]
    payee = {"name": "Example Card"}
    for side in ({"action": "ordinary"}, written_to(accounts["card"])):
        for category in (food, friends):
            values = {"category_id": category, "payee": payee, "other_side": side}
            code = refused(page, [row(page, CARD)], "correct", **values)
            assert code == "ROW_CANNOT_BE_DECIDED"
    wrong = {"category_id": own, "payee": payee, "other_side": written_to(accounts["chequing"])}
    assert refused(page, [row(page, CARD)], "correct", **wrong) == "NOT_A_TRANSFER"
    for side in (
        {"action": "wait", "other_account_id": accounts["savings"]},
        {"action": "pair"},
        {"action": "write"},
        {"action": "ordinary", "other_account_id": accounts["card"]},
    ):
        values = {"category_id": own, "payee": payee, "other_side": side}
        assert refused(page, [row(page, CARD)], "correct", **values) == "INVALID_INPUT"
    said = {"other_side": written_to(accounts["card"])}
    assert refused(page, [row(page, CARD)], "confirm", **said) == "INVALID_INPUT"


def test_the_other_side_is_not_remembered(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, f"{CARD} A", "-75.00"), (9, f"{CARD} B", "-80.00"))
    remember = {"kind": "own_account", "text": text("visa example", "prefix")}
    decide(
        page,
        [row(page, f"{CARD} A")],
        "correct",
        category_id=own,
        payee={"name": "Example Card"},
        remember=remember,
        other_side=written_to(accounts["card"]),
    )
    assert shown(page, f"{CARD} A", f"{CARD} B") == [
        ("confirmed", "written"),
        ("needs_review", "waiting"),
    ]
    later = row(page, f"{CARD} B")
    assert later["choice"]["category"]["id"] == own
    assert later["payee"]["candidates"][0]["name"] == "Example Card"
    # The rest is known, so the answer alone is enough.
    decide(page, [later], "correct", other_side={"action": "ordinary"})
    assert shown(page, f"{CARD} B") == [("confirmed", "ordinary")]


def test_a_transfer_is_never_written_from_both_sides(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=accounts["savings"])
    open_file(page, accounts["savings"], (9, MOVE_IN, "200.00"))
    # What the user wrote stays, but the other side is offered.
    assert both(page) == [("confirmed", "written"), ("needs_review", "proposed")]
    named = {"other_account_id": accounts["chequing"]}
    assert not_settled(page, "write", MOVE_IN, **named) == "NOT_A_TRANSFER"
    assert not_settled(page, "wait", MOVE_IN, **named) == "NOT_A_TRANSFER"
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert both(page) == [("confirmed", "paired")] * 2


def test_what_does_not_fit_is_refused(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(
        page, accounts["chequing"], (8, MOVE_OUT, "-200.00"), (20, CARD, "-75.00"), (21, "X", "-1")
    )
    open_file(page, accounts["savings"], (14, MOVE_IN, "200.00"))
    assert not_settled(page, "pair", MOVE_OUT, MOVE_IN) == "NOT_A_TRANSFER"  # six days
    assert not_settled(page, "pair", MOVE_OUT) == "NOT_A_TRANSFER"
    assert not_settled(page, "separate", MOVE_OUT, CARD) == "NOT_A_TRANSFER"
    for action, name in (
        ("wait", "card"),  # it has no files, so nothing would ever come
        ("wait", "chequing"),
        ("write", "chequing"),
        ("write", "dollars"),
    ):
        code = not_settled(page, action, CARD, other_account_id=accounts[name])
        assert code == "NOT_A_TRANSFER"
    assert not_settled(page, "write", CARD, other_account_id="unknown") == "NOT_A_TRANSFER"
    path = f"/api/v1/accounts/{accounts['card']}"
    assert page.patch(path, json={"is_active": False}, headers={"If-Match": '"1"'}).is_success
    code = not_settled(page, "write", CARD, other_account_id=accounts["card"])
    assert code == "NOT_A_TRANSFER"
    assert not_settled(page, "ordinary", "X") == "ROW_CANNOT_BE_DECIDED"
    assert not_settled(page, "wait", CARD) == "INVALID_INPUT"
    assert not_settled(page, "ordinary", CARD, other_account_id="x") == "INVALID_INPUT"
    decide(page, [row(page, CARD)], "leave_out")
    assert not_settled(page, "ordinary", CARD) == "ROW_CANNOT_BE_DECIDED"
    body = {"row_ids": [row(page, MOVE_OUT)["id"]], "action": "ordinary"}
    assert send(page, "transfers", body, at=1).status_code == 412
    assert send(page, "transfers", {**body, "row_ids": ["gone"]}).status_code == 404


# --- The number of a transfer (Export Design, section 3)


def numbers(session: Session) -> list[str]:
    return [one.number for one in session.numbered_transfers()]


@pytest.mark.parametrize("day_in", [8, 9, 11])
def test_money_out_written_alone_keeps_its_number(
    page: TestClient, session: Session, accounts: dict[str, str], day_in: int
) -> None:
    """This is what makes it safe: the budget program recognizes the transfer again."""
    file = open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    settled(page, "write", MOVE_OUT, other_account_id=accounts["savings"])
    alone = numbers(session)
    assert len(alone) == 1

    # In the same session, the other side is opened later.
    open_file(page, accounts["savings"], (day_in, MOVE_IN, "200.00"))
    assert numbers(session) == alone
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert numbers(session) == alone

    # The next month knows nothing about it: both files are opened anew.
    for path in (file, f"{SESSION}/files/{page.get(SESSION).json()['files'][-1]['id']}"):
        page.delete(path, headers={"If-Match": f'"{revision(page)}"'})
    assert numbers(session) == []
    open_pair(page, accounts, day_in)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    (one,) = session.numbered_transfers()
    assert [one.number] == alone
    assert (one.from_account_id, one.to_account_id) == (accounts["chequing"], accounts["savings"])
    assert one.row_ids == (row(page, MOVE_OUT)["id"], row(page, MOVE_IN)["id"])


@pytest.mark.parametrize(("day_in", "is_same"), [(8, True), (9, False)])
def test_money_in_written_alone_keeps_its_number_only_on_the_same_day(
    page: TestClient, session: Session, accounts: dict[str, str], day_in: int, is_same: bool
) -> None:
    """This is why the page warns about it."""
    path = open_file(page, accounts["savings"], (day_in, MOVE_IN, "200.00"))
    settled(page, "write", MOVE_IN, other_account_id=accounts["chequing"])
    alone = numbers(session)
    page.delete(path, headers={"If-Match": f'"{revision(page)}"'})
    open_pair(page, accounts, day_in)
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert (numbers(session) == alone) is is_same


def test_equal_transfers_keep_their_numbers_too(
    page: TestClient, session: Session, accounts: dict[str, str]
) -> None:
    open_file(
        page, accounts["chequing"], (8, f"{MOVE_OUT} A", "-200.00"), (8, f"{MOVE_OUT} B", "-200.00")
    )
    for one in "AB":
        settled(page, "write", f"{MOVE_OUT} {one}", other_account_id=accounts["savings"])
    alone = numbers(session)
    assert len(set(alone)) == 2
    open_file(page, accounts["savings"], (9, MOVE_IN, "200.00"))
    settled(page, "pair", f"{MOVE_OUT} B", MOVE_IN)
    assert sorted(numbers(session)) == sorted(alone)


def test_only_settled_transfers_have_a_number(
    page: TestClient, session: Session, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    assert numbers(session) == []
    decide(page, [row(page, MOVE_OUT)], "confirm")
    assert len(numbers(session)) == 1
    for name in ("chequing", "savings"):
        set_changeover(page, accounts[name], "2026-12-09")
    assert numbers(session) == []


# --- FIN-34: the changeover date


def test_a_pair_before_both_dates_is_not_exported(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    set_changeover(page, accounts["chequing"], "2026-12-09")
    # Between the two dates, only the user knows.
    assert both(page) == [("needs_review", "proposed")] * 2
    assert row(page, MOVE_IN)["transfer"]["reason"] == "changeover"
    assert not row(page, MOVE_IN)["can_be_confirmed"]
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    assert [one["is_before_changeover"] for one in find(page)["rows"]] == [False, False]

    set_changeover(page, accounts["savings"], "2026-12-09")
    assert [one["is_before_changeover"] for one in find(page)["rows"]] == [True, True]
    undo(page)
    assert both(page) == [("before_changeover", "paired")] * 2
    assert not_settled(page, "pair", MOVE_OUT, MOVE_IN) == "ROW_CANNOT_BE_DECIDED"


def test_the_day_on_which_the_money_left_decides(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts, day_in=10)
    for name in ("chequing", "savings"):
        set_changeover(page, accounts[name], "2026-12-08")
    settled(page, "pair", MOVE_OUT, MOVE_IN)
    undo(page)
    for name in ("chequing", "savings"):
        set_changeover(page, accounts[name], "2026-12-09")
    # Money in is after the date, so it needs an answer. As a pair, both are before it.
    assert both(page) == [("before_changeover", "proposed"), ("needs_review", "proposed")]
    assert not_settled(page, "pair", MOVE_OUT, MOVE_IN) == "ROW_CANNOT_BE_DECIDED"


def test_one_date_for_all_accounts_ends_the_question(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    set_changeover(page, accounts["chequing"], "2026-12-09")
    assert row(page, MOVE_IN)["transfer"]["reason"] == "changeover"
    before = page.get("/api/v1/session").json()["revision"]
    revisions = {
        one["id"]: one["revision"]
        for one in page.get("/api/v1/accounts").json()
        if one["changeover_date"] is None
    }

    wanted = {"changeover_date": "2026-12-09", "revisions": revisions}
    answer = page.post("/api/v1/accounts/changeover-date", json=wanted)

    assert answer.is_success
    assert both(page) == [("before_changeover", "paired")] * 2
    # One change for the session, however many accounts it was.
    assert page.get("/api/v1/session").json()["revision"] == before + 1


def test_rows_before_the_changeover_do_not_wait(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    set_changeover(page, accounts["chequing"], "2026-12-09")
    assert shown(page, MOVE_OUT) == [("before_changeover", None)]
    named = {"other_account_id": accounts["savings"]}
    assert not_settled(page, "write", MOVE_OUT, **named) == "ROW_CANNOT_BE_DECIDED"


def test_the_first_days_are_marked(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(page, accounts["savings"], (1, "SHOP", "-1.00"), (3, MOVE_IN, "200.00"))
    assert row(page, MOVE_IN)["transfer"]["may_be_exported"]


# --- Closing, deleting and filtering


def test_closing_one_file_sends_the_other_side_back(
    page: TestClient, accounts: dict[str, str]
) -> None:
    path = open_pair(page, accounts)
    decide(page, [row(page, MOVE_OUT)], "confirm")
    files = page.get(SESSION).json()["files"]
    assert [one["own_decisions"] for one in files] == [2, 2]  # each loses both
    page.delete(path, headers={"If-Match": f'"{revision(page)}"'})
    assert shown(page, MOVE_OUT) == [("needs_review", "waiting")]


def test_undoing_after_closing_brings_no_broken_pair_back(
    page: TestClient, accounts: dict[str, str]
) -> None:
    path = open_pair(page, accounts)
    decide(page, [row(page, MOVE_OUT)], "confirm")
    decide(page, [row(page, MOVE_OUT)], "leave_out")
    page.delete(path, headers={"If-Match": f'"{revision(page)}"'})
    assert shown(page, MOVE_OUT) == [("left_out", None)]
    undo(page)
    assert shown(page, MOVE_OUT) == [("needs_review", "waiting")]


def test_a_named_account_counts_as_a_decision(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    settled(page, "wait", MOVE_OUT, other_account_id=accounts["savings"])
    assert page.get(SESSION).json()["files"][0]["own_decisions"] == 1


def test_the_filter_finds_transfers(page: TestClient, accounts: dict[str, str]) -> None:
    open_pair(page, accounts)
    open_file(page, accounts["chequing"], (20, CARD, "-75.00"), (21, "SHOP", "-1.00"))
    assert [one["original_text"] for one in find(page, transfer="waiting")["rows"]] == [CARD]
    assert find(page, transfer="paired")["found"] == 2
    assert find(page)["transfers"] == [
        {"state": "paired", "rows": 2},
        {"state": "waiting", "rows": 1},
    ]


def test_cash_stays_ready_and_never_waits(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    """FIN-21. The amounts are equal, but these are no transfers between accounts."""
    assert own
    add_payee(page, "Cash", kind="cash")
    out, into = "ABM WITHDRAWAL EXAMPLE ST", "ABM DEPOSIT EXAMPLE ST"
    open_file(page, accounts["chequing"], (8, out, "-100.00"), (9, CARD, "-75.00"))
    open_file(page, accounts["savings"], (8, into, "100.00"))
    (cash,) = [
        one["id"]
        for one in page.get("/api/v1/categories").json()
        if (one["name"], one["kind"]) == ("Cash", "transfer")
    ]
    for one in (out, into):
        decide(page, [row(page, one)], "correct", category_id=cash, remember={})
    undo(page)
    undo(page)
    assert shown(page, out, into) == [("ready", None)] * 2
    assert shown(page, CARD) == [("needs_review", "waiting")]


@pytest.mark.parametrize("payee", ["Cash", "Example Bank"])
@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Own Accounts", "transfer"),
        ("Credit Card Payment", "transfer"),
        ("Cash", "transfer"),
        ("Friends", "transfer"),
        ("My fees", "expense"),
        ("My income", "income"),
    ],
)
def test_a_rebate_never_waits_whichever_category_it_has(
    page: TestClient, name: str, kind: str, payee: str
) -> None:
    """With the layout that comes with the program, and an equal amount in another account."""
    assert page.post("/api/v1/starter-categories").is_success
    if kind != "transfer":
        assert page.post("/api/v1/categories", json={"name": name, "kind": kind}).is_success
    (category,) = [
        one["id"]
        for one in page.get("/api/v1/categories").json()
        if (one["name"], one["kind"]) == (name, kind)
    ]
    header = "Date,Description,Original Description,Category,Amount,Status\n"
    row_of = {
        "one": "2026-12-08,ATM Rebate,ATM REBATE,ATM Fee,3.50,Posted\n",
        "two": "2026-12-08,Example,USAA FUNDS TRANSFER DB,Transfer,-3.50,Posted\n",
    }
    for account, content in row_of.items():
        path = f"{SESSION}/files"
        name_of_file = {"X-File-Name": f"{account}.csv"}
        state = page.post(path, content=header + content, headers=name_of_file).json()
        path = f"{path}/{state['files'][-1]['id']}"
        match = {"If-Match": f'"{state["revision"]}"'}
        body = {"account_id": add_account(page, account, "USD")}
        assert page.patch(path, json=body, headers=match).is_success
    rebate, transfer = "ATM REBATE", "USAA FUNDS TRANSFER DB"
    assert shown(page, rebate, transfer) == [("needs_review", None), ("needs_review", "waiting")]
    assert row(page, rebate)["payee"]["reason"] == "no_cash_payee"

    add_payee(page, "Cash", kind="cash")
    saved = add_payee(page, "Example Bank") if payee != "Cash" else None
    # The layout proposes Cash. Another payee gets the text, so that later rows have it too.
    remember = {"kind": "own_account", "text": text("atm rebate")} if saved else {}
    values = {"payee": {"id": saved["id"]}} if saved else {}
    decide(page, [row(page, rebate)], "correct", category_id=category, remember=remember, **values)
    assert shown(page, rebate) == [("confirmed", None)]
    undo(page)
    assert shown(page, rebate, transfer) == [("ready", None), ("needs_review", "waiting")]


def test_a_pair_is_ready_only_if_both_rows_are(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_pair(page, accounts)
    for one, name in ((MOVE_OUT, "To savings"), (MOVE_IN, "From chequing")):
        assert both(page)[0][0] != "ready"
        remember = {"kind": "own_account", "text": text(one.lower())}
        values = {"category_id": own, "payee": {"name": name}, "remember": remember}
        decide(page, [row(page, one)], "correct", **values)
        other = MOVE_IN if one == MOVE_OUT else MOVE_OUT
        named = row(page, other)["decision"]["payee"]
        assert named is None or named["name"] != name  # the payee is only for its own side
        undo(page)
    assert both(page) == [("ready", "paired")] * 2
    settled(page, "separate", MOVE_OUT, MOVE_IN)
    # Each choice would make its row ready, but not without the other side.
    assert both(page) == [("needs_review", "waiting")] * 2


def test_remembering_needs_a_payee(page: TestClient, accounts: dict[str, str], own: str) -> None:
    open_pair(page, accounts)
    values = {"category_id": own, "remember": {"kind": "own_account"}}
    assert refused(page, [row(page, MOVE_OUT)], "correct", **values) == "ROW_NOT_COMPLETE"


def test_undoing_never_brings_back_half_a_pair(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    """The payee of one side was deleted since then, so both sides go back to review."""
    open_pair(page, accounts)
    for one, name in ((MOVE_OUT, "To savings"), (MOVE_IN, "From chequing")):
        choose(
            page,
            add_payee(page, name, text(one.lower())),
            own,
            direction="money_out" if one == MOVE_OUT else "money_in",
            type="transfer_candidate",
            layout_type="transfer_candidate",
        )
    assert both(page) == [("ready", "paired")] * 2
    former = add_payee(page, "Former")
    decide(page, [row(page, MOVE_OUT)], "correct", payee={"id": former["id"]})
    decide(page, [row(page, MOVE_OUT)], "correct", payee={"name": "Only here"})
    assert delete(page, f"payees/{former['id']}", 1).is_success

    done = undo(page)
    assert (done["rows"], done["returned"]) == (2, 2)
    # The choices would make both ready, but the user has to see them.
    assert both(page) == [("needs_review", "paired")] * 2
    assert [one["returned_because"] for one in find(page)["rows"]] == ["payee_deleted"] * 2


def test_what_is_ordinary_stays_so_without_its_payee(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    open_file(page, accounts["chequing"], (8, CARD, "-75.00"))
    settled(page, "ordinary", CARD)
    former = add_payee(page, "Former")
    decide(page, [row(page, CARD)], "correct", category_id=own, payee={"id": former["id"]})
    decide(page, [row(page, CARD)], "correct", payee={"name": "Only here"})
    assert delete(page, f"payees/{former['id']}", 1).is_success
    undo(page)
    assert shown(page, CARD) == [("needs_review", "ordinary")]


def test_a_waiting_row_can_be_something_else(page: TestClient, accounts: dict[str, str]) -> None:
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"))
    food = add_category(page, "Meals")
    decide(page, [row(page, MOVE_OUT)], "correct", category_id=food, payee={"name": "Shop"})
    assert shown(page, MOVE_OUT) == [("confirmed", None)]


def test_a_payee_says_more_than_the_layout(page: TestClient, accounts: dict[str, str]) -> None:
    """Cash and people never wait, also if only the payee says so."""
    add_payee(page, "Cash", text("interac e-transfer out"), kind="cash")
    landlord = add_payee(page, "Sam", text("visa example"), kind="person")
    change(page, landlord, ask_each_time=False)
    open_pair(page, accounts)
    open_file(page, accounts["chequing"], (20, CARD, "-75.00"))
    assert shown(page, MOVE_OUT, MOVE_IN, CARD) == [
        ("needs_review", None),
        ("needs_review", "waiting"),
        ("needs_review", None),
    ]
    # Unless the user says that it is a transfer.
    settled(page, "wait", CARD, other_account_id=accounts["savings"])
    assert shown(page, CARD) == [("needs_review", "waiting")]
    assert row(page, CARD)["transfer"]["must_be_settled"]


def test_an_older_choice_does_not_hide_a_transfer(
    page: TestClient, accounts: dict[str, str], own: str
) -> None:
    """The choice is for spending, but the layout says that this row can be a transfer."""
    store = add_payee(page, "Store", text("interac e-transfer"))
    choose(page, store, add_category(page, "Meals"))
    open_pair(page, accounts)
    assert both(page) == [("needs_review", "paired")] * 2
    assert row(page, MOVE_OUT)["choice"] is None
    decide(page, [row(page, MOVE_OUT)], "confirm")
    decision = row(page, MOVE_OUT)["decision"]
    assert (decision["type"], decision["category"]["id"]) == ("transfer_candidate", own)


def test_no_answer_and_no_message_has_more_than_needed(
    page: TestClient, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts, day_in=10)
    answer = settle(page, "pair", MOVE_OUT)
    assert "200" not in json.dumps(answer.json())
    assert MOVE_OUT not in json.dumps(answer.json())
    assert date.fromisoformat(row(page, MOVE_OUT)["transfer"]["others"][0]["date"]).day == 10
