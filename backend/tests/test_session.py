"""The open files in memory: FIN-03 and FIN-06. All rows are invented."""

import dataclasses
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.profile_files import load_import_profiles
from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.bank_categories import BankCategoryMappings
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.mapping import Draft
from transaction_classification.application.profiles import ImportProfile
from transaction_classification.application.reading import (
    MAX_FILE_BYTES,
    MAX_ROWS,
    FileProblem,
    FileRefusedError,
    ReadOptions,
)
from transaction_classification.application.session import (
    AccountCannotBeUsedError,
    FileNotOpenError,
    FilesAreOpenError,
    LayoutAlreadyChosenError,
    LayoutDoesNotFitError,
    Session,
    SessionState,
)
from transaction_classification.application.settings import (
    Account,
    NewAccount,
    OldRevisionError,
    Settings,
)
from transaction_classification.core.same_rows import text_for_comparison
from transaction_classification.main import PACKS_FOLDER

HEADER = "Date,Transaction Details,Funds Out,Funds In\n"
COFFEE = "10/02/2026,COFFEE,3.50,\n"
LUNCH = "10/02/2026,LUNCH,12.00,\n"
PAY = "10/03/2026,PAY,,2000.00\n"
PROFILES = load_import_profiles(PACKS_FOLDER)


class Accounts:
    """Settings with two invented accounts in different currencies, without a file."""

    def accounts(self) -> list[Account]:
        new = NewAccount("example-one", "One", "Example Bank", "CAD")
        one = Account(**dataclasses.asdict(new), id="one")
        return [
            one,
            dataclasses.replace(one, id="two", currency_code="USD"),
            dataclasses.replace(one, id="off", is_active=False),
            dataclasses.replace(one, id="budget-only", is_imported=False),
            dataclasses.replace(one, id="later-currency", currency_code="JPY"),
        ]

    def nothing(self) -> list[object]:
        return []

    layouts = payees = categories = payee_defaults = rules = nothing

    def bank_categories(self) -> BankCategoryMappings:
        return BankCategoryMappings(revision=0, mappings=())

    def row_changes(self) -> int:
        return 0


def new_session() -> Session:
    settings: Settings = Accounts()  # type: ignore[assignment]
    return Session(settings, CsvReader(), Layouts(settings, PROFILES), WRITERS)


def opened(session: Session, *files: str, account: str = "one") -> SessionState:
    """Open files with these rows for an account."""
    state = session.state()
    for rows in files:
        state = session.open("example.csv", (HEADER + rows).encode())
        state = session.set_account(state.files[-1].file.id, account, state.revision)
    return state


def test_an_empty_session() -> None:
    state = new_session().state()

    assert (state.files, state.accounts) == ((), {})


def test_amounts_are_read_only_for_an_account() -> None:
    session = new_session()
    state = session.open("example.csv", (HEADER + COFFEE).encode())
    (one,) = state.files
    assert (one.file.content, one.totals, state.accounts) == (None, None, {})

    state = session.set_account(one.file.id, "one", state.revision)
    (one,) = state.files
    assert one.totals == state.accounts["one"]
    assert (one.totals.currency_code, one.totals.transactions) == ("CAD", 1)
    assert (str(one.totals.money_in), str(one.totals.money_out)) == ("0.00", "-3.50")


# --- FIN-20: recognizing a file that is written in another way


def layout(key: str, **how: object) -> ImportProfile:
    columns = {
        "transaction_date": {"name": "Tag", "format": "DD.MM.YYYY"},
        "original_description": {"name": "Text"},
        "amount": {"name": "Betrag", "money_out": "negative"},
    }
    data = {"schema_version": 1, "key": key, "name": key, "format_key": "csv", "columns": columns}
    return ImportProfile.model_validate({**data, "header": ["Tag", "Text", "Betrag"], **how})


SEMICOLON = layout("semicolon", delimiter=";", decimal_character=",")
OLD = layout("old", delimiter=";", decimal_character=",", encoding="windows-1252")
INTRO = layout("intro", delimiter=";", decimal_character=",", lines_before_header=1)
OTHER_ROWS = "Tag;Text;Betrag\n01.02.2026;CAFÉ;-5,00\n"


def session_with(*profiles: ImportProfile) -> Session:
    settings: Settings = Accounts()  # type: ignore[assignment]
    return Session(settings, CsvReader(), Layouts(settings, (*PROFILES, *profiles)), WRITERS)


@pytest.mark.parametrize(
    ("content", "key"),
    [
        (OTHER_ROWS.encode(), "semicolon"),
        (OTHER_ROWS.encode("windows-1252"), "old"),
        (("Example Bank\n" + OTHER_ROWS).encode(), "intro"),
        ((HEADER + COFFEE).encode(), "simplii-bank-csv"),
    ],
)
def test_the_layout_is_found_by_header_and_way_of_writing(content: bytes, key: str) -> None:
    session = session_with(SEMICOLON, OLD, INTRO)

    (file,) = session.open("example.csv", content).files
    assert file.file.profile
    assert file.file.profile.key == key
    assert file.file.content_as_sent is None  # only the rows are kept

    (file,) = session.set_account(file.file.id, "one", session.state().revision).files
    assert file.file.content
    assert (len(file.file.content.transactions), file.file.content.invalid) == (1, ())


@pytest.mark.parametrize(
    ("content", "lines", "choices"),
    [
        (OTHER_ROWS.replace(";", ",").encode(), 1, []),
        (("Example Bank\n\n\nMore\n" + OTHER_ROWS).encode(), 5, []),
        # Not UTF-8, and no layout names Windows-1252 with commas.
        (OTHER_ROWS.replace(";", ",").encode("windows-1252"), 1, []),
        (b'"Tag;Text\r\n1;2\r3', 2, []),  # the first line cannot be read with commas
        # Two layouts fit, because the text has no accents. The program does not choose one.
        (OTHER_ROWS.replace("É", "E").encode(), 1, ["old", "semicolon"]),
    ],
)
def test_without_exactly_one_layout_a_file_opens_without_one(
    content: bytes, lines: int, choices: list[str]
) -> None:
    session = session_with(SEMICOLON, OLD)

    (file,) = session.open("example.csv", content).files

    assert (file.file.profile, file.file.source, file.totals) == (None, None, None)
    assert [one.key for one in file.file.choices] == choices
    assert file.file.content_as_sent == content  # to be read in another way
    assert file.file.lines == lines


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"", FileProblem.EMPTY_FILE),
        (b"\xef\xbb\xbf \r\n,;|\t\n", FileProblem.EMPTY_FILE),
        (OTHER_ROWS.encode("utf-16"), FileProblem.NOT_A_TEXT_FILE),
        (OTHER_ROWS.encode("utf-16-le"), FileProblem.NOT_A_TEXT_FILE),
        (b"A\n" * (MAX_ROWS + 2), FileProblem.TOO_MANY_ROWS),
        (b"A\r" * (MAX_ROWS + 1) + b"A", FileProblem.TOO_MANY_ROWS),
        (b"A" * (MAX_FILE_BYTES + 1), FileProblem.FILE_TOO_LARGE),
    ],
    ids=lambda value: value if isinstance(value, FileProblem) else "",
)
def test_a_file_that_can_never_be_read_is_refused(content: bytes, problem: FileProblem) -> None:
    session = session_with(SEMICOLON, OLD)

    with pytest.raises(FileRefusedError) as error:
        session.open("example.csv", content)

    assert (error.value.problem, error.value.__context__) == (problem, None)
    assert session.state().files == ()


def test_every_line_but_the_first_counts_for_a_file_without_layout() -> None:
    session = session_with()
    (file,) = session.open("example.csv", b"A\n" * (MAX_ROWS + 1)).files

    assert file.file.lines == MAX_ROWS
    with pytest.raises(FileRefusedError) as error:
        session.open("other.csv", b"A\nB")
    assert error.value.problem is FileProblem.TOO_MANY_ROWS


# --- Choosing a layout for an open file


def unknown(session: Session, content: str = OTHER_ROWS.replace("É", "E")) -> str:
    return session.open("example.csv", content.encode()).files[-1].file.id


def test_a_layout_that_fits_can_be_chosen_with_or_without_an_account() -> None:
    session = session_with(SEMICOLON, OLD)
    first, second = unknown(session), unknown(session)

    state = session.change(first, session.state().revision, profile_key="old")
    state = session.change(second, state.revision, profile_key="semicolon", account_id="one")

    one, two = state.files
    assert (one.file.profile, two.file.profile) == (OLD, SEMICOLON)
    for file in (one.file, two.file):
        assert (file.content_as_sent, file.choices, file.lines) == (None, (), 1)
    assert (one.totals, two.totals and two.totals.money_out) == (None, Decimal("-5.00"))
    state = session.set_account(first, "one", state.revision)
    assert state.files[0].totals == two.totals


def test_a_layout_from_another_way_of_writing_is_read_that_way() -> None:
    session = session_with(SEMICOLON)
    file_id = unknown(session, "Example Bank\n" + OTHER_ROWS)
    session.layouts = Layouts(Accounts(), (*PROFILES, SEMICOLON, INTRO))  # type: ignore[arg-type]

    state = session.change(file_id, session.state().revision, profile_key="intro", account_id="one")

    (file,) = state.files
    assert file.file.content
    assert [one.line for one in file.file.content.transactions] == [3]


@pytest.mark.parametrize("key", ["simplii-bank-csv", "intro", "unknown"])
def test_a_layout_that_does_not_fit_is_refused(key: str) -> None:
    session = session_with(SEMICOLON, OLD, INTRO)
    file_id = unknown(session)
    before = session.state()

    with pytest.raises(LayoutDoesNotFitError):
        session.change(file_id, before.revision, profile_key=key)

    assert session.state() == before


def test_a_file_with_a_layout_keeps_it() -> None:
    session = session_with(SEMICOLON, OLD)
    file_id = unknown(session)
    state = session.change(file_id, session.state().revision, profile_key="old")

    with pytest.raises(LayoutAlreadyChosenError):
        session.change(file_id, state.revision, profile_key="semicolon")
    with pytest.raises(LayoutAlreadyChosenError):
        session.preview(file_id, Draft(ReadOptions()))

    assert session.state() == state


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"profile_key": "semicolon", "account_id": "off"}, AccountCannotBeUsedError),
        ({"profile_key": "simplii-bank-csv", "account_id": "one"}, LayoutDoesNotFitError),
    ],
)
def test_a_change_happens_completely_or_not_at_all(
    change: dict[str, str], error: type[Exception]
) -> None:
    session = session_with(SEMICOLON, OLD)
    file_id = unknown(session)
    before = session.state()

    with pytest.raises(error):
        session.change(file_id, before.revision, **change)

    assert session.state() == before
    with pytest.raises(OldRevisionError):
        session.change(file_id, before.revision - 1, profile_key="semicolon")


# --- FIN-06: each transaction once


def test_the_same_file_twice_counts_once() -> None:
    state = opened(new_session(), COFFEE + PAY, COFFEE + PAY)

    assert [one.already_open for one in state.files] == [0, 2]
    assert state.accounts["one"].transactions == 2
    assert state.accounts["one"].money_out == Decimal("-3.50")


def test_identical_purchases_in_one_file_are_both_kept() -> None:
    state = opened(new_session(), COFFEE + COFFEE)

    assert state.accounts["one"].transactions == 2
    assert state.accounts["one"].money_out == Decimal("-7.00")


@pytest.mark.parametrize(
    ("first", "second", "already_open"),
    [(COFFEE, COFFEE + COFFEE, 1), (COFFEE + COFFEE, COFFEE, 1)],
)
def test_a_download_that_ends_between_two_identical_purchases(
    first: str, second: str, already_open: int
) -> None:
    state = opened(new_session(), first, second)

    assert state.files[1].already_open == already_open
    assert state.accounts["one"].transactions == 2


def test_closing_a_file_keeps_the_rows_that_it_shares() -> None:
    session = new_session()
    state = opened(session, COFFEE + LUNCH, LUNCH + PAY)
    assert state.accounts["one"].transactions == 3

    state = session.close(state.files[0].file.id, state.revision)

    assert [one.already_open for one in state.files] == [0]
    assert state.accounts["one"].transactions == 2
    assert state.accounts["one"].money_out == Decimal("-12.00")


def test_accounts_and_currencies_are_never_put_together() -> None:
    session = new_session()
    opened(session, COFFEE)
    state = opened(session, COFFEE, account="two")

    assert [one.already_open for one in state.files] == [0, 0]
    assert {key: (one.currency_code, one.transactions) for key, one in state.accounts.items()} == {
        "one": ("CAD", 1),
        "two": ("USD", 1),
    }


def test_another_account_reads_the_rows_again() -> None:
    session = new_session()
    state = opened(session, COFFEE)

    state = session.set_account(state.files[0].file.id, "two", state.revision)

    assert list(state.accounts) == ["two"]
    content = state.files[0].file.content
    assert content is not None
    assert content.transactions[0].currency_code == "USD"


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        (" CAFE   ONE ", "CAFE ONE", True),
        ("CAFE\u0301", "CAF\u00c9", True),
        ("CAFE ONE", "Cafe One", False),
        ("\ufb01ve", "five", False),  # NFC keeps it, NFKC would not
    ],
)
def test_texts_are_compared_as_in_the_transaction_number(
    first: str, second: str, same: bool
) -> None:
    assert (text_for_comparison(first) == text_for_comparison(second)) is same


ROWS = st.lists(st.sampled_from([COFFEE, LUNCH, PAY]), max_size=12)


@given(ROWS, st.data())
def test_two_overlapping_downloads_give_exactly_all_rows(
    rows: list[str], data: st.DataObject
) -> None:
    """Both contain whole days in the same order, as banks do."""
    rows = sorted(rows, key=lambda row: row[:10])
    end = data.draw(st.integers(0, len(rows)))
    # The later download starts with a whole day, so that it counts from the first equal row.
    starts = [i for i in range(end + 1) if i in (0, len(rows)) or rows[i][:10] != rows[i - 1][:10]]
    start = data.draw(st.sampled_from(starts))

    whole = opened(new_session(), "".join(rows))
    parts = opened(new_session(), "".join(rows[:end]), "".join(rows[start:]))

    assert parts.accounts["one"] == whole.accounts["one"]


# --- FIN-08: the same file for two accounts


def test_the_same_file_for_two_accounts_gives_a_warning() -> None:
    session = new_session()
    opened(session, COFFEE, COFFEE)  # twice for one account is no mistake
    state = session.state()
    assert [one.also_open_for for one in state.files] == [(), ()]

    state = opened(session, COFFEE, account="two")
    assert [one.also_open_for for one in state.files] == [("two",), ("two",), ("one",)]

    state = session.set_account(state.files[2].file.id, "one", state.revision)
    assert [one.also_open_for for one in state.files] == [(), (), ()]


@pytest.mark.parametrize(("first", "second"), [(COFFEE, COFFEE + LUNCH), ("", "")])
def test_single_equal_rows_and_empty_files_give_no_warning(first: str, second: str) -> None:
    session = new_session()
    opened(session, first)
    state = opened(session, second, account="two")

    assert [one.also_open_for for one in state.files] == [(), ()]


def test_a_file_without_an_account_gives_no_warning() -> None:
    session = new_session()
    opened(session, COFFEE)
    state = session.open("example.csv", (HEADER + COFFEE).encode())

    assert [one.also_open_for for one in state.files] == [(), ()]


# --- Changes and limits


def test_a_change_needs_the_current_revision() -> None:
    session = new_session()
    before = opened(session, COFFEE)
    file_id, old = before.files[0].file.id, before.revision - 1

    with pytest.raises(OldRevisionError):
        session.set_account(file_id, "two", old)
    with pytest.raises(OldRevisionError):
        session.close(file_id, old)
    with pytest.raises(OldRevisionError):
        session.finish(old)
    assert session.state() == before


def test_finish_forgets_everything_and_never_repeats_a_revision() -> None:
    session = new_session()
    before = opened(session, COFFEE, PAY)

    after = session.finish(before.revision)

    assert (after.files, after.accounts) == ((), {})
    assert after.revision > before.revision
    with pytest.raises(FileNotOpenError):
        session.file(before.files[0].file.id)


@pytest.mark.parametrize("account", ["unknown", "off", "budget-only", "later-currency"])
def test_only_accounts_with_bank_files_can_be_used(account: str) -> None:
    session = new_session()
    state = session.open("example.csv", (HEADER + COFFEE).encode())

    with pytest.raises(AccountCannotBeUsedError):
        session.set_account(state.files[0].file.id, account, state.revision)
    assert session.state() == state


def test_a_closed_file_cannot_be_changed() -> None:
    session = new_session()
    state = opened(session, COFFEE)
    file_id = state.files[0].file.id
    state = session.close(file_id, state.revision)

    with pytest.raises(FileNotOpenError):
        session.set_account(file_id, "one", state.revision)
    with pytest.raises(FileNotOpenError):
        session.close(file_id, state.revision)


def test_a_file_without_layout_has_no_rows_also_with_an_account() -> None:
    session = new_session()
    state = session.open("example.csv", b"Some,Other,Header\n1,2,3\n")

    state = session.set_account(state.files[0].file.id, "one", state.revision)

    (file,) = state.files
    assert (file.file.account_id, file.file.content, file.totals) == ("one", None, None)
    assert (state.accounts, file.also_open_for) == ({}, ())


def test_the_limit_of_rows_is_for_all_files_together() -> None:
    session = new_session()
    half = (HEADER + COFFEE * (MAX_ROWS // 2)).encode()
    session.open("1.csv", half)
    state = session.open("2.csv", half)

    with pytest.raises(FileRefusedError) as error:
        session.open("3.csv", (HEADER + COFFEE).encode())
    assert error.value.problem is FileProblem.TOO_MANY_ROWS
    assert session.state() == state

    # Closing a file makes room again.
    session.close(state.files[0].file.id, state.revision)
    assert len(session.open("3.csv", (HEADER + COFFEE).encode()).files) == 2


def test_files_opened_at_once_are_all_there() -> None:
    session = new_session()

    with ThreadPoolExecutor(8) as threads:
        list(threads.map(lambda i: session.open(f"{i}.csv", (HEADER + COFFEE).encode()), range(20)))

    assert len(session.state().files) == 20


def test_stopping_needs_an_agreement_for_exactly_this_state() -> None:
    session = new_session()
    session.check_stop(None)  # nothing is open
    before = opened(session, COFFEE)
    with pytest.raises(FilesAreOpenError):
        session.check_stop(None)

    now = opened(session, PAY)  # in another tab
    with pytest.raises(OldRevisionError):
        session.check_stop(before.revision)
    session.check_stop(now.revision)

    session.finish(now.revision)
    session.check_stop(before.revision)  # nothing is left to lose


def test_nothing_from_a_file_is_shown_in_messages() -> None:
    session = new_session()
    session.open("PRIVATE.csv", (HEADER + "10/02/2026,PRIVATE,9876.54,\n").encode())
    state = session.state()
    state = session.set_account(state.files[0].file.id, "one", state.revision)

    for private in ("PRIVATE", "9876"):
        assert private not in repr(state)


def test_a_real_account_can_be_used(local_settings: UserSettings) -> None:
    account = local_settings.add_account(NewAccount("example-one", "One", "Example Bank", "GBP"))
    session = Session(local_settings, CsvReader(), Layouts(local_settings, PROFILES), WRITERS)

    state = opened(session, COFFEE, account=account.id)

    assert state.accounts[account.id].currency_code == "GBP"
