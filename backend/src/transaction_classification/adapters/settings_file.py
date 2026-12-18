"""The settings file: one SQLite file in the program's private folder (Settings Storage)."""

import contextlib
import sqlite3
import uuid
from datetime import date
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects.sqlite import insert

from transaction_classification.adapters.tables import accounts, app_settings, users
from transaction_classification.application.settings import Account, NewAccount

FILE_NAME = "settings.db"
UNFINISHED_NAME = "settings.new"
MIGRATIONS = Path(__file__).parent / "migrations"


class SettingsFileError(Exception):
    """The settings cannot be used. The text is meant for the user. The file is unchanged."""


class SettingsFile:
    """The open settings file. It gives out settings only for a certain user (ADR-020)."""

    def __init__(self, engine: sa.Engine, local_user_id: str) -> None:
        self._engine = engine
        self.local_user_id = local_user_id

    def for_user(self, user_id: str) -> UserSettings:
        """Return the settings of one user."""
        return UserSettings(self._engine, user_id)


class UserSettings:
    """Reads and writes the settings of one user. Every statement names this user."""

    def __init__(self, engine: sa.Engine, user_id: str) -> None:
        self._engine = engine
        self._user_id = user_id

    def accounts(self) -> list[Account]:
        """Return all accounts, sorted by name."""
        query = (
            sa.select(accounts)
            .where(accounts.c.user_id == self._user_id)
            .order_by(sa.func.lower(accounts.c.name), accounts.c.name)
        )
        with self._engine.begin() as connection:
            return [_account(row) for row in connection.execute(query)]

    def add_account(self, new: NewAccount) -> Account:
        """Save a new account."""
        changeover = new.changeover_date
        query = (
            sa.insert(accounts)
            .values(
                user_id=self._user_id,
                id=str(uuid.uuid4()),
                reference_key=new.reference_key,
                name=new.name,
                institution=new.institution,
                currency_code=new.currency_code,
                changeover_date=changeover and changeover.isoformat(),
                is_imported=int(new.is_imported),
                is_active=1,
                revision=1,
            )
            .returning(accounts)
        )
        with self._engine.begin() as connection:
            return _account(connection.execute(query).one())

    def preferences(self) -> dict[str, str]:
        """Return the saved preferences. A missing one was never chosen."""
        query = sa.select(app_settings.c.key, app_settings.c.value).where(
            app_settings.c.user_id == self._user_id
        )
        with self._engine.begin() as connection:
            return {row.key: row.value for row in connection.execute(query)}

    def set_preference(self, key: str, value: str) -> None:
        """Save one preference."""
        query = insert(app_settings).values(user_id=self._user_id, key=key, value=value)
        query = query.on_conflict_do_update(
            index_elements=[app_settings.c.user_id, app_settings.c.key], set_={"value": value}
        )
        with self._engine.begin() as connection:
            connection.execute(query)


def open_settings(folder: Path) -> SettingsFile:
    """Open the settings file, or create it. Only the program that holds the lock may do this."""
    file = folder / FILE_NAME
    if not file.exists():
        _create(file)
    local_user_id = _check(file)
    return SettingsFile(_engine(file), local_user_id)


def _create(file: Path) -> None:
    # Under another name until it is complete. After a crash, no half file looks like settings.
    unfinished = file.with_name(UNFINISHED_NAME)
    unfinished.unlink(missing_ok=True)
    unfinished.touch(mode=0o600)
    with _engine(unfinished).begin() as connection:
        config = _migrations()
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        connection.execute(sa.insert(users).values(id=str(uuid.uuid4())))
    unfinished.replace(file)


def _check(file: Path) -> str:
    """Make sure that this version can use the file. Nothing is changed. Return the local user."""
    newest = ScriptDirectory.from_config(_migrations()).get_current_head()
    try:
        with contextlib.closing(_connect(file)) as connection:
            if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise _damaged(file)
            versions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
            if versions != [(newest,)]:
                raise SettingsFileError(
                    "Your settings were saved by a newer version of the program. "
                    f"Install that version or a later one. Nothing was changed.\n{file}"
                )
            found = connection.execute("SELECT id FROM users").fetchall()
    except sqlite3.Error as error:
        # The last eight bits hold the general kind of the error.
        kind = getattr(error, "sqlite_errorcode", 0) & 0xFF
        if kind in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise SettingsFileError(
                f"Another program is using your settings. Close it and start again.\n{file}"
            ) from error
        if kind in (sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_PERM, sqlite3.SQLITE_IOERR):
            raise SettingsFileError(
                f"Your settings cannot be read. Nothing was changed.\n{file}"
            ) from error
        raise _damaged(file) from error
    if len(found) != 1:
        raise _damaged(file)
    return str(found[0][0])


def _damaged(file: Path) -> SettingsFileError:
    return SettingsFileError(
        "Your settings file is damaged, or it is not a settings file. Nothing was changed.\n"
        "If you have a copy, put it in this place. To start with empty settings, move the file "
        f"somewhere else.\n{file}"
    )


def _migrations() -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    return config


def _connect(file: Path) -> sqlite3.Connection:
    # "rw": never create an empty file if the real one is missing.
    connection = sqlite3.connect(
        f"{file.resolve().as_uri()}?mode=rw", uri=True, timeout=2, check_same_thread=False
    )
    # SQLAlchemy starts the transactions itself, see below.
    connection.isolation_level = None
    return connection


def _engine(file: Path) -> sa.Engine:
    engine = sa.create_engine(
        "sqlite://",
        creator=lambda: _connect(file),
        poolclass=sa.NullPool,  # the file is open only while it is used
        hide_parameters=True,  # names of payees and accounts must not reach an error message
    )

    @sa.event.listens_for(engine, "connect")
    def check_links(connection: sqlite3.Connection, _: object) -> None:
        connection.execute("PRAGMA foreign_keys = ON")

    @sa.event.listens_for(engine, "begin")
    def begin(connection: sa.Connection) -> None:
        # Otherwise Python starts the transaction too late, and a failed upgrade stays half done.
        connection.exec_driver_sql("BEGIN")

    return engine


def _account(row: sa.Row[tuple[object, ...]]) -> Account:
    values = dict(row._mapping)
    del values["user_id"]
    changeover = values.pop("changeover_date")
    return Account(
        **values | {"is_imported": bool(row.is_imported), "is_active": bool(row.is_active)},
        changeover_date=changeover and date.fromisoformat(changeover),
    )
