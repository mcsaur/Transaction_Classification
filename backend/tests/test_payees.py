"""Recognizing payees by identifying texts: CE-02 and CE-24. All names are invented."""

import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.adapters.profile_files import load_import_profiles
from transaction_classification.core.cleanup import clean_text
from transaction_classification.core.payees import (
    IdentifyingText,
    PayeeFinder,
    PayeeOutcome,
    PayeeReason,
    PayeeResult,
    RowPayee,
    TextMatch,
    TextProblem,
    WrongIdentifyingTextError,
    continues,
    payee_of_row,
    possible_starts,
)
from transaction_classification.main import PACKS_FOLDER

EXACT, PREFIX = TextMatch.EXACT, TextMatch.PREFIX
BANK = "Example Bank"
CLEANUPS = {profile.key: profile.cleanup for profile in load_import_profiles(PACKS_FOLDER)}


def found(text: str, *texts: IdentifyingText, bank: str | None = BANK) -> str | None:
    """Return the one payee that is found."""
    return PayeeFinder(texts).find(text, bank).payee_id


# --- CE-02: one payee, several, or none


@pytest.mark.parametrize(
    ("match", "text", "row", "expected"),
    [
        (EXACT, "example pets", "example pets", "pets"),
        (EXACT, "example pets", "example pets #100", None),
        (EXACT, "example pets #100", "example pets", None),
        (PREFIX, "example pets", "example pets #100", "pets"),
        (PREFIX, "example pets", "example pets", "pets"),
        (PREFIX, "example pets", "example pet", None),
        (PREFIX, "example pets", "the example pets", None),
        (EXACT, "ikon", "ikon", "pets"),  # a short text is fine as the whole name
    ],
)
def test_a_text_finds_its_payee(
    match: TextMatch, text: str, row: str, expected: str | None
) -> None:
    assert found(row, IdentifyingText("pets", match, text)) == expected


@pytest.mark.parametrize("bank", [None, BANK])
@pytest.mark.parametrize("match", [EXACT, PREFIX])
def test_the_same_text_for_two_payees_is_a_conflict(match: TextMatch, bank: str | None) -> None:
    texts = [IdentifyingText(payee, match, "example pets", bank) for payee in ("two", "one")]

    results = [
        PayeeFinder(order).find("example pets", BANK) for order in itertools.permutations(texts)
    ]

    for result in results:
        assert result.outcome is PayeeOutcome.CONFLICT
        assert result.payee_id is None
        assert [one.payee_id for one in result.texts] == ["one", "two"]


def test_two_texts_of_one_payee_are_no_conflict() -> None:
    texts = [
        IdentifyingText("pets", PREFIX, "example pets"),
        IdentifyingText("pets", PREFIX, "EXAMPLE  PETS"),
        IdentifyingText("pets", EXACT, "example pets"),
    ]

    result = PayeeFinder(texts).find("example pets", BANK)

    assert (result.outcome, result.payee_id) == (PayeeOutcome.MATCH, "pets")


def test_without_a_text_nothing_is_found() -> None:
    assert PayeeFinder([]).find("example pets", BANK) == PayeeResult()
    assert PayeeResult().outcome is PayeeOutcome.NONE
    assert PayeeResult().payee_id is None


def test_the_result_says_which_text_decided() -> None:
    text = IdentifyingText("pets", PREFIX, "example pets", BANK)

    assert PayeeFinder([text]).find("example pets #100", BANK).texts == (text,)


# --- CE-24: the order, and names that are cut or change

# The best first. Each one matches the row "example hardware".
RANKED = [
    IdentifyingText("bank, whole", EXACT, "example hardware", BANK),
    IdentifyingText("bank, whole as start", PREFIX, "example hardware", BANK),
    IdentifyingText("bank, long", PREFIX, "example hardwar", BANK),
    IdentifyingText("bank, short", PREFIX, "example", BANK),
    IdentifyingText("all, whole", EXACT, "example hardware"),
    IdentifyingText("all, long", PREFIX, "example hardwar"),
    IdentifyingText("all, short", PREFIX, "examp"),
]


@pytest.mark.parametrize(("better", "worse"), list(itertools.combinations(RANKED, 2)))
def test_the_better_text_wins_in_any_order(better: IdentifyingText, worse: IdentifyingText) -> None:
    assert found("example hardware", better, worse) == better.payee_id
    assert found("example hardware", worse, better) == better.payee_id


@given(st.permutations(RANKED), st.integers(1, len(RANKED)))
def test_the_order_of_the_texts_does_not_matter(texts: list[IdentifyingText], count: int) -> None:
    best = min(texts[:count], key=RANKED.index)

    assert found("example hardware", *texts[:count]) == best.payee_id


@pytest.mark.parametrize(
    ("layout", "text", "originals"),
    [
        # Cut after 15 characters, so the start ends inside a word of the full name.
        (
            "simplii-bank-csv",
            "example hardwar",
            ["POS MERCHANDISE EXAMPLE HARDWAR", "RETAIL PURCHASE RETURN EXAMPLE HARDWARE"],
        ),
        # Another reference every month, which is no code that the cleanup knows.
        (
            "simplii-bank-csv",
            "example stream",
            [" POS PURCHASE EXAMPLE STREAM P1A2", " POS PURCHASE EXAMPLE STREAM P3B4"],
        ),
        (
            "usaa-bank-csv",
            "example pets",
            [
                "EXAMPLE PETS #100        SAMPLEVILLE  ON",
                "EXAMPLE PETS #7          SAMPLETOWN   NY",
                "EXAMPLE PETS*2K4AB1CD3   SAMPLEVILLE  ON",
            ],
        ),
    ],
)
def test_a_start_recognizes_cut_names_and_changing_references(
    layout: str, text: str, originals: list[str]
) -> None:
    for original in originals:
        cleaned = clean_text(original, CLEANUPS[layout])
        assert found(cleaned, IdentifyingText("store", PREFIX, text)) == "store"


# --- Banks


@pytest.mark.parametrize(
    ("bank", "expected"),
    [
        (BANK, "store"),
        ("  EXAMPLE   bank ", "store"),
        ("Example Bank Two", None),
        ("", None),
        (None, None),
    ],
)
def test_a_text_for_one_bank_is_never_used_for_another(
    bank: str | None, expected: str | None
) -> None:
    text = IdentifyingText("store", EXACT, "example pets", BANK)

    assert found("example pets", text, bank=bank) == expected


@pytest.mark.parametrize("bank", [BANK, "Another Bank", "", None])
def test_a_text_for_all_banks_is_used_everywhere(bank: str | None) -> None:
    text = IdentifyingText("store", EXACT, "example pets")

    assert found("example pets", text, bank=bank) == "store"


@pytest.mark.parametrize("empty", ["", "  ", "\u00a0"])
def test_a_bank_without_a_name_is_not_all_banks(empty: str) -> None:
    with pytest.raises(WrongIdentifyingTextError) as error:
        IdentifyingText("store", EXACT, "example pets", empty)

    assert error.value.problem is TextProblem.NO_BANK


# --- What can identify a payee


def test_a_text_is_simplified_but_not_cleaned() -> None:
    text = IdentifyingText("store", EXACT, "  POS MERCHANDISE   Caf\u00c9 ", " Example  BANK ")

    assert (text.text, text.bank) == ("pos merchandise caf\u00e9", "example bank")


@pytest.mark.parametrize(
    ("match", "text", "problem"),
    [
        (PREFIX, "exam", TextProblem.TOO_SHORT),
        (PREFIX, "  exam  ", TextProblem.TOO_SHORT),  # counted after simplifying
        (PREFIX, " ", TextProblem.EMPTY),
        (EXACT, "", TextProblem.EMPTY),
    ],
)
def test_a_text_that_would_match_too_much_is_refused(
    match: TextMatch, text: str, problem: TextProblem
) -> None:
    with pytest.raises(WrongIdentifyingTextError) as error:
        IdentifyingText("store", match, text)

    assert error.value.problem is problem
    assert str(error.value) == problem.value


def test_five_characters_are_enough_for_a_start() -> None:
    assert found("mobility", IdentifyingText("store", PREFIX, "mobil")) == "store"


def test_messages_do_not_name_a_person() -> None:
    result = PayeeFinder([IdentifyingText("one", PREFIX, "Sample Person", BANK)]).find(
        "sample person", BANK
    )

    assert result.payee_id == "one"
    assert "sample" not in repr(result).lower()
    assert "example" not in repr(result).lower()


# --- The payee of a row


def decided(text: str, *texts: IdentifyingText, is_cash: bool, cash: list[str]) -> RowPayee:
    return payee_of_row(text, BANK, is_cash=is_cash, finder=PayeeFinder(texts), cash_payees=cash)


PETS = IdentifyingText("store", PREFIX, "example")


@pytest.mark.parametrize(
    ("is_cash", "cash", "reason", "payee_id"),
    [
        (True, ["money"], PayeeReason.CASH, "money"),
        (True, [], PayeeReason.NO_CASH_PAYEE, None),
        (True, ["money", "more"], PayeeReason.SEVERAL_CASH_PAYEES, None),
        (False, ["money"], PayeeReason.NO_MATCH, None),
    ],
)
def test_cash_is_found_by_its_kind_unless_a_text_fits(
    is_cash: bool, cash: list[str], reason: PayeeReason, payee_id: str | None
) -> None:
    machine = decided("machine 7", PETS, is_cash=is_cash, cash=cash)
    named = decided("example pets", PETS, is_cash=is_cash, cash=cash)

    assert (machine.reason, machine.payee_id, machine.text) == (reason, payee_id, None)
    assert machine.candidates == (tuple(cash) if is_cash else ())
    assert (named.reason, named.payee_id, named.text) == (PayeeReason.TEXT, "store", PETS)


def test_cash_does_not_settle_a_conflict_between_two_texts() -> None:
    other = IdentifyingText("other", PREFIX, "example")

    found = decided("example pets", PETS, other, is_cash=True, cash=["money"])

    assert (found.reason, found.payee_id) == (PayeeReason.SEVERAL_TEXTS, None)
    assert found.candidates == ("other", "store")


@pytest.mark.parametrize(
    ("match", "text", "bank", "fits"),
    [
        (EXACT, "example pets", None, True),
        (EXACT, "example", None, False),
        (PREFIX, "example", None, True),
        (PREFIX, "pets ex", None, False),
        (PREFIX, "example", "EXAMPLE  bank", True),
        (PREFIX, "example", "Another Bank", False),
    ],
)
def test_a_text_fits_a_row(match: TextMatch, text: str, bank: str | None, fits: bool) -> None:
    assert IdentifyingText("store", match, text, bank).fits("example pets", BANK) is fits


# --- Names that differ only in a number


@pytest.mark.parametrize(
    ("name", "starts"),
    [
        ("EXAMPLE  Store", ("example store",)),
        ("example store #1234", ("example store #1234", "example store")),
        ("examplestore1234", ("examplestore1234", "examplestore")),
        ("store 24 no. 7 town", ("store 24 no. 7 town", "store 24 no", "store")),
        ("12 example 3", ("12 example 3", "12 example")),
        ("abc 123", ("abc 123",)),
        ("abc", ()),
        ("", ()),
    ],
)
def test_a_name_could_share_what_comes_before_a_number(name: str, starts: tuple[str, ...]) -> None:
    assert possible_starts(name) == starts


@pytest.mark.parametrize(
    ("name", "start", "expected"),
    [
        ("example store 12", "example store", True),
        ("examplestore12", "examplestore", True),
        ("example storehouse", "example store", False),
        ("example store 123", "example store 12", False),
        ("example store", "example store", False),
        ("another store", "example store", False),
        ("example", "", False),
    ],
)
def test_a_start_is_continued_only_after_a_whole_word_or_number(
    name: str, start: str, expected: bool
) -> None:
    assert continues(name, start) is expected
