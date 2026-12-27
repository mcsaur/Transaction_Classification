"""The payees of open rows, and trying a text: FIN-30 and API-02. All rows are invented."""

from collections.abc import Sequence
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import UserSettings

from .conftest import new_session

NAMES = "/api/v1/session/names-without-payee"
TRY = "/api/v1/session/try-text"
PAYEES = "/api/v1/payees"
FILES = "/api/v1/session/files"
HEADER = "Date,Transaction Details,Funds Out,Funds In"
BANK = "Example Bank"


def add_account(page: TestClient, name: str = "one", institution: str = BANK) -> str:
    body = {
        "reference_key": f"example-{name}",
        "name": name,
        "institution": institution,
        "currency_code": "CAD",
    }
    return cast("str", page.post("/api/v1/accounts", json=body).json()["id"])


def open_rows(page: TestClient, texts: Sequence[str], account: str | None) -> str:
    """Open a file with a row for each text, and return its address. Every amount is different."""
    lines = [f"10/02/2026,{text},{number}.50," for number, text in enumerate(texts, 1)]
    state = page.post(
        FILES, content="\n".join((HEADER, *lines)), headers={"X-File-Name": "a.csv"}
    ).json()
    path = f"{FILES}/{state['files'][-1]['id']}"
    if account:
        match = {"If-Match": f'"{state["revision"]}"'}
        assert page.patch(path, json={"account_id": account}, headers=match).status_code == 200
    return path


def text(value: str, match: str = "prefix", bank: str | None = None) -> dict[str, Any]:
    return {"match": match, "text": value, "institution": bank}


def add_payee(
    page: TestClient, name: str, *texts: dict[str, Any], kind: str = "other"
) -> dict[str, Any]:
    answer = page.post(PAYEES, json={"name": name, "kind": kind, "aliases": list(texts)})
    assert answer.status_code == 201
    return cast("dict[str, Any]", answer.json())


def change(page: TestClient, payee: dict[str, Any], **values: object) -> None:
    match = {"If-Match": f'"{payee["revision"]}"'}
    assert page.patch(f"{PAYEES}/{payee['id']}", json=values, headers=match).status_code == 200


def shown(page: TestClient, path: str) -> list[tuple[str, list[str]]]:
    """Return the reason and the names for the first rows of a file."""
    rows = page.get(path).json()["first_transactions"]
    return [
        (row["payee"]["reason"], [one["name"] for one in row["payee"]["candidates"]])
        for row in rows
    ]


def tried(page: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    answer = page.post(TRY, json=body)
    assert answer.status_code == 200
    return cast("dict[str, Any]", answer.json())


def named(answer: dict[str, Any]) -> list[tuple[str, int]]:
    return [(one["name"], one["rows"]) for one in answer["names"]]


# --- The payee of a row


def test_a_saved_text_works_at_once(page: TestClient) -> None:
    path = open_rows(page, ["EXAMPLE PETS", "BOOKS"], add_account(page))
    assert shown(page, path) == [("no_match", []), ("no_match", [])]

    payee = add_payee(page, "Pets", text("example"), text("books", "exact", "Another Bank"))

    assert shown(page, path) == [("text", ["Pets"]), ("no_match", [])]
    (row, _) = page.get(path).json()["first_transactions"]
    assert row["payee"]["text"] == text("example")
    change(page, payee, is_active=False)
    assert shown(page, path)[0] == ("no_match", [])


def test_a_text_for_a_bank_needs_an_account_there(page: TestClient) -> None:
    here = open_rows(page, ["EXAMPLE PETS"], add_account(page, "one", "EXAMPLE  bank"))
    there = open_rows(page, ["EXAMPLE PETS"], add_account(page, "two", "Another Bank"))
    nowhere = open_rows(page, ["EXAMPLE PETS"], add_account(page, "three", ""))

    add_payee(page, "Pets", text("example", bank=BANK))

    assert [shown(page, path)[0][0] for path in (here, there, nowhere)] == [
        "text",
        "no_match",
        "no_match",
    ]


def test_cash_finds_its_payee_by_the_kind(page: TestClient) -> None:
    path = open_rows(page, ["ABM WITHDRAWAL SAMPLE ST", "ABM DEPOSIT"], add_account(page))
    assert shown(page, path) == [("no_cash_payee", [])] * 2

    add_payee(page, "Cash")  # the name does not matter
    assert shown(page, path) == [("no_cash_payee", [])] * 2

    money = add_payee(page, "Money", kind="cash")
    change(page, money, name="Bargeld")
    assert shown(page, path) == [("cash", ["Bargeld"])] * 2

    second = add_payee(page, "Argent", kind="cash")
    assert shown(page, path) == [("several_cash_payees", ["Argent", "Bargeld"])] * 2

    change(page, second, is_active=False)
    add_payee(page, "Machine", text("abm withdrawal sample st", "exact"))
    assert shown(page, path) == [("text", ["Machine"]), ("cash", ["Bargeld"])]


def test_numbers_do_not_depend_on_the_payee(page: TestClient, local_settings: UserSettings) -> None:
    """FIN-30."""
    account = add_account(page)
    session = new_session(local_settings)
    content = f"{HEADER}\n10/02/2026,EXAMPLE PETS,3.50,\n".encode()
    state = session.open("a.csv", content)
    session.set_account(state.files[0].file.id, account, state.revision)
    before = session.numbered_rows()

    add_payee(page, "Pets", text("example"))

    assert session.names_without_payee().names == ()
    assert session.numbered_rows() == before


# --- Names without a payee


def test_names_are_counted_once_and_sorted(page: TestClient) -> None:
    account = add_account(page)
    add_payee(page, "Known", text("known"))
    rows = ["B", "KNOWN", "ABM DEPOSIT", "C", "A", "C", "B", "C"]
    open_rows(page, rows, account)
    open_rows(page, rows, account)  # the same transactions again
    open_rows(page, ["NOT COUNTED"], None)
    page.post(FILES, content="x,y\n1,2\n", headers={"X-File-Name": "unknown.csv"})

    answer = page.get(NAMES).json()

    assert named(answer) == [("c", 3), ("b", 2), ("a", 1)]
    assert (answer["names_not_shown"], answer["files_not_counted"]) == (0, 2)
    assert answer["reasons"] == [
        {"reason": "text", "rows": 1},
        {"reason": "no_match", "rows": 6},
        {"reason": "no_cash_payee", "rows": 1},
    ]


def test_a_name_comes_with_its_banks_and_possible_transfers(page: TestClient) -> None:
    accounts = [
        add_account(page, "one", "Example Bank"),
        add_account(page, "two", " example  BANK"),
        add_account(page, "three", "Another Bank"),
        add_account(page, "four", ""),
    ]
    for account in accounts:
        open_rows(page, ["EXAMPLE STORE"], account)
    open_rows(page, ["INTERAC E-TRANSFER SEND Sam Sample", "SAM SAMPLE"], accounts[0])

    store, sam = page.get(NAMES).json()["names"]

    assert store == {
        "name": "example store",
        "rows": 4,
        "institutions": [None, "Another Bank", "Example Bank"],
        "suggested_payee": None,
        "possible_transfers": 0,
        "ask_each_time": False,
        "suggested_kind": None,
    }
    assert (sam["rows"], sam["institutions"], sam["possible_transfers"]) == (2, ["Example Bank"], 1)


def open_described(page: TestClient, rows: Sequence[tuple[str, str, str]], account: str) -> None:
    """Open a file with a text, the bank's own name and its category for each row."""
    header = "Date,Description,Original Description,Category,Amount,Status"
    lines = [
        f'2026-10-02,"{own}","{name}",{category},-{number}.50,Posted'
        for number, (name, own, category) in enumerate(rows, 1)
    ]
    state = page.post(
        FILES, content="\n".join((header, *lines)), headers={"X-File-Name": "b.csv"}
    ).json()
    path = f"{FILES}/{state['files'][-1]['id']}"
    match = {"If-Match": f'"{state["revision"]}"'}
    assert page.patch(path, json={"account_id": account}, headers=match).status_code == 200


def test_the_name_that_a_bank_gives_most_often_is_suggested(page: TestClient) -> None:
    given = {
        "EXAMPLE A": ["A rare one", "The usual", "The  usual"],
        "EXAMPLE B": ["Second", "First", ""],
        "EXAMPLE C": ["", " "],
    }
    rows = [(name, own, "Food") for name, names in given.items() for own in names]
    open_described(page, rows, add_account(page))

    names = {one["name"]: one["suggested_payee"] for one in page.get(NAMES).json()["names"]}

    assert names == {"example a": "The usual", "example b": "First", "example c": None}


def test_a_name_says_if_the_layout_suggests_to_ask(page: TestClient) -> None:
    """OD-37: a deposited check can be for anything. One such row is enough."""
    rows = ["DEPOSIT@MOBILE", "Zelle: Sam Sample", "SAM SAMPLE", "EXAMPLE STORE"]
    open_described(page, [(one, "", "") for one in rows], add_account(page))

    names = {
        one["name"]: (one["ask_each_time"], one["suggested_kind"])
        for one in page.get(NAMES).json()["names"]
    }

    assert names == {
        "deposit@mobile": (True, None),
        "sam sample": (True, "person"),
        "example store": (False, None),
    }


def test_the_suggested_name_has_no_city_and_is_never_for_people(page: TestClient) -> None:
    card = "EXAMPLE BAKERY           SAMPLEVILLE  ON"
    rows = [
        (card, "Example Bakery Sampleville", "Food"),
        ("Zelle: SAM SAMPLE", "Sam Sample", ""),
        ("OTHER STORE", "", "Food"),
    ]
    open_described(page, rows, add_account(page))

    found = page.post("/api/v1/session/rows", json={}).json()["rows"]
    assert {one["cleaned_text"]: (one["bank_payee"], one["suggested_payee"]) for one in found} == {
        "example bakery": ("Example Bakery Sampleville", "Example Bakery"),
        "sam sample": ("Sam Sample", None),
        "other store": (None, None),
    }
    names = page.get(NAMES).json()["names"]
    assert {one["name"]: one["suggested_payee"] for one in names} == {
        "example bakery": "Example Bakery",
        "sam sample": None,
        "other store": None,
    }


def test_the_suggested_kind_never_chooses_a_payee(page: TestClient) -> None:
    """Unlike cash: the only person that is saved gets no payments of others."""
    add_payee(page, "Another Person", text("another person"), kind="person")
    open_described(page, [("Zelle: SAM SAMPLE", "", "")], add_account(page))

    (name,) = page.get(NAMES).json()["names"]
    assert (name["name"], name["rows"], name["suggested_kind"]) == ("sam sample", 1, "person")


def test_cash_rows_with_the_same_text_do_not_describe_a_name(page: TestClient) -> None:
    open_described(page, [("EXAMPLE PLACE", "Machine", "Cash")], add_account(page))
    there = add_account(page, "two", "Another Bank")
    open_described(page, [("EXAMPLE PLACE", "Store", "Food")], there)

    assert page.get(NAMES).json()["names"] == [
        {
            "name": "example place",
            "rows": 1,
            "institutions": ["Another Bank"],
            "suggested_payee": "Store",
            "possible_transfers": 0,
            "ask_each_time": False,
            "suggested_kind": None,
        }
    ]


def test_without_open_files_there_are_no_names(page: TestClient) -> None:
    assert page.get(NAMES).json() == {
        "names": [],
        "names_not_shown": 0,
        "reasons": [],
        "files_not_counted": 0,
    }


@pytest.mark.parametrize("more", [0, 3])
def test_long_lists_say_how_many_names_are_missing(page: TestClient, more: int) -> None:
    letters = [f"EXAMPLE {chr(97 + n // 26)}{chr(97 + n % 26)}" for n in range(200 + more)]
    open_rows(page, [*reversed(letters), letters[-1]], add_account(page))

    names, trial = page.get(NAMES).json(), tried(page, text("example"))

    assert (len(names["names"]), names["names_not_shown"]) == (200, more)
    assert (len(trial["names"]), trial["names_not_shown"]) == (50, 150 + more)
    # Nothing is missing in the counts, and the most frequent name comes first.
    assert trial["fits"] == sum(one["rows"] for one in names["reasons"]) == 201 + more
    assert named(names)[:2] == named(trial)[:2] == [(letters[-1].lower(), 2), ("example aa", 1)]


# --- Trying a text


def test_trying_a_text_shows_what_it_would_change_and_saves_nothing(page: TestClient) -> None:
    account = add_account(page)
    path = open_rows(
        page,
        ["EXAMPLE PETS", "EXAMPLE PETS SHOP", "EXAMPLE PETS SHOP", "EXAMPLE TOYS", "OTHER"],
        account,
    )
    open_rows(page, ["EXAMPLE PETS"], None)
    pets = add_payee(page, "Pets", text("example"))
    shop = add_payee(page, "Shop", text("example pets shop", "exact"))
    before = (page.get(PAYEES).json(), page.get("/api/v1/session").json(), shown(page, path))

    trial = tried(page, text("EXAMPLE  Pets"))

    assert trial == {
        "fits": 3,
        "decides": 1,  # the exact text of the shop decides the others
        "stays_cash": 0,
        "goes_to_review": 0,
        "names": [
            {"name": "example pets shop", "rows": 2, "payees": ["Shop"]},
            {"name": "example pets", "rows": 1, "payees": ["Pets"]},
        ],
        "names_not_shown": 0,
        "takes_from": [{"payee_id": pets["id"], "payee_name": "Pets", "rows": 1}],
        "chosen_not_recognized": 0,
        "shared_start": None,
        "files_not_counted": 1,
    }
    after = (page.get(PAYEES).json(), page.get("/api/v1/session").json(), shown(page, path))
    assert after == before

    own = tried(page, {**text("example pets"), "payee_id": pets["id"]})
    assert (own["decides"], own["takes_from"]) == (1, [])
    assert [one["payees"] for one in own["names"]] == [["Shop"], []]  # not the payee itself
    here = tried(page, text("example", bank=BANK))
    assert (here["fits"], here["decides"]) == (4, 4)
    assert [(one["payee_id"], one["rows"]) for one in here["takes_from"]] == [
        (pets["id"], 2),
        (shop["id"], 2),
    ]


def test_the_rows_that_the_user_corrects_are_not_counted(page: TestClient) -> None:
    """The form to correct rows shows what a start would match besides them."""
    names = ["EXAMPLE STORE 1", "EXAMPLE STORE 1", "EXAMPLE STORE 2", "EXAMPLE TOYS", "OTHER"]
    open_rows(page, names, add_account(page))
    add_payee(page, "Toys", text("example toys", "exact"))
    rows = page.post("/api/v1/session/rows", json={}).json()["rows"]
    ids = {row["original_text"]: row["id"] for row in rows}  # one of the two with the same name

    def others(value: str, *chosen: str) -> dict[str, Any]:
        return tried(page, {**text(value), "row_ids": [ids[one] for one in chosen]})

    trial = others("example", "EXAMPLE STORE 1", "EXAMPLE STORE 2")
    assert (trial["fits"], trial["decides"], trial["chosen_not_recognized"]) == (2, 1, 0)
    assert trial["names"] == [
        {"name": "example store 1", "rows": 1, "payees": []},
        {"name": "example toys", "rows": 1, "payees": ["Toys"]},
    ]
    # A row that does not fit, and one that the text of another payee decides.
    assert others("example", "OTHER", "EXAMPLE STORE 2")["chosen_not_recognized"] == 1
    toys = others("example", "EXAMPLE TOYS")
    assert (toys["chosen_not_recognized"], toys["takes_from"]) == (1, [])
    # A row that was closed in another tab does not matter.
    gone = tried(page, {**text("example"), "row_ids": ["closed"]})
    assert (gone["fits"], gone["chosen_not_recognized"]) == (4, 0)


def test_corrected_rows_are_not_taken_from_their_old_payee(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE STORE", "EXAMPLE STORE"], add_account(page))
    add_payee(page, "Old", text("example"))
    (first, second) = page.post("/api/v1/session/rows", json={}).json()["rows"]

    one = tried(page, {**text("example store"), "row_ids": [first["id"]]})
    both = tried(page, {**text("example store"), "row_ids": [first["id"], second["id"]]})

    assert [taken["rows"] for taken in one["takes_from"]] == [1]
    assert (both["fits"], both["names"], both["takes_from"]) == (0, [], [])


def test_a_name_that_two_payees_share_names_both(page: TestClient) -> None:
    open_rows(page, ["ABM WITHDRAWAL SAMPLE ST"], add_account(page))
    for name in ("Purse", "Drawer"):
        add_payee(page, name, kind="cash")

    (name,) = tried(page, text("abm withdrawal"))["names"]

    assert name["payees"] == ["Drawer", "Purse"]


def test_a_text_that_fits_no_row_says_so(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE PETS"], add_account(page))

    for body in (text("nothing"), text("example", "exact"), text("example", bank="Another Bank")):
        trial = tried(page, body)
        assert (trial["fits"], trial["decides"], trial["names"]) == (0, 0, [])


def test_a_whole_name_says_if_others_start_the_same_way(page: TestClient) -> None:
    here = add_account(page)
    there = add_account(page, "two", "Another Bank")
    rows = ["EXAMPLE STORE #12", "EXAMPLE STORE #34", "EXAMPLE STORE #34", "EXAMPLE STORE 5 TOWN"]
    open_rows(page, [*rows, "EXAMPLE STOREHOUSE", "OTHER 123"], here)
    open_rows(page, ["EXAMPLE STORE #78"], there)

    def shared(name: str, **more: str) -> tuple[str, int] | None:
        found = tried(page, {**text(name, "exact", bank=more.pop("bank", None)), **more})
        start = found["shared_start"]
        return start and (start["text"], start["other_names"])

    # The number is what a start would really match: also the last name, which goes on as a word.
    assert shared("Example Store #12") == ("example store", 4)
    assert shared("Example Store #12", bank=BANK) == ("example store", 3)
    assert shared("Example Store") == ("example store", 5)
    assert shared("other 12") == ("other", 1)  # 123 is another number, not a longer 12
    assert shared("other 123") is None
    assert tried(page, text("example store 5"))["shared_start"] is None

    # Names that have a payee do not count, except by the text that would be replaced.
    town = add_payee(page, "Town", text("example store 5", "prefix"))
    assert shared("example store #12") == ("example store", 3)
    replaced = {"payee_id": town["id"], "alias_id": town["aliases"][0]["id"]}
    assert shared("example store #12", **replaced) == ("example store", 4)


def test_cash_rows_do_not_share_the_start_of_a_name(page: TestClient) -> None:
    open_rows(page, ["ABM WITHDRAWAL SAMPLE 12", "ABM WITHDRAWAL SAMPLE 34"], add_account(page))

    assert tried(page, text("abm withdrawal sample 12", "exact"))["shared_start"] is None


def test_a_text_takes_cash_rows_from_the_cash_payee(page: TestClient) -> None:
    open_rows(page, ["ABM WITHDRAWAL SAMPLE ST"], add_account(page))
    money = add_payee(page, "Money", kind="cash")

    trial = tried(page, text("abm withdrawal"))

    assert [(one["payee_id"], one["rows"]) for one in trial["takes_from"]] == [(money["id"], 1)]


def test_a_changed_text_is_tried_without_the_old_one(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE PETS"], add_account(page))
    pets = add_payee(page, "Pets", text("example pets", "exact"))
    body = {**text("example"), "payee_id": pets["id"]}

    beside = tried(page, body)
    instead = tried(page, {**body, "alias_id": pets["aliases"][0]["id"]})

    assert (beside["fits"], beside["decides"]) == (1, 0)
    assert (instead["fits"], instead["decides"]) == (1, 1)


def test_the_text_of_another_payee_would_be_shared(page: TestClient) -> None:
    """Saving it is refused. Until then, no row counts as decided."""
    open_rows(page, ["EXAMPLE PETS", "SAMPLE TOYS"], add_account(page))
    pets = add_payee(page, "Pets", text("example"))
    toys = add_payee(page, "Toys", text("sample"))

    # In both directions, because the ids of the payees are in any order.
    for value, owner, other in (("example", toys, pets), ("sample", pets, toys)):
        trial = tried(page, {**text(value), "payee_id": owner["id"]})

        assert (trial["fits"], trial["decides"]) == (1, 0)
        assert [one["payee_id"] for one in trial["takes_from"]] == [other["id"]]


def test_a_payee_takes_no_rows_from_itself(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE PETS"], add_account(page))
    add_payee(page, "Other", text("example"))
    pets = add_payee(page, "Pets", text("example pets"))
    body = {**text("example"), "payee_id": pets["id"], "alias_id": pets["aliases"][0]["id"]}

    assert tried(page, body)["takes_from"] == []


def test_the_payee_that_loses_most_comes_first(page: TestClient) -> None:
    open_rows(page, ["EXAMPLE B", "EXAMPLE A", "EXAMPLE C", "EXAMPLE C"], add_account(page))
    for name in ("B", "A", "C"):
        add_payee(page, name, text(f"example {name}"))

    trial = tried(page, text("example", bank=BANK))

    assert [(one["payee_name"], one["rows"]) for one in trial["takes_from"]] == [
        ("C", 2),
        ("A", 1),
        ("B", 1),
    ]


def test_a_short_start_decides_the_rows_that_it_was_tried_with(page: TestClient) -> None:
    account = add_account(page)
    names = ["MAC", "MAC WINDSOR", "MAC #12", "MACYS", "MAC'S CONVENIENCE", "MAC HARDWARE"]
    path = open_rows(page, names, account)
    add_payee(page, "Hardware", text("mac hardware"))

    trial = tried(page, text("Mac"))
    add_payee(page, "Mac", text("Mac"))

    assert named(trial) == [("mac", 1), ("mac #12", 1), ("mac hardware", 1), ("mac windsor", 1)]
    assert (trial["fits"], trial["decides"], trial["takes_from"]) == (4, 3, [])
    # What was shown before is what happens afterwards.
    assert [payees for _, payees in shown(page, path)] == [
        ["Mac"],
        ["Mac"],
        ["Mac"],
        [],
        [],
        ["Hardware"],
    ]


def test_a_contained_text_decides_the_rows_that_it_was_tried_with(page: TestClient) -> None:
    names = [
        "EXAMPLE LENDER",
        "PAYPAL *LENDER",
        "LENDERS",
        "LENDER NORTH",
        "GARDEN LENDER",
        "ABM WITHDRAWAL LENDER",
    ]
    path = open_rows(page, names, add_account(page))
    north = add_payee(page, "North", text("lender north"))
    add_payee(page, "Garden", text("garden", "contains"))
    money = add_payee(page, "Money", kind="cash")

    trial = tried(page, text("Lender", "contains"))
    add_payee(page, "Lender", text("Lender", "contains"))

    assert trial["names"] == [
        {"name": "abm withdrawal lender", "rows": 1, "payees": ["Money"]},
        {"name": "example lender", "rows": 1, "payees": []},
        {"name": "garden lender", "rows": 1, "payees": ["Garden"]},
        {"name": "lender north", "rows": 1, "payees": ["North"]},
        {"name": "paypal *lender", "rows": 1, "payees": []},
    ]
    counts = {one: trial[one] for one in ("fits", "decides", "stays_cash", "goes_to_review")}
    assert counts == {"fits": 5, "decides": 2, "stays_cash": 1, "goes_to_review": 1}
    assert [one["payee_name"] for one in trial["takes_from"]] == ["Garden"]
    # What was shown before is what happens afterwards.
    assert [(reason, sorted(payees)) for reason, payees in shown(page, path)] == [
        ("text", ["Lender"]),
        ("text", ["Lender"]),
        ("no_match", []),
        ("text", [north["name"]]),
        ("several_texts", ["Garden", "Lender"]),
        ("cash", [money["name"]]),
    ]


def test_a_common_word_shows_the_most_frequent_names_and_how_many_there_are(
    page: TestClient,
) -> None:
    letters = [a + b for a in "ABCDEFGHJK" for b in "LMNPQR"]
    names = [f"THE {one}" if one[0] < "F" else f"{one} THE STORE" for one in letters]
    open_rows(page, [*names, "THEN", names[-1]], add_account(page))

    trial = tried(page, text("the", "contains"))

    assert (len(trial["names"]), trial["names_not_shown"]) == (50, len(names) - 50)
    assert (trial["fits"], trial["decides"]) == (len(names) + 1, len(names) + 1)
    assert named(trial)[0] == (names[-1].lower(), 2)


def test_a_start_takes_cash_rows_and_none_stays_cash(page: TestClient) -> None:
    open_rows(page, ["ABM WITHDRAWAL EXAMPLE"], add_account(page))
    add_payee(page, "Money", kind="cash")

    start = tried(page, text("abm withdrawal"))
    contained = tried(page, text("withdrawal", "contains"))

    assert (start["decides"], start["stays_cash"]) == (1, 0)
    assert (contained["fits"], contained["decides"], contained["stays_cash"]) == (1, 0, 1)
    assert contained["takes_from"] == []


def test_only_the_rows_that_this_text_would_change_are_explained(page: TestClient) -> None:
    open_rows(page, ["ABM WITHDRAWAL GARDEN", "LENDER NORTH GARDEN"], add_account(page))
    add_payee(page, "Machine", text("abm withdrawal"))
    add_payee(page, "Lender", text("lender north", "contains"))
    add_payee(page, "North", text("north garden", "contains"))

    trial = tried(page, text("garden", "contains"))

    # A start decides the cash row. The other one is in review already, because of longer texts.
    assert (trial["fits"], trial["decides"]) == (2, 0)
    assert (trial["stays_cash"], trial["goes_to_review"]) == (0, 0)


def test_without_a_payee_for_cash_the_rows_stay_cash_too(page: TestClient) -> None:
    path = open_rows(page, ["ABM WITHDRAWAL EXAMPLE"], add_account(page))

    trial = tried(page, text("withdrawal", "contains"))
    add_payee(page, "Machine", text("withdrawal", "contains"))

    assert (trial["decides"], trial["stays_cash"]) == (0, 1)
    assert shown(page, path) == [("no_cash_payee", [])]


def test_a_contained_text_is_never_proposed(page: TestClient) -> None:
    open_rows(page, ["EFT LENDER", "OTHER LENDER", "LENDER"], add_account(page))

    for name in ("eft lender", "lender"):
        assert tried(page, text(name, "exact"))["shared_start"] is None


def test_a_name_with_a_contained_text_is_not_among_the_names_without_a_payee(
    page: TestClient,
) -> None:
    open_rows(page, ["EFT LENDER", "OTHER"], add_account(page))
    add_payee(page, "Lender", text("lender", "contains"))

    assert named(page.get(NAMES).json()) == [("other", 1)]


def test_a_short_start_is_never_proposed(page: TestClient) -> None:
    open_rows(page, ["MAC", "MAC WINDSOR", "MAC 12", "MAC 34"], add_account(page))

    for name in ("mac", "mac 12", "mac windsor"):
        assert tried(page, text(name, "exact"))["shared_start"] is None


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        (text("m"), 422, "TEXT_TOO_SHORT"),
        (text("f", "contains"), 422, "TEXT_TOO_SHORT"),
        (text("marked", bank=" "), 422, "INVALID_INPUT"),
        ({"match": "exact", "text": "marked"}, 422, "INVALID_INPUT"),
        ({**text("marked"), "payee_id": "unknown"}, 404, "NOT_FOUND"),
        ({**text("marked"), "alias_id": "unknown"}, 404, "NOT_FOUND"),
    ],
)
def test_a_text_that_cannot_be_saved_cannot_be_tried(
    page: TestClient, body: dict[str, Any], status: int, code: str
) -> None:
    answer = page.post(TRY, json=body)

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert "mark" not in answer.text


def test_an_unknown_text_of_a_payee_is_not_found(page: TestClient) -> None:
    pets = add_payee(page, "Pets", text("example"))
    other = add_payee(page, "Other", text("other"))

    body = {**text("marked"), "payee_id": pets["id"], "alias_id": other["aliases"][0]["id"]}

    assert page.post(TRY, json=body).status_code == 404
