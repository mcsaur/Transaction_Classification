"""The rules of one user in the settings file."""

import uuid
from dataclasses import replace

import sqlalchemy as sa

from transaction_classification.adapters.tables import accounts, categories, payees, rules
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    UnknownCategoryError,
)
from transaction_classification.application.rules import (
    NewRule,
    RuleChange,
    RuleNameTakenError,
    RuleNotFoundError,
    SavedRule,
    conditions_as_json,
    conditions_from_json,
)
from transaction_classification.application.session import AccountCannotBeUsedError
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.review import PossibleCategory
from transaction_classification.core.rules import (
    RuleMode,
    RulePriority,
    RuleProblem,
    ValueField,
    WrongRuleError,
)


class RuleTable:
    """Reads and writes inside a transaction of the caller. Every statement names the user."""

    def __init__(self, connection: sa.Connection, user_id: str) -> None:
        self._connection = connection
        self._user_id = user_id

    def all(self) -> list[SavedRule]:
        """Return all rules in the order in which they win, those of the same rank by name."""
        query = sa.select(rules).where(rules.c.user_id == self._user_id).order_by(rules.c.name_key)
        order = list(RulePriority)
        return sorted(
            (_rule(row) for row in self._connection.execute(query)),
            key=lambda one: (one.account_id is None, order.index(one.priority)),
        )

    def add(self, new: NewRule) -> SavedRule:
        """Save a new rule."""
        self._check(new)
        rule_id = str(uuid.uuid4())
        self._check_name(new.name, rule_id)
        self._connection.execute(
            sa.insert(rules).values(user_id=self._user_id, id=rule_id, revision=1, **_values(new))
        )
        return self._find(rule_id)

    def change(self, rule_id: str, revision: int, change: RuleChange) -> SavedRule:
        """Save what is in the change. The rule as a whole is checked again."""
        old = self._find(rule_id)
        if old.revision != revision:
            raise OldRevisionError
        new = replace(old, **change)
        self._check(new, old)
        self._check_name(new.name, rule_id)
        self._connection.execute(
            sa.update(rules)
            .where(self._this(rule_id))
            .values(revision=revision + 1, **_values(new))
        )
        return self._find(rule_id)

    def delete(self, rule_id: str, revision: int) -> None:
        """Remove a rule."""
        if self._find(rule_id).revision != revision:
            raise OldRevisionError
        self._connection.execute(sa.delete(rules).where(self._this(rule_id)))

    def merge(self, category_id: str, into_id: str) -> int:
        """Give those with a category another one of its kind. Return how many there were."""
        query = (
            sa.update(rules)
            .where(rules.c.user_id == self._user_id, rules.c.category_id == category_id)
            .values(category_id=into_id, revision=rules.c.revision + 1)
        )
        return self._connection.execute(query).rowcount

    def names_with_payee(self, payee_id: str) -> list[str]:
        """Return the names of the rules that have a condition about a payee."""
        return [one.name for one in self.all() if payee_id in one.ids_of(ValueField.PAYEE)]

    def _find(self, rule_id: str) -> SavedRule:
        row = self._connection.execute(sa.select(rules).where(self._this(rule_id))).first()
        if row is None:
            raise RuleNotFoundError
        return _rule(row)

    def _check(self, new: NewRule, old: SavedRule | None = None) -> None:
        """Check what a rule names. What it has already can stay, also if it is archived by now."""
        if new.account_id is not None and not (old and old.account_id == new.account_id):
            usable = sa.and_(accounts.c.is_active == 1, accounts.c.is_imported == 1)
            if not self._are_there(accounts, {new.account_id}, usable):
                raise AccountCannotBeUsedError
        query = sa.select(categories).where(
            categories.c.user_id == self._user_id, categories.c.id == new.category_id
        )
        category = self._connection.execute(query).first()
        if category is None:
            raise UnknownCategoryError
        if not category.is_active and not (old and old.category_id == new.category_id):
            raise ArchivedCategoryError
        new.checked(
            PossibleCategory(category.id, CategoryKind(category.kind), bool(category.is_active))
        )
        # A payee or account that is switched off can be here: nothing new starts with it.
        for table, field in ((payees, ValueField.PAYEE), (accounts, ValueField.ACCOUNT)):
            if not self._are_there(table, new.ids_of(field)):
                raise WrongRuleError(RuleProblem.UNKNOWN_VALUE)

    def _are_there(
        self, table: sa.Table, ids: set[str], also: sa.ColumnElement[bool] | None = None
    ) -> bool:
        query = sa.select(table.c.id).where(table.c.user_id == self._user_id)
        if also is not None:
            query = query.where(also)
        return ids <= set(self._connection.scalars(query))

    def _check_name(self, name: str, rule_id: str) -> None:
        query = sa.select(rules.c.id).where(
            rules.c.user_id == self._user_id,
            rules.c.name_key == simple_text(name),
            rules.c.id != rule_id,
        )
        if self._connection.execute(query).first():
            raise RuleNameTakenError

    def _this(self, rule_id: str) -> sa.ColumnElement[bool]:
        return sa.and_(rules.c.user_id == self._user_id, rules.c.id == rule_id)


def _values(rule: NewRule) -> dict[str, object]:
    return {
        "name": rule.name,
        "name_key": simple_text(rule.name),
        "account_id": rule.account_id,
        "conditions": conditions_as_json(rule.conditions),
        "category_id": rule.category_id,
        "priority": rule.priority.value,
        "mode": rule.mode.value,
        "is_active": int(rule.is_active),
    }


def _rule(row: sa.Row[tuple[object, ...]]) -> SavedRule:
    return SavedRule(
        id=row.id,
        name=row.name,
        account_id=row.account_id,
        conditions=conditions_from_json(row.conditions),
        category_id=row.category_id,
        priority=RulePriority(row.priority),
        mode=RuleMode(row.mode),
        is_active=bool(row.is_active),
        revision=row.revision,
    )
