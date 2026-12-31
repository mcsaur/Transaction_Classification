"""The settings file: one SQLite file in the program's private folder (Settings Storage)."""

import contextlib
import re
import sqlite3
import threading
import uuid
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects.sqlite import insert

from transaction_classification.adapters.bank_category_table import BankCategoryTable
from transaction_classification.adapters.category_table import CategoryTable
from transaction_classification.adapters.payee_default_table import PayeeDefaultTable
from transaction_classification.adapters.rule_table import RuleTable
from transaction_classification.adapters.tables import (
    accounts,
    app_settings,
    import_profile_versions,
    import_profiles,
    payee_aliases,
    payee_categories,
    payee_defaults,
    payees,
    target_profile_versions,
    target_profiles,
    users,
)
from transaction_classification.application.bank_categories import (
    BankCategoryMapping,
    BankCategoryMappings,
)
from transaction_classification.application.bank_names import BankRename, plan_rename
from transaction_classification.application.categories import (
    Category,
    CategoryChange,
    Merged,
    NewCategory,
    NewPath,
    StarterCategory,
)
from transaction_classification.application.payee_defaults import (
    ChoiceToSave,
    LearnedPayee,
    NewPayeeDefault,
    PayeeDefault,
    PayeeDefaultChange,
    SavedChoice,
)
from transaction_classification.application.payees import (
    Alias,
    AliasChange,
    AliasTakenBySwitchedOffError,
    AliasTakenError,
    NewAlias,
    NewPayee,
    Payee,
    PayeeChange,
    PayeeKind,
    PayeeNameTakenError,
    PayeeNotFoundError,
)
from transaction_classification.application.rules import (
    NewRule,
    PayeeUsedByRuleError,
    RuleChange,
    SavedRule,
)
from transaction_classification.application.settings import (
    Account,
    AccountChange,
    AccountNotFoundError,
    ColorMode,
    LayoutKeyTakenError,
    LayoutKind,
    LayoutNameTakenError,
    LayoutNotFoundError,
    NameTakenError,
    NewAccount,
    OldRevisionError,
    Preferences,
    ReferenceKeyTakenError,
    SavedLayout,
    SavedTarget,
    TargetKeyTakenError,
    TargetNameTakenError,
    TargetNotFoundError,
    Theme,
)
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import IdentifyingText, TextMatch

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
_PREFERRED_TARGET = "preferred_target"


class SettingsFileError(Exception):
    """The settings cannot be used. The text is meant for the user. The file is unchanged."""


class SettingsFile:
    """The open settings file. It gives out settings only for a certain user (ADR-020)."""

    def __init__(
        self, engine: sa.Engine, local_user_id: str, copy: Path | None, folder: Path
    ) -> None:
        self._engine = engine
        self._folder = folder
        self.local_user_id = local_user_id
        self.copy_before_upgrade = copy  # only if this start upgraded the file
        self._changes = _ChangeCount()

    def for_user(self, user_id: str) -> UserSettings:
        """Return the settings of one user."""
        return UserSettings(self._engine, user_id, self._folder, self._changes)


class _ChangeCount:
    """Counts the saved changes of each user that can concern open rows."""

    def __init__(self) -> None:
        self._counts = Counter[str]()
        self._lock = threading.Lock()

    def add(self, user_id: str) -> None:
        with self._lock:
            self._counts[user_id] += 1

    def of(self, user_id: str) -> int:
        with self._lock:
            return self._counts[user_id]


class UserSettings:
    """Reads and writes the settings of one user. Every statement names this user."""

    def __init__(
        self, engine: sa.Engine, user_id: str, folder: Path, changes: _ChangeCount
    ) -> None:
        self._engine = engine
        self._user_id = user_id
        self._folder = folder
        self._changes = changes

    def row_changes(self) -> int:
        """Return a number that grows with each saved change that can concern open rows."""
        return self._changes.of(self._user_id)

    @contextlib.contextmanager
    def _changing_rows(self) -> Iterator[sa.Connection]:
        """Save something that can concern open rows, and count it once it is saved."""
        with self._engine.begin() as connection:
            yield connection
        self._changes.add(self._user_id)

    def accounts(self) -> list[Account]:
        """Return all accounts, sorted by name."""
        with self._engine.begin() as connection:
            return self._accounts(connection)

    def _accounts(self, connection: sa.Connection) -> list[Account]:
        query = (
            sa.select(accounts)
            .where(accounts.c.user_id == self._user_id)
            .order_by(sa.func.lower(accounts.c.name), accounts.c.name)
        )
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
        with _explained(), self._changing_rows() as connection:
            return self._change_account(connection, account_id, revision, change)

    def set_changeover_date(self, day: date, revisions: Mapping[str, int]) -> list[Account]:
        """Save one changeover date for several accounts, each with its revision: all or nothing.

        Raise AccountNotFoundError, or OldRevisionError if a revision is not the current one.
        """
        # One transaction: accounts with different dates are what the user wants to avoid.
        with self._changing_rows() as connection:
            return [
                self._change_account(connection, account_id, revision, {"changeover_date": day})
                for account_id, revision in revisions.items()
            ]

    def try_bank(self, account_id: str, institution: str) -> BankRename:
        """Say what another bank name of an account means for the texts. Saves nothing.

        Raise AccountNotFoundError.
        """
        with self._engine.begin() as connection:
            return self._plan_rename(connection, account_id, institution)

    def change_account_with_texts(
        self, account_id: str, revision: int, change: AccountChange
    ) -> tuple[Account, BankRename]:
        """Save the change, and take the texts of the old bank along: all or nothing.

        A text that another payee has at the new bank stays where it is. That is no error. Raise
        the same errors as change_account.
        """
        # One transaction for everything. Any error takes all of it back, also the bank name.
        with _explained(), self._changing_rows() as connection:
            # Planned here and not when the user was asked: another tab can have changed the texts.
            before = self._account(connection, account_id)
            rename = self._plan_rename(
                connection, account_id, change.get("institution", before.institution)
            )
            saved = self._change_account(connection, account_id, revision, change)
            self._take_texts(connection, rename)
            if rename.categories_taken:
                BankCategoryTable(connection, self._user_id).take_along(
                    simple_text(before.institution), rename.new_bank, is_copied=rename.is_copied
                )
            return saved, rename

    def _account(self, connection: sa.Connection, account_id: str) -> Account:
        for account in self._accounts(connection):
            if account.id == account_id:
                return account
        raise AccountNotFoundError

    def _plan_rename(
        self, connection: sa.Connection, account_id: str, institution: str
    ) -> BankRename:
        account = self._account(connection, account_id)
        return plan_rename(
            account,
            institution,
            self._accounts(connection),
            self._payees(connection),
            BankCategoryTable(connection, self._user_id).all().mappings,
        )

    def _take_texts(self, connection: sa.Connection, rename: BankRename) -> None:
        """Copy or move the texts, and count the change in their payees."""
        aliases = payee_aliases.c
        if rename.is_copied:
            changed = {payee_id for payee_id, _ in rename.taken}
            for payee_id, alias in rename.taken:
                self._add_alias(
                    connection, payee_id, NewAlias(alias.match, alias.text, rename.new_bank)
                )
        else:
            changed = {payee_id for payee_id, _ in (*rename.taken, *rename.doubles)}
            for payee_id, alias in rename.doubles:
                self._remove_alias(connection, payee_id, alias.id)
            for payee_id, alias in rename.taken:
                connection.execute(
                    sa.update(payee_aliases)
                    .where(
                        aliases.user_id == self._user_id,
                        aliases.payee_id == payee_id,
                        aliases.id == alias.id,
                    )
                    .values(institution=rename.new_bank)
                )
        # So that a form that is open in another tab cannot overwrite this.
        connection.execute(
            sa.update(payees)
            .where(payees.c.user_id == self._user_id, payees.c.id.in_(changed))
            .values(revision=payees.c.revision + 1)
        )

    def _change_account(
        self, connection: sa.Connection, account_id: str, revision: int, change: AccountChange
    ) -> Account:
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
        if saved := connection.execute(query).one_or_none():
            return _account(saved)
        if connection.execute(sa.select(accounts.c.id).where(this_one)).first():
            raise OldRevisionError
        raise AccountNotFoundError

    def layouts(self) -> list[SavedLayout]:
        """Return the newest version of every layout of the user, sorted by name."""
        with self._engine.begin() as connection:
            return self._layouts(connection)

    def add_layout(
        self, key: str, name: str, definition: str, kind: LayoutKind = LayoutKind.BANK
    ) -> SavedLayout:
        """Save a new layout. Raise LayoutKeyTakenError or LayoutNameTakenError."""
        with _explained(), self._engine.begin() as connection:
            connection.execute(
                sa.insert(import_profiles).values(
                    user_id=self._user_id, key=key, name=name, is_active=1, revision=1, kind=kind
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
                layouts.kind,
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
            SavedLayout(
                **dict(row._mapping)
                | {"is_active": bool(row.is_active), "kind": LayoutKind(row.kind)}
            )
            for row in connection.execute(query)
        ]

    def targets(self) -> list[SavedTarget]:
        """Return the newest version of every target profile of the user, sorted by name."""
        with self._engine.begin() as connection:
            return self._targets(connection)

    def add_target(self, key: str, program: str, file_format: str, definition: str) -> SavedTarget:
        """Save a new target profile. Raise TargetKeyTakenError or TargetNameTakenError."""
        with _explained(), self._engine.begin() as connection:
            connection.execute(
                sa.insert(target_profiles).values(
                    user_id=self._user_id,
                    key=key,
                    program=program,
                    program_key=simple_text(program),
                    format=file_format,
                    is_active=1,
                    revision=1,
                )
            )
            connection.execute(
                sa.insert(target_profile_versions).values(
                    user_id=self._user_id, key=key, version=1, definition=definition
                )
            )
            return self._targets(connection, key)[0]

    def change_target(
        self,
        key: str,
        revision: int,
        *,
        new_version: tuple[str, str] | None = None,
        is_active: bool | None = None,
    ) -> SavedTarget:
        """Save a new version, as name and definition, or switch the profile on or off.

        Raise TargetNotFoundError, TargetNameTakenError, or OldRevisionError if revision is not
        the current one.
        """
        values: dict[str, object] = {"revision": revision + 1}
        if is_active is not None:
            values["is_active"] = int(is_active)
        if new_version:
            values |= {"program": new_version[0], "program_key": simple_text(new_version[0])}
        this_one = sa.and_(target_profiles.c.user_id == self._user_id, target_profiles.c.key == key)
        # Checks and changes in one step, so that of two changes at once only one succeeds.
        query = sa.update(target_profiles).where(this_one, target_profiles.c.revision == revision)
        # Not counted as a change that concerns rows. The export compares the revision itself.
        with _explained(), self._engine.begin() as connection:
            if connection.execute(query.values(values)).rowcount != 1:
                if connection.execute(sa.select(target_profiles.c.key).where(this_one)).first():
                    raise OldRevisionError
                raise TargetNotFoundError
            if new_version:
                newest = sa.select(sa.func.max(target_profile_versions.c.version)).where(
                    target_profile_versions.c.user_id == self._user_id,
                    target_profile_versions.c.key == key,
                )
                connection.execute(
                    sa.insert(target_profile_versions).values(
                        user_id=self._user_id,
                        key=key,
                        version=connection.execute(newest).scalar_one() + 1,
                        definition=new_version[1],
                    )
                )
            return self._targets(connection, key)[0]

    def _targets(self, connection: sa.Connection, key: str | None = None) -> list[SavedTarget]:
        versions = target_profile_versions.c
        newest = (
            sa.select(versions.key, sa.func.max(versions.version).label("version"))
            .where(versions.user_id == self._user_id)
            .group_by(versions.key)
            .subquery()
        )
        targets = target_profiles.c
        query = (
            sa.select(
                targets.key,
                targets.program,
                targets.format,
                versions.version,
                versions.definition,
                targets.is_active,
                targets.revision,
            )
            .join(
                target_profile_versions,
                sa.and_(versions.user_id == targets.user_id, versions.key == targets.key),
            )
            .join(
                newest, sa.and_(newest.c.key == versions.key, newest.c.version == versions.version)
            )
            .where(targets.user_id == self._user_id)
            .order_by(targets.program_key, targets.format)
        )
        if key is not None:
            query = query.where(targets.key == key)
        return [
            SavedTarget(**dict(row._mapping) | {"is_active": bool(row.is_active)})
            for row in connection.execute(query)
        ]

    def payees(self) -> list[Payee]:
        """Return all payees with their texts, sorted by name."""
        with self._engine.begin() as connection:
            return self._payees(connection)

    def add_payee(self, new: NewPayee) -> Payee:
        """Save a new payee with its texts, all or nothing.

        Raise PayeeNameTakenError, AliasTakenError, WrongIdentifyingTextError, UnknownCategoryError
        or ArchivedCategoryError.
        """
        with _explained(), self._changing_rows() as connection:
            return self._payees(connection, self._insert_payee(connection, new))[0]

    def _insert_payee(self, connection: sa.Connection, new: NewPayee) -> str:
        payee_id = str(uuid.uuid4())
        asks = new.kind.asks_each_time if new.ask_each_time is None else new.ask_each_time
        query = sa.insert(payees).values(
            user_id=self._user_id,
            id=payee_id,
            name=new.name,
            name_key=simple_text(new.name),
            kind=new.kind.value,
            merchant_type=new.merchant_type if new.kind.can_have_merchant_type else None,
            ask_each_time=int(asks),
            is_active=1,
            revision=1,
        )
        connection.execute(query)
        for alias in new.aliases:
            self._add_alias(connection, payee_id, alias)
        CategoryTable(connection, self._user_id).give_payee(payee_id, new.category_ids)
        return payee_id

    def change_payee(self, payee_id: str, revision: int, change: PayeeChange) -> Payee:
        """Save what is in the change.

        Raise PayeeNotFoundError, PayeeNameTakenError, UnknownCategoryError, ArchivedCategoryError,
        or OldRevisionError if revision is not the current one.
        """
        values: dict[str, object] = {**change}
        values.pop("category_ids", None)  # they have their own table
        if "name" in change:
            values["name_key"] = simple_text(change["name"])
        if "kind" in change:
            if not change["kind"].can_have_merchant_type:
                values["merchant_type"] = None
        elif "merchant_type" in change:
            # The saved kind decides, in the same step as the change.
            kinds = [one.value for one in PayeeKind if one.can_have_merchant_type]
            chosen = sa.literal(change["merchant_type"], sa.Text)
            values["merchant_type"] = sa.case((payees.c.kind.in_(kinds), chosen), else_=None)
        with _explained(), self._changing_rows() as connection:
            self._change_payee(connection, payee_id, revision, values)
            if "category_ids" in change:
                table = CategoryTable(connection, self._user_id)
                table.give_payee(payee_id, change["category_ids"])
            return self._payees(connection, payee_id)[0]

    def delete_payee(self, payee_id: str, revision: int) -> None:
        """Remove a payee with its texts and choices completely.

        Raise PayeeNotFoundError, OldRevisionError or PayeeUsedByRuleError.
        """
        with self._changing_rows() as connection:
            self._change_payee(connection, payee_id, revision, {})
            # The database does not know which payees are in the conditions.
            if names := RuleTable(connection, self._user_id).names_with_payee(payee_id):
                raise PayeeUsedByRuleError(names)
            for table, column in (
                (payee_aliases, "payee_id"),
                (payee_categories, "payee_id"),
                (payee_defaults, "payee_id"),
                (payees, "id"),
            ):
                connection.execute(
                    sa.delete(table).where(
                        table.c.user_id == self._user_id, table.c[column] == payee_id
                    )
                )

    def add_alias(self, payee_id: str, revision: int, new: NewAlias) -> Payee:
        """Save another text of a payee.

        Raise PayeeNotFoundError, AliasTakenError, WrongIdentifyingTextError or OldRevisionError.
        """
        with _explained(), self._changing_rows() as connection:
            self._change_payee(connection, payee_id, revision, {})
            self._add_alias(connection, payee_id, new)
            return self._payees(connection, payee_id)[0]

    def change_alias(
        self, payee_id: str, revision: int, alias_id: str, change: AliasChange
    ) -> Payee:
        """Save what is in the change of a text. Raise the same errors as add_alias."""
        with _explained(), self._changing_rows() as connection:
            self._change_payee(connection, payee_id, revision, {})
            # Taken out first, so that the text is not in its own way. All or nothing.
            old = self._remove_alias(connection, payee_id, alias_id)
            new = NewAlias(
                match=change.get("match", old.match),
                text=change.get("text", old.text),
                institution=change.get("institution", old.institution),
            )
            self._add_alias(connection, payee_id, new, alias_id)
            return self._payees(connection, payee_id)[0]

    def delete_alias(self, payee_id: str, revision: int, alias_id: str) -> Payee:
        """Remove a text of a payee. Raise PayeeNotFoundError or OldRevisionError."""
        with self._changing_rows() as connection:
            self._change_payee(connection, payee_id, revision, {})
            self._remove_alias(connection, payee_id, alias_id)
            return self._payees(connection, payee_id)[0]

    def _remove_alias(self, connection: sa.Connection, payee_id: str, alias_id: str) -> Alias:
        query = (
            sa.delete(payee_aliases)
            .where(
                payee_aliases.c.user_id == self._user_id,
                payee_aliases.c.payee_id == payee_id,
                payee_aliases.c.id == alias_id,
            )
            .returning(payee_aliases)
        )
        row = connection.execute(query).one_or_none()
        if row is None:
            raise PayeeNotFoundError
        return _alias(row)

    def _change_payee(
        self, connection: sa.Connection, payee_id: str, revision: int, values: dict[str, object]
    ) -> None:
        """Change a payee, or only count a change of its texts."""
        this_one = sa.and_(payees.c.user_id == self._user_id, payees.c.id == payee_id)
        # Checks and changes in one step, so that of two changes at once only one succeeds.
        query = sa.update(payees).where(this_one, payees.c.revision == revision)
        if connection.execute(query.values(values | {"revision": revision + 1})).rowcount != 1:
            if connection.execute(sa.select(payees.c.id).where(this_one)).first():
                raise OldRevisionError
            raise PayeeNotFoundError

    def _add_alias(
        self, connection: sa.Connection, payee_id: str, new: NewAlias, alias_id: str | None = None
    ) -> None:
        checked = IdentifyingText(payee_id, new.match, new.text, new.institution)
        institution = checked.bank or ""  # empty in the file: all banks
        aliases = payee_aliases.c
        taken = (
            sa.select(payees.c.is_active)
            .join(
                payee_aliases,
                sa.and_(aliases.user_id == payees.c.user_id, aliases.payee_id == payees.c.id),
            )
            .where(
                aliases.user_id == self._user_id,
                aliases.institution == institution,
                aliases.match == checked.match.value,
                aliases.text == checked.text,
            )
        )
        if found := connection.execute(taken).first():
            raise AliasTakenError if found.is_active else AliasTakenBySwitchedOffError
        connection.execute(
            sa.insert(payee_aliases).values(
                user_id=self._user_id,
                id=alias_id or str(uuid.uuid4()),
                payee_id=payee_id,
                institution=institution,
                match=checked.match.value,
                text=checked.text,
            )
        )

    def _payees(self, connection: sa.Connection, payee_id: str | None = None) -> list[Payee]:
        aliases = payee_aliases.c
        texts = (
            sa.select(payee_aliases)
            .where(aliases.user_id == self._user_id)
            .order_by(aliases.text, aliases.institution, aliases.match)
        )
        query = (
            sa.select(payees)
            .where(payees.c.user_id == self._user_id)
            .order_by(payees.c.name_key, payees.c.id)
        )
        if payee_id is not None:
            texts = texts.where(aliases.payee_id == payee_id)
            query = query.where(payees.c.id == payee_id)
        category_ids = CategoryTable(connection, self._user_id).of_payees()
        found: dict[str, list[Alias]] = {}
        for row in connection.execute(texts):
            found.setdefault(row.payee_id, []).append(_alias(row))
        return [
            Payee(
                id=row.id,
                name=row.name,
                kind=PayeeKind(row.kind),
                merchant_type=row.merchant_type and MerchantType(row.merchant_type),
                ask_each_time=bool(row.ask_each_time),
                is_active=bool(row.is_active),
                aliases=tuple(found.get(row.id, ())),
                category_ids=category_ids.get(row.id, ()),
                revision=row.revision,
            )
            for row in connection.execute(query)
        ]

    def payee_defaults(self) -> list[PayeeDefault]:
        """Return the "always" choices by payee, those for all accounts first."""
        with self._engine.begin() as connection:
            return PayeeDefaultTable(connection, self._user_id).all()

    def save_payee_default(self, payee_revision: int, new: NewPayeeDefault) -> PayeeDefault:
        """Save a choice instead of the one for the same payee, direction and account.

        Raise PayeeNotFoundError, AccountCannotBeUsedError, UnknownCategoryError,
        ArchivedCategoryError, CategoryDoesNotSuitError, or OldRevisionError if payee_revision is
        not the current one.
        """
        with self._changing_rows() as connection:
            self._change_payee(connection, new.payee_id, payee_revision, {})
            table = PayeeDefaultTable(connection, self._user_id)
            return table.find(table.save(new))

    def remember(self, new: ChoiceToSave) -> SavedChoice:
        """Save a choice together with its payee or a text: all or nothing (DB-05).

        Raise the errors of add_payee, add_alias and save_payee_default.
        """
        choice = new.choice
        with _explained(), self._changing_rows() as connection:
            if new.new_payee is not None:
                choice = replace(choice, payee_id=self._insert_payee(connection, new.new_payee))
            else:
                self._change_payee(connection, choice.payee_id, new.payee_revision, {})
            if new.text is not None:
                self._add_alias(connection, choice.payee_id, new.text)
            table = PayeeDefaultTable(connection, self._user_id)
            replaced = table.at_place_of(choice)
            return SavedChoice(
                choice=table.find(table.save(choice)),
                replaced=replaced,
                is_new_payee=new.new_payee is not None,
                has_new_text=bool(new.text or (new.new_payee and new.new_payee.aliases)),
            )

    def save_learned(self, learned: Sequence[LearnedPayee]) -> list[str]:
        """Save payees, texts and choices together: all or nothing. Return the IDs of the payees.

        Raise the errors of add_payee, add_alias and save_payee_default.
        """
        with _explained(), self._changing_rows() as connection:
            table = PayeeDefaultTable(connection, self._user_id)
            saved = []
            for one in learned:
                payee_id = one.payee_id
                if one.new_payee is not None:
                    payee_id = self._insert_payee(connection, one.new_payee)
                else:
                    self._change_payee(connection, payee_id, one.payee_revision, {})
                for text in one.texts:
                    self._add_alias(connection, payee_id, text)
                if one.category_ids:
                    categories = CategoryTable(connection, self._user_id)
                    has = categories.of_payees().get(payee_id, ())
                    categories.give_payee(payee_id, (*has, *one.category_ids))
                for choice in one.choices:
                    table.save(replace(choice, payee_id=payee_id))
                saved.append(payee_id)
            return saved

    def take_back(self, choice_id: str, replaced: PayeeDefault | None) -> None:
        """Remove a choice, and bring back the one that it replaced exactly as it was.

        Raise PayeeDefaultNotFoundError.
        """
        with self._changing_rows() as connection:
            table = PayeeDefaultTable(connection, self._user_id)
            choice = table.find(choice_id)
            self._change_payee(connection, choice.payee_id, choice.payee_revision, {})
            table.delete(choice_id)
            if replaced is not None:
                table.bring_back(replaced)

    def change_payee_default(
        self, default_id: str, payee_revision: int, change: PayeeDefaultChange
    ) -> PayeeDefault:
        """Save what is in the change.

        Raise PayeeDefaultNotFoundError, or the same errors as save_payee_default.
        """
        with self._changing_rows() as connection:
            table = PayeeDefaultTable(connection, self._user_id)
            old = table.find(default_id)
            self._change_payee(connection, old.payee_id, payee_revision, {})
            table.change(old, change)
            return table.find(default_id)

    def delete_payee_default(self, default_id: str, payee_revision: int) -> None:
        """Remove a choice. Raise PayeeDefaultNotFoundError or OldRevisionError."""
        with self._changing_rows() as connection:
            table = PayeeDefaultTable(connection, self._user_id)
            self._change_payee(connection, table.find(default_id).payee_id, payee_revision, {})
            table.delete(default_id)

    def bring_back_payee_default(self, deleted: PayeeDefault) -> PayeeDefault:
        """Save a deleted choice again exactly as it was.

        Raise PayeeNotFoundError, UnknownCategoryError or PayeeDefaultExistsError.
        """
        with self._changing_rows() as connection:
            payee = next(iter(self._payees(connection, deleted.payee_id)), None)
            if payee is None:
                raise PayeeNotFoundError
            self._change_payee(connection, payee.id, payee.revision, {})
            table = PayeeDefaultTable(connection, self._user_id)
            table.bring_back(deleted)
            return table.find(deleted.id)

    def rules(self) -> list[SavedRule]:
        """Return the rules in the order in which they win, those of the same rank by name."""
        with self._engine.begin() as connection:
            return RuleTable(connection, self._user_id).all()

    def add_rule(self, new: NewRule) -> SavedRule:
        """Save a new rule.

        Raise RuleNameTakenError, WrongRuleError, AccountCannotBeUsedError, UnknownCategoryError
        or ArchivedCategoryError.
        """
        with self._changing_rows() as connection:
            return RuleTable(connection, self._user_id).add(new)

    def change_rule(self, rule_id: str, revision: int, change: RuleChange) -> SavedRule:
        """Save what is in the change.

        Raise RuleNotFoundError, OldRevisionError, or the same errors as add_rule.
        """
        with self._changing_rows() as connection:
            return RuleTable(connection, self._user_id).change(rule_id, revision, change)

    def delete_rule(self, rule_id: str, revision: int) -> None:
        """Remove a rule. Raise RuleNotFoundError or OldRevisionError."""
        with self._changing_rows() as connection:
            RuleTable(connection, self._user_id).delete(rule_id, revision)

    def categories(self) -> list[Category]:
        """Return all categories by kind and name, each main one followed by those below it."""
        with self._engine.begin() as connection:
            return CategoryTable(connection, self._user_id).all()

    def add_category(self, new: NewCategory) -> Category:
        """Save a new category.

        Raise CategoryNameTakenError, WrongParentError or ArchivedParentError.
        """
        with self._changing_rows() as connection:
            return CategoryTable(connection, self._user_id).add(new)

    def add_category_paths(self, new: Sequence[NewPath], used: Collection[str]) -> list[Category]:
        """Save new categories, all or nothing, and return them in the same order.

        Raise UnknownCategoryError, ArchivedCategoryError, or the same errors as add_category.
        """
        with self._changing_rows() as connection:
            table = CategoryTable(connection, self._user_id)
            table.check_in_use(used)
            return table.add_paths(new)

    def add_starter_categories(self, starter: Sequence[StarterCategory]) -> list[Category]:
        """Save the starter list, all or nothing. Raise CategoriesExistError if there are any."""
        with self._changing_rows() as connection:
            table = CategoryTable(connection, self._user_id)
            table.add_starter(starter)
            return table.all()

    def change_category(self, category_id: str, revision: int, change: CategoryChange) -> Category:
        """Save what is in the change. Archiving also archives the categories below.

        Raise CategoryNotFoundError, OldRevisionError, or the same errors as add_category.
        """
        with self._changing_rows() as connection:
            return CategoryTable(connection, self._user_id).change(category_id, revision, change)

    def delete_category(self, category_id: str, revision: int) -> None:
        """Remove a category that nothing uses.

        Raise CategoryNotFoundError, CategoryInUseError or OldRevisionError.
        """
        with self._changing_rows() as connection:
            CategoryTable(connection, self._user_id).delete(category_id, revision)

    def merge_category(self, category_id: str, revision: int, into_id: str) -> Merged:
        """Give everything that uses a category another one, and delete it: all or nothing.

        Raise CategoryNotFoundError, CannotMergeError,
        ArchivedCategoryError or OldRevisionError.
        """
        with self._changing_rows() as connection:
            return CategoryTable(connection, self._user_id).merge(category_id, revision, into_id)

    def bank_categories(self) -> BankCategoryMappings:
        """Return the user's categories for the categories of the banks."""
        with self._engine.begin() as connection:
            return BankCategoryTable(connection, self._user_id).all()

    def save_bank_categories(
        self, revision: int, wanted: Sequence[BankCategoryMapping]
    ) -> BankCategoryMappings:
        """Save these instead of all others: all or nothing.

        Raise WrongBankCategoryError, UnknownCategoryError, ArchivedCategoryError, or
        OldRevisionError if revision is not the current one.
        """
        with self._changing_rows() as connection:
            table = BankCategoryTable(connection, self._user_id)
            table.replace(revision, wanted)
            return table.all()

    def copies(self) -> list[str]:
        """Return the names of the copies from before upgrades.

        They can still contain what was deleted since then.
        """
        return sorted(path.name for path in _copies(self._folder))

    def delete_copies(self) -> list[str]:
        """Delete these copies. Return the names of those that another program is using."""
        for path in _copies(self._folder):
            with contextlib.suppress(OSError):
                path.unlink()
        return self.copies()

    def preferences(self) -> Preferences:
        """Return the preferences of the user."""
        with self._engine.begin() as connection:
            return self._preferences(connection)

    def change_preferences(
        self,
        revision: int,
        *,
        theme: Theme | None = None,
        color_mode: ColorMode | None = None,
        preferred_target: str | None = None,
    ) -> Preferences:
        """Save what is not None. An empty preferred_target means none from now on.

        Raise OldRevisionError if revision is not the current one.
        """
        with self._engine.begin() as connection:
            # Checks and counts in one step, so that of two changes at once only one succeeds.
            count = (
                sa.update(users)
                .where(users.c.id == self._user_id, users.c.preferences_revision == revision)
                .values(preferences_revision=revision + 1)
            )
            if connection.execute(count).rowcount != 1:
                raise OldRevisionError
            for key, value in (
                (_THEME, theme),
                (_COLOR_MODE, color_mode),
                (_PREFERRED_TARGET, preferred_target),
            ):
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
            preferred_target=saved.get(_PREFERRED_TARGET) or None,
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
    return SettingsFile(_engine(file), local_user_id, copy, folder)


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


def _copies(folder: Path) -> list[Path]:
    return [path for path in folder.iterdir() if COPY_NAME.fullmatch(path.name)]


def _delete_old_copies(folder: Path, newest: Path) -> None:
    copies = [path for path in _copies(folder) if path != newest]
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
    # A deleted name must not stay readable in the free space of the file. The default depends on
    # how SQLite was built. Copies are made with this too.
    connection.execute("PRAGMA secure_delete = ON")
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
        if "payees.name_key" in str(error.orig):
            raise PayeeNameTakenError from None
        if "import_profiles.key" in str(error.orig):
            raise LayoutKeyTakenError from None
        if "import_profiles.name" in str(error.orig):
            raise LayoutNameTakenError from None
        if "target_profiles.program_key" in str(error.orig):
            raise TargetNameTakenError from None
        if "target_profiles.key" in str(error.orig):
            raise TargetKeyTakenError from None
        raise


def _alias(row: sa.Row[tuple[object, ...]]) -> Alias:
    return Alias(TextMatch(row.match), row.text, row.institution or None, row.id)


def _account(row: sa.Row[tuple[object, ...]]) -> Account:
    values = dict(row._mapping)
    del values["user_id"]
    changeover = values.pop("changeover_date")
    return Account(
        **values | {"is_imported": bool(row.is_imported), "is_active": bool(row.is_active)},
        changeover_date=changeover and date.fromisoformat(changeover),
    )
