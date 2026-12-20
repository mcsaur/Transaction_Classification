"""The settings file: one SQLite file in the program's private folder (Settings Storage)."""

import contextlib
import re
import sqlite3
import uuid
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects.sqlite import insert

from transaction_classification.adapters.tables import (
    accounts,
    app_settings,
    import_profile_versions,
    import_profiles,
    users,
)
from transaction_classification.application.settings import (
    Account,
    AccountChange,
    AccountNotFoundError,
    ColorMode,
    LayoutKeyTakenError,
    LayoutNameTakenError,
    LayoutNotFoundError,
    NameTakenError,
    NewAccount,
    OldRevisionError,
    Preferences,
    ReferenceKeyTakenError,
    SavedLayout,
    Theme,
)

FILE_NAME = "settings.db"
UNFINISHED_NAME = "settings.new"
UNFINISHED_COPY_NAME = "settings.copy"
# Only files with exactly this name are ever deleted.
COPY_NAME = re.compile(r"settings-before-[0-9]{4}(-[0-9]+)?\.db")
COPIES_TO_KEEP = 3
MIGRATIONS = Path(__file__).parent / "migrations"

# Keys in app_settings
_THEME = "theme"
_COLOR_MODE = "color_mode"


class SettingsFileError(Exception):
    """The settings cannot be used. The text is meant for the user. The file is unchanged."""


class SettingsFile:
    """The open settings file. It gives out settings only for a certain user (ADR-020)."""

    def __init__(self, engine: sa.Engine, local_user_id: str, copy: Path | None) -> None:
        self._engine = engine
        self.local_user_id = local_user_id
        self.copy_before_upgrade = copy  # only if this start upgraded the file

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
        """Save a new account. Raise NameTakenError or ReferenceKeyTakenError."""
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
        with _explained(), self._engine.begin() as connection:
            return _account(connection.execute(query).one())

    def change_account(self, account_id: str, revision: int, change: AccountChange) -> Account:
        """Save what is in the change.

        Raise AccountNotFoundError, NameTakenError, or OldRevisionError if revision is not the
        current one.
        """
        values: dict[str, object] = {"revision": revision + 1, **change}
        if "changeover_date" in change:
            changeover = change["changeover_date"]
            values["changeover_date"] = changeover and changeover.isoformat()
        this_one = sa.and_(accounts.c.user_id == self._user_id, accounts.c.id == account_id)
        # Checks and changes in one step, so that of two changes at once only one succeeds.
        query = (
            sa.update(accounts)
            .where(this_one, accounts.c.revision == revision)
            .values(values)
            .returning(accounts)
        )
        with _explained(), self._engine.begin() as connection:
            if saved := connection.execute(query).one_or_none():
                return _account(saved)
            if connection.execute(sa.select(accounts.c.id).where(this_one)).first():
                raise OldRevisionError
            raise AccountNotFoundError

    def layouts(self) -> list[SavedLayout]:
        """Return the newest version of every layout of the user, sorted by name."""
        with self._engine.begin() as connection:
            return self._layouts(connection)

    def add_layout(self, key: str, name: str, definition: str) -> SavedLayout:
        """Save a new layout. Raise LayoutKeyTakenError or LayoutNameTakenError."""
        with _explained(), self._engine.begin() as connection:
            connection.execute(
                sa.insert(import_profiles).values(
                    user_id=self._user_id, key=key, name=name, is_active=1, revision=1
                )
            )
            connection.execute(
                sa.insert(import_profile_versions).values(
                    user_id=self._user_id, key=key, version=1, definition=definition
                )
            )
            return self._layouts(connection, key)[0]

    def change_layout(
        self,
        key: str,
        revision: int,
        *,
        new_version: tuple[str, str] | None = None,
        is_active: bool | None = None,
    ) -> SavedLayout:
        """Save a new version, as name and definition, or switch the layout on or off.

        Raise LayoutNotFoundError, LayoutNameTakenError, or OldRevisionError if revision is not
        the current one.
        """
        values: dict[str, object] = {"revision": revision + 1}
        if is_active is not None:
            values["is_active"] = int(is_active)
        if new_version:
            values["name"] = new_version[0]
        this_one = sa.and_(import_profiles.c.user_id == self._user_id, import_profiles.c.key == key)
        # Checks and changes in one step, so that of two changes at once only one succeeds.
        query = sa.update(import_profiles).where(this_one, import_profiles.c.revision == revision)
        with _explained(), self._engine.begin() as connection:
            if connection.execute(query.values(values)).rowcount != 1:
                if connection.execute(sa.select(import_profiles.c.key).where(this_one)).first():
                    raise OldRevisionError
                raise LayoutNotFoundError
            if new_version:
                newest = sa.select(sa.func.max(import_profile_versions.c.version)).where(
                    import_profile_versions.c.user_id == self._user_id,
                    import_profile_versions.c.key == key,
                )
                connection.execute(
                    sa.insert(import_profile_versions).values(
                        user_id=self._user_id,
                        key=key,
                        version=connection.execute(newest).scalar_one() + 1,
                        definition=new_version[1],
                    )
                )
            return self._layouts(connection, key)[0]

    def _layouts(self, connection: sa.Connection, key: str | None = None) -> list[SavedLayout]:
        versions = import_profile_versions.c
        newest = (
            sa.select(versions.key, sa.func.max(versions.version).label("version"))
            .where(versions.user_id == self._user_id)
            .group_by(versions.key)
            .subquery()
        )
        layouts = import_profiles.c
        query = (
            sa.select(
                layouts.key,
                layouts.name,
                versions.version,
                versions.definition,
                layouts.is_active,
                layouts.revision,
            )
            .join(
                import_profile_versions,
                sa.and_(versions.user_id == layouts.user_id, versions.key == layouts.key),
            )
            .join(
                newest, sa.and_(newest.c.key == versions.key, newest.c.version == versions.version)
            )
            .where(layouts.user_id == self._user_id)
            .order_by(sa.func.lower(layouts.name), layouts.name)
        )
        if key is not None:
            query = query.where(layouts.key == key)
        return [
            SavedLayout(**dict(row._mapping) | {"is_active": bool(row.is_active)})
            for row in connection.execute(query)
        ]

    def preferences(self) -> Preferences:
        """Return the preferences of the user."""
        with self._engine.begin() as connection:
            return self._preferences(connection)

    def change_preferences(
        self, revision: int, *, theme: Theme | None = None, color_mode: ColorMode | None = None
    ) -> Preferences:
        """Save what is not None. Raise OldRevisionError if revision is not the current one."""
        with self._engine.begin() as connection:
            # Checks and counts in one step, so that of two changes at once only one succeeds.
            count = (
                sa.update(users)
                .where(users.c.id == self._user_id, users.c.preferences_revision == revision)
                .values(preferences_revision=revision + 1)
            )
            if connection.execute(count).rowcount != 1:
                raise OldRevisionError
            for key, value in ((_THEME, theme), (_COLOR_MODE, color_mode)):
                if value is not None:
                    connection.execute(self._set(key, value))
            return self._preferences(connection)

    def _preferences(self, connection: sa.Connection) -> Preferences:
        revision = sa.select(users.c.preferences_revision).where(users.c.id == self._user_id)
        query = sa.select(app_settings.c.key, app_settings.c.value).where(
            app_settings.c.user_id == self._user_id
        )
        saved = {row.key: row.value for row in connection.execute(query)}
        # A later version can have saved a value that this one does not know: use the default.
        return Preferences(
            theme=next((one for one in Theme if one == saved.get(_THEME)), Theme.HARBOR),
            color_mode=next(
                (one for one in ColorMode if one == saved.get(_COLOR_MODE)), ColorMode.SYSTEM
            ),
            revision=connection.execute(revision).scalar_one(),
        )

    def _set(self, key: str, value: str) -> sa.Insert:
        query = insert(app_settings).values(user_id=self._user_id, key=key, value=value)
        return query.on_conflict_do_update(
            index_elements=[app_settings.c.user_id, app_settings.c.key], set_={"value": value}
        )


def open_settings(folder: Path) -> SettingsFile:
    """Open the settings file. Create or upgrade it first if needed.

    Only the program that holds the lock may do this.
    """
    file = folder / FILE_NAME
    if not file.exists():
        _create(file)
    version, local_user_id = _check(file)
    copy = None
    if version != _newest_version():
        copy = _upgrade(file, local_user_id)
    return SettingsFile(_engine(file), local_user_id, copy)


def _create(file: Path) -> None:
    # Under another name until it is complete. After a crash, no half file looks like settings.
    unfinished = _empty(file.with_name(UNFINISHED_NAME))
    _migrate(unfinished, new_user_id=str(uuid.uuid4()))
    unfinished.replace(file)


def _upgrade(file: Path, local_user_id: str) -> Path:
    """Upgrade the file and return the copy of the old one.

    All work is done on another file. The settings are replaced in one step at the very end, so
    until then every failure leaves them as they were.
    """
    newest = _newest_version()
    try:
        unfinished = _empty(file.with_name(UNFINISHED_NAME))
        _copy(file, unfinished)
        _migrate(unfinished)
        if _check(unfinished) != (newest, local_user_id):
            raise _damaged(unfinished)
        copy = _save_copy(file, newest)
        try:
            unfinished.replace(file)
        except OSError:
            copy.unlink()  # useless, and it would count as one of the last copies
            raise
    except PermissionError as error:
        raise SettingsFileError(
            "Your settings need an upgrade, but the file cannot be replaced. Close other programs "
            f"that use it and start again. Your settings were not changed.\n{file}"
        ) from error
    except Exception as error:
        raise SettingsFileError(
            "Your settings could not be upgraded for this version of the program. They were not "
            f"changed, and the version that you used before can still open them.\n{file}"
        ) from error
    finally:
        # They hold settings too, so a failure must not leave them behind.
        for name in (UNFINISHED_NAME, UNFINISHED_COPY_NAME):
            with contextlib.suppress(OSError):
                file.with_name(name).unlink(missing_ok=True)
    _delete_old_copies(file.parent, copy)
    return copy


def _empty(file: Path) -> Path:
    """Create an empty file that only this user can read. Remove what a crash left there."""
    # SQLite could use the journal of the old file to "repair" the new one.
    for old in (file, file.with_name(f"{file.name}-journal")):
        old.unlink(missing_ok=True)
    file.touch(mode=0o600)
    return file


def _migrate(file: Path, new_user_id: str | None = None) -> None:
    """Bring the tables to the newest version, completely or not at all."""
    # SQLite changes most tables by replacing them. With links switched on, it would silently
    # delete every row that belongs to a row of the replaced table. They are checked at the end.
    with _engine(file, check_links=False).begin() as connection:
        config = _migrations()
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        if new_user_id:
            connection.execute(sa.insert(users).values(id=new_user_id))
        if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise _damaged(file)


def _copy(source: Path, target: Path) -> None:
    with (
        contextlib.closing(_connect(source)) as old,
        contextlib.closing(_connect(target)) as new,
    ):
        old.backup(new)


def _save_copy(file: Path, newest: str) -> Path:
    """Save the old settings under a name that is still free."""
    copy = file.with_name(f"settings-before-{newest}.db")
    number = 1
    while copy.exists():  # somebody went back to an old copy and upgrades again
        number += 1
        copy = file.with_name(f"settings-before-{newest}-{number}.db")
    unfinished = _empty(file.with_name(UNFINISHED_COPY_NAME))
    _copy(file, unfinished)
    return unfinished.replace(copy)


def _delete_old_copies(folder: Path, newest: Path) -> None:
    copies = [
        path for path in folder.iterdir() if COPY_NAME.fullmatch(path.name) and path != newest
    ]
    copies.sort(key=lambda path: path.stat().st_mtime_ns, reverse=True)
    for path in copies[COPIES_TO_KEEP - 1 :]:
        # A copy that is open elsewhere is deleted after the next upgrade.
        with contextlib.suppress(OSError):
            path.unlink()


def _check(file: Path) -> tuple[str, str]:
    """Make sure that this program can use the file. Return its version and the local user.

    Nothing is changed.
    """
    try:
        with contextlib.closing(_connect(file)) as connection:
            if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise _damaged(file)
            versions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
            if len(versions) != 1:
                raise _damaged(file)
            version = str(versions[0][0])
            if version not in _known_versions():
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
    return version, str(found[0][0])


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


def _known_versions() -> list[str]:
    """Return the versions of the tables, the newest first."""
    script = ScriptDirectory.from_config(_migrations())
    return [migration.revision for migration in script.walk_revisions()]


def _newest_version() -> str:
    return _known_versions()[0]


def _connect(file: Path) -> sqlite3.Connection:
    # "rw": never create an empty file if the real one is missing.
    connection = sqlite3.connect(
        f"{file.resolve().as_uri()}?mode=rw", uri=True, timeout=2, check_same_thread=False
    )
    # SQLAlchemy starts the transactions itself, see below.
    connection.isolation_level = None
    return connection


def _engine(file: Path, *, check_links: bool = True) -> sa.Engine:
    engine = sa.create_engine(
        "sqlite://",
        creator=lambda: _connect(file),
        poolclass=sa.NullPool,  # the file is open only while it is used
        hide_parameters=True,  # names of payees and accounts must not reach an error message
    )

    @sa.event.listens_for(engine, "connect")
    def set_links(connection: sqlite3.Connection, _: object) -> None:
        connection.execute(f"PRAGMA foreign_keys = {'ON' if check_links else 'OFF'}")

    @sa.event.listens_for(engine, "begin")
    def begin(connection: sa.Connection) -> None:
        # Otherwise Python starts the transaction too late, and a failed upgrade stays half done.
        connection.exec_driver_sql("BEGIN")

    return engine


@contextlib.contextmanager
def _explained() -> Iterator[None]:
    """Say which value exists already, when the database refuses it."""
    try:
        yield
    except sa.exc.IntegrityError as error:
        # SQLite names only the columns here, never a value.
        if "accounts.reference_key" in str(error.orig):
            raise ReferenceKeyTakenError from None
        if "accounts.name" in str(error.orig):
            raise NameTakenError from None
        if "import_profiles.key" in str(error.orig):
            raise LayoutKeyTakenError from None
        if "import_profiles.name" in str(error.orig):
            raise LayoutNameTakenError from None
        raise


def _account(row: sa.Row[tuple[object, ...]]) -> Account:
    values = dict(row._mapping)
    del values["user_id"]
    changeover = values.pop("changeover_date")
    return Account(
        **values | {"is_imported": bool(row.is_imported), "is_active": bool(row.is_active)},
        changeover_date=changeover and date.fromisoformat(changeover),
    )
