"""The categories of one user in the settings file.

Every change is written first and checked afterwards, in one transaction. So nobody can change
something in between, and an error takes everything back.
"""

import contextlib
import uuid
from collections.abc import Collection, Iterator, Sequence

import sqlalchemy as sa

from transaction_classification.adapters.bank_category_table import BankCategoryTable
from transaction_classification.adapters.payee_default_table import PayeeDefaultTable
from transaction_classification.adapters.rule_table import RuleTable
from transaction_classification.adapters.tables import categories, payee_categories, payees
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    ArchivedParentError,
    CannotMergeError,
    CategoriesExistError,
    Category,
    CategoryChange,
    CategoryInUseError,
    CategoryNameTakenByArchivedError,
    CategoryNameTakenError,
    CategoryNotFoundError,
    Merged,
    NewCategory,
    NewPath,
    StarterCategory,
    UnknownCategoryError,
    WrongParentError,
)
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.cleanup import simple_text

_KINDS = list(CategoryKind)


class CategoryTable:
    """Reads and writes inside a transaction of the caller. Every statement names the user."""

    def __init__(self, connection: sa.Connection, user_id: str) -> None:
        self._connection = connection
        self._user_id = user_id

    def all(self) -> list[Category]:
        """Return all categories by kind and name, each main one followed by those below it."""
        query = sa.select(categories).where(categories.c.user_id == self._user_id)
        rows = {row.id: row for row in self._connection.execute(query)}

        def place(row: sa.Row[tuple[object, ...]]) -> tuple[object, ...]:
            main = rows[row.parent_id or row.id]
            return _KINDS.index(row.kind), main.name_key, bool(row.parent_id), row.name_key

        return [_category(row) for row in sorted(rows.values(), key=place)]

    def add(self, new: NewCategory) -> Category:
        """Save a new category."""
        kind = new.kind
        if new.parent_id is not None:
            parent = self._find(new.parent_id)
            if parent is None:
                raise WrongParentError
            kind = parent.kind
        if kind is None:
            raise WrongParentError
        category_id = self._insert(new.name, new.description, kind, new.parent_id)
        return self._checked(category_id)

    def add_paths(self, new: Sequence[NewPath]) -> list[Category]:
        """Save new categories by their whole names, and return them in the same order."""
        added: dict[tuple[str, ...], Category] = {}
        # The main ones first, so that one that is in the list too is not added by those below it.
        for one in sorted(new, key=lambda one: len(one.levels)):
            parent_id = None
            if len(one.levels) > 1:
                parent = self._main(one.levels[0])
                parent_id = parent.id if parent else self._insert(one.levels[0], "", one.kind, None)
            # With the kind that was asked for. If the parent has another one, it is refused.
            category_id = self._insert(one.levels[-1], "", one.kind, parent_id)
            added[one.levels] = self._checked(category_id)
        return [added[one.levels] for one in new]

    def check_in_use(self, category_ids: Collection[str]) -> None:
        """Raise UnknownCategoryError or ArchivedCategoryError if one cannot be chosen."""
        found = {one.id: one for one in self.all()}
        for category_id in category_ids:
            if category_id not in found:
                raise UnknownCategoryError
            if not found[category_id].is_active:
                raise ArchivedCategoryError

    def add_starter(self, starter: Sequence[StarterCategory]) -> None:
        """Save the starter list. Only if there are no categories."""
        if self.all():
            raise CategoriesExistError
        for main in starter:
            parent_id = self._insert(main.name, main.description, main.kind, None, main.key)
            for one in main.children:
                self._insert(one.name, one.description, one.kind, parent_id, one.key)

    def change(self, category_id: str, revision: int, change: CategoryChange) -> Category:
        """Save what is in the change. Archiving also archives the categories below."""
        values: dict[str, object] = {**change, "revision": revision + 1}
        if "name" in change:
            values["name_key"] = simple_text(change["name"])
        query = (
            sa.update(categories)
            .where(self._this(category_id), categories.c.revision == revision)
            .values(values)
        )
        with self._explained(category_id, change.get("name"), change):
            is_saved = self._connection.execute(query).rowcount == 1
        if not is_saved:
            raise self._not_changed(category_id)
        if change.get("is_active") is False:
            self._connection.execute(
                sa.update(categories)
                .where(
                    categories.c.user_id == self._user_id,
                    categories.c.parent_id == category_id,
                    categories.c.is_active == 1,
                )
                .values(is_active=0, revision=categories.c.revision + 1)
            )
        return self._checked(category_id)

    def delete(self, category_id: str, revision: int) -> None:
        """Remove a category that nothing uses. The links in the database decide that."""
        query = sa.delete(categories).where(
            self._this(category_id), categories.c.revision == revision
        )
        try:
            is_deleted = self._connection.execute(query).rowcount == 1
        except sa.exc.IntegrityError:
            raise CategoryInUseError from None
        if not is_deleted:
            raise self._not_changed(category_id)

    def merge(self, category_id: str, revision: int, into_id: str) -> Merged:
        """Give everything that uses a category another one, and delete it.

        Later settings that use categories belong here too.
        """
        old, into = self._find(category_id), self._find(into_id)
        if old is None:
            raise CategoryNotFoundError
        if into is None or into.id == old.id or into.kind != old.kind:
            raise CannotMergeError
        if not into.is_active:
            raise ArchivedCategoryError
        links = payee_categories.c
        concerned = self._connection.scalars(
            sa.select(links.payee_id).where(
                links.user_id == self._user_id, links.category_id == category_id
            )
        ).all()
        # A payee can have both already.
        self._connection.execute(
            sa.update(payee_categories)
            .prefix_with("OR IGNORE")
            .where(links.user_id == self._user_id, links.category_id == category_id)
            .values(category_id=into_id)
        )
        self._connection.execute(
            sa.delete(payee_categories).where(
                links.user_id == self._user_id, links.category_id == category_id
            )
        )
        # Each choice of a payee is for another place, so none of them gets in the way of another.
        of_defaults = PayeeDefaultTable(self._connection, self._user_id).merge(category_id, into_id)
        self._connection.execute(
            sa.update(payees)
            .where(payees.c.user_id == self._user_id, payees.c.id.in_({*concerned, *of_defaults}))
            .values(revision=payees.c.revision + 1)
        )
        of_banks = BankCategoryTable(self._connection, self._user_id).merge(category_id, into_id)
        of_rules = RuleTable(self._connection, self._user_id).merge(category_id, into_id)
        try:
            self.delete(category_id, revision)
        except CategoryInUseError:  # there are others below it
            raise CannotMergeError from None
        return Merged(len(concerned), of_banks, len(of_defaults), of_rules)

    def of_payees(self) -> dict[str, tuple[str, ...]]:
        """Return the possible categories of each payee that has some, in the usual order."""
        links = payee_categories.c
        query = sa.select(links.payee_id, links.category_id).where(links.user_id == self._user_id)
        found: dict[str, set[str]] = {}
        for payee_id, category_id in self._connection.execute(query):
            found.setdefault(payee_id, set()).add(category_id)
        order = [one.id for one in self.all()] if found else []
        return {payee_id: tuple(i for i in order if i in ids) for payee_id, ids in found.items()}

    def give_payee(self, payee_id: str, category_ids: Sequence[str]) -> None:
        """Replace the possible categories of a payee. It keeps an archived one that it has."""
        old, wanted = set(self.of_payees().get(payee_id, ())), set(category_ids)
        for category_id in wanted - old:
            category = self._find(category_id)
            if category is None:
                raise UnknownCategoryError
            if not category.is_active:
                raise ArchivedCategoryError
            self._connection.execute(
                sa.insert(payee_categories).values(
                    user_id=self._user_id, payee_id=payee_id, category_id=category_id
                )
            )
        links = payee_categories.c
        self._connection.execute(
            sa.delete(payee_categories).where(
                links.user_id == self._user_id,
                links.payee_id == payee_id,
                links.category_id.in_(old - wanted),
            )
        )

    def _main(self, name: str) -> Category | None:
        row = self._connection.execute(
            sa.select(categories).where(
                categories.c.user_id == self._user_id,
                categories.c.parent_id.is_(None),
                categories.c.name_key == simple_text(name),
            )
        ).first()
        return None if row is None else _category(row)

    def _insert(
        self,
        name: str,
        description: str,
        kind: CategoryKind,
        parent_id: str | None,
        template_key: str | None = None,
    ) -> str:
        category_id = str(uuid.uuid4())
        query = sa.insert(categories).values(
            user_id=self._user_id,
            id=category_id,
            template_key=template_key,
            parent_id=parent_id,
            name=name,
            name_key=simple_text(name),
            description=description,
            kind=kind.value,
            is_active=1,
            revision=1,
        )
        with self._explained(category_id, name, {"parent_id": parent_id}):
            self._connection.execute(query)
        return category_id

    def _checked(self, category_id: str) -> Category:
        """Return the saved category, or refuse it if it cannot be where it is."""
        saved = self._find(category_id)
        if saved is None:
            raise CategoryNotFoundError
        if saved.parent_id is None:
            return saved
        parent = self._find(saved.parent_id)
        has_children = self._connection.execute(
            sa.select(categories.c.id).where(
                categories.c.user_id == self._user_id, categories.c.parent_id == category_id
            )
        ).first()
        if parent is None or parent.parent_id is not None or has_children:
            raise WrongParentError
        if saved.is_active and not parent.is_active:
            raise ArchivedParentError
        return saved

    def _find(self, category_id: str) -> Category | None:
        row = self._connection.execute(sa.select(categories).where(self._this(category_id))).first()
        return None if row is None else _category(row)

    def _this(self, category_id: str) -> sa.ColumnElement[bool]:
        return sa.and_(categories.c.user_id == self._user_id, categories.c.id == category_id)

    def _not_changed(self, category_id: str) -> Exception:
        return OldRevisionError() if self._find(category_id) else CategoryNotFoundError()

    @contextlib.contextmanager
    def _explained(
        self, category_id: str, name: str | None, change: CategoryChange
    ) -> Iterator[None]:
        """Say what is wrong when the database refuses a category."""
        try:
            yield
        except sa.exc.IntegrityError as error:
            # SQLite names only the columns here, never a value.
            reason = str(error.orig)
            if "categories.name_key" in reason:
                raise self._name_taken(category_id, name, change) from None
            if "FOREIGN KEY" in reason or "parent_id <> id" in reason:
                raise WrongParentError from None
            raise

    def _name_taken(
        self, category_id: str, name: str | None, change: CategoryChange
    ) -> CategoryNameTakenError:
        """Return whether the category with this name is archived."""
        old = self._find(category_id)  # None for a new one, which has both values
        parent_id = change.get("parent_id", old and old.parent_id)
        key = simple_text(name or (old.name if old else ""))
        others = [one for one in self.all() if one.parent_id == parent_id]
        is_active = any(one.is_active for one in others if simple_text(one.name) == key)
        return CategoryNameTakenError() if is_active else CategoryNameTakenByArchivedError()


def _category(row: sa.Row[tuple[object, ...]]) -> Category:
    values = dict(row._mapping)
    del values["user_id"], values["name_key"]
    return Category(**values | {"kind": CategoryKind(row.kind), "is_active": bool(row.is_active)})
