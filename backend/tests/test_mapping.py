"""Trying a layout on a file before it is saved: FIN-04 and FIN-20. All rows are invented."""

from typing import Any

import pytest

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.application.mapping import (
    ROWS_SHOWN,
    Draft,
    Preview,
    preview,
    suggest_roles,
)
from transaction_classification.application.reading import FileProblem, ReadOptions
from transaction_classification.application.settings import Currency
from transaction_classification.core.values import DateFormat

SEMICOLONS = ReadOptions(delimiter=";")
CARD = "Tag;Text;Betrag;\n01.02.2026;CAFÉ;12,50;\n02.02.2026;REFUND;-2,00;\n"
COLUMNS: dict[str, Any] = {
    "transaction_date": {"name": "Tag", "format": "DD.MM.YYYY"},
    "original_description": {"name": "Text"},
    "amount": {"name": "Betrag", "money_out": "positive"},
}


def try_on(
    text: str | bytes,
    options: ReadOptions = SEMICOLONS,
    columns: dict[str, Any] | None = None,
    currency: Currency | None = Currency.EUR,
    decimal_character: str = ",",
) -> Preview:
    content = text.encode() if isinstance(text, str) else text
    draft = Draft(options, decimal_character, columns)  # type: ignore[arg-type]
    return preview(CsvReader(), content, draft, currency)


def test_without_columns_the_file_is_shown_as_it_is() -> None:
    found = try_on(CARD)

    assert found.problem is None
    assert found.header == ("Tag", "Text", "Betrag", "")
    assert [(row.line, row.values) for row in found.first_rows] == [
        (2, ("01.02.2026", "CAFÉ", "12,50", "")),
        (3, ("02.02.2026", "REFUND", "-2,00", "")),
    ]
    assert (found.rows, found.unreadable, found.empty_lines) == (2, 0, 0)
    assert (found.layout_problems, found.content, found.totals) == ((), None, None)


def test_a_complete_draft_shows_the_transactions_and_totals() -> None:
    found = try_on(CARD + "03.02.2026;BAD;1.5;\n", columns=COLUMNS)

    assert found.layout_problems == ()
    assert found.content is not None
    assert [(one.line, str(one.amount)) for one in found.content.transactions] == [
        (2, "-12.50"),
        (3, "2.00"),
    ]
    assert [(one.line, one.problem, one.column) for one in found.content.invalid] == [
        (4, "not_an_amount", "Betrag")
    ]
    assert found.totals is not None
    totals = found.totals
    assert (totals.currency_code, totals.transactions) == ("EUR", 2)
    assert (str(totals.money_in), str(totals.money_out)) == ("2.00", "-12.50")


def test_without_an_account_amounts_are_not_read() -> None:
    found = try_on(CARD, columns=COLUMNS, currency=None)

    assert (found.layout_problems, found.content, found.totals) == ((), None, None)


@pytest.mark.parametrize(
    ("columns", "field", "code"),
    [
        ({}, "columns.transaction_date", "missing"),
        ({**COLUMNS, "amount": None}, "columns", "value_error"),
        (
            {**COLUMNS, "amount": {"name": "Betrag", "money_out": "?"}},
            "columns.amount.money_out",
            "literal_error",
        ),
        ({**COLUMNS, "original_description": {"name": "Missing"}}, "", "value_error"),
        ({**COLUMNS, "bank_payee": {"name": "Text"}}, "", "value_error"),
        ({**COLUMNS, "unknown": {}}, "columns.unknown", "extra_forbidden"),
    ],
)
def test_an_incomplete_draft_says_what_is_missing(
    columns: dict[str, Any], field: str, code: str
) -> None:
    found = try_on(CARD, columns={k: v for k, v in columns.items() if v is not None})

    assert (field, code) in {(one.field, one.code) for one in found.layout_problems}
    assert (found.content, found.totals) == (None, None)
    assert found.header  # the file is still shown


@pytest.mark.parametrize(
    ("content", "options", "problem"),
    [
        (CARD.encode("windows-1252"), SEMICOLONS, FileProblem.NOT_UTF8),
        (CARD.encode(), ReadOptions(";", "windows-1252"), FileProblem.WRONG_ENCODING),
        (b'"Tag;Text\n1;2\n', SEMICOLONS, FileProblem.BROKEN_HEADER),
        (CARD.encode(), ReadOptions(";", lines_before_header=3), FileProblem.EMPTY_FILE),
    ],
)
def test_a_way_of_reading_that_does_not_fit_is_explained(
    content: bytes, options: ReadOptions, problem: FileProblem
) -> None:
    found = try_on(content, options, COLUMNS)

    assert found.problem is problem
    assert (found.header, found.first_rows, found.content) == ((), (), None)


def test_the_same_file_read_in_another_way() -> None:
    text = "Example Bank; Account\n" + CARD
    options = ReadOptions(";", "windows-1252", lines_before_header=1)

    found = try_on(text.encode("windows-1252"), options, COLUMNS)

    assert found.header == ("Tag", "Text", "Betrag", "")
    assert found.content is not None
    assert [one.original_text for one in found.content.transactions] == ["CAFÉ", "REFUND"]


def test_only_the_first_rows_are_shown_but_all_are_counted() -> None:
    rows = "".join(f"{day:02d}.01.2026;ROW {day};1,00;\n" for day in range(1, 31))

    found = try_on("Tag;Text;Betrag;\n" + rows, columns=COLUMNS)

    assert len(found.first_rows) == ROWS_SHOWN
    assert found.totals is not None
    assert found.rows == found.totals.transactions == 30


# --- FIN-04: dates are never guessed


@pytest.mark.parametrize(
    ("dates", "expected"),
    [
        (["13/02/2026", "01/02/2026"], ["DD/MM/YYYY"]),
        (["02/13/2026", "02/01/2026"], ["MM/DD/YYYY"]),
        (["01/02/2026", "02/03/2026"], ["MM/DD/YYYY", "DD/MM/YYYY"]),
        (["2026-02-01", ""], ["YYYY-MM-DD"]),
        (["01.02.2026", "13.02.2026"], ["DD.MM.YYYY"]),
        (["13/02/2026", "02/13/2026"], []),
        (["Feb 1, 2026"], []),
        ([""], []),
    ],
)
def test_every_date_format_that_fits_all_dates_is_offered(
    dates: list[str], expected: list[str]
) -> None:
    rows = "".join(f"{one};TEXT;1,00;\n" for one in dates)

    found = try_on("Date;Text;Betrag;\n" + rows)

    assert found.date_formats == tuple(DateFormat(one) for one in expected)


def test_two_columns_of_the_same_name_offer_no_date_format() -> None:
    found = try_on("Date;Date;Text\n2026-02-01;01.02.2026;A\n")

    assert found.date_formats == ()


def test_the_chosen_date_column_is_checked_instead_of_the_suggested_one() -> None:
    text = "Date;Booked;Text\n2026-02-01;01.02.2026;A\n"
    columns = {"transaction_date": {"name": "Booked", "format": "DD.MM.YYYY"}}

    assert try_on(text).date_formats == (DateFormat.YEAR_MONTH_DAY,)
    assert try_on(text, columns=columns).date_formats == (DateFormat.DAY_MONTH_YEAR_DOTS,)


# --- Suggestions and a missing header


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (
            ("Date", "Transaction Details", "Funds Out", "Funds In"),
            {
                "transaction_date": "Date",
                "original_description": "Transaction Details",
                "money_out": "Funds Out",
                "money_in": "Funds In",
            },
        ),
        (
            ("Date", "Description", "Original Description", "Category", "Amount", "Status"),
            {
                "transaction_date": "Date",
                "original_description": "Original Description",
                "bank_payee": "Description",
                "bank_category": "Category",
                "amount": "Amount",
                "status": "Status",
            },
        ),
        (
            (" POSTED DATE ", "memo", "Debit"),
            {"transaction_date": " POSTED DATE ", "original_description": "memo"},
        ),
        (("Amount", "Debit", "Credit"), {"amount": "Amount"}),
        (("Date", "Date", ""), {"transaction_date": "Date"}),
        # A column has one role: the payee is not the description.
        (
            ("Date", "Description"),
            {"transaction_date": "Date", "original_description": "Description"},
        ),
        (("Tag", "Text", "Betrag"), {}),
    ],
)
def test_usual_column_names_are_suggested(
    header: tuple[str, ...], expected: dict[str, str]
) -> None:
    assert suggest_roles(header) == expected


@pytest.mark.parametrize(
    "first_line", ["01/02/2026,COFFEE,3.50", "2026-02-01;PRIVATE;-3,50", "COFFEE,12.34"]
)
def test_a_file_without_a_header_is_noticed(first_line: str) -> None:
    """Its first row would otherwise become the names of the columns, and be saved."""
    found = try_on(f"{first_line}\n01/03/2026,LUNCH,12.00\n", ReadOptions(), {"x": {}})

    assert found.no_header
    assert found.layout_problems
    for one in found.layout_problems:
        assert "PRIVATE" not in one.message
        assert "3,50" not in one.message


def test_a_header_that_looks_like_a_row_makes_the_draft_unusable() -> None:
    columns = {
        "transaction_date": {"name": "Date", "format": "MM/DD/YYYY"},
        "original_description": {"name": "Text"},
        "amount": {"name": "Amount", "money_out": "negative"},
    }

    found = try_on(
        "Date,Text,Amount,PRIVATE 12.34\n", ReadOptions(), columns, decimal_character="."
    )

    assert found.no_header
    assert [(one.field, one.code) for one in found.layout_problems] == [("", "value_error")]
    assert "transaction" in found.layout_problems[0].message
    assert "PRIVATE" not in found.layout_problems[0].message


# --- Values of the status and category columns, to choose from


def test_the_different_values_are_offered_in_their_order() -> None:
    text = (
        "Date;Text;Category;Status\n"
        "2026-02-01;A;Food; Posted \n"
        "2026-02-02;B;;Pending\n"
        "2026-02-03;C;Food;Posted\n"
        f"2026-02-04;D;{'X' * 41};Posted\n"
    )

    found = try_on(text)

    assert found.values == {"status": ("Posted", "Pending"), "bank_category": ("Food",)}


def test_the_chosen_columns_are_used_instead_of_the_suggested_ones() -> None:
    text = "Date;Text;Status;State\n2026-02-01;A;Posted;Done\n"
    columns = {"status": {"name": "State"}, "bank_category": {"name": "Text"}}

    found = try_on(text, columns=columns)

    assert found.values == {"status": ("Done",), "bank_category": ("A",)}


def test_at_most_fifty_values_are_offered() -> None:
    rows = "".join(f"2026-02-01;T;S{number}\n" for number in range(60))

    found = try_on("Date;Text;Status\n" + rows)

    assert found.values["status"] == tuple(f"S{number}" for number in range(50))


def test_without_such_columns_no_values_are_offered() -> None:
    assert try_on("Date;Text;Status;Status\n1;2;3;4\n").values == {"status": ()}
    assert try_on(CARD).values == {}


# --- Types: patterns, fallback and what each pattern does (FIN-16)

TYPED = (
    "Date;Text;Amount;Category;Status\n"
    "2026-02-01;REFUND SHOP;5.00;;Posted\n"
    "2026-02-02;REFUND FEE;1.00;Food;Posted\n"
    "2026-02-03;INTEREST;0.10;None;Posted\n"
    "2026-02-04;REFUND LATER;9.00;;Pending\n"  # skipped
    "2026-02-05;REFUND NOTHING;0.00;;Posted\n"  # unknown before any pattern
    "2026-02-06;CAFE;-3.00;Food;Posted\n"
    "2026-02-07;REFUND BAD;x;;Posted\n"  # invalid
)
TYPED_COLUMNS: dict[str, Any] = {
    "transaction_date": {"name": "Date", "format": "YYYY-MM-DD"},
    "original_description": {"name": "Text"},
    "amount": {"name": "Amount", "money_out": "negative"},
    "bank_category": {"name": "Category", "empty_values": ["None"]},
    "status": {"name": "Status", "import": ["Posted"], "skip": ["Pending"]},
}


def starts(value: str, kind: str, **more: str) -> dict[str, object]:
    return {
        "field": "original_description",
        "op": "starts_with",
        "value": value,
        "type": kind,
        **more,
    }


def try_types(
    *patterns: dict[str, object],
    fallback: dict[str, object] | None = None,
    columns: dict[str, Any] = TYPED_COLUMNS,
) -> Preview:
    draft = Draft(SEMICOLONS, ".", columns, patterns, fallback)
    return preview(CsvReader(), TYPED.encode(), draft, Currency.CAD)


def uses(found: Preview) -> list[tuple[int, int]]:
    assert found.layout_problems == ()
    return [(one.fits, one.decides) for one in found.pattern_uses]


def test_a_draft_without_patterns_uses_the_usual_fallback() -> None:
    found = try_types()

    assert found.types == {"expense": 1, "unknown": 4}
    assert found.pattern_uses == ()


def test_patterns_and_fallback_of_the_draft_decide_the_types() -> None:
    found = try_types(
        starts("refund", "refund"), fallback={"money_out": "fee", "money_in": "income"}
    )

    assert found.content is not None
    assert [one.type_decision.type for one in found.content.transactions] == [
        "refund",
        "refund",
        "income",
        "unknown",
        "fee",
    ]
    assert list(found.types.items()) == [("fee", 1), ("refund", 2), ("income", 1), ("unknown", 1)]


def test_a_pattern_that_nothing_matches_fits_no_row() -> None:
    assert uses(try_types(starts("REFUND", "refund"), starts("REFUNDS", "fee"))) == [(2, 2), (0, 0)]


def test_a_pattern_whose_rows_an_earlier_one_decides_still_fits_them() -> None:
    general, precise = starts("REFUND", "refund"), starts("REFUND FEE", "fee")

    assert uses(try_types(general, precise)) == [(2, 2), (1, 0)]
    assert uses(try_types(precise, general)) == [(1, 1), (2, 1)]
    assert uses(try_types(general, general)) == [(2, 2), (2, 0)]


def test_a_pattern_counts_only_rows_that_it_could_decide() -> None:
    """Skipped, invalid and zero rows do not count, nor another direction or no category."""
    found = try_types(
        starts("REFUND", "refund", direction="money_out"),
        {"field": "bank_category", "op": "eq", "value": "None", "type": "fee"},
        {"field": "bank_category", "op": "eq", "value": "food", "type": "expense"},
    )

    assert uses(found) == [(0, 0), (0, 0), (2, 2)]


@pytest.mark.parametrize(
    ("patterns", "fallback", "field"),
    [
        ([starts("PRIVATE 12345", "fee")], None, "type_patterns.0"),
        ([starts("OK", "fee"), starts("PRIVATE 3.50", "fee")], None, "type_patterns.1"),
        ([starts(" ", "fee")], None, "type_patterns.0.value"),
        ([starts("OK", "PRIVATE")], None, "type_patterns.0.type"),
        ([{"value": "OK"}], None, "type_patterns.0.type"),
        ([starts("OK", "fee")] * 101, None, "type_patterns"),
        ([], {"money_in": "PRIVATE"}, "type_fallback.money_in"),
    ],
)
def test_a_wrong_pattern_or_fallback_is_named_without_its_value(
    patterns: list[dict[str, object]], fallback: dict[str, object] | None, field: str
) -> None:
    found = try_types(*patterns, fallback=fallback)

    assert field in [one.field for one in found.layout_problems]
    assert not any("PRIVATE" in one.message for one in found.layout_problems)
    assert (found.content, found.types, found.pattern_uses) == (None, {}, ())


def test_a_category_pattern_needs_a_category_column() -> None:
    columns = {role: one for role, one in TYPED_COLUMNS.items() if role != "bank_category"}
    pattern: dict[str, object] = {
        "field": "bank_category",
        "op": "eq",
        "value": "Food",
        "type": "expense",
    }

    found = try_types(pattern, columns=columns)

    assert [one.field for one in found.layout_problems] == [""]
