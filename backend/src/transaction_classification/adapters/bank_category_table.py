"""The user's own categories for the categories of a bank, in the settings file."""

from collections.abc import Sequence

import sqlalchemy as sa

from transaction_classification.adapters.tables import bank_category_mappings as table
from transaction_classification.adapters.tables import categories, users
from transaction_classification.application.bank_categories import (
    BankCategoryMapping,
    BankCategoryMappings,
    WrongBankCategoryError,
)
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    UnknownCategoryError,
)
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.cleanup import simple_text


class BankCategoryTable:
    """Reads and writes inside a transaction of the caller. Every statement names the user."""

    def __init__(self, connection: sa.Connection, user_id: str) -> None:
        self._connection = connection
        self._user_id = user_id

    def all(self) -> BankCategoryMappings:
        """Return all of them, with their common revision."""
        revision = sa.select(users.c.bank_categories_revision).where(users.c.id == self._user_id)
        query = (
            sa.select(table.c.institution, table.c.bank_category, table.c.category_id)
            .where(table.c.user_id == self._user_id)
            .order_by(table.c.institution, table.c.bank_category)
        )
        return BankCategoryMappings(
            self._connection.execute(revision).scalar_one(),
            tuple(BankCategoryMapping(*row) for row in self._connection.execute(query)),
        )

    def replace(self, revision: int, wanted: Sequence[BankCategoryMapping]) -> None:
        """Save these instead of all others. One that has an archived category can keep it."""
        # Checks and counts in one step, so that of two changes at once only one succeeds.
        if self._count(users.c.bank_categories_revision == revision) != 1:
            raise OldRevisionError
        new = [
            BankCategoryMapping(
                simple_text(one.institution), simple_text(one.bank_category), one.category_id
            )
            for one in wanted
        ]
        is_complete = all(one.institution and one.bank_category for one in new)
        if not is_complete or len({one.key for one in new}) < len(new):
            raise WrongBankCategoryError
        old = set(self.all().mappings)
        query = sa.select(categories.c.id, categories.c.is_active).where(
            categories.c.user_id == self._user_id
        )
        is_active = {row.id: bool(row.is_active) for row in self._connection.execute(query)}
        for one in new:
            if one.category_id not in is_active:
                raise UnknownCategoryError
            if not is_active[one.category_id] and one not in old:
                raise ArchivedCategoryError
        self._delete(table.c.user_id == self._user_id)
        self._insert(new)

    def merge(self, category_id: str, into_id: str) -> int:
        """Give those with a category another one. Return how many."""
        query = (
            sa.update(table)
            .where(table.c.user_id == self._user_id, table.c.category_id == category_id)
            .values(category_id=into_id)
        )
        changed = self._connection.execute(query).rowcount
        if changed:
            self._count()
        return changed

    def take_along(self, old_bank: str, new_bank: str, *, is_copied: bool) -> None:
        """Copy or move those of a bank to another one. What the new bank has stays as it is."""
        everything = self.all().mappings
        there = {
            one.bank_category: one.category_id for one in everything if one.institution == new_bank
        }
        of_old = [one for one in everything if one.institution == old_bank]
        self._insert(
            [
                BankCategoryMapping(new_bank, one.bank_category, one.category_id)
                for one in of_old
                if one.bank_category not in there
            ]
        )
        if not is_copied:
            # One with another category at the new bank stays, so that nothing is lost silently.
            for one in of_old:
                if there.get(one.bank_category, one.category_id) == one.category_id:
                    self._delete(
                        sa.and_(
                            table.c.user_id == self._user_id,
                            table.c.institution == old_bank,
                            table.c.bank_category == one.bank_category,
                        )
                    )
        if of_old:
            self._count()

    def _count(self, *conditions: sa.ColumnElement[bool]) -> int:
        """Count a change, so that a form that is open in another tab cannot overwrite it."""
        query = (
            sa.update(users)
            .where(users.c.id == self._user_id, *conditions)
            .values(bank_categories_revision=users.c.bank_categories_revision + 1)
        )
        return self._connection.execute(query).rowcount

    def _insert(self, new: Sequence[BankCategoryMapping]) -> None:
        for one in new:
            self._connection.execute(
                sa.insert(table).values(
                    user_id=self._user_id,
                    institution=one.institution,
                    bank_category=one.bank_category,
                    category_id=one.category_id,
                )
            )

    def _delete(self, condition: sa.ColumnElement[bool]) -> None:
        self._connection.execute(sa.delete(table).where(condition))
