"""The written files: FIN-23, FIN-25, SEC-07, and TGT-02 and TGT-04 for the files.

All rows, names and budget programs are invented.
"""

import csv
import io
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.adapters.csv_writer import CsvWriter
from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.profile_files import load_target_profiles
from transaction_classification.adapters.qif_writer import QifWriter
from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.export import ExportChoice
from transaction_classification.application.export_file import FileEntry, write_file
from transaction_classification.application.session import Session
from transaction_classification.application.targets import (
    TargetOptions,
    TargetProfile,
)
from transaction_classification.core.file_texts import in_one_line, without_formula
from transaction_classification.core.numbers import row_number
from transaction_classification.core.values import DateFormat, write_amount, write_date
from transaction_classification.main import PACKS_FOLDER

from .test_decisions import decide, row
from .test_review import add_category
from .test_targets import QIF, SECOND, changed, columns, load
from .test_transfer_decisions import MOVE_IN, MOVE_OUT, open_file, open_pair

SHIPPED = {one.key: one for one in load_target_profiles(PACKS_FOLDER)}
LINKS, ONE_ACCOUNT, GENERAL = (
    SHIPPED[key].options for key in ("mmex-qif", "mmex-csv", "general-csv")
)


def entry(amount: str = "-41.23", **changes: Any) -> FileEntry:  # noqa: ANN401
    values: dict[str, Any] = {
        "account": "Example Main",
        "currency_code": "CAD",
        "date": date(2026, 10, 2),
        "payee": "Example Grocer",
        "number": "TC1-AHTRXSOBAV4MHFBU",
        "category": "Food:Groceries",
        "note": "POS MERCHANDISE EXAMPLE GROCER",
    }
    return FileEntry(amount=Decimal(amount), **{**values, **changes})


def as_csv(options: TargetOptions, *entries: FileEntry) -> str:
    return CsvWriter().write(entries, options).decode("utf-8")


def as_qif(*entries: FileEntry, options: TargetOptions = LINKS) -> list[str]:
    text = QifWriter().write(entries, options).decode("utf-8")
    assert text.endswith("\r\n")
    return text.removesuffix("\r\n").split("\r\n")


def cells(text: str, delimiter: str = ",") -> list[dict[str, str]]:
    """Read the file as a spreadsheet would."""
    return list(csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))


def options_of(folder: Path, profile: dict[str, Any]) -> TargetOptions:
    return load(folder, profile).options


# --- Values


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        ("-41.23", "-41.23"),
        ("1234567.50", "1234567.50"),
        ("-0.00", "0.00"),
        ("0.00", "0.00"),
        ("0.05", "0.05"),
        ("-999999999999.99", "-999999999999.99"),
        ("1E+3", "1000"),
        ("0.0000001", "0.0000001"),
    ],
)
def test_an_amount_is_written_exactly(amount: str, text: str) -> None:
    assert write_amount(Decimal(amount)) == text
    assert write_amount(Decimal(amount), ",") == text.replace(".", ",")


def test_a_date_is_written_in_each_format() -> None:
    assert {one.value: write_date(date(2026, 2, 3), one) for one in DateFormat} == {
        "YYYY-MM-DD": "2026-02-03",
        "MM/DD/YYYY": "02/03/2026",
        "DD/MM/YYYY": "03/02/2026",
        "DD.MM.YYYY": "03.02.2026",
    }


# --- SEC-07: no text can do anything

SIGNS = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")


@pytest.mark.parametrize("before", ["", " ", "\t", "\r\n", "\u00a0", "\u200b", "\ufeff"])
@pytest.mark.parametrize("sign", SIGNS)
def test_a_text_that_starts_like_a_formula_gets_an_apostrophe(sign: str, before: str) -> None:
    text = f"{before}{sign}1+1"
    assert without_formula(text) == f"'{in_one_line(text)}"


@pytest.mark.parametrize("between", ["", " ", "\u00a0\u200b", '"', ' " ', ";", "\n"])
@pytest.mark.parametrize("separator", [";", "|", "\t"])
@pytest.mark.parametrize("sign", SIGNS)
def test_a_formula_after_a_separator_gets_an_apostrophe(
    sign: str, separator: str, between: str
) -> None:
    """Some spreadsheets split a line there, although the file has commas."""
    before = f"A{separator}{between}"
    assert without_formula(f"{before}{sign}1+1") == f"{in_one_line(before)}'{sign}1+1"


def test_every_dangerous_part_of_a_text_is_made_safe() -> None:
    text = without_formula("=1;+2|A;B-3;@4")
    assert text == "'=1;'+2|A;B-3;'@4"
    assert without_formula(text) == text


def test_a_split_line_contains_no_formula() -> None:
    """Read with semicolons, as some spreadsheets do."""
    bad = 'A;"=1+1;=2+2| =3+3'
    line = as_csv(GENERAL, entry(note=bad, payee=bad)).splitlines()[1]
    for separator in ";|":
        (row_found,) = csv.reader([line], delimiter=separator)
        assert len(row_found) > 1
        assert not [one for one in row_found if one.strip().startswith(SIGNS)]


@pytest.mark.parametrize("delimiter", [";", "\t", "|"])
@pytest.mark.parametrize("between", ["", " ", "\u00a0\u200b", '"', "\n"])
@pytest.mark.parametrize("sign", SIGNS)
def test_a_comma_is_a_separator_too_in_a_file_with_another_one(
    sign: str, between: str, delimiter: str
) -> None:
    """A spreadsheet that is set to commas would split the line there."""
    text = f"A,{between}{sign}1+1"
    assert without_formula(text, delimiter) == f"{in_one_line(f'A,{between}')}'{sign}1+1"
    assert without_formula(text) == in_one_line(text)  # in quotation marks there


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_no_cell_is_a_formula_however_the_line_is_split(delimiter: str) -> None:
    bad = 'A,=1+1;@2|+3\t-4,"=5'
    target = TargetProfile.model_validate(changed(SECOND, options={"delimiter": delimiter})).options
    names = ("account", "payee", "category")

    line = as_csv(target, entry(**dict.fromkeys(names, bad))).splitlines()[1]

    for separator in (",", ";", "|", "\t"):
        (row_found,) = csv.reader([line], delimiter=separator)
        assert not [one for one in row_found if one.strip().startswith(SIGNS)]


@pytest.mark.parametrize("delimiter", [",", ";"])
def test_the_check_shows_a_name_as_the_file_has_it(delimiter: str) -> None:
    options = GENERAL.model_copy(update={"delimiter": delimiter})
    line = as_csv(options, entry(payee="Shop,=1"))
    (found,) = csv.DictReader(io.StringIO(line), delimiter=delimiter)
    assert found["Payee"] == CsvWriter().as_written("Shop,=1", options)
    assert (found["Payee"] == "Shop,=1") is (delimiter == ",")


@pytest.mark.parametrize(
    "text",
    [
        "",
        " ",
        "A;1",
        "A; B-1",
        "A|B=1",
        "A, -1",
        "A=1",
        "'=1",
        "Café +",
        "1-2",
        "É",
        "(=1)",
        "日本",
    ],
)
def test_other_texts_stay_as_they_are(text: str) -> None:
    assert without_formula(text) == text


@pytest.mark.parametrize(
    "one", ["\t", "\n", "\r", "\x00", "\x0b", "\x1b", "\x7f", "\x85", "\u2028", "\u2029"]
)
def test_what_breaks_a_line_becomes_a_space(one: str) -> None:
    assert in_one_line(f"A{one}B") == without_formula(f"A{one}B") == "A B"


@pytest.mark.parametrize("sign", SIGNS)
def test_no_text_column_can_run_as_a_formula(sign: str) -> None:
    """The negative amount next to it is still a number."""
    bad = f'{sign}HYPERLINK("http://x.example","a")'
    names = ("account", "currency_code", "payee", "number", "category", "note")

    (found,) = cells(as_csv(GENERAL, entry(**dict.fromkeys(names, bad))))

    assert found.pop("Date") == "2026-10-02"
    assert found.pop("Amount") == "-41.23"
    assert set(found) == {"Account", "Payee", "Currency", "Category", "Number", "Notes"}
    assert set(found.values()) == {f"'{bad}"}


def test_a_payee_that_looks_like_an_amount_is_a_text() -> None:
    (found,) = cells(as_csv(GENERAL, entry(payee="-41.23")))
    assert (found["Payee"], found["Amount"]) == ("'-41.23", "-41.23")


def test_markup_is_only_text() -> None:
    markup = "<script>alert('x')</script>"
    (found,) = cells(as_csv(GENERAL, entry(payee=markup)))
    assert found["Payee"] == markup
    assert f"P{markup}" in as_qif(entry(payee=markup))


def test_no_text_can_end_an_entry_or_start_a_field() -> None:
    bad = "A\r\n^\nT999.00\rLFood\u2028!Account"
    lines = as_qif(entry(account=bad, payee=bad, number=bad, category=bad, note=bad))
    text = "A  ^ T999.00 LFood !Account"
    assert lines == [
        *("!Account", f"N{text}", "TBank", "D[CAD]", "^", "!Type:Bank"),
        *("D2026-10-02", "T-41.23", f"P{text}", f"N{text}", f"L{text}", f"M{text}", "^"),
    ]


@given(st.lists(st.text(st.characters(exclude_categories=["Cs"])), min_size=5, max_size=5))
def test_whatever_a_text_contains_the_file_keeps_its_shape(texts: list[str]) -> None:
    names = ("account", "payee", "number", "category", "note")
    one = entry(**dict(zip(names, texts, strict=True)))

    file = as_csv(GENERAL, one, one)

    found = cells(file)
    assert len(found) == 2
    assert file.count("\r\n") == file.count("\n") == file.count("\r") == 3
    assert [found[0][name] for name in ("Account", "Payee", "Number", "Category", "Notes")] == [
        without_formula(text) for text in texts
    ]
    assert all(not text.lstrip().startswith(SIGNS) for text in map(without_formula, texts))
    if not {"[", "]"} & set(texts[3]):
        lines = as_qif(one, one)
        assert len(lines) == 6 + 2 * 7
        assert [line for line in lines if line == "^"] == ["^"] * 3


# --- CSV


def test_a_csv_file_for_one_account_has_the_columns_of_the_documents() -> None:
    """FIN-23, the example of MMEX Integration, section 3."""
    first = entry()
    second = entry("1500.00", payee='Say "Hi", Ltd', category=None, note=None, number="TC1-B")
    assert as_csv(ONE_ACCOUNT, first, second) == (
        "Date,Payee,Amount,Category,Number,Notes\r\n"
        "2026-10-02,Example Grocer,-41.23,Food:Groceries,TC1-AHTRXSOBAV4MHFBU,"
        "POS MERCHANDISE EXAMPLE GROCER\r\n"
        '2026-10-02,"Say ""Hi"", Ltd",1500.00,,TC1-B,\r\n'
    )


def test_a_file_has_accents_in_utf_8_and_no_mark_at_the_start() -> None:
    for writer, options in ((CsvWriter(), GENERAL), (QifWriter(), LINKS)):
        file = writer.write([entry(payee="Café Zoë")], options)
        assert not file.startswith(b"\xef\xbb\xbf")
        assert "Café Zoë".encode() in file


def test_the_general_csv_names_account_and_currency_of_each_entry() -> None:
    other = entry("20.00", account="Example Dollars", currency_code="USD")
    found = cells(as_csv(GENERAL, entry(), other))
    assert [(one["Account"], one["Amount"], one["Currency"]) for one in found] == [
        ("Example Main", "-41.23", "CAD"),
        ("Example Dollars", "20.00", "USD"),
    ]


def test_a_program_can_have_its_own_order_signs_and_characters(tmp_path: Path) -> None:
    """TGT-02: only the profile says so."""
    options = options_of(tmp_path, SECOND)
    file = as_csv(options, entry("-1234.50", category="Food > Eating; out"), entry("7.00"))
    assert file == (
        "Betrag;Konto;Tag;Kategorie;Name\r\n"
        '1234,50;Example Main;02.10.2026;"Food > Eating; out";Example Grocer\r\n'
        "-7,00;Example Main;02.10.2026;Food:Groceries;Example Grocer\r\n"
    )


def test_each_direction_can_have_its_own_column(tmp_path: Path) -> None:
    order = columns("date", "account", "payee", "category", "money_out", "money_in")
    options = options_of(tmp_path, changed(SECOND, options={"columns": order, "money_out": None}))
    found = cells(as_csv(options, entry("-3.50"), entry("8.00"), entry("0.00")), ";")
    assert [(one["Column money_out"], one["Column money_in"]) for one in found] == [
        ("3,50", ""),
        ("", "8,00"),
        ("", "0,00"),
    ]


def test_a_csv_file_never_contains_half_of_a_linked_transfer() -> None:
    with pytest.raises(ValueError, match="linked transfer"):
        as_csv(GENERAL, entry(to_account="Example Savings"))


# --- QIF


def test_a_qif_file_has_a_section_for_each_account_and_a_transfer_once() -> None:
    """FIN-25, with the order of MMEX Integration, section 4."""
    transfer = entry("-200.00", payee="Savings", number="TC1-T", to_account="Savings", note="MOVE")
    dollars = entry("5.00", account="Dollars", currency_code="USD", category=None, note=None)
    assert as_qif(transfer, dollars, entry(note="TWO\r\nLINES")) == [
        *("!Account", "NExample Main", "TBank", "D[CAD]", "^", "!Type:Bank"),
        # The other account instead of the category.
        *("D2026-10-02", "T-200.00", "PSavings", "NTC1-T", "L[Savings]", "MMOVE", "^"),
        *("D2026-10-02", "T-41.23", "PExample Grocer", "NTC1-AHTRXSOBAV4MHFBU"),
        *("LFood:Groceries", "MTWO  LINES", "^"),
        *("!Account", "NDollars", "TBank", "D[USD]", "^", "!Type:Bank"),
        *("D2026-10-02", "T5.00", "PExample Grocer", "NTC1-AHTRXSOBAV4MHFBU", "^"),
    ]


def test_the_profile_says_how_qif_shows_dates_amounts_and_the_currency(tmp_path: Path) -> None:
    options = options_of(tmp_path, changed(QIF, options={"decimal_character": ","}))
    lines = as_qif(entry(), options=options)
    assert lines[:7] == [
        *("!Account", "NExample Main", "TBank", "^", "!Type:Bank"),
        *("D10/02/2026", "T-41,23"),
    ]


@pytest.mark.parametrize("name", ["A[B", "A]", "[A]"])
def test_a_name_that_could_book_to_another_account_is_never_written(name: str) -> None:
    for wrong in (entry(to_account=name), entry(category=name)):
        with pytest.raises(ValueError, match="square bracket") as error:
            as_qif(wrong)
        assert name not in str(error.value)
    assert f"P{name}" in as_qif(entry(payee=name))  # only text there


# --- From the open rows to the file


def file_of(session: Session, settings: UserSettings, target: TargetProfile) -> str:
    found = session.check_export(ExportChoice(target))
    assert found.stopped_by == ()
    parts = (found.entries, settings.accounts(), settings.categories())
    return write_file(*parts, target, WRITERS).decode("utf-8")


def total(amounts: Iterable[str]) -> Decimal:
    return sum(map(Decimal, amounts), Decimal())


def test_two_programs_get_the_same_money_and_numbers(
    tmp_path: Path,
    page: TestClient,
    session: Session,
    local_settings: UserSettings,
    accounts: dict[str, str],
    own: str,
) -> None:
    """TGT-04: only the linked transfer is written in another way."""
    assert own
    parent = add_category(page, "Food/Drinks")
    child = add_category(page, "Out & About", parent=parent)
    open_file(page, accounts["chequing"], (8, MOVE_OUT, "-200.00"), (9, "SHOP", "-1.00"))
    open_file(page, accounts["savings"], (8, MOVE_IN, "200.00"), (9, "SALE", "3.00"))
    decide(page, [row(page, "SHOP")], "correct", payee={"name": "Shop"}, category_id=child)
    decide(
        page,
        [row(page, "SALE")],
        "correct",
        type="refund",
        payee={"name": "Sale"},
        category_id=parent,
    )
    decide(page, [row(page, MOVE_IN)], "confirm")
    numbers = {one.row_id: one.number for one in session.numbered_rows()}
    of = {one: numbers[row(page, one)["id"]] for one in (MOVE_OUT, MOVE_IN, "SHOP", "SALE")}
    (transfer,) = session.numbered_transfers()

    qif = file_of(session, local_settings, SHIPPED["mmex-qif"])
    general = cells(file_of(session, local_settings, SHIPPED["general-csv"]))
    second = cells(file_of(session, local_settings, load(tmp_path, SECOND)), ";")

    assert qif.replace("\r\n", "\n").split("^\n") == [
        "!Account\nNchequing\nTBank\nD[CAD]\n",
        (
            f"!Type:Bank\nD2026-12-08\nT-200.00\nPsavings\nN{transfer.number}\n"
            f"L[savings]\nM{MOVE_OUT}\n"
        ),
        f"D2026-12-09\nT-1.00\nPShop\nN{of['SHOP']}\nLFood-Drinks:Out & About\nMSHOP\n",
        "!Account\nNsavings\nTBank\nD[CAD]\n",
        f"!Type:Bank\nD2026-12-09\nT3.00\nPSale\nN{of['SALE']}\nLFood-Drinks\nMSALE\n",
        "",
    ]
    assert {one["Number"]: (one["Account"], one["Amount"], one["Category"]) for one in general} == {
        of[MOVE_OUT]: ("chequing", "-200.00", "Transfer:Between us"),
        of[MOVE_IN]: ("savings", "200.00", "Transfer:Between us"),
        of["SHOP"]: ("chequing", "-1.00", "Food/Drinks:Out & About"),
        of["SALE"]: ("savings", "3.00", "Food/Drinks"),
    }
    assert {(one["Konto"], one["Betrag"], one["Kategorie"]) for one in second} == {
        ("chequing", "200,00", "Transfer > Between us"),
        ("savings", "-200,00", "Transfer > Between us"),
        ("chequing", "1,00", "Food/Drinks > Out and About"),
        ("savings", "-3,00", "Food/Drinks"),
    }
    # The same totals as the check has shown.
    shown = session.check_export(ExportChoice(SHIPPED["general-csv"])).accounts
    names = {one.id: one.name for one in local_settings.accounts()}
    assert {names[one.account_id]: one.written.money_in + one.written.money_out
            for one in shown if one.written.transactions} == {
        name: total(one["Amount"] for one in general if one["Account"] == name)
        for name in ("chequing", "savings")
    }  # fmt: skip


def test_only_the_csv_file_changes_never_the_text_that_the_number_comes_from(
    page: TestClient, session: Session, local_settings: UserSettings, accounts: dict[str, str]
) -> None:
    bank_text = "SHOP; =1+1"
    open_file(page, accounts["chequing"], (9, bank_text, "-1.00"))
    food = add_category(page, "Food")
    decide(page, [row(page, bank_text)], "correct", payee={"name": "Shop"}, category_id=food)
    number = row_number("example-chequing", ("2026-12-09", "-1.00", bank_text, 1))

    (found,) = cells(file_of(session, local_settings, SHIPPED["general-csv"]))
    qif = file_of(session, local_settings, SHIPPED["mmex-qif"])

    assert (found["Number"], found["Notes"]) == (number, "SHOP; '=1+1")
    assert f"N{number}\r\n" in qif
    assert f"M{bank_text}\r\n" in qif
    assert row(page, bank_text)["original_text"] == bank_text
    assert [one.number for one in session.numbered_rows()] == [number]


def test_a_transfer_without_a_category_has_an_empty_one(
    page: TestClient, session: Session, local_settings: UserSettings, accounts: dict[str, str]
) -> None:
    open_pair(page, accounts)
    decide(page, [row(page, MOVE_IN)], "confirm")

    found = cells(file_of(session, local_settings, SHIPPED["general-csv"]))

    assert [(one["Payee"], one["Category"]) for one in found] == [("savings", ""), ("chequing", "")]


def test_a_program_without_categories_and_notes_gets_none(
    tmp_path: Path,
    page: TestClient,
    session: Session,
    local_settings: UserSettings,
    accounts: dict[str, str],
) -> None:
    food = add_category(page, "Food")
    open_file(page, accounts["chequing"], (9, "SHOP", "-1.00"))
    decide(page, [row(page, "SHOP")], "correct", payee={"name": "Shop"}, category_id=food)
    plain = changed(QIF, options={"category_style": None}, can={"categories": False})

    lines = file_of(session, local_settings, load(tmp_path, plain)).splitlines()

    assert [line[0] for line in lines[5:]] == ["D", "T", "P", "N", "^"]


def test_nothing_of_a_written_entry_is_in_its_text_for_errors() -> None:
    assert repr(entry(to_account="Other")) == "FileEntry(currency_code='CAD')"
