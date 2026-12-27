"""Bank layouts and the rows read with them: FIN-01, 03 to 05, 10, 16, 17 and 20.

All rows are invented.
"""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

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
from transaction_classification.core.same_rows import row_keys
from transaction_classification.core.types import TypeSource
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
            "cleaned": one.cleaned_text,
            "bank_payee": one.bank_payee,
            "bank_category": one.bank_category,
            "type": one.type_decision.type,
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


# --- FIN-10 and FIN-16: the type of each row


def types(key: str, *lines: str) -> list[tuple[str, TypeSource]]:
    """Read invented rows with a shipped layout and return the type and its source of each."""
    (profile,) = (one for one in SHIPPED if one.key == key)
    source = read("\n".join([",".join(profile.header), *lines]))
    result = to_transactions(source, profile, Currency.CAD)
    assert not result.invalid
    return [(one.type_decision.type, one.type_decision.source) for one in result.transactions]


PATTERN, FALLBACK = TypeSource.PROFILE_PATTERN, TypeSource.FALLBACK

SIMPLII = {
    "card payment, Mastercard": (
        "INTERNET BILL PAYMENT MASTERCARD EXAMPLE",
        "out",
        "transfer_candidate",
        PATTERN,
    ),
    "card payment, Visa": (
        " INTERNET BILL PAYMENT VISA EXAMPLE",
        "out",
        "transfer_candidate",
        PATTERN,
    ),
    "other bill payment": ("INTERNET BILL PAYMENT EXAMPLE HYDRO", "out", "expense", FALLBACK),
    "cash withdrawal": ("ABM WITHDRAWAL EXAMPLE", "out", "transfer_candidate", PATTERN),
    "cash deposit": ("ABM DEPOSIT EXAMPLE", "in", "transfer_candidate", PATTERN),
    "money sent to a person": (
        " INTERAC E-TRANSFER SEND Sample Person",
        "out",
        "transfer_candidate",
        PATTERN,
    ),
    "money from a person": (
        " INTERAC E-TRANSFER RECEIVE Sample Person",
        "in",
        "transfer_candidate",
        PATTERN,
    ),
    "refund": ("POS REFUND EXAMPLE SHOP", "in", "refund", PATTERN),
    "return": ("RETAIL PURCHASE RETURN EXAMPLE SHOP", "in", "refund", PATTERN),
    "reversed payment": ("CURRENT CREDIT ADJUSTMENT", "in", "refund", PATTERN),
    "reversed automatic payment": (
        "CURRENT CREDIT ADJUSTMENT EFT REVERSAL EXAMPLE LENDER",
        "in",
        "refund",
        PATTERN,
    ),
    "automatic payment": (
        "MISCELLANEOUS PAYMENTS EFT EXAMPLE LENDER INC. CHEQUE",
        "out",
        "expense",
        FALLBACK,
    ),
    "automatic payment to an insurer": (
        "INSURANCE EFT EXAMPLE MUTUAL CHEQUE",
        "out",
        "expense",
        FALLBACK,
    ),
    "fee": ("NSF FEE", "out", "fee", PATTERN),
    "interest": ("INTEREST", "in", "income", PATTERN),
    "purchase": ("POS MERCHANDISE EXAMPLE GROCER", "out", "expense", FALLBACK),
    "other money in": ("EXAMPLE EMPLOYER PAY", "in", "income", FALLBACK),
}


@pytest.mark.parametrize(("text", "direction", "expected", "source"), SIMPLII.values(), ids=SIMPLII)
def test_a_simplii_row_gets_its_type(
    text: str, direction: str, expected: str, source: TypeSource
) -> None:
    amounts = "12.34," if direction == "out" else ",12.34"

    assert types("simplii-bank-csv", f"10/02/2026,{text},{amounts}") == [(expected, source)]


USAA = {
    "own transfer": ("USAA FUNDS TRANSFER DB", "Transfer", "-1.00", "transfer_candidate", PATTERN),
    "rebate of a cash machine fee": (
        "ATM REBATE",
        "Atm Fee",
        "1.00",
        "transfer_candidate",
        PATTERN,
    ),
    "money sent to a person": (
        "Zelle to Sample Person",
        "Uncategorized",
        "-1.00",
        "transfer_candidate",
        PATTERN,
    ),
    "money from a person": (
        "Zelle from Sample Person",
        "Uncategorized",
        "1.00",
        "transfer_candidate",
        PATTERN,
    ),
    "mobile deposit": ("DEPOSIT@MOBILE", "Income", "1.00", "unknown", PATTERN),
    "cash withdrawal": ("90000001 SAMPLE ST", "Cash", "-1.00", "transfer_candidate", PATTERN),
    "card payment": (
        "EXAMPLE CARD PAYMENT",
        "Credit Card Payment",
        "-1.00",
        "transfer_candidate",
        PATTERN,
    ),
    "pay": ("EXAMPLE EMPLOYER", "Paycheck", "1.00", "income", PATTERN),
    "interest": ("INTEREST PAID", "Interest Income", "1.00", "income", PATTERN),
    "money out with an income category": (
        "EXAMPLE EMPLOYER",
        "Income",
        "-1.00",
        "expense",
        FALLBACK,
    ),
    "purchase that the bank calls a transfer": (
        "EXAMPLE SHOP",
        "Transfer",
        "-1.00",
        "expense",
        FALLBACK,
    ),
    "purchase": ("EXAMPLE PETS #100", "Pet Food & Supplies", "-1.00", "expense", FALLBACK),
    "merchant refund (OD-23)": (
        "EXAMPLE PETS #100",
        "Pet Food & Supplies",
        "1.00",
        "unknown",
        FALLBACK,
    ),
    "no category": ("EXAMPLE CASH", "Category Pending", "-1.00", "expense", FALLBACK),
}


@pytest.mark.parametrize(
    ("text", "category", "amount", "expected", "source"), USAA.values(), ids=USAA
)
def test_a_usaa_row_gets_its_type(
    text: str, category: str, amount: str, expected: str, source: TypeSource
) -> None:
    row = f"2026-12-08,Example,{text},{category},{amount},Posted"

    assert types("usaa-bank-csv", row) == [(expected, source)]


def test_the_shipped_layouts_know_which_rows_to_ask_about() -> None:
    """OD-37 and FIN-27. A pattern says so only if its layout does."""
    asks = {
        profile.key: [one.value for one in profile.patterns if one.asks_each_time]
        for profile in SHIPPED
    }

    assert asks == {
        "simplii-bank-csv": ["INTERAC E-TRANSFER RECEIVE", "INTERAC E-TRANSFER SEND"],
        "usaa-bank-csv": ["Zelle", "DEPOSIT@MOBILE"],
    }


def test_the_shipped_layouts_suggest_a_person_for_payments_between_people() -> None:
    """The owner decided on 2026-12-24. Phone deposits suggest no kind."""
    suggested = {
        profile.key: {one.value: one.suggested_kind for one in profile.patterns}
        for profile in SHIPPED
    }

    assert {
        key: {value for value, kind in kinds.items() if kind == "person"}
        for key, kinds in suggested.items()
    } == {
        "simplii-bank-csv": {"INTERAC E-TRANSFER RECEIVE", "INTERAC E-TRANSFER SEND"},
        "usaa-bank-csv": {"Zelle"},
    }


def test_a_pattern_has_only_one_of_the_two_kinds() -> None:
    """One decides the payee, the other only fills in the form. The message says so."""
    both = {**pattern(), "payee_kind": "cash", "suggested_kind": "person"}
    with pytest.raises(ValidationError, match="cannot have both payee_kind") as error:
        ImportProfile.model_validate({**SIGNED, "type_patterns": [both]})
    assert "suggested_kind, which only fills in the form" in str(error.value)


def test_the_shipped_layouts_know_which_rows_are_about_cash() -> None:
    cash = {
        profile.key: [one.value for one in profile.patterns if one.is_cash] for profile in SHIPPED
    }

    assert cash == {
        "simplii-bank-csv": ["ABM DEPOSIT", "ABM WITHDRAWAL"],
        "usaa-bank-csv": ["ATM REBATE", "Cash"],
    }


def test_a_layout_without_patterns_assumes_spending_and_does_not_know_money_in() -> None:
    result = rows(SIGNED, "01/02/2026,SHOP,-1.00,Done", "01/02/2026,SHOP,1.00,Done")

    assert [(one.type_decision.type, one.type_decision.source) for one in result.transactions] == [
        ("expense", FALLBACK),
        ("unknown", FALLBACK),
    ]


def test_the_patterns_of_a_layout_are_used_in_their_order() -> None:
    profile = {
        **with_columns(SIGNED, bank_category={"name": "Group"}),
        "header": ["Day", "Text", "Sum", "State", "Group"],
        "type_patterns": [
            pattern("bank_category", "eq", "Moves", "transfer_candidate"),
            {**pattern(value="SHOP", type="fee"), "direction": "money_out"},
            pattern(value="SHOP", type="refund"),
        ],
        "type_fallback": {"money_out": "unknown", "money_in": "income"},
    }
    result = rows(
        profile,
        "01/02/2026,SHOP,-1.00,Done,Moves",
        "01/02/2026,SHOP,-1.00,Done,",
        "01/02/2026,SHOP,1.00,Done,",
        "01/02/2026,OTHER,-1.00,Done,",
        "01/02/2026,OTHER,1.00,Done,",
        "01/02/2026,SHOP,0.00,Done,Moves",
    )

    assert [one.type_decision.type for one in result.transactions] == [
        "transfer_candidate",
        "fee",
        "refund",
        "unknown",
        "income",
        "unknown",
    ]


def test_a_value_that_means_no_category_fits_no_pattern() -> None:
    profile = {
        **with_columns(SIGNED, bank_category={"name": "Group", "empty_values": ["Moves"]}),
        "header": ["Day", "Text", "Sum", "State", "Group"],
        "type_patterns": [pattern("bank_category", "eq", "Moves", "transfer_candidate")],
    }
    (one,) = rows(profile, "01/02/2026,SHOP,-1.00,Done,Moves").transactions

    assert (one.bank_category, one.type_decision.type) == (None, "expense")


def test_the_type_is_not_part_of_what_identifies_a_row() -> None:
    """The transaction number must not change when a layout gets a new pattern (Export Design 3)."""
    plain = rows(SIGNED, "01/02/2026,SHOP REFUND,1.00,Done")
    with_pattern = rows(
        {**SIGNED, "type_patterns": [pattern()]}, "01/02/2026,SHOP REFUND,1.00,Done"
    )

    assert row_keys(plain.transactions) == row_keys(with_pattern.transactions)
    assert plain.transactions[0].type_decision != with_pattern.transactions[0].type_decision


# --- What a profile may contain


def with_columns(profile: dict[str, Any], **changes: object) -> dict[str, Any]:
    columns = {**profile["columns"], **changes}
    return {**profile, "columns": {role: one for role, one in columns.items() if one is not None}}


def pattern(
    field: str = "original_description",
    op: str = "starts_with",
    value: str = "SHOP REFUND",
    type: str = "refund",  # noqa: A002 - the name in the profile file
) -> dict[str, str]:
    return {"field": field, "op": op, "value": value, "type": type}


def cleaned_up(**cleanup: object) -> dict[str, Any]:
    return {**SIGNED, "text_cleanup": cleanup}


WRONG = {
    "newer version": ({**SIGNED, "schema_version": 2}, "schema_version"),
    "no version": ({k: v for k, v in SIGNED.items() if k != "schema_version"}, "schema_version"),
    "unknown field": ({**SIGNED, "payee_patterns": []}, "payee_patterns"),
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
    "pattern for another payee than cash": (
        {**SIGNED, "type_patterns": [{**pattern(), "payee_kind": "person"}]},
        "payee_kind",
    ),
    "suggested kind that is not a person": (
        {**SIGNED, "type_patterns": [{**pattern(), "suggested_kind": "cash"}]},
        "suggested_kind",
    ),
    "ask each time is no yes or no": (
        {**SIGNED, "type_patterns": [{**pattern(), "ask_each_time": "yes"}]},
        "ask_each_time",
    ),
    "pattern on a missing category": (
        {**SIGNED, "type_patterns": [pattern("bank_category", "eq", "Cash")]},
        "no column has it",
    ),
    "pattern with an amount": (
        {**SIGNED, "type_patterns": [pattern(value="PAYMENT 12.50")]},
        "type_patterns.0",
    ),
    "pattern with a date": (
        {**SIGNED, "type_patterns": [pattern(value="FEE 12/31/2026")]},
        "type_patterns.0",
    ),
    "pattern with an account number": (
        {**SIGNED, "type_patterns": [pattern(value="TRANSFER TO 12345")]},
        "type_patterns.0",
    ),
    "pattern with a split account number": (
        {**SIGNED, "type_patterns": [pattern(value="TRANSFER TO 12-345")]},
        "type_patterns.0",
    ),
    "empty pattern": ({**SIGNED, "type_patterns": [pattern(value=" ")]}, "type_patterns.0.value"),
    "long pattern": (
        {**SIGNED, "type_patterns": [pattern(value="A" * 101)]},
        "type_patterns.0.value",
    ),
    "pattern with code": (
        {**SIGNED, "type_patterns": [pattern("original_description", "regex", "^SHOP")]},
        "type_patterns.0.op",
    ),
    "pattern on another field": (
        {**SIGNED, "type_patterns": [pattern("bank_payee", "eq", "Shop")]},
        "type_patterns.0.field",
    ),
    "unknown type": (
        {**SIGNED, "type_patterns": [pattern(type="salary")]},
        "type_patterns.0.type",
    ),
    "unknown direction": (
        {**SIGNED, "type_patterns": [{**pattern(), "direction": "both"}]},
        "type_patterns.0.direction",
    ),
    "unknown pattern detail": (
        {**SIGNED, "type_patterns": [{**pattern(), "payee": "Cash"}]},
        "type_patterns.0.payee",
    ),
    "too many patterns": ({**SIGNED, "type_patterns": [pattern()] * 101}, "type_patterns"),
    "unknown fallback": (
        {**SIGNED, "type_fallback": {"money_out": "spending", "money_in": "unknown"}},
        "type_fallback.money_out",
    ),
    "unknown fallback detail": (
        {**SIGNED, "type_fallback": {"zero": "unknown"}},
        "type_fallback.zero",
    ),
    "unknown cleanup": (cleaned_up(remove_everywhere=["A"]), "text_cleanup.remove_everywhere"),
    "unknown reference": (cleaned_up(references=["regex"]), "text_cleanup.references.0"),
    "private word at the start": (
        cleaned_up(remove_at_start=["PAYMENT 12345"]),
        "text_cleanup.remove_at_start.0",
    ),
    "private word at the end": (
        cleaned_up(remove_at_end=[{"words": "12/31/2026", "after": ["PAYMENT"]}]),
        "text_cleanup.remove_at_end.0.words",
    ),
    "private beginning": (
        cleaned_up(remove_at_end=[{"words": "CHECK", "after": ["PAYMENT 12.50"]}]),
        "text_cleanup.remove_at_end.0.after.0",
    ),
    "end without a beginning": (
        cleaned_up(remove_at_end=[{"words": "CHECK", "after": []}]),
        "text_cleanup.remove_at_end.0.after",
    ),
    "too many words at the start": (
        cleaned_up(remove_at_start=["A"] * 101),
        "text_cleanup.remove_at_start",
    ),
    "positions for every text": (
        cleaned_up(fixed_positions=[{"name_length": 25, "capitals_at_end": 2}]),
        "needs a length or a marker",
    ),
    "name as long as the text": (
        cleaned_up(fixed_positions=[{"name_length": 40, "length": 40}]),
        "as long as the whole text",
    ),
    "marker inside the name": (
        cleaned_up(fixed_positions=[{"name_length": 16, "marker": {"position": 16, "text": "*"}}]),
        "inside the name",
    ),
    "city inside the name": (
        cleaned_up(
            fixed_positions=[
                {"name_length": 25, "length": 40, "city": {"position": 25, "length": 13}}
            ]
        ),
        "the city is inside the name",
    ),
    "city behind the end": (
        cleaned_up(
            fixed_positions=[
                {"name_length": 25, "length": 40, "city": {"position": 26, "length": 16}}
            ]
        ),
        "the city is longer than the text",
    ),
    "private marker": (
        cleaned_up(
            fixed_positions=[{"name_length": 16, "marker": {"position": 29, "text": "12345"}}]
        ),
        "text_cleanup.fixed_positions.0.marker.text",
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
