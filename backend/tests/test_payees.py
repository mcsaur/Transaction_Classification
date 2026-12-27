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

EXACT, PREFIX, CONTAINS = TextMatch.EXACT, TextMatch.PREFIX, TextMatch.CONTAINS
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
        (PREFIX, "m", TextProblem.TOO_SHORT),
        (CONTAINS, "f", TextProblem.TOO_SHORT),
        (CONTAINS, "  f  ", TextProblem.TOO_SHORT),
        (PREFIX, "  m  ", TextProblem.TOO_SHORT),  # counted after simplifying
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


def test_five_characters_are_enough_for_a_start_inside_a_word() -> None:
    assert found("mobility", IdentifyingText("store", PREFIX, "mobil")) == "store"
    assert found("mobility", IdentifyingText("store", PREFIX, "mobi")) is None


# --- Short starts match whole words only


@pytest.mark.parametrize(
    ("start", "row", "fits"),
    [
        ("mac", "mac", True),
        ("mac", "mac windsor", True),
        ("mac", "mac #12", True),
        ("  MAC ", "mac windsor", True),  # simplified first
        ("mac", "macys", False),
        ("mac", "mac's convenience", False),
        ("mac", "mac-windsor", False),
        ("mac", "mac*windsor", False),
        ("mac", "mac12", False),
        ("mac", "the mac", False),
        ("mac", "ma", False),
        ("ab", "ab store", True),
        ("ab", "abc", False),
        ("a b", "a b store", True),
        ("a b", "a bc", False),
        ("a&w", "a&w windsor", True),
        ("four", "four stores", True),
        ("four", "fours", False),
        ("four ", "fours", False),
        # From five characters on, a start can end inside a word. The spaces between words count.
        ("macys", "macysville", True),
        ("mac w", "mac windsor", True),
        # Counted in characters, not in bytes.
        ("\u00e9t\u00e9", "\u00e9t\u00e9 store", True),
        ("\u00e9t\u00e9", "\u00e9t\u00e9s", False),
    ],
)
def test_a_short_start_matches_whole_words_only(start: str, row: str, *, fits: bool) -> None:
    text = IdentifyingText("store", PREFIX, start)

    assert text.fits(row, BANK) is fits
    assert found(row, text) == ("store" if fits else None)


SHORT = [
    IdentifyingText("bank, whole", EXACT, "mac hardware", BANK),
    IdentifyingText("bank, longer", PREFIX, "mac hardw", BANK),
    IdentifyingText("bank, short", PREFIX, "mac", BANK),
    IdentifyingText("all, whole", EXACT, "mac hardware"),
    IdentifyingText("all, longer", PREFIX, "mac hardware"),
    IdentifyingText("all, short", PREFIX, "mac"),
]


@pytest.mark.parametrize(("better", "worse"), list(itertools.combinations(SHORT, 2)))
def test_short_starts_keep_the_order(better: IdentifyingText, worse: IdentifyingText) -> None:
    assert found("mac hardware", better, worse) == better.payee_id
    assert found("mac hardware", worse, better) == better.payee_id


def test_a_short_start_that_does_not_fit_leaves_the_row_to_another_text() -> None:
    texts = [
        IdentifyingText("mac", PREFIX, "mac", BANK),
        IdentifyingText("ma", PREFIX, "ma", BANK),
        IdentifyingText("macys", PREFIX, "macys"),
    ]

    assert found("macys windsor", *texts) == "macys"
    assert found("mac windsor", *texts) == "mac"
    assert found("macro", *texts) is None


@given(st.text("ab '-1", max_size=8), st.text("ab '-1", min_size=2, max_size=6))
def test_finding_and_fitting_agree(row: str, start: str) -> None:
    name = " ".join(row.split())
    if len(" ".join(start.split())) < 2:
        return
    text = IdentifyingText("store", PREFIX, start)

    assert (found(name, text) == "store") is text.fits(name, BANK)


def test_messages_do_not_name_a_person() -> None:
    result = PayeeFinder([IdentifyingText("one", PREFIX, "Sample Person", BANK)]).find(
        "sample person", BANK
    )

    assert result.payee_id == "one"
    assert "sample" not in repr(result).lower()
    assert "example" not in repr(result).lower()


# --- The payee of a row


# --- Texts that a name contains


@pytest.mark.parametrize(
    ("words", "row", "fits"),
    [
        ("lender", "lender", True),
        ("lender", "eft example lender inc.", True),
        ("  LENDER ", "example lender", True),  # simplified first
        # A sign begins and ends a word.
        ("lender", "paypal *lender", True),
        ("lender", "lender.com", True),
        ("lender", "lender-12", True),
        ("lender", "example_lender", True),
        ("lender", "(lender)", True),
        # Letters, digits and apostrophes continue it.
        ("lender", "lenders", False),
        ("lender", "example moneylender", False),
        ("lender", "lender12", False),
        ("lender", "7lender", False),
        ("lender", "lender's", False),
        ("lender", "lender\u2019s", False),
        ("lender", "d'lender", False),
        ("lender", "lender\u00e9", False),
        ("lender", "lenderx\u0302", False),
        ("lendex", "lendex\u0302", False),  # the accent belongs to the letter before it
        # Every place counts, not only the first.
        ("lender", "lenders example lender", True),
        ("lender", "lenders lender12", False),
        ("aa aa", "aaa aa aa", True),
        # Short texts too, at every length.
        ("fuel", "fuel stop", True),
        ("fuel", "main st fuel", True),
        ("fuel", "paypal *fuel", True),
        ("fuel", "fuels", False),
        ("fuel", "refuel", False),
        ("fuel", "fuel's", False),
        ("fuel", "refuel fuel", True),
        ("st", "main st fuel", True),
        ("st", "store first", False),
        # Several words, with their signs and spaces.
        ("example lender", "eft example lender inc.", True),
        ("example lender", "example the lender", False),
        ("*lender", "paypal*lender", True),
        ("lender.", "lender.com", True),
        ("lender'", "lender's", False),
        ("lende", "lender", False),
    ],
)
def test_a_name_contains_whole_words(words: str, row: str, *, fits: bool) -> None:
    text = IdentifyingText("store", CONTAINS, words)

    assert text.fits(row, BANK) is fits
    assert found(row, text) == ("store" if fits else None)


# From the best to the worst.
RANKED_CONTAINED = [
    IdentifyingText("bank, whole", EXACT, "eft example lender", BANK),
    IdentifyingText("bank, start", PREFIX, "eft", BANK),
    IdentifyingText("all, whole", EXACT, "eft example lender"),
    IdentifyingText("all, start", PREFIX, "eft"),
    IdentifyingText("bank, long", CONTAINS, "example lender", BANK),
    IdentifyingText("bank, short", CONTAINS, "lender", BANK),
    IdentifyingText("all, long", CONTAINS, "example lender"),
    IdentifyingText("all, short", CONTAINS, "lender"),
]


@pytest.mark.parametrize(("better", "worse"), list(itertools.combinations(RANKED_CONTAINED, 2)))
def test_a_contained_text_is_the_last_resort(
    better: IdentifyingText, worse: IdentifyingText
) -> None:
    assert found("eft example lender", better, worse) == better.payee_id
    assert found("eft example lender", worse, better) == better.payee_id


def test_a_contained_text_for_one_bank_is_not_used_for_another() -> None:
    text = IdentifyingText("store", CONTAINS, "lender", BANK)

    assert found("example lender", text, bank="Other Bank") is None
    assert found("example lender", text, bank=None) is None


def test_contained_texts_of_the_same_length_are_a_conflict_between_two_payees() -> None:
    lender = IdentifyingText("lender", CONTAINS, "lender")
    garden = IdentifyingText("garden", CONTAINS, "garden")
    longer = IdentifyingText("longer", CONTAINS, "garden lender")

    result = PayeeFinder([lender, garden]).find("garden lender", BANK)
    row = decided("garden lender", lender, garden, is_cash=False, cash=[])

    assert result.outcome is PayeeOutcome.CONFLICT
    assert row == RowPayee(PayeeReason.SEVERAL_TEXTS, ("garden", "lender"), None)
    assert found("garden lender", lender, garden, longer) == "longer"
    assert found("garden", lender, garden) == "garden"


def test_two_contained_texts_of_one_payee_are_no_conflict() -> None:
    texts = [IdentifyingText("store", CONTAINS, one) for one in ("lender", "garden")]

    for order in (texts, texts[::-1]):
        result = PayeeFinder(order).find("lender garden", BANK)
        assert result.payee_id == "store"
        assert [one.text for one in result.texts] == ["garden"]  # always the same reason


@given(st.text("ab '.*1", max_size=12), st.text("ab '.*1", min_size=2, max_size=6))
def test_finding_and_fitting_a_contained_text_agree(row: str, words: str) -> None:
    name = " ".join(row.split())
    if len(" ".join(words.split())) < 2:
        return
    text = IdentifyingText("store", CONTAINS, words)

    assert (found(name, text) == "store") is text.fits(name, BANK)


@pytest.mark.parametrize(
    ("cash", "reason"),
    [
        ([], PayeeReason.NO_CASH_PAYEE),
        (["money"], PayeeReason.CASH),
        (["money", "other"], PayeeReason.SEVERAL_CASH_PAYEES),
    ],
)
def test_cash_comes_before_a_contained_text(cash: list[str], reason: PayeeReason) -> None:
    contained = IdentifyingText("machine", CONTAINS, "withdrawal")
    start = IdentifyingText("start", PREFIX, "abm withdrawal")
    row = "abm withdrawal example"

    assert decided(row, contained, is_cash=True, cash=cash).reason is reason
    assert decided(row, contained, is_cash=False, cash=cash).payee_id == "machine"
    # Whole names and starts still come before cash.
    assert decided(row, contained, start, is_cash=True, cash=cash).payee_id == "start"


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
        ("mac 12 no. 7", ("mac 12 no. 7", "mac 12 no")),  # not "mac"
        ("mac", ()),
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
