"""Learning payees, texts and choices from a budget: CE-26. All names are invented."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.payee_default_table import PayeeDefaultTable
from transaction_classification.adapters.settings_file import open_settings
from transaction_classification.application.categories import ArchivedCategoryError
from transaction_classification.application.payee_defaults import LearnedPayee
from transaction_classification.application.payees import NewAlias, NewPayee, PayeeKind
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.payees import TextMatch, shared_start

from .test_history import HISTORY
from .test_history_categories import CATEGORIES, add, choose
from .test_history_matches import BANK, BUDGET, entry
from .test_session_api import FILES, PATH, at, new_account, open_file

PROPOSALS, APPROVAL = f"{HISTORY}/proposals", f"{HISTORY}/approval"
PAYEES, DEFAULTS = "/api/v1/payees", "/api/v1/payee-defaults"
OUT, IN = "money_out", "money_in"
ANY = "Food"

# The text of the bank, the payee and category of the budget. Money comes in with a "+" before it.
type Row = tuple[str, str, str]


def learn(page: TestClient, *rows: Row, more: str = "", bank: str = "Example Bank") -> None:
    """Open a bank file and an export in which exactly these rows match, one each day."""
    account_id = new_account(page, name="One", institution=bank)
    open_rows(page, account_id, rows)
    budget = "".join(
        entry(number, f"{number:02}", payee, amount(number, text), category=category)
        for number, (text, payee, category) in enumerate(rows, 1)
    )
    headers = {"X-File-Name": "budget.csv"}
    assert page.post(HISTORY, content=BUDGET + budget + more, headers=headers).status_code == 201


def open_rows(page: TestClient, account_id: str, rows: tuple[Row, ...], first: int = 1) -> None:
    content = "".join(
        f"10/{number:02}/2026,{text.removeprefix('+')},"
        + (f",{number}.00\n" if text.startswith("+") else f"{number}.00,\n")
        for number, (text, _, _) in enumerate(rows, first)
    )
    state = open_file(page, BANK + content).json()
    path = f"{FILES}/{state['files'][-1]['id']}"
    answer = page.patch(path, json={"account_id": account_id}, headers=at(state["revision"]))
    assert answer.status_code == 200


def amount(number: int, text: str) -> str:
    return f"{'' if text.startswith('+') else '-'}{number}.00"


def use(page: TestClient, *names: str, kind: str = "expense") -> dict[str, str]:
    """Add a category for each of these names of the budget, and return their IDs."""
    answer = choose(page, *({"name": name, "action": "add", "kind": kind} for name in names))
    assert answer.status_code == 200
    return {
        one["name"]: one["choice"]["category_id"] for one in answer.json()["names"] if one["choice"]
    }


def found(page: TestClient) -> dict[str, Any]:
    answer = page.get(PROPOSALS)
    assert answer.status_code == 200
    body: dict[str, Any] = answer.json()
    return body


def by_payee(page: TestClient) -> dict[str, Any]:
    return {one["name"]: one for one in found(page)["payees"]}


def approve(
    page: TestClient,
    *payees: dict[str, Any],
    revision: int = 0,
    left_out: Sequence[dict[str, Any]] = (),
) -> httpx2.Response:
    now = revision or found(page)["revision"]
    body = {"payees": list(payees), "left_out": list(left_out)}
    return page.post(APPROVAL, json=body, headers=at(now))


def as_proposed(one: dict[str, Any], **other: object) -> dict[str, Any]:
    """Return a proposal as the page sends it if the user changes nothing."""
    new = {"kind": one["kind"], "ask_each_time": one["ask_each_time"]}
    return {
        "name": one["budget_name"],
        **({} if one["payee_id"] else new),
        "texts": [text["text"] for text in one["texts"]],
        "choices": [
            {"direction": choice["direction"], "category_id": choice["category_id"]}
            for choice in one["choices"]
            if choice["reason"] is None
        ],
        "category_ids": [some["category_id"] for some in one["categories"]],
        **other,
    }


def text(match: str, value: str, institution: str | None = "Example Bank") -> dict[str, Any]:
    return {"match": match, "text": value, "institution": institution}


# --- CE-26


def test_a_choice_for_consistent_payees_none_for_mixed_ones_and_people(page: TestClient) -> None:
    learn(
        page,
        ("GROCER", "Invented Grocer", "Food"),
        ("GROCER", "Invented Grocer", "Food"),
        ("BIG STORE", "Big Store", "Food"),
        ("BIG STORE", "Big Store", "Clothes"),
        ("INTERAC E-TRANSFER SEND ALEX", "Alex Example", "Food"),
        ("INTERAC E-TRANSFER SEND ALEX", "Alex Example", "Food"),
        ("KIOSK", "Kiosk", "Food"),
    )
    food = use(page, "Food", "Clothes")["Food"]
    before = page.get(PAYEES).json(), page.get(DEFAULTS).json()
    proposals = by_payee(page)

    def choice(name: str) -> list[tuple[Any, ...]]:
        some = proposals[name]["choices"]
        return [
            (one["direction"], one["entries"], one["type"], one["category_id"], one["reason"])
            for one in some
        ]

    assert choice("Invented Grocer") == [(OUT, 2, "expense", food, None)]
    assert choice("Big Store") == [(OUT, 2, None, None, "several_categories")]
    assert choice("Alex Example") == [(OUT, 2, None, None, "asks_each_time")]
    assert choice("Kiosk") == [(OUT, 1, None, None, "too_few")]
    kinds = {name: (one["kind"], one["ask_each_time"]) for name, one in proposals.items()}
    assert kinds.pop("Alex Example") == ("person", True)
    assert set(kinds.values()) == {("merchant", False)}
    assert proposals["Invented Grocer"]["texts"] == [
        {
            "text": text("exact", "grocer"),
            "names": ["grocer"],
            "rows": 2,
            "also_fits": [],
            "also_fits_not_shown": 0,
            "is_left_out": False,
        }
    ]
    # Nothing is saved before the user approves.
    assert (page.get(PAYEES).json(), page.get(DEFAULTS).json()) == before == ([], [])


def test_only_what_is_approved_is_saved(page: TestClient) -> None:
    learn(
        page,
        ("GROCER", "Invented Grocer", "Food"),
        ("GROCER", "Invented Grocer", "Food"),
        ("KIOSK", "Kiosk", "Food"),
        ("OTHER", "Other", "Food"),
    )
    food = use(page, "Food")["Food"]
    proposals = by_payee(page)
    answer = approve(
        page,
        as_proposed(proposals["Invented Grocer"]),
        as_proposed(proposals["Kiosk"], kind="other"),
    )

    assert answer.status_code == 200
    now = answer.json()
    assert now.pop("revision") == found(page)["revision"]
    assert now == {
        "new_payees": 2,
        "texts": 2,
        "choices": 1,
        "possible_categories": 1,  # of the kiosk, which has only one entry
        "rows_back_to_review": 0,
        "became_ready": 2,
        "back_because": [],
    }
    saved = {one["name"]: one for one in page.get(PAYEES).json()}
    assert {name: one["kind"] for name, one in saved.items()} == {
        "Invented Grocer": "merchant",
        "Kiosk": "other",
    }
    (choice,) = page.get(DEFAULTS).json()
    assert (choice["payee_id"], choice["direction"], choice["account_id"]) == (
        saved["Invented Grocer"]["id"],
        OUT,
        None,
    )
    assert (choice["type"], choice["category_id"], choice["layout_type"]) == (
        "expense",
        food,
        "expense",
    )
    # What is saved is not proposed again.
    assert list(by_payee(page)) == ["Other"]


def test_a_bank_name_with_several_payees_gets_only_a_note(page: TestClient) -> None:
    learn(
        page,
        ("MARKET", "Baker", ANY),
        ("MARKET", "Butcher", ANY),
        ("MARKET", "baker", ANY),
        ("BAKERY", "BAKER", ANY),
    )
    now = found(page)

    assert now["names_not_used"] == [
        {
            "name": "market",
            "institution": "Example Bank",
            "rows": 3,
            "reason": "several_payees",
            "payees": ["Baker", "Butcher"],
        }
    ]
    # One payee, whatever the capitals. It is still proposed for its other name.
    assert [(one["name"], one["rows"]) for one in now["payees"]] == [("Baker", 1)]


# --- The categories


def test_choices_wait_for_the_category_names(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Food"))
    (one,) = found(page)["payees"]
    assert one["choices"][0]["reason"] == "name_not_decided"
    assert found(page)["category_names_not_decided"] == 1

    choose(page, {"name": "Food", "action": "ignore"})
    (one,) = found(page)["payees"]
    assert one["choices"][0]["reason"] == "no_category"
    assert found(page)["category_names_not_decided"] == 0
    assert one["texts"]  # the payee is still learned


def test_a_vague_name_is_decided_for_each_payee(page: TestClient) -> None:
    learn(
        page,
        ("GAMES", "Games", "Miscellaneous"),
        ("BOTH", "Both", "Miscellaneous"),
        ("BOTH", "Both", "Food"),
        ("MIXED", "Mixed", "Miscellaneous"),
        ("MIXED", "Mixed", "Food"),
        ("MIXED", "Mixed", "Clothes"),
    )
    answer = choose(
        page,
        {"name": "Miscellaneous", "action": "per_payee"},
        {"name": "Food", "action": "add", "kind": "expense"},
        {"name": "Clothes", "action": "add", "kind": "expense"},
    )
    assert answer.status_code == 200
    toys = add(page, "Toys")["id"]
    proposals = by_payee(page)
    assert {name: one["choices"][0]["reason"] for name, one in proposals.items()} == {
        "Games": "decide",
        "Both": "decide",
        "Mixed": "several_categories",
    }
    kinds = {name: one["choices"][0]["suitable_kinds"] for name, one in proposals.items()}
    assert "expense" in kinds["Games"]
    assert "income" not in kinds["Games"]
    assert kinds["Mixed"] == []

    chosen = [{"direction": OUT, "category_id": toys}]
    assert approve(page, as_proposed(proposals["Games"], choices=chosen)).status_code == 200
    (saved,) = page.get(DEFAULTS).json()
    assert (saved["type"], saved["category_id"]) == ("expense", toys)
    refused = approve(page, as_proposed(proposals["Mixed"], choices=chosen))
    assert refused.json()["code"] == "WRONG_PROPOSAL"


def test_ignored_rows_do_not_make_a_payee_mixed(page: TestClient) -> None:
    rows = [("GROCER", "Grocer", one) for one in ("Food", "Unknown", "Food", "")]
    learn(page, *rows)
    answer = choose(
        page,
        {"name": "Food", "action": "add", "kind": "expense"},
        {"name": "Unknown", "action": "ignore"},
    )
    assert answer.status_code == 200
    (one,) = found(page)["payees"]
    assert (one["choices"][0]["reason"], one["choices"][0]["entries"]) == (None, 4)


def test_entries_outside_the_bank_files_count_for_the_category(page: TestClient) -> None:
    more = (
        entry(50, "20", "Grocer", "-50.00", category="Food")
        + entry(51, "21", "Mixed", "-51.00", category="Clothes")
        + entry(52, "22", "Grocer", "52.00", category="Food")
        # Neither of these teaches anything.
        + entry(53, "23", "Grocer", "-1.00", category="Clothes")
        + entry(53, "23", "Grocer", "-2.00", category="Food")
        + entry(54, "24", "Grocer", "-54.00", category="Clothes", kind="Transfer")
    )
    learn(page, ("GROCER", "Grocer", "Food"), ("MIXED", "Mixed", "Food"), more=more)
    use(page, "Food", "Clothes")
    proposals = by_payee(page)

    assert [
        (one["direction"], one["entries"], one["reason"])
        for one in (*proposals["Grocer"]["choices"], *proposals["Mixed"]["choices"])
    ] == [(OUT, 2, None), (IN, 1, "no_bank_row"), (OUT, 2, "several_categories")]


def test_an_archived_category_is_not_proposed(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Food"))
    food = use(page, "Food")["Food"]
    archived = page.patch(f"{CATEGORIES}/{food}", json={"is_active": False}, headers=at(1))
    assert archived.status_code == 200
    (one,) = found(page)["payees"]
    assert one["choices"][0]["reason"] == "archived"


# --- The type


@pytest.mark.parametrize(
    ("texts", "kind", "expected", "layout_type"),
    [
        (["SHOP", "SHOP"], "expense", "expense", "expense"),
        # The layout only assumes income. The budget says that it was spending.
        (["+SHOP", "+SHOP"], "expense", "refund", "income"),
        (["+SHOP", "+SHOP"], "income", "income", "income"),
        # The user has said that these are transfers, or that they are none.
        (["SHOP", "SHOP"], "transfer", "transfer_candidate", "expense"),
        (["INTERAC E-TRANSFER", "INTERAC E-TRANSFER"], "expense", "expense", "transfer_candidate"),
        # Most of them decide, and a fee stays a fee.
        (["NSF FEE", "SHOP", "SHOP"], "expense", "expense", "expense"),
        (["NSF FEE", "NSF FEE", "SHOP"], "expense", "fee", "fee"),
        # A bank that says "interest" is not overruled.
        (["+INTEREST", "+INTEREST"], "expense", None, None),
        (["SHOP", "SHOP"], "income", None, None),
        (["+SHOP", "+SHOP"], "neutral", None, None),
    ],
)
def test_the_type_follows_from_the_category(
    page: TestClient, texts: list[str], kind: str, expected: str | None, layout_type: str | None
) -> None:
    learn(page, *((one, "Shop", "Any") for one in texts))
    category_id = use(page, "Any", kind=kind)["Any"]
    (one,) = found(page)["payees"]
    (choice,) = one["choices"]

    assert (choice["type"], choice["reason"]) == (
        expected,
        None if expected else "does_not_suit",
    )
    assert (kind in choice["suitable_kinds"]) is (expected is not None)
    if expected is None:
        return
    done = approve(page, as_proposed(one)).json()
    (saved,) = page.get(DEFAULTS).json()
    assert (saved["type"], saved["layout_type"]) == (expected, layout_type)
    assert saved["category_id"] == category_id
    # Rows that the layout calls something else stay in review. An assumed type says nothing.
    # Transfers wait for their other side, also with an "always" choice.
    assert done["became_ready"] == {"fee": 3, "transfer_candidate": 0}.get(expected, 2)
    waiting = page.post("/api/v1/session/rows", json={"transfer": "waiting"}).json()["found"]
    assert waiting == (2 if kind == "transfer" else 0)


def test_the_user_can_choose_another_category(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Food"))
    use(page, "Food")
    other, wages = add(page, "Other")["id"], add(page, "Wages", kind="income")["id"]
    (one,) = found(page)["payees"]
    for category_id, code in ((wages, "CATEGORY_DOES_NOT_SUIT"), ("x", "UNKNOWN_CATEGORY")):
        wish = as_proposed(one, choices=[{"direction": OUT, "category_id": category_id}])
        assert approve(page, wish).json()["code"] == code
    assert "income" not in one["choices"][0]["suitable_kinds"]
    assert page.get(PAYEES).json() == []

    wish = as_proposed(one, choices=[{"direction": OUT, "category_id": other}])
    assert approve(page, wish).status_code == 200
    assert page.get(DEFAULTS).json()[0]["category_id"] == other


# --- The texts


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["example store 12", "example store 345"], "example store"),
        (["example store 12", "example store 123"], "example store"),
        (["example store #12", "example store #34"], "example store"),
        (["invented hardwa", "invented hardware"], "invented"),
        (["the bistro", "the body shop"], None),
        (["example", "example shop"], "example"),
        (["example", "example"], "example"),
        (["store12", "store34"], "store"),
        (["abcd 1", "abcd 2"], None),
        (["abcde 1", "abcde 2"], "abcde"),
        (["one store", "two store"], None),
        # A mark belongs to the letter before it, so this would cut a word.
        (["example x\u0331", "example xy"], "example"),
        (["example x", "example x\u0331"], "example"),
    ],
)
def test_the_start_that_names_share(names: list[str], expected: str | None) -> None:
    assert shared_start(names) == expected
    assert shared_start(names[::-1]) == expected


def test_several_names_get_one_start_if_nobody_else_has_it(page: TestClient) -> None:
    rows = (("EXAMPLE STORE 1", "Example Store", ANY), ("EXAMPLE STORE 22", "Example Store", ANY))
    learn(page, *rows)
    account_id = page.get("/api/v1/accounts").json()[0]["id"]
    open_rows(page, account_id, (("EXAMPLE STORE 333", "", ""), ("EXAMPLES", "", "")), first=11)
    (one,) = found(page)["payees"]

    assert one["texts"] == [
        {
            "text": text("prefix", "example store"),
            "names": ["example store 1", "example store 22"],
            "rows": 2,
            # Not matched with the budget, so the user sees it before approving.
            "also_fits": ["example store 333"],
            "also_fits_not_shown": 0,
            "is_left_out": False,
        }
    ]
    assert approve(page, as_proposed(one)).status_code == 200
    assert page.get("/api/v1/session/names-without-payee").json()["names"][0]["name"] == "examples"


@pytest.mark.parametrize(
    "other", ["budget", "several", "saved", "not in the budget", "switched off"]
)
def test_a_start_never_takes_a_name_from_somebody_else(page: TestClient, other: str) -> None:
    rows: list[Row] = [("EXAMPLE STORE 1", "Store", ANY), ("EXAMPLE STORE 22", "Store", ANY)]
    if other not in ("budget", "several"):
        is_off = other == "switched off"
        alias = text("prefix", "example store") if is_off else text("exact", "example store cafe")
        body = {"name": "Cafe", "kind": "merchant", "aliases": [alias]}
        payee_id = page.post(PAYEES, json=body).json()["id"]
        path = f"{PAYEES}/{payee_id}"
        change = page.patch(path, json={"is_active": not is_off}, headers=at(1))
        assert change.status_code == 200
    if other == "saved":
        rows.append(("EXAMPLE STORE CAFE", "Cafe", ANY))
    if other in ("budget", "several"):
        rows.append(("EXAMPLE STORE CAFE", "Cafe", ANY))
    if other == "several":
        rows.append(("EXAMPLE STORE CAFE", "Another Cafe", ANY))
    learn(page, *rows)
    if other == "not in the budget":
        account_id = page.get("/api/v1/accounts").json()[0]["id"]
        open_rows(page, account_id, (("EXAMPLE STORE CAFE", "", ""),), first=11)
    one = by_payee(page)["Store"]

    assert [some["text"] for some in one["texts"]] == [
        text("exact", "example store 1"),
        text("exact", "example store 22"),
    ]
    assert approve(page, as_proposed(one)).status_code == 200


def test_without_a_bank_name_no_start_is_proposed(page: TestClient) -> None:
    learn(page, ("EXAMPLE STORE 1", "Store", ANY), ("EXAMPLE STORE 22", "Store", ANY), bank="")
    (one,) = found(page)["payees"]
    assert [some["text"] for some in one["texts"]] == [
        text("exact", "example store 1", None),
        text("exact", "example store 22", None),
    ]


def test_each_bank_gets_its_own_start(page: TestClient) -> None:
    more = "".join(entry(day, f"{day}", "Store", f"-{day}.00", account="Two") for day in (11, 12))
    rows = (("EXAMPLE STORE 1", "Store", ANY), ("EXAMPLE STORE 22", "Store", ANY))
    learn(page, *rows, more=more)
    other = new_account(page, name="Two", reference_key="example-two", institution="Other Bank")
    open_rows(page, other, (("EXAMPLE SHOP 1", "", ""), ("EXAMPLE SHOP 22", "", "")), first=11)

    (one,) = found(page)["payees"]
    assert [some["text"] for some in one["texts"]] == [
        text("prefix", "example store"),
        text("prefix", "example shop", "Other Bank"),
    ]
    assert approve(page, as_proposed(one)).status_code == 200


def test_people_never_share_a_start(page: TestClient) -> None:
    start = "INTERAC E-TRANSFER SEND"
    learn(page, (f"{start} EXAMPLE ALEX", "Alex", ANY), (f"{start} EXAMPLE ALEXANDER", "Alex", ANY))
    (one,) = found(page)["payees"]
    assert {some["text"]["match"] for some in one["texts"]} == {"exact"}
    assert len(one["texts"]) == 2


@pytest.mark.parametrize(("bank", "institution"), [("Example Bank", "Example Bank"), ("", None)])
def test_a_text_is_for_the_bank_of_the_account(
    page: TestClient, bank: str, institution: str | None
) -> None:
    learn(page, ("GROCER", "Grocer", ANY), bank=bank)
    (one,) = found(page)["payees"]
    assert one["is_recognized"] is False
    assert one["texts"][0]["text"] == text("exact", "grocer", institution)
    assert approve(page, as_proposed(one)).status_code == 200


# --- What is saved already


def test_a_saved_payee_gets_what_is_missing(page: TestClient) -> None:
    body = {"name": "GROCER", "kind": "merchant", "aliases": [text("exact", "grocer")]}
    saved = page.post(PAYEES, json=body).json()
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER 2", "Grocer", "Food"))
    use(page, "Food")
    (one,) = found(page)["payees"]
    assert (one["name"], one["payee_id"], one["is_recognized"]) == ("GROCER", saved["id"], True)
    assert [some["text"] for some in one["texts"]] == [text("exact", "grocer 2")]

    wrong = approve(page, as_proposed(one, kind="other"))
    assert wrong.json()["code"] == "WRONG_PROPOSAL"
    # The choice alone is fine, because a text finds the payee already.
    assert approve(page, as_proposed(one, texts=[])).json()["choices"] == 1
    (one,) = found(page)["payees"]
    assert one["choices"][0]["reason"] == "exists"
    assert approve(page, as_proposed(one)).json()["texts"] == 1
    assert found(page)["payees"] == []
    assert len(page.get(PAYEES).json()) == 1


def test_a_choice_for_one_account_leaves_room_for_a_general_one(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Food"))
    food = use(page, "Food")["Food"]
    body = {"name": "Grocer", "kind": "merchant", "aliases": [text("exact", "grocer")]}
    choice = {
        "payee_id": page.post(PAYEES, json=body).json()["id"],
        "direction": OUT,
        "account_id": page.get("/api/v1/accounts").json()[0]["id"],
        "type": "expense",
        "category_id": food,
        "layout_type": "expense",
    }
    assert page.post(DEFAULTS, json=choice, headers=at(1)).status_code == 201

    (one,) = found(page)["payees"]
    assert one["choices"][0]["reason"] is None
    assert approve(page, as_proposed(one)).status_code == 200
    assert len(page.get(DEFAULTS).json()) == 2


def test_a_payee_that_changed_in_between_is_refused(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    saved = settings.add_payee(NewPayee("Grocer", PayeeKind.MERCHANT))
    new = LearnedPayee(None, saved.id, saved.revision, (NewAlias(TextMatch.EXACT, "grocer"),))
    settings.save_learned([new])
    assert settings.payees()[0].revision == saved.revision + 1
    with pytest.raises(OldRevisionError):
        settings.save_learned([replace(new, texts=())])


def test_a_saved_choice_is_never_replaced(page: TestClient) -> None:
    body = {"name": "Grocer", "kind": "merchant", "aliases": [text("exact", "grocer")]}
    saved = page.post(PAYEES, json=body).json()
    other = add(page, "Other")["id"]
    choice = {
        "payee_id": saved["id"],
        "direction": OUT,
        "account_id": None,
        "type": "expense",
        "category_id": other,
        "layout_type": "expense",
    }
    assert page.post(DEFAULTS, json=choice, headers=at(1)).status_code == 201
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Food"))
    food = use(page, "Food")["Food"]

    assert found(page)["payees"] == []
    wish = {"name": "Grocer", "choices": [{"direction": OUT, "category_id": food}]}
    assert approve(page, wish).json()["code"] == "WRONG_PROPOSAL"
    assert page.get(DEFAULTS).json()[0]["category_id"] == other


@pytest.mark.parametrize(
    ("name", "alias", "is_active", "reason"),
    [
        ("Somebody else", "grocer", True, "other_payee"),
        ("Somebody else", "grocer", False, "switched_off"),
        ("Grocer", "another text", False, "switched_off"),
    ],
)
def test_a_name_that_the_settings_know_otherwise_gets_only_a_note(
    page: TestClient, name: str, alias: str, is_active: bool, reason: str
) -> None:
    body = {"name": name, "kind": "merchant", "aliases": [text("exact", alias)]}
    saved = page.post(PAYEES, json=body).json()
    change = page.patch(f"{PAYEES}/{saved['id']}", json={"is_active": is_active}, headers=at(1))
    assert change.status_code == 200
    learn(page, ("GROCER", "Grocer", ANY))
    now = found(page)
    assert now["payees"] == []
    assert [(one["name"], one["reason"]) for one in now["names_not_used"]] == [("grocer", reason)]


@pytest.mark.parametrize(("length", "is_used"), [(80, True), (81, False)])
def test_a_name_that_is_too_long_gets_only_a_note(
    page: TestClient, length: int, is_used: bool
) -> None:
    learn(page, ("GROCER", "x" * length, ANY))
    now = found(page)
    assert len(now["payees"]) == is_used
    assert [one["reason"] for one in now["names_not_used"]] == ["wrong_name"] * (not is_used)
    if is_used:
        assert approve(page, as_proposed(now["payees"][0])).status_code == 200


def test_cash_needs_no_text(page: TestClient) -> None:
    learn(page, ("ABM WITHDRAWAL", "Wallet", "Cash"), ("ABM WITHDRAWAL", "Wallet", "Cash"))
    use(page, "Cash", kind="neutral")
    now = found(page)
    assert (now["payees"], now["names_not_used"], now["cash_rows"]) == ([], [], 2)
    assert now["cash_payee_missing"] is True

    # Its name does not matter. One that is switched off does not count.
    cash = page.post(PAYEES, json={"name": "Money", "kind": "cash"}).json()
    assert found(page)["cash_payee_missing"] is False
    page.patch(f"{PAYEES}/{cash['id']}", json={"is_active": False}, headers=at(1))
    assert found(page)["cash_payee_missing"] is True


def test_without_cash_rows_no_cash_payee_is_missing(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", ANY))
    assert (found(page)["cash_rows"], found(page)["cash_payee_missing"]) == (0, False)


# --- Another name for a new payee


def test_a_new_payee_can_get_another_name_and_leaves_the_list(page: TestClient) -> None:
    learn(page, ("GROCER", "GROCER  INC", "Food"), ("GROCER", "GROCER INC", "Food"))
    use(page, "Food")
    (one,) = found(page)["payees"]
    done = approve(page, as_proposed(one, new_name=" Grocer "))
    assert done.json()["new_payees"] == 1
    (saved,) = page.get(PAYEES).json()
    assert saved["name"] == "Grocer"
    now = found(page)
    # Not as a name that belongs to another payee either.
    assert (now["payees"], now["names_not_used"]) == ([], [])
    assert now["renamed"] == [{"budget_name": "GROCER INC", "name": "Grocer"}]

    # The payee counts, not its name.
    change = {"name": "Corner Grocer"}
    answer = page.patch(f"{PAYEES}/{saved['id']}", json=change, headers=at(saved["revision"]))
    assert answer.status_code == 200
    now = found(page)
    assert (now["payees"], now["names_not_used"]) == ([], [])
    assert now["renamed"] == [{"budget_name": "GROCER INC", "name": "Corner Grocer"}]

    # With the name of the budget again, there is nothing to rename.
    change = {"name": "GROCER INC"}
    revision = answer.json()["revision"]
    answer = page.patch(f"{PAYEES}/{saved['id']}", json=change, headers=at(revision))
    assert found(page)["renamed"] == []
    change, revision = {"name": "Corner Grocer"}, answer.json()["revision"]
    page.patch(f"{PAYEES}/{saved['id']}", json=change, headers=at(revision))

    # Closing the export forgets it.
    revision = page.get(PATH).json()["revision"]
    assert page.delete(HISTORY, headers=at(revision)).status_code == 200
    budget = BUDGET + entry(1, "01", "GROCER INC", "-1.00")
    page.post(HISTORY, content=budget, headers={"X-File-Name": "budget.csv"})
    now = found(page)
    assert now["renamed"] == []
    assert [one["reason"] for one in now["names_not_used"]] == ["other_payee"]


def test_what_was_left_out_is_still_proposed_for_a_renamed_payee(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Clothes"))
    use(page, "Food", "Clothes")
    (one,) = found(page)["payees"]
    assert approve(page, as_proposed(one, new_name="Nice", category_ids=[])).status_code == 200
    (one,) = found(page)["payees"]
    assert (one["budget_name"], one["name"], one["texts"]) == ("Grocer", "Nice", [])
    # It is saved now, so its name is changed on the page for payees.
    refused = approve(page, as_proposed(one, new_name="Nicer"))
    assert refused.json()["code"] == "WRONG_PROPOSAL"
    assert approve(page, as_proposed(one)).json()["possible_categories"] == 2
    assert found(page)["payees"] == []


def test_a_deleted_payee_is_proposed_again(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", ANY))
    (one,) = found(page)["payees"]
    approve(page, as_proposed(one, new_name="Nice"))
    (saved,) = page.get(PAYEES).json()
    assert page.delete(f"{PAYEES}/{saved['id']}", headers=at(1)).status_code == 204
    now = found(page)
    assert now["renamed"] == []
    assert [one["name"] for one in now["payees"]] == ["Grocer"]
    assert now["payees"][0]["payee_id"] is None


def test_a_name_that_another_payee_has_is_refused(page: TestClient) -> None:
    page.post(PAYEES, json={"name": "Saved", "kind": "merchant"})
    rows = [(name.upper(), name, ANY) for name in ("Baker", "Butcher", "Kiosk", "Shop")]
    # This one has no bank row, so it is not in the list.
    more = entry(40, "28", "Only here", "-77.00")
    learn(page, *rows, more=more)
    now = by_payee(page)
    new = {"Baker": "SAVED", "Butcher": "only  here", "Kiosk": "shop", "Shop": "SHOP"}
    refused = approve(page, *(as_proposed(now[name], new_name=new[name]) for name in new))
    assert (refused.status_code, refused.json()["code"]) == (409, "PAYEE_NAME_TAKEN")
    # All of them together. Another spelling of its own name is fine.
    assert refused.json()["errors"] == [
        {"field": f"body.payees.{place}.new_name", "code": "name_taken"} for place in range(3)
    ]
    assert "Only here" not in refused.text

    twice = approve(page, *(as_proposed(now[name], new_name="Both") for name in ("Baker", "Shop")))
    assert len(twice.json()["errors"]) == 2
    assert len(page.get(PAYEES).json()) == 1
    assert approve(page, as_proposed(now["Shop"], new_name="SHOP")).status_code == 200
    for wrong in ("", " ", "x" * 81, "two\nlines"):
        answer = approve(page, as_proposed(now["Baker"], new_name=wrong))
        assert answer.json()["code"] == "INVALID_INPUT"


# --- What is ticked at first


def test_the_program_says_what_is_ticked_at_first(page: TestClient) -> None:
    learn(
        page,
        ("GROCER", "Grocer", "Food"),
        ("GROCER", "Grocer", "Clothes"),
        ("EXAMPLE STORE 1", "Store", "Food"),
        ("EXAMPLE STORE 22", "Store", "Food"),
        ("LATER", "Later", "Food"),
    )
    ids = use(page, "Food", "Clothes")
    account = page.get("/api/v1/accounts").json()[0]["id"]
    open_rows(page, account, (("EXAMPLE STORE 333", "", ""),), first=20)

    def ticked() -> dict[str, bool]:
        return {name: one["is_ticked_at_first"] for name, one in by_payee(page).items()}

    # The start of the store fits one more name.
    assert ticked() == {"Grocer": True, "Store": False, "Later": True}
    grocer = by_payee(page)["Grocer"]
    texts = [one["text"] for one in grocer["texts"]]
    left_out: list[dict[str, Any]] = [
        {"name": "Later", "is_left_out": True},
        {"name": "Grocer", "texts": texts},
    ]
    approve(page, left_out=left_out)
    # Without its text, a new payee has nothing to save.
    assert ticked() == {"Grocer": False, "Store": False, "Later": False}

    # A saved one can get more categories, unless all of them were left out.
    clothes = [{"name": "Grocer", "category_ids": [ids["Clothes"]]}]
    approve(page, as_proposed(grocer, category_ids=[ids["Food"]]), left_out=clothes)
    assert ticked()["Grocer"] is False
    approve(page, left_out=[{"name": "Grocer"}])
    assert ticked()["Grocer"] is True


# --- What was left out


def test_what_was_left_out_is_remembered_until_the_export_is_closed(page: TestClient) -> None:
    learn(
        page,
        ("GROCER", "Grocer", "Food"),
        ("GROCER", "Grocer", "Clothes"),
        ("KIOSK", "Kiosk", "Food"),
        ("KIOSK", "Kiosk", "Food"),
    )
    ids = use(page, "Food", "Clothes")
    now = by_payee(page)
    assert not any(one["is_left_out"] for one in now.values())
    grocer = as_proposed(now["Grocer"], category_ids=[ids["Food"]])
    left_out: list[dict[str, Any]] = [
        {"name": "Grocer", "category_ids": [ids["Clothes"]]},
        {
            "name": "Kiosk",
            "is_left_out": True,
            "directions": [OUT],
            "texts": [now["Kiosk"]["texts"][0]["text"]],
        },
    ]
    before = found(page)["revision"]
    done = approve(page, grocer, left_out=left_out)
    assert done.status_code == 200
    now = by_payee(page)
    assert [(one["category_id"], one["is_left_out"]) for one in now["Grocer"]["categories"]] == [
        (ids["Clothes"], True)
    ]
    assert now["Grocer"]["is_left_out"] is False
    kiosk = now["Kiosk"]
    assert (kiosk["is_left_out"], kiosk["choices"][0]["is_left_out"]) == (True, True)
    assert kiosk["texts"][0]["is_left_out"] is True

    # Another tab with the state before must not overwrite it.
    assert approve(page, left_out=left_out, revision=before).status_code == 412
    # For payees that are not named, it stays. Only remembering is possible too.
    assert approve(page, as_proposed(kiosk)).status_code == 200
    assert by_payee(page)["Grocer"]["categories"][0]["is_left_out"] is True
    before = found(page)["revision"]
    done = approve(page, left_out=[{"name": "Grocer"}])
    assert done.json()["revision"] == before + 1
    assert by_payee(page)["Grocer"]["categories"][0]["is_left_out"] is False

    gone = {"name": "Grocer", "is_left_out": True}
    approve(page, left_out=[gone])
    revision = page.get(PATH).json()["revision"]
    page.delete(HISTORY, headers=at(revision))
    budget = BUDGET + "".join(entry(day, f"0{day}", "Grocer", f"-{day}.00") for day in (1, 2))
    page.post(HISTORY, content=budget, headers={"X-File-Name": "budget.csv"})
    again = {"name": "Food", "action": "use", "category_id": ids["Food"]}
    assert choose(page, again).status_code == 200
    assert by_payee(page)["Grocer"]["is_left_out"] is False


def test_each_payee_is_remembered_for_itself_and_can_come_back(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", ANY), ("KIOSK", "Kiosk", ANY))
    texts = [by_payee(page)["Grocer"]["texts"][0]["text"]]
    approve(page, left_out=[{"name": "Grocer", "texts": texts}])
    approve(page, left_out=[{"name": "Kiosk", "is_left_out": True}])
    now = by_payee(page)
    assert now["Kiosk"]["is_left_out"] is True
    assert now["Grocer"]["texts"][0]["is_left_out"] is True

    approve(page, left_out=[{"name": "Grocer"}])
    now = by_payee(page)
    assert now["Grocer"]["texts"][0]["is_left_out"] is False
    assert now["Kiosk"]["is_left_out"] is True


def test_a_text_that_was_left_out_does_not_come_back_as_a_start(page: TestClient) -> None:
    more = (("COFFEEHOUSE SOUTH", "Coffee", ANY), ("COFFEEHOUSE EAST", "Coffee", ANY))
    budget = "".join(entry(day, f"{day}", "Coffee", f"-{day}.00") for day in (20, 21))
    learn(page, ("COFFEEHOUSE NORTH", "Coffee", ANY), more=budget)
    (one,) = found(page)["payees"]
    texts = [one["texts"][0]["text"]]
    assert approve(page, left_out=[{"name": "Coffee", "texts": texts}]).status_code == 200

    # With another bank file, a start for all three names is proposed instead.
    open_rows(page, page.get("/api/v1/accounts").json()[0]["id"], more, first=20)
    (one,) = found(page)["payees"]
    (proposed,) = one["texts"]
    assert proposed["text"] == text("prefix", "coffeehouse")
    assert proposed["is_left_out"] is True


def test_what_is_not_proposed_now_stays_left_out(page: TestClient) -> None:
    more = (("KIOSK SOUTH", "Kiosk", "Food"), ("KIOSK SOUTH", "Kiosk", "Food"))
    budget = "".join(entry(day, f"{day}", "Kiosk", f"-{day}.00") for day in (20, 21))
    learn(page, ("OTHER", "Kiosk", "Food"), more=budget)
    use(page, "Food")
    account = page.get("/api/v1/accounts").json()[0]["id"]
    open_rows(page, account, more, first=20)
    state = page.get(PATH).json()
    (one,) = found(page)["payees"]
    texts = [some["text"] for some in one["texts"] if "south" in some["text"]["text"]]
    assert len(texts) == 1
    approve(page, left_out=[{"name": "Kiosk", "texts": texts}])

    path = f"{FILES}/{state['files'][-1]['id']}"
    assert page.delete(path, headers=at(page.get(PATH).json()["revision"])).status_code == 200
    (one,) = found(page)["payees"]
    assert len(one["texts"]) == 1
    # The page can only say something about what it shows.
    assert approve(page, left_out=[{"name": "Kiosk", "directions": [OUT]}]).status_code == 200

    open_rows(page, account, more, first=20)
    (one,) = found(page)["payees"]
    assert {some["text"]["text"]: some["is_left_out"] for some in one["texts"]} == {
        "other": False,
        "kiosk south": True,
    }
    assert [some["is_left_out"] for some in one["choices"]] == [True]


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": "Nobody"},
        {"name": "Grocer", "texts": [text("exact", "other")]},
        {"name": "Grocer", "directions": [IN]},
        {"name": "Grocer", "category_ids": ["x"]},
    ],
)
def test_only_what_was_proposed_can_be_left_out(page: TestClient, wrong: dict[str, Any]) -> None:
    learn(page, ("GROCER", "Grocer", ANY))
    (one,) = found(page)["payees"]
    refused = approve(page, as_proposed(one), left_out=[wrong])
    assert refused.json()["code"] == "WRONG_PROPOSAL"
    twice = [{"name": "Grocer"}, {"name": "GROCER"}]
    assert approve(page, left_out=twice).json()["code"] == "WRONG_PROPOSAL"
    assert page.get(PAYEES).json() == []


def test_a_category_that_is_merged_stays_left_out(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", "Food"), ("GROCER", "Grocer", "Clothes"))
    ids = use(page, "Food", "Clothes")
    other = add(page, "Other")["id"]
    approve(page, left_out=[{"name": "Grocer", "category_ids": [ids["Food"]]}])
    path = f"/api/v1/categories/{ids['Food']}/merge"
    assert page.post(path, json={"into_id": other}, headers=at(1)).status_code == 200
    (one,) = found(page)["payees"]
    assert {some["category_id"]: some["is_left_out"] for some in one["categories"]} == {
        other: True,
        ids["Clothes"]: False,
    }


# --- Possible categories


def test_a_mixed_payee_gets_its_categories_as_possible_ones(page: TestClient) -> None:
    names = ("Food", "Clothes", "Clothes", "Unknown", "Later", "Vague", "Old", "Old", "Old")
    toys = [entry(day, f"{day}", "Big Store", "-50.00", category="Toys") for day in (20, 21, 22)]
    more = "".join(toys) + entry(51, "21", "Big Store", "51.00", category="Only money in")
    learn(page, *(("BIG STORE", "Big Store", one) for one in names), more=more)
    added = ("Food", "Clothes", "Toys", "Old", "Only money in")
    answer = choose(
        page,
        *({"name": one, "action": "add", "kind": "expense"} for one in added),
        {"name": "Unknown", "action": "ignore"},
        {"name": "Vague", "action": "per_payee"},
    )
    ids = {
        one["name"]: one["choice"]["category_id"] for one in answer.json()["names"] if one["choice"]
    }
    archived = page.patch(f"{CATEGORIES}/{ids['Old']}", json={"is_active": False}, headers=at(1))
    assert archived.status_code == 200
    (one,) = found(page)["payees"]

    assert one["categories"] == [
        {"category_id": ids["Toys"], "entries": 3, "is_left_out": False},
        {"category_id": ids["Clothes"], "entries": 2, "is_left_out": False},
        {"category_id": ids["Food"], "entries": 1, "is_left_out": False},
    ]
    # The user leaves out one of them.
    kept = [ids["Clothes"], ids["Toys"]]
    done = approve(page, as_proposed(one, category_ids=kept)).json()
    assert (done["possible_categories"], done["choices"], done["became_ready"]) == (2, 0, 0)
    (saved,) = page.get(PAYEES).json()
    assert saved["category_ids"] == kept
    assert page.get(DEFAULTS).json() == []

    # The other one can still be added, and nothing is lost.
    (one,) = found(page)["payees"]
    assert [some["category_id"] for some in one["categories"]] == [ids["Food"]]
    assert approve(page, as_proposed(one, category_ids=[ids["Food"]])).status_code == 200
    (saved,) = page.get(PAYEES).json()
    assert set(saved["category_ids"]) == {*kept, ids["Food"]}
    assert found(page)["payees"] == []


def test_a_payee_with_one_category_in_each_direction_is_not_mixed(page: TestClient) -> None:
    learn(page, *[("SHOP", "Shop", "Food"), ("+SHOP", "Shop", "Clothes")] * 2)
    use(page, "Food", "Clothes")
    (one,) = found(page)["payees"]
    assert [some["reason"] for some in one["choices"]] == [None, None]
    assert one["categories"] == []


def test_a_store_with_one_entry_gets_its_category_as_a_possible_one(page: TestClient) -> None:
    learn(page, ("KIOSK", "Kiosk", "Food"))
    food = use(page, "Food")["Food"]
    (one,) = found(page)["payees"]
    assert [some["reason"] for some in one["choices"]] == ["too_few"]
    assert one["categories"] == [{"category_id": food, "entries": 1, "is_left_out": False}]
    done = approve(page, as_proposed(one)).json()
    assert (done["possible_categories"], done["choices"], done["became_ready"]) == (1, 0, 0)
    assert page.get(DEFAULTS).json() == []
    assert found(page)["payees"] == []

    # The next row is only filled in, and the user confirms it.
    account_id = page.get("/api/v1/accounts").json()[0]["id"]
    open_rows(page, account_id, (("KIOSK", "", ""),), first=11)
    rows = page.post(f"{PATH}/rows", json={}).json()["rows"]
    assert len(rows) == 2
    for row in rows:
        assert (row["state"], row["category"]["reason"]) == ("needs_review", "one_possible")
        assert [some["id"] for some in row["category"]["candidates"]] == [food]


def test_the_category_of_a_single_entry_can_be_left_out(page: TestClient) -> None:
    learn(page, ("KIOSK", "Kiosk", "Food"))
    use(page, "Food")
    (one,) = found(page)["payees"]
    assert approve(page, as_proposed(one, category_ids=[])).status_code == 200
    assert page.get(PAYEES).json()[0]["category_ids"] == []


@pytest.mark.parametrize("why", ["ignored", "archived", "not decided", "vague", "no bank row"])
def test_a_single_entry_teaches_no_category_if_something_else_is_missing(
    page: TestClient, why: str
) -> None:
    rows: list[Row] = [("KIOSK", "Kiosk", "Food")]
    if why in ("not decided", "vague"):
        rows.append(("KIOSK", "Kiosk", "Other"))
    more = entry(50, "20", "Kiosk", "50.00", category="Clothes") if why == "no bank row" else ""
    learn(page, *rows, more=more)
    add_food = {"name": "Food", "action": "add", "kind": "expense"}
    choices = {
        "ignored": [{"name": "Food", "action": "ignore"}],
        "vague": [add_food, {"name": "Other", "action": "per_payee"}],
        "no bank row": [
            {"name": "Food", "action": "ignore"},
            {"name": "Clothes", "action": "add", "kind": "expense"},
        ],
    }
    answer = choose(page, *choices.get(why, [add_food]))
    assert answer.status_code == 200
    if why == "archived":
        (name,) = answer.json()["names"]
        path = f"{CATEGORIES}/{name['choice']['category_id']}"
        assert page.patch(path, json={"is_active": False}, headers=at(1)).status_code == 200
    (one,) = found(page)["payees"]
    assert one["categories"] == []


@pytest.mark.parametrize(
    ("bank_text", "saved"),
    [
        ("INTERAC E-TRANSFER SEND ALEX", None),
        ("ALEX", {"kind": "person", "ask_each_time": True}),
        ("ALEX", {"kind": "person", "ask_each_time": False}),
        ("ALEX", {"kind": "payment_service", "ask_each_time": True}),
    ],
)
def test_people_get_no_possible_categories(
    page: TestClient, bank_text: str, saved: dict[str, Any] | None
) -> None:
    if saved:
        assert page.post(PAYEES, json={"name": "Alex", **saved}).status_code == 201
    # Several categories for money out, and a single entry for money in.
    learn(
        page,
        (bank_text, "Alex", "Food"),
        (bank_text, "Alex", "Clothes"),
        (f"+{bank_text}", "Alex", "Food"),
    )
    ids = use(page, "Food", "Clothes")
    (one,) = found(page)["payees"]
    assert one["categories"] == []
    refused = approve(page, as_proposed(one, category_ids=[ids["Food"]]))
    assert refused.json()["code"] == "WRONG_PROPOSAL"


def test_possible_categories_that_were_not_proposed_are_refused(page: TestClient) -> None:
    learn(page, ("SHOP", "Shop", "Food"), ("SHOP", "Shop", "Clothes"))
    ids = use(page, "Food", "Clothes")
    other, food = add(page, "Other")["id"], ids["Food"]
    (one,) = found(page)["payees"]
    for wrong in (
        {"category_ids": [other]},
        {"category_ids": [food, food]},
        {"category_ids": [food], "kind": "person", "ask_each_time": False},
        {"category_ids": [food], "ask_each_time": True},
        {"category_ids": [food], "texts": []},
    ):
        assert approve(page, as_proposed(one, **wrong)).json()["code"] == "WRONG_PROPOSAL"
    assert page.get(PAYEES).json() == []


def test_a_direction_with_a_choice_needs_no_possible_categories(page: TestClient) -> None:
    learn(page, ("SHOP", "Shop", "Food"), ("SHOP", "Shop", "Clothes"))
    food = use(page, "Food", "Clothes")["Food"]
    body = {"name": "Shop", "kind": "merchant", "aliases": [text("exact", "shop")]}
    choice = {
        "payee_id": page.post(PAYEES, json=body).json()["id"],
        "direction": OUT,
        "account_id": None,
        "type": "expense",
        "category_id": food,
        "layout_type": "expense",
    }
    assert page.post(DEFAULTS, json=choice, headers=at(1)).status_code == 201
    assert found(page)["payees"] == []


def test_a_saved_payee_without_a_text_gets_no_possible_categories_alone(page: TestClient) -> None:
    page.post(PAYEES, json={"name": "Shop", "kind": "merchant"})
    learn(page, ("SHOP", "Shop", "Food"), ("SHOP", "Shop", "Clothes"))
    food = use(page, "Food", "Clothes")["Food"]
    (one,) = found(page)["payees"]
    refused = approve(page, as_proposed(one, texts=[], category_ids=[food]))
    assert refused.json()["code"] == "WRONG_PROPOSAL"
    assert approve(page, as_proposed(one, category_ids=[food])).status_code == 200


# --- Approving


def test_everything_is_saved_or_nothing(page: TestClient) -> None:
    learn(
        page, ("GROCER", "Grocer", "Food"), ("KIOSK", "Kiosk", "Food"), ("KIOSK", "Kiosk", "Food")
    )
    use(page, "Food")
    proposals = by_payee(page)
    good, other = as_proposed(proposals["Grocer"]), as_proposed(proposals["Kiosk"])
    before = found(page)

    for wrong, code in (
        ({**other, "name": "Not there"}, "WRONG_PROPOSAL"),
        ({**good, "name": "GROCER"}, "WRONG_PROPOSAL"),
        ({**other, "kind": None}, "WRONG_PROPOSAL"),
        ({**other, "texts": []}, "WRONG_PROPOSAL"),
        ({**other, "texts": good["texts"]}, "WRONG_PROPOSAL"),
        ({**other, "texts": other["texts"] * 2}, "WRONG_PROPOSAL"),
        ({**other, "choices": other["choices"] * 2}, "WRONG_PROPOSAL"),
        ({**other, "choices": [{**other["choices"][0], "direction": IN}]}, "WRONG_PROPOSAL"),
        # Somebody who is asked about each time gets no choice.
        ({**other, "ask_each_time": True}, "WRONG_PROPOSAL"),
        ({**other, "kind": "person", "ask_each_time": None}, "WRONG_PROPOSAL"),
        ({**other, "rows": 1}, "INVALID_INPUT"),
    ):
        answer = approve(page, good, wrong)
        assert (answer.status_code, answer.json()["code"]) == (422, code)
    assert page.post(APPROVAL, json={"payees": []}, headers=at(1)).status_code == 422
    assert found(page) == before
    assert page.get(PAYEES).json() == []


def test_an_error_in_the_middle_of_saving_takes_everything_back(
    page: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learn(
        page, ("GROCER", "Grocer", "Food"), ("KIOSK", "Kiosk", "Food"), ("KIOSK", "Kiosk", "Food")
    )
    use(page, "Food")
    wishes = [as_proposed(one) for one in by_payee(page).values()]

    def fail(*_: object) -> None:
        raise ArchivedCategoryError

    with monkeypatch.context() as broken:
        broken.setattr(PayeeDefaultTable, "save", fail)
        assert approve(page, *wishes[::-1]).json()["code"] == "ARCHIVED_CATEGORY"
    assert page.get(PAYEES).json() == []
    assert approve(page, *wishes).status_code == 200


def test_an_approval_based_on_an_old_state_is_refused(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", ANY))
    now = found(page)
    wish = as_proposed(now["payees"][0])
    page.post(PAYEES, json={"name": "New", "kind": "other"})  # in another tab

    assert approve(page, wish, revision=now["revision"]).status_code == 412
    assert page.post(APPROVAL, json={"payees": [wish]}).status_code == 428
    assert approve(page, wish).status_code == 200


def test_without_an_export_there_is_nothing(page: TestClient) -> None:
    learn(page, ("GROCER", "Grocer", ANY))
    revision = found(page)["revision"]
    assert page.delete(PATH, headers=at(revision)).status_code == 200
    assert page.get(PROPOSALS).status_code == 404
    wish = {"payees": [{"name": "Grocer", "kind": "merchant"}]}
    assert page.post(APPROVAL, json=wish, headers=at(revision + 1)).status_code == 404
