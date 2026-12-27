"""The settings file: DB-03, DB-07 and the separation of users (ADR-020). All names are invented."""

import dataclasses
import sqlite3
import traceback
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command

from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    UNFINISHED_NAME,
    SettingsFileError,
    UserSettings,
    open_settings,
)
from transaction_classification.adapters.tables import metadata
from transaction_classification.application.settings import (
    AccountChange,
    AccountNotFoundError,
    ColorMode,
    NameTakenError,
    NewAccount,
    OldRevisionError,
    Preferences,
    ReferenceKeyTakenError,
    Theme,
)

CHECKING = NewAccount(
    reference_key="example-checking",
    name="Example Checking",
    institution="Example Bank",
    currency_code="CAD",
    changeover_date=date(2026, 12, 1),
)


@pytest.fixture
def settings(tmp_path: Path) -> UserSettings:
    """The settings of the local user."""
    opened = open_settings(tmp_path)
    return opened.for_user(opened.local_user_id)


@pytest.fixture
def database(tmp_path: Path, settings: UserSettings) -> Iterator[sqlite3.Connection]:
    """The file itself with one account, to show what the database refuses without our code."""
    settings.add_account(CHECKING)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


# --- Saving and opening


def test_settings_survive_a_restart(tmp_path: Path, settings: UserSettings) -> None:
    saved = settings.add_account(CHECKING)
    settings.change_preferences(1, theme=Theme.PLUM)
    settings.change_preferences(2, theme=Theme.EVERGREEN)

    reopened = open_settings(tmp_path)
    again = reopened.for_user(reopened.local_user_id)

    assert again.accounts() == [saved]
    assert saved.changeover_date == date(2026, 12, 1)
    assert (saved.is_imported, saved.is_active, saved.revision) == (True, True, 1)
    assert again.preferences() == Preferences(theme=Theme.EVERGREEN, revision=3)


def test_accounts_are_sorted_by_name(settings: UserSettings) -> None:
    for key, name in (("b", "savings"), ("c", "Visa"), ("a", "Checking")):
        settings.add_account(dataclasses.replace(CHECKING, reference_key=key, name=name))

    assert [account.name for account in settings.accounts()] == ["Checking", "savings", "Visa"]


def test_a_start_that_was_cut_off_leaves_no_half_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(*_: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as broken:
        broken.setattr(command, "upgrade", crash)
        with pytest.raises(KeyboardInterrupt):
            open_settings(tmp_path)
    assert not (tmp_path / FILE_NAME).exists()

    assert open_settings(tmp_path).local_user_id
    assert not (tmp_path / UNFINISHED_NAME).exists()


def test_the_folder_can_have_any_name(tmp_path: Path) -> None:
    folder = tmp_path / "100% é #1 & more"
    folder.mkdir()

    assert open_settings(folder).local_user_id == open_settings(folder).local_user_id


def described_tables(file: Path) -> dict[str, dict[str, Sequence[object]]]:
    """Return what each table consists of.

    Its SQL text cannot be compared: SQLite writes an added column in another way than a new table.
    """
    with closing(sqlite3.connect(file)) as connection:

        def ask(pragma: str, name: str) -> list[tuple[object, ...]]:
            return connection.execute(f"PRAGMA {pragma}('{name}')").fetchall()

        tables = connection.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'")
        return {
            name: {
                # Name, type, not null, default value, position in the key
                "columns": [column[1:] for column in ask("table_info", name)],
                "strict": [row[5] for row in ask("table_list", name)],
                "links": sorted(link[2:] for link in ask("foreign_key_list", name)),
                "unique": sorted(
                    tuple(column[2] for column in ask("index_info", str(index[1])))
                    for index in ask("index_list", name)
                    if index[2]
                ),
                "checks": sorted(checks_in(sql)),
            }
            for name, sql in tables.fetchall()
        }


def checks_in(sql: str) -> Iterator[str]:
    """Yield the rule inside each CHECK (...)."""
    for part in sql.split("CHECK (")[1:]:
        open_brackets = 1
        for position, character in enumerate(part):
            open_brackets += {"(": 1, ")": -1}.get(character, 0)
            if open_brackets == 0:
                yield " ".join(part[:position].split())
                break


def test_the_migrations_make_the_same_tables_as_the_code(
    tmp_path: Path, settings: UserSettings
) -> None:
    assert settings.accounts() == []
    engine = sa.create_engine(f"sqlite:///{(tmp_path / 'expected.db').as_posix()}")
    metadata.create_all(engine)
    engine.dispose()

    migrated = described_tables(tmp_path / FILE_NAME)
    del migrated["alembic_version"]
    assert migrated == described_tables(tmp_path / "expected.db")
    # The description must not be empty by mistake.
    assert migrated["users"]["checks"] == [
        "bank_categories_revision >= 1",
        "preferences_revision >= 1",
    ]
    assert len(migrated["accounts"]["checks"]) == 7
    assert len(migrated["accounts"]["unique"]) == 3
    assert migrated["accounts"]["links"]
    assert migrated["accounts"]["strict"] == [1]


# --- Preferences and their revision (API-03)


def test_nothing_chosen_means_the_defaults(settings: UserSettings) -> None:
    assert settings.preferences() == Preferences(Theme.HARBOR, ColorMode.SYSTEM, revision=1)


def test_a_change_leaves_the_other_preference_as_it_is(settings: UserSettings) -> None:
    settings.change_preferences(1, theme=Theme.PLUM)

    saved = settings.change_preferences(2, color_mode=ColorMode.DARK)

    assert saved == settings.preferences() == Preferences(Theme.PLUM, ColorMode.DARK, revision=3)


@pytest.mark.parametrize("revision", [0, 1, 3])
def test_a_change_based_on_another_revision_saves_nothing(
    settings: UserSettings, revision: int
) -> None:
    before = settings.change_preferences(1, theme=Theme.PLUM)

    with pytest.raises(OldRevisionError):
        settings.change_preferences(revision, theme=Theme.EVERGREEN, color_mode=ColorMode.DARK)

    assert settings.preferences() == before


def test_a_change_that_fails_does_not_count(tmp_path: Path, settings: UserSettings) -> None:
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON app_settings WHEN new.key = 'color_mode' "
            "BEGIN SELECT RAISE(ABORT, 'invented failure'); END"
        )

    with pytest.raises(sa.exc.IntegrityError):
        settings.change_preferences(1, theme=Theme.PLUM, color_mode=ColorMode.DARK)

    assert settings.preferences() == Preferences()


def test_of_many_changes_at_once_only_one_succeeds(settings: UserSettings) -> None:
    def change(_: int) -> bool:
        try:
            settings.change_preferences(1, theme=Theme.PLUM)
        except OldRevisionError:
            return False
        return True

    with ThreadPoolExecutor(8) as threads:
        succeeded = list(threads.map(change, range(8)))

    assert succeeded.count(True) == 1
    assert settings.preferences().revision == 2


def test_an_unknown_saved_value_counts_as_the_default(
    tmp_path: Path, settings: UserSettings
) -> None:
    settings.change_preferences(1, theme=Theme.PLUM, color_mode=ColorMode.DARK)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("UPDATE app_settings SET value = 'later' WHERE key = 'theme'")

    assert settings.preferences() == Preferences(Theme.HARBOR, ColorMode.DARK, revision=2)


# --- DB-03: the database itself refuses wrong values


@pytest.mark.parametrize(
    "change",
    [
        "currency_code = 'cad'",
        "currency_code = 'CA'",
        "currency_code = ''",
        "changeover_date = '2026-02-30'",
        "changeover_date = '01/12/2026'",
        "changeover_date = ''",
        "is_imported = 2",
        "is_active = 'yes'",
        "revision = 0",
        "revision = 1.5",
        "name = ''",
        "name = ' Example'",
        "name = NULL",
        "reference_key = 'another-key'",
        "reference_key = ''",
        "user_id = 'nobody'",
    ],
)
def test_the_database_refuses_wrong_values(database: sqlite3.Connection, change: str) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(f"UPDATE accounts SET {change}")  # noqa: S608 - fixed texts


def test_the_database_accepts_right_values(database: sqlite3.Connection) -> None:
    database.execute(
        "UPDATE accounts SET name = 'New name', currency_code = 'USD', changeover_date = NULL, "
        "is_imported = 0, revision = 2, reference_key = reference_key"
    )
    assert database.execute("SELECT name, revision FROM accounts").fetchall() == [("New name", 2)]


@pytest.mark.parametrize(
    ("field", "expected"), [("reference_key", ReferenceKeyTakenError), ("name", NameTakenError)]
)
def test_an_account_exists_once_and_the_error_shows_no_private_text(
    settings: UserSettings, field: str, expected: type[Exception]
) -> None:
    settings.add_account(CHECKING)
    other = NewAccount("other-key", "Other name", "Example Bank", "CAD")
    twin = dataclasses.replace(other, **{field: getattr(CHECKING, field)})

    with pytest.raises(expected) as error:
        settings.add_account(twin)

    shown = "".join(traceback.format_exception(error.value))
    for private in (twin.name, twin.reference_key, twin.institution):
        assert private not in shown
    assert len(settings.accounts()) == 1


def test_the_program_checks_links_between_tables(tmp_path: Path) -> None:
    nobody = open_settings(tmp_path).for_user("nobody")

    with pytest.raises(sa.exc.IntegrityError):
        nobody.add_account(CHECKING)


# --- Changing an account


def test_a_changed_account_survives_a_restart(tmp_path: Path, settings: UserSettings) -> None:
    saved = settings.add_account(CHECKING)

    first = settings.change_account(saved.id, 1, {"name": "New name", "is_active": False})
    second = settings.change_account(saved.id, 2, {"changeover_date": None})

    assert first == dataclasses.replace(saved, name="New name", is_active=False, revision=2)
    assert second == dataclasses.replace(first, changeover_date=None, revision=3)
    reopened = open_settings(tmp_path)
    assert reopened.for_user(reopened.local_user_id).accounts() == [second]


@pytest.mark.parametrize("revision", [0, 1, 3])
def test_an_outdated_change_of_an_account_saves_nothing(
    settings: UserSettings, revision: int
) -> None:
    saved = settings.add_account(CHECKING)
    before = settings.change_account(saved.id, 1, {"name": "New name"})

    with pytest.raises(OldRevisionError):
        settings.change_account(saved.id, revision, {"name": "Newer name"})

    assert settings.accounts() == [before]


def test_an_account_cannot_take_the_name_of_another(settings: UserSettings) -> None:
    settings.add_account(CHECKING)
    other = settings.add_account(NewAccount("other-key", "Other name", "Example Bank", "CAD"))

    with pytest.raises(NameTakenError):
        settings.change_account(other.id, 1, {"name": CHECKING.name})

    assert other in settings.accounts()


# --- ADR-020: every setting belongs to one user


def test_one_user_neither_sees_nor_changes_the_settings_of_another(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("INSERT INTO users (id) VALUES ('second-user')")
    first, second = opened.for_user(opened.local_user_id), opened.for_user("second-user")
    mine = first.add_account(CHECKING)
    first.change_preferences(1, theme=Theme.PLUM, preferred_target="mmex-qif")

    assert second.accounts() == []
    assert second.preferences() == Preferences()
    change: AccountChange = {"name": "Changed by someone else"}
    with pytest.raises(AccountNotFoundError):
        second.change_account(mine.id, mine.revision, change)

    # The same names are allowed, because they belong to someone else.
    theirs = second.add_account(CHECKING)
    second.change_preferences(1, theme=Theme.EVERGREEN)

    assert first.accounts() == [mine]
    assert second.accounts() == [theirs]
    assert first.preferences() == Preferences(
        theme=Theme.PLUM, revision=2, preferred_target="mmex-qif"
    )
    assert second.preferences() == Preferences(theme=Theme.EVERGREEN, revision=2)


def test_every_table_belongs_to_a_user(database: sqlite3.Connection) -> None:
    """Looks at the real file, so that a later table cannot forget it."""
    query = "SELECT name FROM sqlite_master WHERE type = 'table'"
    tables = {name for (name,) in database.execute(query)} - {"users", "alembic_version"}
    assert tables >= {"accounts", "app_settings"}
    for table in tables:
        columns = {row[1]: row for row in database.execute(f"PRAGMA table_info({table})")}
        assert "user_id" in columns, table
        assert columns["user_id"][5] > 0, f"{table}: user_id is not part of the key"
        links: dict[int, dict[str, str]] = {}
        for link in database.execute(f"PRAGMA foreign_key_list({table})"):
            links.setdefault(link[0], {"table": link[2]})[link[3]] = link[4]
        assert {"table": "users", "user_id": "id"} in links.values(), table
        for target in links.values():
            assert "user_id" in target, f"{table}: a link to {target['table']} ignores the user"


# --- DB-07: a file that cannot be used is left untouched


def _newer(file: Path) -> None:
    with closing(sqlite3.connect(file, autocommit=True)) as connection:
        connection.execute("UPDATE alembic_version SET version_num = '9999'")


def _without_version(file: Path) -> None:
    with closing(sqlite3.connect(file, autocommit=True)) as connection:
        connection.execute("DELETE FROM alembic_version")


def _without_user(file: Path) -> None:
    with closing(sqlite3.connect(file, autocommit=True)) as connection:
        connection.execute("DELETE FROM users")


def _damaged_inside(file: Path) -> None:
    # The whole second page. Damage in an unused part would not matter, and nobody would notice.
    content = file.read_bytes()
    file.write_bytes(content[:4096] + b"\xff" * 4096 + content[8192:])


def _damaged_at_the_end(file: Path) -> None:
    # Only the full check finds this: the version and the user are in other pages.
    file.write_bytes(file.read_bytes()[:-4096] + b"\xff" * 4096)


def _other_database(file: Path) -> None:
    file.unlink()
    with closing(sqlite3.connect(file, autocommit=True)) as connection:
        connection.execute("CREATE TABLE something (else_entirely TEXT)")


@pytest.mark.parametrize(
    ("spoil", "explanation"),
    [
        (_newer, "newer version"),
        (_without_version, "damaged"),
        (_without_user, "damaged"),
        (_damaged_inside, "damaged"),
        (_damaged_at_the_end, "damaged"),
        (_other_database, "not a settings file"),
        (lambda file: file.write_text("This is a text. " * 100), "damaged"),
        (lambda file: file.write_bytes(b""), "damaged"),
        (lambda file: file.write_bytes(file.read_bytes()[:6000]), "damaged"),
    ],
)
def test_a_file_that_cannot_be_used_is_explained_and_left_untouched(
    tmp_path: Path, spoil: Callable[[Path], object], explanation: str
) -> None:
    open_settings(tmp_path)
    file = tmp_path / FILE_NAME
    spoil(file)
    before = file.read_bytes()

    with pytest.raises(SettingsFileError, match=explanation) as error:
        open_settings(tmp_path)

    assert str(file) in str(error.value)
    assert file.read_bytes() == before
    assert [path.name for path in tmp_path.iterdir()] == [FILE_NAME]


def test_a_file_in_use_is_not_called_damaged(tmp_path: Path) -> None:
    open_settings(tmp_path)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as other:
        other.execute("BEGIN EXCLUSIVE")
        with pytest.raises(SettingsFileError, match="Another program is using"):
            open_settings(tmp_path)


def test_a_missing_file_is_not_replaced_while_the_program_runs(
    tmp_path: Path, settings: UserSettings
) -> None:
    (tmp_path / FILE_NAME).unlink()

    with pytest.raises(sa.exc.OperationalError):
        settings.accounts()
    assert not (tmp_path / FILE_NAME).exists()
