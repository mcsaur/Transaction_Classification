"""Saved payees and their texts: DB-03, real deletion, separate users. All names are invented."""

import sqlite3
import traceback
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
import sqlalchemy as sa

from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    SettingsFile,
    UserSettings,
    open_settings,
)
from transaction_classification.application.payees import (
    AliasChange,
    AliasTakenBySwitchedOffError,
    AliasTakenError,
    NewAlias,
    NewPayee,
    Payee,
    PayeeKind,
    PayeeNameTakenError,
    PayeeNotFoundError,
)
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import TextMatch, WrongIdentifyingTextError

EXACT, PREFIX, CONTAINS = TextMatch.EXACT, TextMatch.PREFIX, TextMatch.CONTAINS
PETS = NewPayee("Example Pets", PayeeKind.MERCHANT, aliases=(NewAlias(PREFIX, "example pets"),))
MARKER = "Marker-Payee-4402"


@pytest.fixture
def opened(tmp_path: Path) -> SettingsFile:
    """A new settings file."""
    return open_settings(tmp_path)


@pytest.fixture
def settings(opened: SettingsFile) -> UserSettings:
    """The settings of the local user."""
    return opened.for_user(opened.local_user_id)


@pytest.fixture
def database(tmp_path: Path, settings: UserSettings) -> Iterator[sqlite3.Connection]:
    """The file itself with two payees, to show what the database refuses without our code."""
    settings.add_payee(PETS)
    settings.add_payee(NewPayee("Example Books", PayeeKind.OTHER))
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def texts(payee: Payee) -> list[tuple[str, str, str | None]]:
    return [(alias.match.value, alias.text, alias.institution) for alias in payee.aliases]


# --- Saving


NO_STORE = (PayeeKind.PERSON, PayeeKind.OWN_ACCOUNT, PayeeKind.CASH)


@pytest.mark.parametrize("kind", list(PayeeKind))
def test_only_who_sells_something_has_a_merchant_type(
    tmp_path: Path, settings: UserSettings, kind: PayeeKind
) -> None:
    """A person, an own account and cash have none, whatever is sent and in whatever order."""
    sent = MerchantType.PET_STORE
    expected = None if kind in NO_STORE else sent

    added = settings.add_payee(NewPayee("Example One", kind, merchant_type=sent))
    other = settings.add_payee(NewPayee("Example Two", kind))
    changed = settings.change_payee(other.id, other.revision, {"merchant_type": sent})
    shop = settings.add_payee(NewPayee("Example Three", PayeeKind.MERCHANT, merchant_type=sent))
    turned = settings.change_payee(shop.id, shop.revision, {"kind": kind})
    both = settings.change_payee(
        turned.id, turned.revision, {"kind": kind, "merchant_type": MerchantType.CAFE}
    )

    assert [one.merchant_type for one in (added, changed, turned)] == [expected] * 3
    assert both.merchant_type == (None if kind in NO_STORE else MerchantType.CAFE)
    again = open_settings(tmp_path)
    saved = {one.name: one.merchant_type for one in again.for_user(again.local_user_id).payees()}
    assert saved == {
        "Example One": expected,
        "Example Two": expected,
        "Example Three": both.merchant_type,
    }


@pytest.mark.parametrize("change", ["merchant_type = ''", "merchant_type = 'cafe', kind = 'cash'"])
def test_the_database_refuses_a_wrong_merchant_type(
    database: sqlite3.Connection, change: str
) -> None:
    """Also without our code."""
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        database.execute(f"UPDATE payees SET {change}")  # noqa: S608 - fixed texts


def test_a_payee_and_its_texts_survive_a_restart(tmp_path: Path, settings: UserSettings) -> None:
    new = NewPayee(
        "Éxample  Pets",
        PayeeKind.MERCHANT,
        aliases=(NewAlias(PREFIX, "  ÉXAMPLE   Pets "), NewAlias(EXACT, "Pets", "Example  BANK")),
    )

    saved = settings.add_payee(new)

    assert texts(saved) == [("exact", "pets", "example bank"), ("prefix", "éxample pets", None)]
    assert (saved.name, saved.is_active, saved.revision) == ("Éxample  Pets", True, 1)
    again = open_settings(tmp_path)
    assert again.for_user(again.local_user_id).payees() == [saved]


@pytest.mark.parametrize("kind", PayeeKind)
def test_only_people_and_payment_services_are_asked_about_each_time(
    settings: UserSettings, kind: PayeeKind
) -> None:
    usual = settings.add_payee(NewPayee("As usual", kind))
    chosen = settings.add_payee(NewPayee("Chosen", kind, ask_each_time=not usual.ask_each_time))

    assert usual.ask_each_time == (kind in {PayeeKind.PERSON, PayeeKind.PAYMENT_SERVICE})
    assert chosen.ask_each_time != usual.ask_each_time


def test_payees_are_sorted_by_name(settings: UserSettings) -> None:
    for name in ("pets", "Books", "Travel"):
        settings.add_payee(NewPayee(name, PayeeKind.MERCHANT))

    assert [payee.name for payee in settings.payees()] == ["Books", "pets", "Travel"]


def test_a_payee_with_a_wrong_text_is_not_saved_at_all(settings: UserSettings) -> None:
    settings.add_payee(PETS)
    good = NewAlias(EXACT, "example books")

    for wrong, error in (
        (NewAlias(PREFIX, "b"), WrongIdentifyingTextError),
        (NewAlias(PREFIX, "example pets"), AliasTakenError),
        (good, AliasTakenError),  # twice in the same payee
    ):
        with pytest.raises(error):
            settings.add_payee(NewPayee("Example Books", PayeeKind.OTHER, aliases=(good, wrong)))

    assert [payee.name for payee in settings.payees()] == ["Example Pets"]


@pytest.mark.parametrize("institution", ["", "   ", "\u00a0"])
def test_a_text_for_one_bank_never_becomes_a_text_for_all_banks(
    settings: UserSettings, institution: str
) -> None:
    for_one_bank = NewAlias(EXACT, "pets", "Example Bank")
    pets = settings.add_payee(NewPayee("Pets", PayeeKind.OTHER, aliases=(for_one_bank,)))
    without_name = NewAlias(EXACT, "other", institution)

    with pytest.raises(WrongIdentifyingTextError):
        settings.add_payee(NewPayee("Other", PayeeKind.OTHER, aliases=(without_name,)))
    with pytest.raises(WrongIdentifyingTextError):
        settings.add_alias(pets.id, 1, without_name)
    with pytest.raises(WrongIdentifyingTextError):
        settings.change_alias(pets.id, 1, pets.aliases[0].id, {"institution": institution})

    assert settings.payees() == [pets]
    everywhere = settings.change_alias(pets.id, 1, pets.aliases[0].id, {"institution": None})
    assert texts(everywhere) == [("exact", "pets", None)]


# --- DB-03: nothing exists twice


@pytest.mark.parametrize("institution", [None, "Example Bank"])
@pytest.mark.parametrize("text", ["example pets", "EXAMPLE  Pets"])
def test_two_payees_cannot_have_the_same_text(
    settings: UserSettings, institution: str | None, text: str
) -> None:
    first = NewPayee("First", PayeeKind.OTHER, aliases=(NewAlias(EXACT, text, institution),))
    settings.add_payee(first)
    again = institution and institution.upper()
    second = settings.add_payee(NewPayee("Second", PayeeKind.OTHER))

    with pytest.raises(AliasTakenError):
        settings.add_alias(second.id, 1, NewAlias(EXACT, "example pets", again))

    assert second in settings.payees()


def test_the_same_text_in_another_way_is_another_text(settings: UserSettings) -> None:
    settings.add_payee(PETS)
    others = (
        NewAlias(EXACT, "example pets"),
        NewAlias(PREFIX, "example pets", "Example Bank"),
        NewAlias(PREFIX, "example pets shop"),
    )

    other = settings.add_payee(NewPayee("Other", PayeeKind.OTHER, aliases=others))

    assert len(other.aliases) == 3


def test_a_conflict_with_a_switched_off_payee_is_said(settings: UserSettings) -> None:
    pets = settings.add_payee(PETS)
    settings.change_payee(pets.id, 1, {"is_active": False})

    with pytest.raises(AliasTakenBySwitchedOffError):
        settings.add_payee(NewPayee("Other", PayeeKind.OTHER, aliases=PETS.aliases))


def test_the_database_itself_refuses_the_same_text_for_all_banks(
    database: sqlite3.Connection,
) -> None:
    """In a plain UNIQUE, two NULL values would count as different."""
    copy = (
        "INSERT INTO payee_aliases SELECT user_id, 'other-id', "
        "(SELECT id FROM payees WHERE name = 'Example Books'), {}, match, text FROM payee_aliases"
    )
    for institution in ("''", "NULL"):
        with pytest.raises(sqlite3.IntegrityError):
            database.execute(copy.format(institution))
    database.execute(copy.format("'example bank'"))

    assert database.execute("SELECT count(*) FROM payee_aliases").fetchone() == (2,)


# The last one has the accent as a character of its own.
@pytest.mark.parametrize("twin", ["Café Éxample", "CAFÉ  ÉXAMPLE", "Cafe\u0301 E\u0301xample"])
def test_a_name_exists_once_also_in_other_capitals(settings: UserSettings, twin: str) -> None:
    saved = settings.add_payee(NewPayee("Café Éxample", PayeeKind.MERCHANT))
    other = settings.add_payee(NewPayee("Cafe Example", PayeeKind.MERCHANT))

    with pytest.raises(PayeeNameTakenError) as error:
        settings.add_payee(NewPayee(twin, PayeeKind.PERSON))
    with pytest.raises(PayeeNameTakenError):
        settings.change_payee(other.id, 1, {"name": twin})

    assert twin not in "".join(traceback.format_exception(error.value))
    assert settings.payees() == [other, saved]
    # The same payee can get other capitals.
    assert settings.change_payee(saved.id, 1, {"name": twin}).name == twin


@pytest.mark.parametrize(
    "change",
    [
        "payees SET kind = 'shop'",
        "payees SET name = ' x'",
        "payees SET name_key = ''",
        "payees SET ask_each_time = 2",
        "payees SET is_active = 'yes'",
        "payees SET revision = 0",
        "payees SET user_id = 'nobody'",
        "payee_aliases SET match = 'inside'",
        "payee_aliases SET text = ''",
        "payee_aliases SET text = 'm'",
        "payee_aliases SET match = 'contains', text = 'f'",
        "payee_aliases SET match = 'other'",
        "payee_aliases SET institution = ' x'",
        "payee_aliases SET payee_id = 'nobody'",
    ],
)
def test_the_database_refuses_wrong_values(database: sqlite3.Connection, change: str) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(f"UPDATE {change}")


# --- Changing


def test_a_changed_payee_keeps_the_rest(settings: UserSettings) -> None:
    pets = settings.add_payee(PETS)

    named = settings.change_payee(pets.id, 1, {"name": "Pet Shop", "kind": PayeeKind.PERSON})
    off = settings.change_payee(pets.id, 2, {"is_active": False, "ask_each_time": True})

    assert (named.name, named.kind, named.ask_each_time) == ("Pet Shop", PayeeKind.PERSON, False)
    assert (off.name, off.is_active, off.ask_each_time) == ("Pet Shop", False, True)
    assert (off.aliases, off.revision) == (pets.aliases, 3)
    assert settings.payees() == [off]


def test_a_short_start_is_saved_and_changed(settings: UserSettings) -> None:
    store = settings.add_payee(NewPayee("Mac", PayeeKind.OTHER, aliases=(NewAlias(PREFIX, "Mac"),)))

    shorter = settings.change_alias(store.id, 1, store.aliases[0].id, {"text": "MA"})

    assert texts(store) == [("prefix", "mac", None)]
    assert texts(shorter) == [("prefix", "ma", None)]


def test_a_contained_text_is_saved_and_changed(settings: UserSettings) -> None:
    lender = settings.add_payee(
        NewPayee("Lender", PayeeKind.OTHER, aliases=(NewAlias(CONTAINS, " Example  LENDER"),))
    )
    alias = lender.aliases[0].id

    shorter = settings.change_alias(lender.id, 1, alias, {"text": "Lender"})

    assert texts(lender) == [("contains", "example lender", None)]
    assert texts(shorter) == [("contains", "lender", None)]
    with pytest.raises(WrongIdentifyingTextError):
        settings.change_alias(lender.id, 2, alias, {"text": "l"})
    # The same words can be compared in another way too, but only once in each.
    other = settings.add_payee(NewPayee("Other", PayeeKind.OTHER, aliases=()))
    with pytest.raises(AliasTakenError):
        settings.add_alias(other.id, 1, NewAlias(CONTAINS, "lender"))
    both = settings.add_alias(other.id, 1, NewAlias(PREFIX, "lender"))
    assert texts(both) == [("prefix", "lender", None)]


def test_a_text_is_changed_in_one_step(settings: UserSettings) -> None:
    pets = settings.add_payee(PETS)
    settings.add_payee(
        NewPayee("Other", PayeeKind.OTHER, aliases=(NewAlias(EXACT, "example books"),))
    )
    alias = pets.aliases[0].id

    same = settings.change_alias(pets.id, 1, alias, {"text": "EXAMPLE PETS"})
    longer = settings.change_alias(pets.id, 2, alias, {"text": "Example Pets Shop"})
    bank = settings.change_alias(pets.id, 3, alias, {"institution": "Example Bank"})

    assert texts(same) == texts(pets)
    assert texts(longer) == [("prefix", "example pets shop", None)]
    assert texts(bank) == [("prefix", "example pets shop", "example bank")]
    assert bank.aliases[0].id == alias
    with pytest.raises(WrongIdentifyingTextError):
        settings.change_alias(pets.id, 4, alias, {"text": "m"})
    taken: AliasChange = {"text": "example books", "match": EXACT, "institution": None}
    with pytest.raises(AliasTakenError):
        settings.change_alias(pets.id, 4, alias, taken)
    assert bank in settings.payees()  # the old text is still there


def test_every_change_needs_the_current_revision(settings: UserSettings) -> None:
    pets = settings.add_payee(PETS)
    now = settings.add_alias(pets.id, 1, NewAlias(EXACT, "pets"))
    alias = now.aliases[0].id

    for revision in (0, 1, 3):
        with pytest.raises(OldRevisionError):
            settings.change_payee(pets.id, revision, {"name": "Other"})
        with pytest.raises(OldRevisionError):
            settings.add_alias(pets.id, revision, NewAlias(EXACT, "other"))
        with pytest.raises(OldRevisionError):
            settings.change_alias(pets.id, revision, alias, {"text": "other"})
        with pytest.raises(OldRevisionError):
            settings.delete_alias(pets.id, revision, alias)
        with pytest.raises(OldRevisionError):
            settings.delete_payee(pets.id, revision)

    assert settings.payees() == [now]


def test_a_text_of_another_payee_is_not_found(settings: UserSettings) -> None:
    pets = settings.add_payee(PETS)
    other = settings.add_payee(NewPayee("Other", PayeeKind.OTHER))

    with pytest.raises(PayeeNotFoundError):
        settings.delete_alias(other.id, 1, pets.aliases[0].id)
    with pytest.raises(PayeeNotFoundError):
        settings.change_alias(other.id, 1, pets.aliases[0].id, {"text": "something"})

    assert settings.payees() == [pets, other]  # also the revision


# --- Deleting


def marked(settings: UserSettings) -> Payee:
    """Save a payee whose name, text and bank can be found in the file."""
    alias = NewAlias(PREFIX, f"{MARKER} text", f"{MARKER} bank")
    return settings.add_payee(NewPayee(MARKER, PayeeKind.PERSON, aliases=(alias,)))


def marker_in(folder: Path) -> bool:
    return any(MARKER.lower().encode() in file.read_bytes().lower() for file in folder.iterdir())


@pytest.mark.parametrize("others", [0, 300])
def test_a_deleted_payee_is_gone_from_the_bytes_of_the_file(
    tmp_path: Path, settings: UserSettings, others: int
) -> None:
    """Without secure_delete, SQLite leaves the name in the free space of the file."""
    for number in range(others):  # so that the payee is not in the only page of its table
        text = NewAlias(EXACT, f"example {number}")
        settings.add_payee(NewPayee(f"Example {number}", PayeeKind.OTHER, aliases=(text,)))
    payee = marked(settings)
    assert marker_in(tmp_path)

    settings.delete_payee(payee.id, 1)

    assert len(settings.payees()) == others
    assert not marker_in(tmp_path)


def test_a_replaced_name_and_a_deleted_text_are_gone_too(
    tmp_path: Path, settings: UserSettings
) -> None:
    payee = marked(settings)

    settings.change_payee(payee.id, 1, {"name": "Other"})
    left = settings.delete_alias(payee.id, 2, payee.aliases[0].id)

    assert left.aliases == ()
    assert not marker_in(tmp_path)


def test_copies_from_before_upgrades_are_deleted_only_on_request(
    tmp_path: Path, settings: UserSettings
) -> None:
    payee = marked(settings)
    copies = ["settings-before-0005-2.db", "settings-before-0005.db"]
    for name in copies:
        (tmp_path / name).write_bytes((tmp_path / FILE_NAME).read_bytes())
    (tmp_path / "settings-before-holiday.db").touch()  # not a copy of the program

    settings.delete_payee(payee.id, 1)
    assert settings.copies() == copies
    assert marker_in(tmp_path)

    assert settings.delete_copies() == []
    assert settings.copies() == []
    assert not marker_in(tmp_path)
    assert {file.name for file in tmp_path.iterdir()} == {FILE_NAME, "settings-before-holiday.db"}


def test_a_copy_that_cannot_be_deleted_is_named(
    tmp_path: Path, settings: UserSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("settings-before-0004.db", "settings-before-0005.db"):
        (tmp_path / name).touch()
    unlink = Path.unlink

    def refuse(self: Path, *, missing_ok: bool = False) -> None:
        if self.name == "settings-before-0004.db":
            raise PermissionError
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refuse)

    assert settings.delete_copies() == ["settings-before-0004.db"]


# --- ADR-020: every setting belongs to one user


def test_one_user_neither_sees_nor_changes_the_payees_of_another(
    tmp_path: Path, opened: SettingsFile, settings: UserSettings
) -> None:
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("INSERT INTO users (id) VALUES ('second-user')")
    second = opened.for_user("second-user")
    mine = settings.add_payee(PETS)
    alias = mine.aliases[0].id

    assert second.payees() == []
    with pytest.raises(PayeeNotFoundError):
        second.change_payee(mine.id, 1, {"name": "Other"})
    with pytest.raises(PayeeNotFoundError):
        second.delete_payee(mine.id, 1)
    with pytest.raises(PayeeNotFoundError):
        second.add_alias(mine.id, 1, NewAlias(EXACT, "other"))
    with pytest.raises(PayeeNotFoundError):
        second.delete_alias(mine.id, 1, alias)

    theirs = second.add_payee(PETS)  # the same name and text, because they belong to someone else
    second.delete_payee(theirs.id, 1)

    assert settings.payees() == [mine]


def test_texts_stay_with_their_user_even_if_two_payees_have_the_same_id(
    opened: SettingsFile, database: sqlite3.Connection
) -> None:
    database.execute("INSERT INTO users (id) VALUES ('second-user')")
    database.execute(
        "INSERT INTO payees SELECT 'second-user', id, name, name_key, kind, ask_each_time, "
        "is_active, revision, merchant_type FROM payees"
    )

    assert [payee.aliases for payee in opened.for_user("second-user").payees()] == [(), ()]


def test_errors_and_descriptions_show_no_names(settings: UserSettings) -> None:
    payee = marked(settings)
    nobody = NewPayee(f"{MARKER} 2", PayeeKind.PERSON, aliases=payee.aliases)

    with pytest.raises(AliasTakenError) as error:
        settings.add_payee(nobody)

    shown = "".join(traceback.format_exception(error.value)) + repr(payee) + repr(nobody)
    assert MARKER.lower() not in shown.lower()


def test_the_program_checks_links_between_tables(opened: SettingsFile) -> None:
    with pytest.raises(sa.exc.IntegrityError):
        opened.for_user("nobody").add_payee(PETS)
