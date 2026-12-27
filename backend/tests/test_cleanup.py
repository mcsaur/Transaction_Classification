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
    without_city,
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
        "MISCELLANEOUS PAYMENTS EFT",
        "INTERNET BILL PAYMENT",
        "UTILITY BILL PAYMENT",
        "EFT DEBIT",
        "EFT CREDIT",
        "PERSONAL LOANS",
        "INSURANCE",
        "INSURANCE EFT",
        "NSF FEE",
        "CURRENT CREDIT ADJUSTMENT",
        "CURRENT CREDIT ADJUSTMENT EFT REVERSAL",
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
        # Also after the longer beginnings.
        ("MISCELLANEOUS PAYMENTS EFT EXAMPLE LENDER INC. CHEQUE", "example lender inc."),
        ("INSURANCE EFT EXAMPLE MUTUAL CHEQUE", "example mutual"),
        ("CURRENT CREDIT ADJUSTMENT EFT REVERSAL EXAMPLE CHEQUE", "example cheque"),
        # Only after these beginnings.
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


def test_one_payee_has_one_start_in_every_kind_of_payment_of_simplii() -> None:
    texts = (
        "MISCELLANEOUS PAYMENTS EXAMPLE LENDER INC.",
        "MISCELLANEOUS PAYMENTS EFT EXAMPLE LENDER INC. CHEQUE",
        "CURRENT CREDIT ADJUSTMENT EFT REVERSAL EXAMPLE LENDER",
    )

    assert [clean_text(one, SIMPLII) for one in texts] == [
        "example lender inc.",
        "example lender inc.",
        "example lender",
    ]


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("MISCELLANEOUS PAYMENTS EFTON BOOKS", "efton books"),
        ("INSURANCE EFTON MUTUAL", "efton mutual"),
        ("CURRENT CREDIT ADJUSTMENT EFT REVERSALS EXAMPLE", "eft reversals example"),
        # Only what the bank was seen to write.
        ("CURRENT CREDIT ADJUSTMENT EFT EXAMPLE", "eft example"),
        ("POS PURCHASE EFT EXAMPLE", "eft example"),
    ],
)
def test_eft_is_removed_only_as_whole_words_after_its_beginnings(
    original: str, expected: str
) -> None:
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


# --- The city in the bank's own name


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Example Bakery Sampleville", "Example Bakery"),
        ("EXAMPLE  Bakery   sampleville", "EXAMPLE Bakery"),
        ("Example Bakery - Sampleville", "Example Bakery"),
        ("Example Bakery, Sampleville", "Example Bakery"),
        ("Example Bakery", "Example Bakery"),
        # Only at the end, and only whole words.
        ("Sampleville Bakery", "Sampleville Bakery"),
        ("Example Newsampleville", "Example Newsampleville"),
        # Nothing would be left.
        ("Sampleville", "Sampleville"),
        ("- Sampleville", "- Sampleville"),
        ("& Sampleville", "& Sampleville"),
        # Not the city of this row.
        ("Example Bakery Otherville", "Example Bakery Otherville"),
    ],
)
def test_the_city_is_removed_from_the_end(name: str, expected: str) -> None:
    assert without_city(name, CARD, USAA) == expected


def test_a_city_can_have_several_words_or_be_a_phone_number() -> None:
    town = "EXAMPLE BAKERY           NEW SAMPLE   ON"
    phone = "EXAMPLE BAKERY           800-555-0100 ON"
    longest = "EXAMPLE BAKERY           SAINT EXAMPLEON"

    assert without_city("Example Bakery New Sample", town, USAA) == "Example Bakery"
    assert without_city("Example Bakery Sample", town, USAA) == "Example Bakery Sample"
    assert without_city("Example Bakery 800-555-0100", phone, USAA) == "Example Bakery"
    assert without_city("Example Bakery Saint Example", longest, USAA) == "Example Bakery"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Example Bakery Sampleville ON", "Example Bakery"),
        ("Example Bakery, Sampleville, on", "Example Bakery, Sampleville, on"),
        # Another region, more after it, or no city before it.
        ("Example Bakery Sampleville MI", "Example Bakery Sampleville MI"),
        ("Example Bakery Sampleville ON 5", "Example Bakery Sampleville ON 5"),
        ("Example Bakery ON", "Example Bakery ON"),
        ("Sampleville ON", "Sampleville ON"),
    ],
)
def test_the_region_goes_with_the_city(name: str, expected: str) -> None:
    assert without_city(name, CARD, USAA) == expected


def test_without_capitals_at_the_end_there_is_no_region() -> None:
    cleanup = TextCleanup((FixedPositions(8, length=12, city_position=9, city_length=4),))

    assert without_city("Example City", "EXAMPLE CITY", cleanup) == "Example"
    assert without_city("Example City TY", "EXAMPLE CITY", cleanup) == "Example City TY"


def test_a_city_in_the_name_of_the_store_stays() -> None:
    hotel = "HOTEL SAMPLEVILLE        SAMPLEVILLE  ON"
    other = "HOTEL NEWSAMPLEVILLE     SAMPLEVILLE  ON"
    before = "SAMPLEVILLE HOTEL        SAMPLEVILLE  ON"

    assert without_city("Hotel Sampleville", hotel, USAA) == "Hotel Sampleville"
    assert without_city("Hotel Sampleville", other, USAA) == "Hotel"
    assert without_city("Sampleville Hotel Sampleville", before, USAA) == "Sampleville Hotel"


@pytest.mark.parametrize(
    ("original", "cleanup"),
    [
        (CARD, NOTHING),
        (CARD, SIMPLII),
        ("EXAMPLE BAKERY SAMPLEVILLE", USAA),
        (PAYMENT, USAA),
        ("EXAMPLE BAKERY" + " " * 24 + "ON", USAA),
    ],
)
def test_without_a_known_city_the_name_stays(original: str, cleanup: TextCleanup) -> None:
    for name in ("Example Sampleville", "Example ON"):
        assert without_city(name, original, cleanup) == name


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
