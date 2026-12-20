"""Bank layouts and the rows read with them: FIN-01, 03 to 05, 17 and 20. All rows are invented."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.profile_files import (
    ProfileFileError,
    load_import_profiles,
)
from transaction_classification.application.bank_rows import (
    BankFile,
    ProfileDoesNotFitError,
    to_transactions,
)
from transaction_classification.application.profiles import ImportProfile, matching_profiles
from transaction_classification.application.reading import ReadOptions, SourceFile
from transaction_classification.application.settings import Currency
from transaction_classification.main import PACKS_FOLDER

FILES = Path(__file__).parents[2] / "fixtures" / "synthetic" / "bank-files"
SHIPPED = load_import_profiles(PACKS_FOLDER)

# Everything that a layout can say about how a file is written. Positive amounts are money out.
OTHER_WAY: dict[str, Any] = {
    "schema_version": 1,
    "key": "example-other-way",
    "name": "Example Card",
    "format_key": "csv",
    "encoding": "windows-1252",
    "delimiter": ";",
    "decimal_character": ",",
    "lines_before_header": 2,
    "header": ["Tag", "Text", "Betrag"],
    "columns": {
        "transaction_date": {"name": "Tag", "format": "DD.MM.YYYY"},
        "original_description": {"name": "Text"},
        "amount": {"name": "Betrag", "money_out": "positive"},
    },
}

# Two small layouts without a real bank: one signed column, and one column for each direction.
SIGNED: dict[str, Any] = {
    "schema_version": 1,
    "key": "example-signed",
    "name": "Example Signed",
    "format_key": "csv",
    "header": ["Day", "Text", "Sum", "State"],
    "columns": {
        "transaction_date": {"name": "Day", "format": "DD/MM/YYYY"},
        "original_description": {"name": "Text"},
        "amount": {"name": "Sum", "money_out": "negative"},
        "status": {"name": "State", "import": ["Done"], "skip": ["Open"]},
    },
}
SEPARATE: dict[str, Any] = {
    **SIGNED,
    "key": "example-separate",
    "header": ["Day", "Text", "Out", "In"],
    "columns": {
        "transaction_date": {"name": "Day", "format": "DD/MM/YYYY"},
        "original_description": {"name": "Text"},
        "money_out": {"name": "Out"},
        "money_in": {"name": "In"},
    },
}


def read(text: str | bytes) -> SourceFile:
    content = text.encode() if isinstance(text, str) else text
    return CsvReader().read(content, ReadOptions())


def rows(profile: dict[str, Any], *lines: str, currency: Currency = Currency.CAD) -> BankFile:
    text = "\n".join([",".join(profile["header"]), *lines])
    return to_transactions(read(text), ImportProfile.model_validate(profile), currency)


# --- The shipped profiles


def test_every_profile_has_an_invented_file() -> None:
    keys = {profile.key for profile in SHIPPED}

    assert {file.stem for file in FILES.glob("*.csv")} == keys
    assert {file.stem for file in FILES.glob("*.json")} == keys


@pytest.mark.parametrize("profile", SHIPPED, ids=lambda profile: profile.key)
def test_a_shipped_profile_reads_its_file(profile: ImportProfile) -> None:
    """The expected results are written by hand, never by the program."""
    expected = json.loads((FILES / f"{profile.key}.json").read_text(encoding="utf-8"))
    source = read((FILES / f"{profile.key}.csv").read_bytes())

    assert matching_profiles(source.header, SHIPPED) == (profile,)
    result = to_transactions(source, profile, Currency(expected["currency_code"]))

    assert [
        {
            "line": one.line,
            "date": one.date.isoformat(),
            "amount": str(one.amount),
            "currency_code": one.currency_code,
            "text": one.original_text,
            "bank_payee": one.bank_payee,
            "bank_category": one.bank_category,
        }
        for one in result.transactions
    ] == [
        {
            "bank_payee": None,
            "bank_category": None,
            "currency_code": expected["currency_code"],
            **one,
        }
        for one in expected["transactions"]
    ]
    assert list(result.skipped) == expected["skipped"]
    assert [
        {"line": one.line, "problem": one.problem, "column": one.column} for one in result.invalid
    ] == expected["invalid"]
    found = len(result.transactions) + len(result.skipped) + len(result.invalid)
    assert 1 + found + source.empty_lines == expected["lines"]


# --- FIN-20: recognizing a file


@pytest.mark.parametrize("profile", SHIPPED, ids=lambda profile: profile.key)
def test_a_changed_header_is_never_read_with_the_old_profile(profile: ImportProfile) -> None:
    header = profile.header
    loud = tuple(f"  {name.upper()} " for name in header)
    assert matching_profiles(loud, SHIPPED) == (profile,)

    for changed in (
        header[::-1],
        header[:-1],
        (*header, "New"),
        (*header, ""),
        ("Renamed", *header[1:]),
        (),
    ):
        assert matching_profiles(changed, SHIPPED) == ()
        with pytest.raises(ProfileDoesNotFitError):
            to_transactions(SourceFile(changed, (), (), 0), profile, Currency.CAD)


def test_two_profiles_for_one_header_are_both_offered() -> None:
    first = ImportProfile.model_validate(SIGNED)
    second = ImportProfile.model_validate({**SIGNED, "key": "second"})

    assert matching_profiles(first.header, (first, second)) == (first, second)


# --- FIN-01, 03, 04, 17: from row to transaction


def test_money_out_is_negative_in_both_layouts() -> None:
    signed = rows(SIGNED, "01/02/2026,A,-5.00,Done", "01/02/2026,B,5.00,Done")
    separate = rows(SEPARATE, "01/02/2026,A,5.00,", "01/02/2026,B,,5.00")

    for result in (signed, separate):
        assert [one.amount for one in result.transactions] == [Decimal("-5.00"), Decimal("5.00")]


@pytest.mark.parametrize(
    ("amounts", "problem", "column"),
    [
        (",", "not_one_amount", "Out"),
        ("1.00,1.00", "not_one_amount", "Out"),
        ("0.00,1.00", "not_one_amount", "Out"),
        ("-1.00,", "unexpected_sign", "Out"),
        (",+1.00", "unexpected_sign", "In"),
        (",1.001", "too_many_decimals", "In"),
        ("abc,", "not_an_amount", "Out"),
    ],
)
def test_separate_columns_have_exactly_one_plain_amount(
    amounts: str, problem: str, column: str
) -> None:
    result = rows(SEPARATE, f"01/02/2026,A,{amounts}")

    assert result.transactions == ()
    assert [(one.problem, one.column) for one in result.invalid] == [(problem, column)]


@pytest.mark.parametrize("currency", list(Currency))
def test_the_currency_is_the_one_of_the_account(currency: Currency) -> None:
    (one,) = rows(SIGNED, "01/02/2026,9.00 USD@1.40,-12.60,Done", currency=currency).transactions

    assert (str(one.amount), one.currency_code) == ("-12.60", currency.value)


def test_the_profile_decides_how_a_date_is_read() -> None:
    american = json.loads(json.dumps(SIGNED).replace("DD/MM/YYYY", "MM/DD/YYYY"))

    (one,) = rows(SIGNED, "01/02/2026,A,1.00,Done").transactions
    (other,) = rows(american, "01/02/2026,A,1.00,Done").transactions

    assert (one.date.isoformat(), other.date.isoformat()) == ("2026-02-01", "2026-01-02")


def test_a_pending_row_is_skipped_even_if_it_is_incomplete() -> None:
    result = rows(SIGNED, ",,,Open", "01/02/2026,A,1.00, Done ", "01/02/2026,A,1.00,done")

    assert result.skipped == (2,)
    assert [one.line for one in result.transactions] == [3]
    assert [(one.line, one.problem) for one in result.invalid] == [(4, "unknown_status")]


def test_a_file_written_in_another_way_is_read_as_the_layout_says() -> None:
    profile = ImportProfile.model_validate(OTHER_WAY)
    text = (
        "Example Bank; Überblick\n\nTag;Text;Betrag\n"
        "01.02.2026;CAFÉ, MÜNCHEN;1234,56\n"
        "02.02.2026;REFUND;-5\n"
        "03.02.2026;NOTHING;0,00\n"
        "04.02.2026;OTHER STYLE;1.234,56\n"
        "05.02.2026;OTHER STYLE;5.00\n"
    )

    source = CsvReader().read(text.encode("windows-1252"), profile.read_options)
    result = to_transactions(source, profile, Currency.EUR)

    assert [(one.line, str(one.amount), one.original_text) for one in result.transactions] == [
        (4, "-1234.56", "CAFÉ, MÜNCHEN"),
        (5, "5.00", "REFUND"),
        (6, "0.00", "NOTHING"),
    ]
    assert [(one.line, one.problem) for one in result.invalid] == [
        (7, "not_an_amount"),
        (8, "not_an_amount"),
    ]


def test_a_transaction_does_not_show_its_content() -> None:
    result = rows(SIGNED, "01/02/2026,PRIVATE,-1234.56,Done", "01/02/2026,PRIVATE,PRIVATE,Done")

    assert len(result.transactions) == len(result.invalid) == 1
    for private in ("PRIVATE", "1234", "2026"):
        assert private not in repr(result)


# --- What a profile may contain


def with_columns(profile: dict[str, Any], **changes: object) -> dict[str, Any]:
    columns = {**profile["columns"], **changes}
    return {**profile, "columns": {role: one for role, one in columns.items() if one is not None}}


WRONG = {
    "newer version": ({**SIGNED, "schema_version": 2}, "schema_version"),
    "no version": ({k: v for k, v in SIGNED.items() if k != "schema_version"}, "schema_version"),
    "unknown field": ({**SIGNED, "type_patterns": []}, "type_patterns"),
    "unknown role": (with_columns(SIGNED, value_date={"name": "Day"}), "columns.value_date"),
    "unknown detail": (
        with_columns(SIGNED, original_description={"name": "Text", "layouts": []}),
        "columns.original_description.layouts",
    ),
    "unknown date format": (
        with_columns(SIGNED, transaction_date={"name": "Day", "format": "DD/MM/YY"}),
        "columns.transaction_date.format",
    ),
    "other file format": ({**SIGNED, "format_key": "ofx"}, "format_key"),
    "bad key": ({**SIGNED, "key": "../example"}, "key"),
    "no text": (with_columns(SIGNED, original_description=None), "columns.original_description"),
    "no amount": (with_columns(SIGNED, amount=None), "either amount, or both"),
    "only money out": (with_columns(SEPARATE, money_in=None), "either amount, or both"),
    "both layouts": (
        with_columns(
            {**SEPARATE, "header": ["Day", "Text", "Out", "In", "Sum"]},
            amount={"name": "Sum", "money_out": "negative"},
        ),
        "either amount, or both",
    ),
    "column not in header": (
        with_columns(SIGNED, bank_payee={"name": "Payee"}),
        "not in the header",
    ),
    "column used twice": (with_columns(SIGNED, bank_payee={"name": " text "}), "used twice"),
    "repeated header": ({**SIGNED, "header": ["Day", "Text", "Sum", "State", "day"]}, "same name"),
    "status in both lists": (
        with_columns(SIGNED, status={"name": "State", "import": ["Done"], "skip": ["Done"]}),
        "imported and skipped",
    ),
    "no name": ({k: v for k, v in SIGNED.items() if k != "name"}, "name"),
    "empty name": ({**SIGNED, "name": " "}, "name"),
    "unknown encoding": ({**SIGNED, "encoding": "utf-16"}, "encoding"),
    "unknown delimiter": ({**SIGNED, "delimiter": ":"}, "delimiter"),
    "unknown decimal character": ({**SIGNED, "decimal_character": "'"}, "decimal_character"),
    "too many lines before the header": (
        {**SIGNED, "lines_before_header": 51},
        "lines_before_header",
    ),
    "unclear sign": (
        with_columns(SIGNED, amount={"name": "Sum", "money_out": "both"}),
        "columns.amount.money_out",
    ),
    "too many status values": (
        with_columns(SIGNED, status={"name": "State", "import": [f"Done {n}" for n in range(11)]}),
        "columns.status.import",
    ),
    "long status to skip": (
        with_columns(SIGNED, status={"name": "State", "import": ["Done"], "skip": ["A" * 41]}),
        "columns.status.skip",
    ),
    "long empty category": (
        with_columns(SIGNED, bank_category={"name": "State", "empty_values": ["A" * 41]}),
        "columns.bank_category.empty_values",
    ),
    "nothing to import": (
        with_columns(SIGNED, status={"name": "State", "import": [], "skip": ["Open"]}),
        "columns.status.import",
    ),
}


def packs_with(folder: Path, name: str, content: str) -> Path:
    (folder / "import-profiles").mkdir()
    (folder / "import-profiles" / name).write_text(content, encoding="utf-8")
    return folder


@pytest.mark.parametrize("profile", [SIGNED, SEPARATE], ids=["signed", "separate"])
def test_the_examples_are_right(tmp_path: Path, profile: dict[str, Any]) -> None:
    packs = packs_with(tmp_path, f"{profile['key']}.json", json.dumps(profile))

    assert load_import_profiles(packs) == (ImportProfile.model_validate(profile),)


@pytest.mark.parametrize(("profile", "reason"), WRONG.values(), ids=WRONG)
def test_a_wrong_profile_is_refused_with_its_reason(
    tmp_path: Path, profile: dict[str, Any], reason: str
) -> None:
    packs = packs_with(tmp_path, "example-signed.json", json.dumps(profile))

    with pytest.raises(ProfileFileError) as error:
        load_import_profiles(packs)

    assert "example-signed.json" in str(error.value)
    assert reason in str(error.value)


@pytest.mark.parametrize(
    "header",
    [
        ["Day", "Text", "Sum", "State", ""],
        ["", "Day", "", "Text", "Sum", "State", " "],
        ["Day", "Text", "Sum", "State", "Note", "note"],
    ],
)
def test_columns_that_are_not_used_may_have_no_name_or_the_same(header: list[str]) -> None:
    profile = ImportProfile.model_validate({**SIGNED, "header": header})

    assert profile.matches(tuple(header))
    assert not profile.matches(tuple(header[:-1]))
    values = {"Day": "01/02/2026", "Text": "A", "Sum": "-1.00", "State": "Done"}
    row = ",".join(values.get(name.strip(), "") for name in header)
    result = to_transactions(read(f"{','.join(header)}\n{row}"), profile, Currency.CAD)
    assert [str(one.amount) for one in result.transactions] == ["-1.00"]


@pytest.mark.parametrize(
    "value",
    [
        "12/31/2026",
        "2026-12-31",
        "31.12.26",
        "2026-12-31T10:00Z",
        "41.23",
        "-5",
        "$1,234.56",
        "41,23 EUR",
        "POS 9.00 USD@1.40000000",
        "20261231",
        "****1234",
    ],
)
def test_a_transaction_is_never_taken_for_the_header(tmp_path: Path, value: str) -> None:
    """A file without a header would otherwise put its first row into the saved layout."""
    profile = {**SIGNED, "header": [*SIGNED["header"], value]}

    with pytest.raises(ProfileFileError, match="looks like a transaction") as error:
        load_import_profiles(packs_with(tmp_path, "example-signed.json", json.dumps(profile)))

    assert value not in str(error.value)


@pytest.mark.parametrize(
    "name", ["Address 2", "Amount (CAD)", "Memo/Notes", "1st Text", "Betrag €"]
)
def test_unusual_column_names_are_allowed(name: str) -> None:
    ImportProfile.model_validate({**SIGNED, "header": [*SIGNED["header"], name]})


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("other-name.json", json.dumps(SIGNED)),
        ("example-signed.json", "{"),
        ("example-signed.json", json.dumps(SIGNED).replace('"key"', '"key": "first", "key"')),
    ],
)
def test_a_wrong_file_is_refused(tmp_path: Path, name: str, content: str) -> None:
    with pytest.raises(ProfileFileError, match=name):
        load_import_profiles(packs_with(tmp_path, name, content))


def test_a_missing_folder_is_noticed(tmp_path: Path) -> None:
    with pytest.raises(ProfileFileError):
        load_import_profiles(tmp_path)
