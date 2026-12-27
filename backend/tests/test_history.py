"""Opening the export of a budget program (Export Design, section 6). All rows are invented."""

import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.profile_files import load_history_layouts
from transaction_classification.application.history import (
    EntryKind,
    History,
    HistoryLayout,
    read_history,
)
from transaction_classification.application.reading import MAX_ROWS, ReadOptions
from transaction_classification.application.settings import Account
from transaction_classification.main import PACKS_FOLDER

from .test_session_api import FILES, NOTHING_SAVED, PATH, at, new_account, open_file

EXPORTS = Path(__file__).parents[2] / "fixtures" / "synthetic" / "history-files"
SHIPPED = load_history_layouts(PACKS_FOLDER)
HISTORY = f"{PATH}/history"

# Another program: other names, date, separators and sign, and no ID or type of an entry.
SMALL: dict[str, Any] = {
    "schema_version": 1,
    "key": "example-export",
    "name": "Example Budget",
    "format_key": "csv",
    "delimiter": ";",
    "decimal_character": ",",
    "header": ["Konto", "Tag", "Wer", "Wof\u00fcr", "Betrag"],
    "columns": {
        "transaction_date": {"name": "Tag", "format": "DD.MM.YYYY"},
        "account": {"name": "Konto"},
        "payee": {"name": "Wer"},
        "category": {"name": "Wof\u00fcr"},
        "amount": {"name": "Betrag", "money_out": "positive"},
    },
}

# A third one: a column for each direction and for the main category, and no type of an entry.
WIDE: dict[str, Any] = {
    "schema_version": 1,
    "key": "wide-export",
    "name": "Wide Budget",
    "format_key": "csv",
    "header": ["Account", "Date", "Payee", "Group", "Category", "Out", "In"],
    "columns": {
        "transaction_date": {"name": "Date", "format": "YYYY-MM-DD"},
        "account": {"name": "Account"},
        "payee": {"name": "Payee", "transfer_starts": ["Move  to"]},
        "main_category": {"name": "Group"},
        "category": {"name": "Category"},
        "money_out": {"name": "Out"},
        "money_in": {"name": "In"},
    },
}


def account(name: str, currency_code: str = "CAD") -> Account:
    return Account(
        id=f"id of {name}",
        reference_key=name.lower().replace(" ", "-"),
        name=name,
        institution="Example Bank",
        currency_code=currency_code,
    )


def small(
    *rows: str,
    accounts: tuple[Account, ...] = (account("One"),),
    definition: dict[str, Any] = SMALL,
) -> History:
    layout = HistoryLayout.model_validate(definition)
    text = "\n".join([layout.delimiter.join(layout.header), *rows])
    return read_history(CsvReader().read(text.encode(), layout.read_options), layout, accounts)


def test_every_shipped_layout_has_an_invented_export() -> None:
    keys = {layout.key for layout in SHIPPED}

    assert {file.stem for file in EXPORTS.glob("*.csv")} == keys
    assert {file.stem for file in EXPORTS.glob("*.json")} == keys


@pytest.mark.parametrize("layout", SHIPPED, ids=lambda layout: layout.key)
def test_a_shipped_layout_reads_its_export(layout: HistoryLayout) -> None:
    """The expected results are written by hand, never by the program."""
    expected = json.loads((EXPORTS / f"{layout.key}.json").read_text(encoding="utf-8"))
    source = CsvReader().read((EXPORTS / f"{layout.key}.csv").read_bytes(), ReadOptions())
    accounts = [account(name, code) for name, code in expected["accounts"].items()]

    assert layout.matches(source.header)
    found = read_history(source, layout, accounts)

    assert [
        {
            "line": one.line,
            "account": one.account_id.removeprefix("id of "),
            "date": one.date.isoformat(),
            "amount": str(one.amount),
            "kind": one.kind,
            "payee": one.payee,
            "category": one.category,
        }
        for one in found.entries
    ] == expected["entries"]
    assert [
        {"line": one.line, "problem": one.problem, "column": one.column} for one in found.invalid
    ] == expected["invalid"]
    assert [
        {"name": one.name, "known": one.account_id is not None, "rows": one.rows}
        for one in found.accounts
    ] == expected["found_accounts"]
    assert 1 + source.lines == expected["lines"]


def test_another_program_needs_only_another_layout() -> None:
    found = small("one;03.10.2026;Shop;Food;12,50", "ONE;04.10.2026;;;-3,00")

    first, second = found.entries
    assert (first.date.isoformat(), str(first.amount)) == ("2026-10-03", "-12.50")
    assert (first.payee, first.category, first.kind) == ("Shop", "Food", EntryKind.ORDINARY)
    assert (str(second.amount), second.payee, second.category) == ("3.00", None, None)


def test_equal_rows_without_an_id_are_two_entries() -> None:
    assert len(small(*["One;03.10.2026;Cafe;Food;3,50"] * 2).entries) == 2


def test_the_currency_of_the_account_decides_the_decimals_and_nothing_is_guessed() -> None:
    known = (account("One"), account("Later", "JPY"))
    found = small("Later;03.10.2026;Shop;Food;5", "Two;wrong;Shop;Food;x", accounts=known)

    assert (found.entries, found.invalid) == ((), ())
    assert [(one.name, one.account_id, one.rows) for one in found.accounts] == [
        ("Later", None, 1),
        ("Two", None, 1),
    ]


@pytest.mark.parametrize(
    ("first", "second", "neither"),
    [
        ("My Card", "my card", "MY CARD"),
        ("My Card", "My  Card", "My   Card"),
        ("My Card", "my  card", "my card"),
    ],
)
def test_accounts_that_differ_only_in_case_or_spaces_need_the_exact_name(
    first: str, second: str, neither: str
) -> None:
    row = "{};03.10.2026;Shop;Food;1,00"
    known = (account(first), account(second))
    found = small(*(row.format(name) for name in (first, second, neither)), accounts=known)

    ids = [f"id of {first}", f"id of {second}"]
    assert [one.account_id for one in found.entries] == ids
    assert [one.account_id for one in found.accounts] == [*ids, None]


def test_spaces_in_the_name_of_an_account_do_not_matter() -> None:
    known = (account("Big  Savings"),)
    found = small("big savings;03.10.2026;Shop;Food;1,00", accounts=known)

    assert found.accounts[0].account_id == "id of Big  Savings"


@pytest.mark.parametrize(
    ("out", "into", "amount"),
    [
        ("12.50", "", "-12.50"),
        ("", "12.50", "12.50"),
        ("12.50", "0.00", "-12.50"),
        ("0.00", "12.50", "12.50"),
        ("0.00", "0.00", "0.00"),
        ("0", "", "0.00"),
    ],
)
def test_one_column_for_each_direction(out: str, into: str, amount: str) -> None:
    found = small(f"One,2026-10-03,Shop,Home,Food,{out},{into}", definition=WIDE)

    assert [str(one.amount) for one in found.entries] == [amount]


@pytest.mark.parametrize(
    ("out", "into", "problem", "column"),
    [
        ("", "", "not_one_amount", "Out"),
        ("1.00", "2.00", "not_one_amount", "Out"),
        ("-1.00", "", "unexpected_sign", "Out"),
        ("1.00", "-0.00", "unexpected_sign", "In"),
        ("$1.00", "0.00", "not_an_amount", "Out"),
        ("1.00", "$0.00", "not_an_amount", "In"),
        ("1.00", "0.000", "too_many_decimals", "In"),
    ],
)
def test_amounts_that_are_not_clear_are_invalid(
    out: str, into: str, problem: str, column: str
) -> None:
    found = small(f"One,2026-10-03,Shop,Home,Food,{out},{into}", definition=WIDE)

    assert found.entries == ()
    assert [(one.line, one.problem, one.column) for one in found.invalid] == [(2, problem, column)]


def test_the_main_category_can_have_a_column_of_its_own() -> None:
    both = [("Home", "Food"), ("Home", ""), ("", "Food"), ("", ""), ("HOME", " food ")]
    rows = [f"One,2026-10-03,Shop,{main},{below},1.00," for main, below in both]
    found = small(*rows, definition=WIDE)

    names = [one.category for one in found.entries]
    assert names == ["Home:Food", "Home", "Food", None, "HOME:food"]
    assert [(one.key, one.rows) for one in found.categories] == [
        (("home", "food"), 2),
        (("home",), 1),
        (("food",), 1),
    ]


@pytest.mark.parametrize(
    ("payee", "is_transfer"),
    [
        ("Other Account", True),  # it is not known here, only in the export
        ("OTHER   account", True),
        ("One", True),
        ("Other Accounts", False),
        ("Move to Savings", True),
        ("MOVE TO: Savings", True),
        ("Move together", False),
        ("Please move to Savings", False),
        ("", False),
    ],
)
def test_transfers_without_a_type_of_the_entry(payee: str, *, is_transfer: bool) -> None:
    found = small(
        f"One,2026-10-03,{payee},Home,Food,1.00,",
        "Other Account,2026-10-04,Shop,Home,Food,1.00,",
        ",2026-10-04,Shop,Home,Food,1.00,",  # without an account
        definition=WIDE,
    )

    assert [one.kind for one in found.entries] == [
        EntryKind.TRANSFER if is_transfer else EntryKind.ORDINARY
    ]
    assert found.categories[0].transfers == is_transfer


@pytest.mark.parametrize(
    ("words", "payee"),
    [("Transfer :", "Transfer : Savings"), ("Transfer:", "Transfer:Savings")],
)
def test_fixed_words_can_end_in_a_symbol(words: str, payee: str) -> None:
    columns = {**WIDE["columns"], "payee": {"name": "Payee", "transfer_starts": [words]}}
    rows = [f"One,2026-10-03,{one},Home,Food,1.00," for one in (payee, "Transferred")]
    found = small(*rows, definition={**WIDE, "columns": columns})

    assert [one.kind for one in found.entries] == [EntryKind.TRANSFER, EntryKind.ORDINARY]


def test_an_account_name_is_enough_without_fixed_words() -> None:
    found = small("One;03.10.2026;Two;Food;1,00", "Two;03.10.2026;One;Food;-1,00")

    assert [one.kind for one in found.entries] == [EntryKind.TRANSFER]


def test_only_the_type_decides_if_there_is_one() -> None:
    columns = {**WIDE["columns"], "payee": {"name": "Payee"}}
    # The main category column stands in for the type.
    del columns["main_category"]
    columns["entry_type"] = {"name": "Group", "transfer": ["Move"]}
    found = small(
        "One,2026-10-03,One,Purchase,Food,1.00,",
        "One,2026-10-04,Shop,Move,Food,1.00,",
        definition={**WIDE, "columns": columns},
    )

    assert [one.kind for one in found.entries] == [EntryKind.ORDINARY, EntryKind.TRANSFER]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"money_in": None}, "both money_out and money_in"),
        ({"amount": {"name": "Out", "money_out": "negative"}}, "needs either amount"),
        ({"money_out": None, "money_in": None}, "needs either amount"),
        ({"main_category": {"name": "Category"}}, "used twice"),
        ({"payee": {"name": "Payee", "transfer_starts": ["To 12345"]}}, "account number"),
        ({"payee": {"name": "Payee", "transfer_starts": ["x" * 41]}}, "at most 40"),
        ({"category": {"name": "Category", "placeholders": ["Food 5.00"]}}, "part of a trans"),
        ({"entry_type": {"name": "Group", "transfer": ["10/03/2026"]}}, "part of a trans"),
        (
            {"main_category": None, "entry_type": {"name": "Group", "transfer": ["Move"]}},
            "entry_type decides",
        ),
    ],
)
def test_columns_that_contradict_each_other_are_refused(
    change: dict[str, Any], reason: str
) -> None:
    HistoryLayout.model_validate(WIDE)
    with pytest.raises(ValidationError, match=reason):
        HistoryLayout.model_validate({**WIDE, "columns": {**WIDE["columns"], **change}})


def test_nothing_from_the_export_is_in_a_repr() -> None:
    found = small("One;03.10.2026;Secret Person;Secret Category;12,50")

    assert "Secret" not in repr(found)
    assert "12" not in repr(found)
    assert "2026" not in repr(found)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"other": 1}, "Extra inputs"),
        ({"header": ["Konto", "Tag", "Wer", "Betrag"]}, "not in the header"),
        ({"header": [*SMALL["header"], "wer"]}, "same name as a used one"),
        ({"header": [*SMALL["header"], "03.10.2026"]}, "looks like a transaction"),
        ({"columns": {**SMALL["columns"], "payee": {"name": "Tag"}}}, "used twice"),
        ({"columns": {**SMALL["columns"], "entry_type": {"name": "Wer"}}}, "transfer"),
        (
            {"columns": {**SMALL["columns"], "original_description": {"name": "Wer"}}},
            "Extra inputs",
        ),
    ],
)
def test_a_wrong_layout_is_refused(change: dict[str, Any], reason: str) -> None:
    with pytest.raises(ValidationError, match=reason):
        HistoryLayout.model_validate({**SMALL, **change})


# --- Through the API


def open_history(page: TestClient, content: bytes | None = None) -> httpx2.Response:
    if content is None:
        content = (EXPORTS / "mmex-csv-export.csv").read_bytes()
    return page.post(HISTORY, content=content, headers={"X-File-Name": "Budget%202026.csv"})


def test_an_export_from_opening_to_closing(page: TestClient) -> None:
    assert page.get(HISTORY).status_code == 404
    first = new_account(page, name="Example Chequing")

    answer = open_history(page)
    assert (answer.status_code, answer.headers["etag"]) == (201, '"2"')
    found = answer.json()
    assert {key: value for key, value in found.items() if key != "invalid"} == {
        "revision": 2,
        "name": "Budget 2026.csv",
        "layout_key": "mmex-csv-export",
        "layout_name": "Money Manager Ex",
        "layout_choices": [],
        "entries": 6,
        "transfers": 1,
        "splits": 1,
        "first_date": "2026-10-02",
        "last_date": "2026-10-09",
        "accounts": [
            {"name": "Example Chequing", "account_id": first, "rows": 9},
            {"name": "example chequing", "account_id": first, "rows": 1},
            {"name": "Example Card", "account_id": None, "rows": 1},
            {"name": "Example Savings", "account_id": None, "rows": 1},
        ],
        "matches": [
            {
                "account_id": first,
                "matched": 0,
                "rows_not_matched": 0,
                "entries_not_matched": 0,
                "rows_not_clear": 0,
                "entries_not_clear": 0,
                "rows_outside": 0,
                "entries_outside": 6,  # no bank file is open
                "rows": [],
                "entries": [],
                "not_clear": [],
            }
        ],
        "files_not_counted": 0,
        "category_names": 6,
        "category_names_decided": 0,
    }
    assert found["invalid"][0] == {"line": 9, "problem": "not_a_date", "column": "Date"}
    assert page.get(HISTORY).json() == found

    # It is no bank file, and its rows are not reviewed.
    assert page.get(PATH).json() == {
        "revision": 2,
        "files": [],
        "accounts": [],
        "rows": {"undecided": 0, "decided": 0, **NOTHING_SAVED},
        "history_name": "Budget 2026.csv",
    }
    assert page.post(f"{PATH}/rows", json={}).json()["rows"] == []

    assert page.delete(HISTORY).status_code == 428
    assert page.delete(HISTORY, headers=at(1)).status_code == 412
    closed = page.delete(HISTORY, headers=at(2))
    assert closed.json() == {
        "revision": 3,
        "files": [],
        "accounts": [],
        "rows": {"undecided": 0, "decided": 0, **NOTHING_SAVED},
        "history_name": None,
    }
    assert page.get(HISTORY).status_code == 404
    assert page.delete(HISTORY, headers=at(3)).status_code == 404


def test_an_account_that_is_added_or_renamed_later_is_found_then(page: TestClient) -> None:
    open_history(page)
    assert page.get(HISTORY).json()["entries"] == 0

    account_id = new_account(page, name="Example Saving")
    assert page.get(HISTORY).json()["entries"] == 0
    name = {"name": "EXAMPLE SAVINGS"}
    path = f"/api/v1/accounts/{account_id}"
    assert page.patch(path, json=name, headers=at(1)).status_code == 200

    found = page.get(HISTORY).json()
    assert (found["entries"], found["accounts"][3]["account_id"]) == (1, account_id)


def test_a_second_export_is_refused_and_the_first_one_stays(page: TestClient) -> None:
    before = open_history(page).json()

    answer = open_history(page)
    assert (answer.status_code, answer.json()["code"]) == (409, "HISTORY_ALREADY_OPEN")
    assert page.get(HISTORY).json() == before


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (b"", "EMPTY_FILE"),
        ("a,b\n".encode("utf-16"), "NOT_A_TEXT_FILE"),
    ],
)
def test_a_file_that_is_no_table_is_refused(page: TestClient, content: bytes, code: str) -> None:
    answer = open_history(page, content)

    assert (answer.status_code, answer.json()["code"]) == (422, code)
    assert page.get(HISTORY).status_code == 404


def test_finishing_and_quitting_know_the_export(page: TestClient) -> None:
    open_history(page)

    assert page.post("/api/v1/quit").json()["code"] == "FILES_ARE_OPEN"
    # Agreed before the export was opened.
    assert page.post("/api/v1/quit", headers=at(1)).status_code == 412
    assert page.delete(PATH, headers=at(1)).status_code == 412

    assert page.delete(PATH, headers=at(2)).json()["history_name"] is None
    assert page.get(HISTORY).status_code == 404
    assert page.post("/api/v1/quit").status_code == 204


def test_the_bank_files_stay_open_when_the_export_is_closed(page: TestClient) -> None:
    open_file(page)
    open_history(page)

    assert len(page.delete(HISTORY, headers=at(3)).json()["files"]) == 1


def test_the_export_counts_towards_the_limit_of_the_session(page: TestClient) -> None:
    header, row = "Date,Transaction Details,Funds Out,Funds In\n", "10/05/2026,A,1.00,\n"
    export_rows = 14
    fits = MAX_ROWS - export_rows

    assert open_file(page, header + row * (fits + 1)).status_code == 201
    assert open_history(page).json()["code"] == "TOO_MANY_ROWS"
    (file,) = page.get(PATH).json()["files"]
    page.delete(f"{FILES}/{file['id']}", headers=at(2))

    assert open_history(page).status_code == 201
    assert open_file(page, header + row * (fits + 1)).json()["code"] == "TOO_MANY_ROWS"
    assert open_file(page, header + row * fits).status_code == 201
