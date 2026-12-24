"""The "always" choices of one user in the settings file."""

import uuid
from datetime import date, datetime

import sqlalchemy as sa

from transaction_classification.adapters.tables import accounts, categories, payees
from transaction_classification.adapters.tables import payee_defaults as table
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    UnknownCategoryError,
)
from transaction_classification.application.decisions import CategoryDoesNotSuitError
from transaction_classification.application.payee_defaults import (
    NewPayeeDefault,
    PayeeDefault,
    PayeeDefaultChange,
    PayeeDefaultExistsError,
    PayeeDefaultNotFoundError,
)
from transaction_classification.application.session import AccountCannotBeUsedError
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.review import suits
from transaction_classification.core.types import Direction, TransactionType


class PayeeDefaultTable:
    """Reads and writes inside a transaction of the caller. Every statement names the user.

    The caller counts each change in the revision of the payee.
    """

    def __init__(self, connection: sa.Connection, user_id: str) -> None:
        self._connection = connection
        self._user_id = user_id

    def all(self) -> list[PayeeDefault]:
        """Return all of them by payee, those for all accounts first."""
        query = (
            sa.select(table, payees.c.revision.label("payee_revision"))
            .join(
                payees,
                sa.and_(payees.c.user_id == table.c.user_id, payees.c.id == table.c.payee_id),
            )
            .where(table.c.user_id == self._user_id)
            .order_by(
                payees.c.name_key,
                table.c.direction.desc(),  # money out first
                table.c.account_id,  # NULL comes first
            )
        )
        return [_default(row) for row in self._connection.execute(query)]

    def find(self, default_id: str) -> PayeeDefault:
        """Return one of them. Raise PayeeDefaultNotFoundError."""
        found = next((one for one in self.all() if one.id == default_id), None)
        if found is None:
            raise PayeeDefaultNotFoundError
        return found

    def save(self, new: NewPayeeDefault) -> str:
        """Save a choice instead of the one for the same place, if there is one. Return its ID."""
        if new.account_id is not None:
            self._check_account(new.account_id)
        self._check_category(new.type, new.category_id, new.direction)
        if (old := self.at_place_of(new)) is not None:
            self.delete(old.id)
        default_id = str(uuid.uuid4())
        self._insert(new, default_id, _today(), is_active=True)
        return default_id

    def at_place_of(self, new: NewPayeeDefault) -> PayeeDefault | None:
        """Return the choice that this one would replace."""
        place = (new.payee_id, new.direction, new.account_id)
        return next(
            (one for one in self.all() if (one.payee_id, one.direction, one.account_id) == place),
            None,
        )

    def bring_back(self, old: PayeeDefault) -> None:
        """Save a choice again as it was, also if its category is archived by now.

        Raise UnknownCategoryError, or PayeeDefaultExistsError if there is one for its place.
        """
        # Its category can have been deleted, but its kind, and so what suits it, never changes.
        self._check_category(old.type, old.category_id, old.direction, kept=old.category_id)
        if self.at_place_of(old) is not None:
            raise PayeeDefaultExistsError
        self._insert(old, old.id, old.created_on.isoformat(), is_active=old.is_active)

    def _insert(
        self, new: NewPayeeDefault, default_id: str, created_on: str, *, is_active: bool
    ) -> None:
        self._connection.execute(
            sa.insert(table).values(
                user_id=self._user_id,
                id=default_id,
                payee_id=new.payee_id,
                direction=new.direction.value,
                account_id=new.account_id,
                transaction_type=new.type.value,
                category_id=new.category_id,
                layout_type=new.layout_type.value,
                is_active=int(is_active),
                created_on=created_on,
            )
        )

    def change(self, old: PayeeDefault, change: PayeeDefaultChange) -> None:
        """Save what is in the change. Another type or category is a new choice of today."""
        row_type = change.get("type", old.type)
        category_id = change.get("category_id", old.category_id)
        values: dict[str, object] = {}
        if (row_type, category_id) != (old.type, old.category_id):
            # One that is archived by now can stay, but not be chosen.
            self._check_category(row_type, category_id, old.direction, kept=old.category_id)
            values = {
                "transaction_type": row_type.value,
                "category_id": category_id,
                "created_on": _today(),
            }
        if "is_active" in change:
            values["is_active"] = int(change["is_active"])
        if values:
            self._connection.execute(sa.update(table).where(self._this(old.id)).values(values))

    def delete(self, default_id: str) -> None:
        """Remove a choice."""
        self._connection.execute(sa.delete(table).where(self._this(default_id)))

    def merge(self, category_id: str, into_id: str) -> list[str]:
        """Give those with a category another one of its kind. Return the payee of each."""
        query = (
            sa.update(table)
            .where(table.c.user_id == self._user_id, table.c.category_id == category_id)
            .values(category_id=into_id)
            .returning(table.c.payee_id)
        )
        return list(self._connection.scalars(query))

    def _check_account(self, account_id: str) -> None:
        query = sa.select(accounts.c.id).where(
            accounts.c.user_id == self._user_id,
            accounts.c.id == account_id,
            accounts.c.is_active == 1,
            accounts.c.is_imported == 1,
        )
        if self._connection.execute(query).first() is None:
            raise AccountCannotBeUsedError

    def _check_category(
        self,
        row_type: TransactionType,
        category_id: str,
        direction: Direction,
        kept: str | None = None,
    ) -> None:
        query = sa.select(categories.c.kind, categories.c.is_active).where(
            categories.c.user_id == self._user_id, categories.c.id == category_id
        )
        category = self._connection.execute(query).first()
        if category is None:
            raise UnknownCategoryError
        if not category.is_active and category_id != kept:
            raise ArchivedCategoryError
        if not suits(row_type, CategoryKind(category.kind), direction):
            raise CategoryDoesNotSuitError

    def _this(self, default_id: str) -> sa.ColumnElement[bool]:
        return sa.and_(table.c.user_id == self._user_id, table.c.id == default_id)


def _today() -> str:
    """Return the day where the user is."""
    return datetime.now().astimezone().date().isoformat()


def _default(row: sa.Row[tuple[object, ...]]) -> PayeeDefault:
    return PayeeDefault(
        payee_id=row.payee_id,
        direction=Direction(row.direction),
        account_id=row.account_id,
        type=TransactionType(row.transaction_type),
        category_id=row.category_id,
        layout_type=TransactionType(row.layout_type),
        id=row.id,
        is_active=bool(row.is_active),
        created_on=date.fromisoformat(row.created_on),
        payee_revision=row.payee_revision,
    )
