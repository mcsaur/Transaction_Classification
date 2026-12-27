"""Transaction numbers: FIN-07, 18, 29 to 31, 33 and the overlap test. All rows are invented.

The expected numbers are written out, never computed here: the recipe is frozen.
"""

import dataclasses
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.application import session as session_module
from transaction_classification.application.bank_rows import to_transactions
from transaction_classification.application.session import NumberedRow, Session
from transaction_classification.application.settings import Currency
from transaction_classification.core.numbers import row_number, shared_numbers, transfer_number
from transaction_classification.core.same_rows import row_keys
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import TypeFallback, decide_type

from .test_profiles import SHIPPED, SIGNED, read, rows, with_columns
from .test_session import COFFEE, LUNCH, PAY, Accounts, new_session, opened

GROCER = "POS MERCHANDISE EXAMPLE GROCER"


def bank_row(text: str = GROCER, amount: str = "-41.23") -> BankTransaction:
    """Return the row of the example in Export Design, section 3."""
    exact = Decimal(amount)
    decision = decide_type(exact, text, None, (), TypeFallback())
    return BankTransaction(
        2, date(2026, 10, 2), exact, "CAD", text, cleaned_text="", type_decision=decision
    )


def numbers(*transactions: BankTransaction, account: str = "simplii-chequing") -> list[str]:
    """Return the numbers of the rows of one file."""
    return [row_number(account, key) for key in row_keys(transactions)]


def session_numbers(session: Session) -> list[str]:
    return [one.number for one in session.numbered_rows()]


# --- FIN-29: exactly the numbers in the documents


def test_the_numbers_of_the_documents() -> None:
    assert numbers(bank_row(), bank_row()) == ["TC1-AHTRXSOBAV4MHFBU", "TC1-JNJP7LJFGYDKYRAO"]


@pytest.mark.parametrize(
    "text",
    ["CAF\u00c9 EXAMPLE", "CAFE\u0301 EXAMPLE"],
    ids=["one character", "E plus an accent"],
)
def test_an_accent_stays_as_it_is(text: str) -> None:
    assert numbers(bank_row(text)) == ["TC1-I4GIHGXVUSU4DW35"]


@pytest.mark.parametrize("amount", ["-200.00", "200.00"])
def test_a_transfer_has_the_same_number_from_both_sides(amount: str) -> None:
    day = date(2026, 12, 8)
    accounts = ("example-us-checking", "example-us-savings")

    assert transfer_number(*accounts, day, Decimal(amount), 1) == "TC1-276J6QRVUMLUHB3N"


def test_direction_and_counter_tell_transfers_apart() -> None:
    day, amount = date(2026, 12, 8), Decimal("200.00")

    different = {
        transfer_number("example-one", "example-two", day, amount, 1),
        transfer_number("example-two", "example-one", day, amount, 1),
        transfer_number("example-one", "example-two", day, amount, 2),
    }

    assert len(different) == 3


# --- FIN-18, FIN-30, FIN-31: what changes a number and what does not


def test_what_the_bank_can_change_later_is_not_part_of_the_number() -> None:
    changed = dataclasses.replace(
        bank_row(),
        line=9,
        cleaned_text="another cleanup",
        bank_payee="Example Grocer",
        bank_category="Groceries",
    )

    assert numbers(changed) == numbers(bank_row())


def test_spaces_do_not_change_the_number() -> None:
    assert numbers(bank_row(f"  {GROCER.replace(' ', '   ')} ")) == numbers(bank_row())


@pytest.mark.parametrize(
    "changed",
    [
        dataclasses.replace(bank_row(), date=date(2026, 10, 3)),
        bank_row(amount="-41.24"),
        bank_row(amount="41.23"),
        bank_row(GROCER.lower()),
        bank_row(GROCER.replace("GROCER", "GROCERY")),
    ],
    ids=["date", "amount", "direction", "case", "text"],
)
def test_another_date_amount_or_text_gives_another_number(changed: BankTransaction) -> None:
    assert numbers(changed) != numbers(bank_row())


def test_another_account_gives_another_number() -> None:
    assert numbers(bank_row(), account="example-other") != numbers(bank_row())


def test_the_name_of_the_account_does_not_change_the_numbers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = new_session()
    opened(session, COFFEE + LUNCH)
    before = session_numbers(session)
    renamed = [dataclasses.replace(one, name="Renamed") for one in Accounts().accounts()]
    monkeypatch.setattr(Accounts, "accounts", lambda _: renamed)

    assert session_numbers(session) == before


def test_the_order_of_the_rows_does_not_change_the_numbers() -> None:
    first, second = new_session(), new_session()
    opened(first, COFFEE + LUNCH + COFFEE + PAY)
    opened(second, PAY + COFFEE + COFFEE + LUNCH)

    assert sorted(session_numbers(first)) == sorted(session_numbers(second))


@pytest.mark.parametrize(
    "columns",
    [
        {"original_description": {"name": "Other"}},
        {"transaction_date": {"name": "Day", "format": "MM/DD/YYYY"}},
    ],
    ids=["text column", "date format"],
)
def test_a_layout_that_reads_text_or_date_differently_changes_the_number(
    columns: dict[str, Any],
) -> None:
    layout = {**SIGNED, "header": ["Day", "Text", "Sum", "State", "Other"]}
    line = "01/02/2026,SHOP,-1.00,Done,SHOP 7"

    before = rows(layout, line).transactions
    after = rows(with_columns(layout, **columns), line).transactions

    assert (len(before), len(after)) == (1, 1)
    assert numbers(*before) != numbers(*after)


def test_the_cleanup_does_not_change_the_numbers() -> None:
    line = "01/02/2026,SHOP EXAMPLE,-1.00,Done"
    layout = {**SIGNED, "text_cleanup": {"remove_at_start": ["SHOP"]}}

    before, after = rows(SIGNED, line).transactions, rows(layout, line).transactions

    assert (before[0].cleaned_text, after[0].cleaned_text) == ("shop example", "example")
    assert numbers(*before) == numbers(*after)


# --- FIN-07: identical purchases and overlapping downloads


def test_eft_payments_keep_the_numbers_from_before_the_cleanup_removed_the_word() -> None:
    (simplii,) = (one for one in SHIPPED if one.key == "simplii-bank-csv")
    lines = (
        ",".join(simplii.header),
        "10/02/2026,MISCELLANEOUS PAYMENTS EFT EXAMPLE LENDER INC. CHEQUE,41.23,",
        "10/02/2026,INSURANCE EFT EXAMPLE MUTUAL CHEQUE,41.23,",
        "10/02/2026,CURRENT CREDIT ADJUSTMENT EFT REVERSAL EXAMPLE LENDER,,41.23",
    )

    found = to_transactions(read("\n".join(lines)), simplii, Currency.CAD).transactions

    # Made with the layout before this change.
    assert numbers(*found) == [
        "TC1-BR5WXH6P2W6KQJTH",
        "TC1-ABBHJMVPOXZQ4WSR",
        "TC1-N42T3HNMLVFYNIFJ",
    ]


def test_an_open_transaction_has_one_number_also_from_two_files() -> None:
    session = new_session()
    state = opened(session, COFFEE, COFFEE + COFFEE + LUNCH)
    first, second = (one.file.id for one in state.files)

    found = session.numbered_rows()

    assert [(one.file_id, one.transaction.line) for one in found] == [
        (first, 2),
        (second, 3),
        (second, 4),
    ]
    assert len({one.number for one in found}) == 3


def test_each_account_has_its_own_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    accounts = [
        dataclasses.replace(one, reference_key=f"example-{one.id}") for one in Accounts().accounts()
    ]
    monkeypatch.setattr(Accounts, "accounts", lambda _: accounts)
    session = new_session()
    opened(session, COFFEE)
    opened(session, COFFEE, account="two")

    found = session.numbered_rows()

    assert [one.account_id for one in found] == ["one", "two"]
    assert not shared_numbers(one.number for one in found)


def test_a_file_without_an_account_has_no_numbers() -> None:
    session = new_session()
    session.open("example.csv", b"Date,Transaction Details,Funds Out,Funds In\n" + COFFEE.encode())

    assert session.numbered_rows() == ()


def added_by_a_budget_program(*downloads: list[str]) -> Counter[tuple[date, Decimal, str]]:
    """Import each download on its own, as in different months, and skip known numbers."""
    known: dict[str, NumberedRow] = {}
    for download in downloads:
        session = new_session()
        opened(session, "".join(download))
        for one in session.numbered_rows():
            known.setdefault(one.number, one)
    kept = [one.transaction for one in known.values()]
    return Counter((one.date, one.amount, one.original_text) for one in kept)


def test_a_download_that_ends_between_two_identical_purchases() -> None:
    found = added_by_a_budget_program([COFFEE], [COFFEE, COFFEE])

    assert found == {(date(2026, 10, 2), Decimal("-3.50"), "COFFEE"): 2}


DAYS = st.lists(
    st.lists(st.sampled_from([COFFEE, LUNCH]), max_size=5).map(tuple), min_size=1, max_size=4
)


@given(DAYS, st.data())
def test_overlapping_downloads_give_exactly_the_original_transactions(
    days: list[tuple[str, ...]], data: st.DataObject
) -> None:
    """The first download can end anywhere. The later one starts with a whole day."""
    by_day = [
        [row.replace("10/02/", f"10/{day:02}/") for row in one] for day, one in enumerate(days, 1)
    ]
    every_row = [row for day in by_day for row in day]
    end = data.draw(st.integers(0, len(every_row)))
    starts = [sum(len(day) for day in by_day[:count]) for count in range(len(by_day) + 1)]
    start = data.draw(st.sampled_from([one for one in starts if one <= end]))

    found = added_by_a_budget_program(every_row[:end], every_row[start:])

    # Written out from the generated rows, so that nothing here depends on the program.
    expected = Counter(
        (date(2026, 10, int(row[3:5])), -Decimal(row.split(",")[2]), row.split(",")[1])
        for row in every_row
    )
    assert found == expected


def test_a_later_download_that_starts_within_a_day_loses_an_identical_purchase() -> None:
    """The known limit in Export Design, section 3. The user guide says how to avoid it."""
    found = added_by_a_budget_program([COFFEE], [COFFEE + LUNCH])

    assert found.total() == 2  # with the second coffee it should be 3


# --- FIN-33: different rows with the same number


def test_rows_with_the_same_number_are_found_and_named(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        session_module,
        "row_number",
        lambda _, key: "TC1-SAME" if key[2] in ("COFFEE", "PAY") else "TC1-OTHER",
    )
    session = new_session()
    state = opened(session, COFFEE + LUNCH, COFFEE + PAY)
    first, second = (one.file.id for one in state.files)

    found = session.numbered_rows()
    shared = shared_numbers(one.number for one in found)

    assert shared == {"TC1-SAME"}
    named = [(one.file_id, one.transaction.line) for one in found if one.number in shared]
    assert named == [(first, 2), (second, 3)]


def test_different_numbers_are_not_shared() -> None:
    assert shared_numbers(["TC1-ONE", "TC1-TWO"]) == frozenset()


def test_a_numbered_row_shows_nothing_from_the_file() -> None:
    session = new_session()
    opened(session, COFFEE)
    (one,) = session.numbered_rows()

    assert "COFFEE" not in repr(one)
    assert "3.50" not in repr(one)
    assert one.number not in repr(one)
