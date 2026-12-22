"""The text that payees are recognized by: CE-01. All names are invented."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.adapters.profile_files import load_import_profiles
from transaction_classification.core.cleanup import (
    EndWords,
    FixedPositions,
    Reference,
    TextCleanup,
    clean_text,
    simple_text,
)
from transaction_classification.main import PACKS_FOLDER

LAYOUTS = {profile.key: profile.cleanup for profile in load_import_profiles(PACKS_FOLDER)}
SIMPLII, USAA = LAYOUTS["simplii-bank-csv"], LAYOUTS["usaa-bank-csv"]
NOTHING = TextCleanup()
CARD = "EXAMPLE BAKERY           SAMPLEVILLE  ON"
PAYMENT = "EXAMPLE EMPLOYER PAYROLL    ***********0000"


# --- For every bank


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("  EXAMPLE   Caf\u00c9 ", "example caf\u00e9"),
        ("CAFE\u0301", "caf\u00e9"),
        ("\uff25\uff38\uff21\uff2d\uff30\uff2c\uff25\u00a0ONE", "example one"),  # wide letters
        ("7-Eleven", "7-eleven"),
        ("STUDIO 54", "studio 54"),
        ("POS PURCHASE EXAMPLE*2K4AB1CD3", "pos purchase example*2k4ab1cd3"),
    ],
)
def test_without_settings_only_the_writing_changes(original: str, expected: str) -> None:
    assert clean_text(original, NOTHING) == expected


@given(st.text(min_size=1, max_size=60).filter(str.strip), st.sampled_from([SIMPLII, USAA]))
def test_a_text_never_becomes_empty(original: str, cleanup: TextCleanup) -> None:
    cleaned = clean_text(original, cleanup)

    assert cleaned
    assert cleaned == simple_text(cleaned)
    assert cleaned == clean_text(original, cleanup)


# --- Words at the start and at the end


@pytest.mark.parametrize(
    "beginning",
    [
        "POS MERCHANDISE",
        "POS PURCHASE",
        "POS REFUND",
        "RETAIL PURCHASE RETURN",
        "INTERAC E-TRANSFER RECEIVE",
        "INTERAC E-TRANSFER SEND",
        "MISCELLANEOUS PAYMENTS",
        "INTERNET BILL PAYMENT",
        "UTILITY BILL PAYMENT",
        "EFT DEBIT",
        "EFT CREDIT",
        "PERSONAL LOANS",
        "INSURANCE",
        "NSF FEE",
        "CURRENT CREDIT ADJUSTMENT",
        "INTEREST",
    ],
)
def test_the_words_of_simplii_are_removed(beginning: str) -> None:
    assert clean_text(f" {beginning} EXAMPLE NAME", SIMPLII) == "example name"
    # Nothing else is left, so the text stays.
    assert clean_text(f" {beginning} ", SIMPLII) == beginning.lower()


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("MISCELLANEOUS PAYMENTS EXAMPLE GYM CHEQUE", "example gym"),
        ("EFT DEBIT EXAMPLE PROPERTY MGMT CHEQUE", "example property mgmt"),
        ("INSURANCE EXAMPLE MUTUAL CHEQUE", "example mutual"),
        ("UTILITY BILL PAYMENT EXAMPLE POWER CHEQUE", "example power"),
        # Only after these four beginnings.
        ("POS MERCHANDISE EXAMPLE CHEQUE", "example cheque"),
        ("EXAMPLE CHEQUE", "example cheque"),
        # Only as a whole word, and only at the end.
        ("EFT DEBIT EXAMPLECHEQUE", "examplecheque"),
        ("EFT DEBIT CHEQUE EXAMPLE", "cheque example"),
        ("EFT DEBIT CHEQUE", "eft debit cheque"),
    ],
)
def test_cheque_is_removed_only_from_automatic_payments(original: str, expected: str) -> None:
    assert clean_text(original, SIMPLII) == expected


def test_words_at_the_start_are_whole_words() -> None:
    assert clean_text("INTERESTING BOOKS", SIMPLII) == "interesting books"
    assert clean_text("ABM DEPOSIT", SIMPLII) == "abm deposit"


def test_the_longest_beginning_is_removed_and_only_once() -> None:
    cleanup = TextCleanup(remove_at_start=("PAY", "PAY BILL"))

    assert clean_text("PAY BILL PAY EXAMPLE", cleanup) == "pay example"


@pytest.mark.parametrize(
    "original", ["Zelle: Sample Person", "ZELLE:   SAMPLE  PERSON", " zelle: sample person "]
)
def test_the_name_after_zelle(original: str) -> None:
    assert clean_text(original, USAA) == "sample person"


# --- Fixed positions


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        (CARD, "example bakery"),
        ("EXAMPLE STORE NAME OF 25CSAMPLEVILLE  ON", "example store name of 25c"),
        # The end is not filled up without a region, so the text stays whole.
        ("EXAMPLE BAKERY           SAMPLETN", "example bakery sampletn"),
        # 40 characters of something else.
        (CARD[:-2] + "12", "example bakery sampleville 12"),
        (CARD[:-2] + "A1", "example bakery sampleville a1"),
        (CARD.lower(), "example bakery sampleville on"),
        (PAYMENT, "example employer"),
        (PAYMENT.removesuffix("0000"), "example employer"),
        # The stars are at another place. Then they are only a masked number.
        ("EXAMPLE EMPLOYER PAYROLL ***********0000", "example employer payroll"),
    ],
)
def test_the_fixed_positions_of_usaa(original: str, expected: str) -> None:
    assert clean_text(original, USAA) == expected


def test_positions_count_before_spaces_are_joined() -> None:
    cleanup = TextCleanup(fixed_positions=(FixedPositions(name_length=8, length=12),))

    assert clean_text("A   B   CITY", cleanup) == "a b"
    assert clean_text("A   B  CITY", cleanup) == "a b city"


def test_an_empty_name_gives_the_whole_text() -> None:
    assert clean_text(" " * 25 + "SAMPLEVILLE  ON", USAA) == "sampleville on"


# --- References that change every time


@pytest.mark.parametrize(
    ("kind", "original", "expected"),
    [
        (Reference.FOREIGN_AMOUNT, "EXAMPLE APP 9.00 USD@1.40000000", "example app"),
        (Reference.FOREIGN_AMOUNT, "EXAMPLE 24 USD", "example 24 usd"),
        (Reference.STORE_NUMBER, "EXAMPLE@ - 4133", "example"),
        (Reference.STORE_NUMBER, "EXAMPLE PETS #100", "example pets #100"),
        (Reference.STORE_NUMBER, "EXAMPLE - 4133", "example - 4133"),
        (Reference.MASKED_NUMBER, "EXAMPLE ***********0000 CARD", "example card"),
        (Reference.MASKED_NUMBER, "EXAMPLE *** BAR", "example *** bar"),
        (Reference.ORDER_NUMBER, "EXAMPLE MARKET*2K4AB1CD3", "example market"),
        (Reference.ORDER_NUMBER, "EXAMPLE PAY *EXAMPLE", "example pay *example"),
        (Reference.ORDER_NUMBER, "EXAMPLE PAY *STUDIO 54", "example pay *studio 54"),
        (Reference.ORDER_NUMBER, "EXAMPLE PAY *7-ELEVEN", "example pay *7-eleven"),
        (Reference.ORDER_NUMBER, "EXAMPLE PAY *AB12", "example pay *ab12"),
        (Reference.BILL_CODE, "EXAMPLE.COM/BILL 2K4AB1CD3", "example.com/bill"),
        (Reference.BILL_CODE, "EXAMPLE BILL PAYMENT", "example bill payment"),
        (Reference.BILL_CODE, "EXAMPLE PLAYBILL 2K4AB1CD3", "example playbill 2k4ab1cd3"),
    ],
)
def test_references_are_removed_and_names_stay(
    kind: Reference, original: str, expected: str
) -> None:
    assert clean_text(original, TextCleanup(references=frozenset({kind}))) == expected
    assert clean_text(original, NOTHING) == simple_text(original)


def test_a_text_that_is_only_a_reference_stays() -> None:
    assert clean_text("***********0000", USAA) == "***********0000"


def test_the_end_depends_on_the_beginning() -> None:
    cleanup = TextCleanup(remove_at_end=(EndWords("CHECK", ("AUTO PAY",)),))

    assert clean_text("AUTO PAY EXAMPLE CHECK", cleanup) == "auto pay example"
    assert clean_text("EXAMPLE CHECK", cleanup) == "example check"
