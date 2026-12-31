"""Upgrades of the settings file (DB-02). All names are invented.

Most tests add an invented next version. It replaces a table that others link to, which is the
dangerous kind of change in SQLite.
"""

import os
import shutil
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command

from transaction_classification.adapters import settings_file
from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    UNFINISHED_COPY_NAME,
    UNFINISHED_NAME,
    SettingsFileError,
    open_settings,
)
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.own_targets import Targets
from transaction_classification.application.payees import NewAlias
from transaction_classification.application.settings import Account, Theme
from transaction_classification.core.payees import TextMatch
from transaction_classification.core.rules import (
    AmountField,
    AmountIs,
    AmountTest,
    DateIs,
    DateTest,
    OneOf,
    RuleMode,
    RulePriority,
    TextField,
    TextIs,
    ValueField,
)

SAVED = Path(__file__).parents[2] / "fixtures" / "synthetic" / "settings"
# Invented, and built on the newest real version. So nothing changes here when a real one is added.
NEWEST = max(path.stem for path in SAVED.glob("*.sql"))
NEXT = "9999"
COPY = f"settings-before-{NEXT}.db"

NEXT_VERSION = """
from alembic import op


def upgrade() -> None:
    op.execute("CREATE TABLE new_users (id TEXT NOT NULL PRIMARY KEY, extra TEXT) STRICT")
    op.execute("INSERT INTO new_users SELECT id, 'new' FROM users")
    op.execute("DROP TABLE users")
    op.execute("ALTER TABLE new_users RENAME TO users")
"""


def load(file: Path, version: str = NEWEST) -> None:
    """Write the saved settings of an earlier version."""
    with closing(sqlite3.connect(file, autocommit=True)) as connection:
        connection.executescript((SAVED / f"{version}.sql").read_text(encoding="utf-8"))


def rows(file: Path, table: str) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(file)) as connection:
        return connection.execute(f"SELECT * FROM {table}").fetchall()  # noqa: S608 - fixed names


def names(folder: Path) -> set[str]:
    return {path.name for path in folder.iterdir()}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A private folder with settings of the newest real version."""
    folder = tmp_path / "own"
    folder.mkdir()
    load(folder / FILE_NAME)
    return folder


type AddVersion = Callable[[str], None]


@pytest.fixture
def add_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AddVersion:
    """Return a function that gives the program an invented next version."""

    def add(code: str) -> None:
        migrations = tmp_path / "migrations"
        shutil.copytree(
            settings_file.MIGRATIONS, migrations, ignore=shutil.ignore_patterns("__pycache__")
        )
        (migrations / "versions" / "m9999_invented.py").write_text(
            f"revision = {NEXT!r}\ndown_revision = {NEWEST!r}\n{code}", encoding="utf-8"
        )
        monkeypatch.setattr(settings_file, "MIGRATIONS", migrations)

    return add


# --- Every version that was ever in use


def test_every_version_is_saved_for_these_tests() -> None:
    """A new version of the tables needs its file too. test_settings_file.py covers empty ones."""
    versions = {path.name[1:5] for path in (settings_file.MIGRATIONS / "versions").glob("m*.py")}

    assert versions == {path.stem for path in SAVED.glob("*.sql")}


@pytest.mark.parametrize("version", sorted(path.stem for path in SAVED.glob("*.sql")))
def test_settings_of_every_version_can_be_used(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)

    cash, checking = sorted(settings.accounts(), key=lambda account: account.reference_key)
    assert checking == Account(
        reference_key="example-checking",
        name="Example Checking",
        institution="Example Bank",
        currency_code="CAD",
        changeover_date=date(2026, 12, 1),
        id=checking.id,
    )
    assert (cash.name, cash.is_imported, cash.changeover_date) == ("Éxample Cash", False, None)
    assert settings.preferences().theme == Theme.PLUM


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0003")
)
def test_saved_layouts_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    layouts = Layouts(opened.for_user(opened.local_user_id), ()).all()

    assert [(one.key, one.name, one.version, one.is_active) for one in layouts] == [
        ("example-card", "Example Card", 2, True),
        ("example-old", "Example Old", 1, False),
    ]
    assert all(one.profile for one in layouts)


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0010")
)
def test_saved_target_profiles_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    targets = Targets(opened.for_user(opened.local_user_id), ()).all()

    assert [(one.key, one.program, one.format, one.version, one.is_active) for one in targets] == [
        ("example-budget", "Example Budget", "csv", 2, True),
        ("example-old", "Example Old", "csv", 1, False),
    ]
    assert all(one.profile for one in targets)


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0004")
)
def test_saved_payees_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    payees = opened.for_user(opened.local_user_id).payees()

    assert [
        (one.name, one.kind, one.ask_each_time, one.is_active, one.revision) for one in payees
    ] == [
        ("Alex Example", "person", True, False, 2),
        ("Éxample Pets", "merchant", False, True, 1),
    ]
    assert [
        [(one.match, one.text, one.institution) for one in payee.aliases] for payee in payees
    ] == [
        [("exact", "alex example", None)],
        [("exact", "pets", "example bank"), ("prefix", "éxample pets", None)],
    ]


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0004")
)
def test_merchant_types_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    """Payees from before version 0014 have none."""
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    payees = opened.for_user(opened.local_user_id).payees()

    pets = "pet_store" if version >= "0014" else None
    assert [(one.name, one.merchant_type) for one in payees] == [
        ("Alex Example", None),
        ("Éxample Pets", pets),
    ]


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0015")
)
def test_saved_rules_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    pets = next(one.id for one in settings.payees() if one.name == "Éxample Pets")
    account = next(one.id for one in settings.accounts() if one.is_active and one.is_imported)

    old, small = settings.rules()
    assert (old.name, old.account_id, old.priority, old.mode, old.is_active, old.revision) == (
        "Example old rule",
        account,
        RulePriority.NORMAL,
        RuleMode.SUGGEST,
        False,
        1,
    )
    assert old.conditions == (
        TextIs(TextField.CLEANED_TEXT, TextMatch.CONTAINS, ("éxample", "pets")),
        DateIs(DateTest.BETWEEN, date(2026, 1, 1), date(2026, 12, 31)),
    )
    assert (small.name, small.account_id, small.priority, small.mode, small.is_active) == (
        "Éxample small purchases",
        None,
        RulePriority.HIGH,
        RuleMode.AUTOMATIC,
        True,
    )
    assert small.conditions == (
        OneOf(ValueField.MERCHANT_TYPE, ("pet_store",)),
        OneOf(ValueField.PAYEE, (pets,)),
        AmountIs(AmountField.EXPENSE_AMOUNT, AmountTest.LESS_THAN, "CAD", Decimal("15.00")),
    )


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0005")
)
def test_saved_categories_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    categories = opened.for_user(opened.local_user_id).categories()

    assert [
        (one.name, one.kind, one.template_key, one.is_active, one.revision) for one in categories
    ] == [
        ("Éxample Food", "expense", "food", True, 2),
        ("Snacks", "expense", "food.snacks", False, 2),
        ("Salary", "income", None, True, 1),
    ]
    assert [one.parent_id for one in categories] == [None, categories[0].id, None]
    assert categories[1].description == "Between meals"


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0006")
)
def test_possible_categories_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    names = {one.id: one.name for one in settings.categories()}

    assert [[names[i] for i in one.category_ids] for one in settings.payees()] == [
        ["Éxample Food", "Snacks"],
        [],
    ]


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0007")
)
def test_categories_of_a_bank_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    names = {one.id: one.name for one in settings.categories()}
    saved = settings.bank_categories()

    assert saved.revision == 3
    assert [
        (one.institution, one.bank_category, names[one.category_id]) for one in saved.mappings
    ] == [
        ("example bank", "fast food", "Snacks"),
        ("example bank", "éxample groceries", "Éxample Food"),
    ]


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0008")
)
def test_always_choices_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    names = {one.id: one.name for one in settings.payees()}
    names |= {one.id: one.name for one in settings.categories()}
    names |= {one.id: one.name for one in settings.accounts()}
    saved = settings.payee_defaults()

    assert [
        (names[one.payee_id], one.direction, one.type, one.layout_type, one.is_active)
        for one in saved
    ] == [
        ("Alex Example", "money_in", "income", "unknown", False),
        ("Éxample Pets", "money_out", "expense", "expense", True),
        ("Éxample Pets", "money_out", "fee", "transfer_candidate", True),
    ]
    assert [names[one.category_id] for one in saved] == ["Salary", "Éxample Food", "Éxample Food"]
    in_account = [one.account_id and names[one.account_id] for one in saved]
    assert in_account == [None, None, "Example Checking"]
    assert {one.created_on for one in saved} == {date(2026, 12, 15)}


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0009")
)
def test_layouts_for_exports_survive_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)

    opened = open_settings(tmp_path)
    (layout,) = Layouts(opened.for_user(opened.local_user_id), ()).for_history.all()

    assert (layout.key, layout.name, layout.version) == ("example-budget", "Éxample Budget", 1)
    assert layout.profile
    assert layout.profile.columns.payee.transfer_starts == ("Transfer :",)


@pytest.mark.parametrize("version", sorted(path.stem for path in SAVED.glob("*.sql")))
def test_an_upgraded_file_protects_the_same_as_a_new_one(tmp_path: Path, version: str) -> None:
    """A migration that replaces a table must create its triggers again."""

    def triggers(folder: Path) -> list[tuple[str, str]]:
        with closing(sqlite3.connect(folder / FILE_NAME)) as connection:
            query = "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name"
            return connection.execute(query).fetchall()

    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    load(old / FILE_NAME, version)
    open_settings(old)
    open_settings(new)

    assert triggers(old) == triggers(new)
    assert "accounts_keep_reference_key" in dict(triggers(old))
    assert "import_profile_versions_never_change" in dict(triggers(new))


# --- A successful upgrade


@pytest.mark.parametrize(
    "version", sorted(path.stem for path in SAVED.glob("*.sql") if path.stem >= "0004")
)
def test_every_kind_of_text_can_be_saved_after_every_upgrade(tmp_path: Path, version: str) -> None:
    load(tmp_path / FILE_NAME, version)
    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    pets = next(one for one in settings.payees() if one.is_active)

    changed = settings.add_alias(pets.id, pets.revision, NewAlias(TextMatch.PREFIX, "mac"))
    settings.add_alias(pets.id, changed.revision, NewAlias(TextMatch.CONTAINS, "st"))

    (saved,) = (one for one in settings.payees() if one.id == pets.id)
    assert {("prefix", "mac"), ("contains", "st")} <= {
        (one.match, one.text) for one in saved.aliases
    }


def test_an_upgrade_keeps_every_setting_and_a_copy(folder: Path, add_version: AddVersion) -> None:
    file = folder / FILE_NAME
    before = {table: rows(file, table) for table in ("users", "accounts", "app_settings")}
    add_version(NEXT_VERSION)

    opened = open_settings(folder)

    assert opened.copy_before_upgrade == folder / COPY
    assert names(folder) == {FILE_NAME, COPY}
    for table, content in before.items():
        assert rows(folder / COPY, table) == content
    assert rows(folder / COPY, "alembic_version") == [(NEWEST,)]
    assert rows(file, "alembic_version") == [(NEXT,)]
    assert rows(file, "users") == [(opened.local_user_id, "new")]
    assert rows(file, "accounts") == before["accounts"]
    assert rows(file, "app_settings") == before["app_settings"]


def test_replacing_a_table_does_not_delete_the_rows_that_link_to_it(
    folder: Path, add_version: AddVersion
) -> None:
    """With links switched on, SQLite deletes them without an error."""
    with closing(sqlite3.connect(folder / FILE_NAME, autocommit=True)) as connection:
        connection.execute(
            "CREATE TABLE notes (user_id TEXT REFERENCES users (id) ON DELETE CASCADE) STRICT"
        )
        connection.execute("INSERT INTO notes SELECT id FROM users")
    add_version(NEXT_VERSION)

    opened = open_settings(folder)

    assert rows(folder / FILE_NAME, "notes") == [(opened.local_user_id,)]


def test_the_next_start_does_not_upgrade_again(folder: Path, add_version: AddVersion) -> None:
    add_version(NEXT_VERSION)
    open_settings(folder)

    assert open_settings(folder).copy_before_upgrade is None
    assert names(folder) == {FILE_NAME, COPY}


def test_a_new_file_needs_no_upgrade(tmp_path: Path, add_version: AddVersion) -> None:
    add_version(NEXT_VERSION)
    empty = tmp_path / "empty"
    empty.mkdir()

    assert open_settings(empty).copy_before_upgrade is None
    assert rows(empty / FILE_NAME, "alembic_version") == [(NEXT,)]


# --- Copies


def test_an_existing_copy_is_never_overwritten(folder: Path, add_version: AddVersion) -> None:
    add_version(NEXT_VERSION)
    open_settings(folder)
    first = (folder / COPY).read_bytes()
    shutil.copy(folder / COPY, folder / FILE_NAME)  # the user goes back

    again = open_settings(folder).copy_before_upgrade

    assert again == folder / f"settings-before-{NEXT}-2.db"
    assert (folder / COPY).read_bytes() == first


def test_only_the_last_three_copies_are_kept(folder: Path, add_version: AddVersion) -> None:
    others = {
        "settings-before-0001.db.txt",
        "settings-before-holiday.db",
        "my settings-before-0001.db",
    }
    for name in others:
        (folder / name).touch()
        os.utime(folder / name, (1, 1))
    # The name does not decide: somebody can go back and upgrade again.
    for age, name in enumerate(("0009", "0003", "0005-2", "0004"), start=1):
        copy = folder / f"settings-before-{name}.db"
        copy.touch()
        os.utime(copy, (1_000_000 - age, 1_000_000 - age))
    add_version(NEXT_VERSION)

    open_settings(folder)

    kept = {COPY, "settings-before-0009.db", "settings-before-0003.db"}
    assert names(folder) == {FILE_NAME} | kept | others


# --- Failures: the settings stay as they were


def next_version_with(*statements: str) -> str:
    """Return the invented next version with more steps at its end."""
    return NEXT_VERSION + "".join(f"    op.execute({statement!r})\n" for statement in statements)


FAILS_AT_THE_END = NEXT_VERSION + "    raise ValueError('Example Checking')\n"
BREAKS_A_LINK = next_version_with("UPDATE accounts SET user_id = 'nobody'")
LOSES_THE_USER = next_version_with(
    "DELETE FROM accounts", "DELETE FROM app_settings", "DELETE FROM users"
)
CHANGES_THE_USER = next_version_with(
    "UPDATE users SET id = 'other'",
    "UPDATE accounts SET user_id = 'other'",
    "UPDATE app_settings SET user_id = 'other'",
)


@pytest.mark.parametrize(
    "code", [FAILS_AT_THE_END, BREAKS_A_LINK, LOSES_THE_USER, CHANGES_THE_USER]
)
def test_a_failed_upgrade_changes_nothing(folder: Path, add_version: AddVersion, code: str) -> None:
    before = (folder / FILE_NAME).read_bytes()
    add_version(code)

    for _ in range(2):  # a second try must not behave differently
        with pytest.raises(SettingsFileError, match="could not be upgraded") as error:
            open_settings(folder)

    assert "Example Checking" not in str(error.value)
    assert (folder / FILE_NAME).read_bytes() == before
    assert names(folder) == {FILE_NAME}


def test_a_file_that_cannot_be_replaced_is_explained(
    folder: Path, add_version: AddVersion, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = (folder / FILE_NAME).read_bytes()
    add_version(NEXT_VERSION)
    replace = Path.replace

    def refuse(self: Path, target: Path) -> Path:
        if target.name == FILE_NAME:
            raise PermissionError
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(SettingsFileError, match="Close other programs"):
        open_settings(folder)

    assert (folder / FILE_NAME).read_bytes() == before
    assert names(folder) == {FILE_NAME}  # no useless copy


@pytest.mark.skipif(sys.platform != "win32", reason="Other systems can replace an open file")
def test_windows_refuses_to_replace_a_file_in_use(folder: Path, add_version: AddVersion) -> None:
    add_version(NEXT_VERSION)
    with (folder / FILE_NAME).open("rb"):
        with pytest.raises(SettingsFileError, match="Close other programs"):
            open_settings(folder)
        assert rows(folder / FILE_NAME, "alembic_version") == [(NEWEST,)]

    assert open_settings(folder).copy_before_upgrade == folder / COPY


@pytest.mark.parametrize("step", ["upgrade", "copy", "replace"])
def test_the_next_start_repeats_an_upgrade_that_was_cut_off(
    folder: Path, add_version: AddVersion, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    before = (folder / FILE_NAME).read_bytes()
    add_version(NEXT_VERSION)
    replace = Path.replace

    def crash(*_: object) -> None:
        raise KeyboardInterrupt

    def crash_at_the_end(self: Path, target: Path) -> Path:
        if target.name == FILE_NAME:
            raise KeyboardInterrupt
        return replace(self, target)

    with monkeypatch.context() as broken:
        if step == "upgrade":
            broken.setattr(command, "upgrade", crash)
        elif step == "copy":
            broken.setattr(settings_file, "_save_copy", crash)
        else:
            broken.setattr(Path, "replace", crash_at_the_end)
        with pytest.raises(KeyboardInterrupt):
            open_settings(folder)
    assert (folder / FILE_NAME).read_bytes() == before
    for name in (UNFINISHED_NAME, UNFINISHED_COPY_NAME):  # what a power cut can leave
        (folder / name).write_bytes(b"half")
        (folder / f"{name}-journal").write_bytes(b"half")

    copy = open_settings(folder).copy_before_upgrade

    assert copy
    assert rows(copy, "alembic_version") == [(NEWEST,)]
    assert rows(folder / FILE_NAME, "alembic_version") == [(NEXT,)]
    assert {UNFINISHED_NAME, UNFINISHED_COPY_NAME}.isdisjoint(names(folder))
    assert not [name for name in names(folder) if name.endswith("-journal")]
