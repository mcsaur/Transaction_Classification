"""The rules in the settings and through the API: DB-03, DB-04, TAX-07. All names are invented."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    SettingsFile,
    UserSettings,
    open_settings,
)
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    CannotMergeError,
    Category,
    CategoryInUseError,
    Merged,
    NewCategory,
    UnknownCategoryError,
)
from transaction_classification.application.payees import NewPayee, Payee, PayeeKind
from transaction_classification.application.rules import (
    NewRule,
    PayeeUsedByRuleError,
    RuleNameTakenError,
    RuleNotFoundError,
)
from transaction_classification.application.session import AccountCannotBeUsedError
from transaction_classification.application.settings import (
    Account,
    NewAccount,
    OldRevisionError,
)
from transaction_classification.core.categories import CategoryKind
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
    RuleProblem,
    TextField,
    TextIs,
    ValueField,
    WrongRuleError,
)

PATH = "/api/v1/rules"
GAS = OneOf(ValueField.MERCHANT_TYPE, ("gas_station",))
SMALL = AmountIs(AmountField.EXPENSE_AMOUNT, AmountTest.LESS_THAN, "CAD", Decimal("15.00"))
WRITTEN_GAS: dict[str, object] = {"field": "merchant_type", "values": ["gas_station"]}


@pytest.fixture
def opened(tmp_path: Path) -> SettingsFile:
    """A new settings file."""
    return open_settings(tmp_path)


@pytest.fixture
def settings(opened: SettingsFile) -> UserSettings:
    """The settings of the local user."""
    return opened.for_user(opened.local_user_id)


@pytest.fixture
def snacks(settings: UserSettings) -> Category:
    """A category for spending."""
    return settings.add_category(NewCategory("Snacks", kind=CategoryKind.EXPENSE))


@pytest.fixture
def fun(settings: UserSettings) -> Category:
    """Another one."""
    return settings.add_category(NewCategory("Fun", kind=CategoryKind.EXPENSE))


@pytest.fixture
def store(settings: UserSettings) -> Payee:
    """A payee."""
    return settings.add_payee(NewPayee("Example Store", PayeeKind.MERCHANT))


@pytest.fixture
def account(settings: UserSettings) -> Account:
    """An account with bank files."""
    return settings.add_account(NewAccount("one", "One", "Example Bank", "CAD"))


@pytest.fixture
def database(tmp_path: Path, opened: SettingsFile) -> Iterator[sqlite3.Connection]:
    """The file itself."""
    assert opened
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def a_rule(category: Category, name: str = "Small at a gas station") -> NewRule:
    """Return a general rule that only suggests."""
    return NewRule(name, None, (GAS, SMALL), category.id)


def about(payee: Payee) -> OneOf:
    """Return a condition about a payee."""
    return OneOf(ValueField.PAYEE, (payee.id,))


# --- Saving


def test_every_kind_of_condition_survives_a_restart(
    tmp_path: Path, settings: UserSettings, snacks: Category, store: Payee, account: Account
) -> None:
    conditions = (
        about(store),
        GAS,
        OneOf(ValueField.ACCOUNT, (account.id,)),
        OneOf(ValueField.TRANSACTION_TYPE, ("expense", "refund")),
        OneOf(ValueField.CURRENCY, ("CAD", "USD")),
        TextIs(TextField.CLEANED_TEXT, TextMatch.PREFIX, ("Éxample  Gas",)),
        TextIs(TextField.ORIGINAL_TEXT, TextMatch.CONTAINS, ('"quoted" #12',)),
        SMALL,
        AmountIs(
            AmountField.AMOUNT, AmountTest.BETWEEN, "CAD", Decimal("-50.00"), Decimal("-0.10")
        ),
        DateIs(DateTest.AFTER, date(2026, 12, 1)),
        DateIs(DateTest.BETWEEN, date(2026, 1, 1), date(2026, 12, 31)),
    )
    new = NewRule(
        "Every kind",
        account.id,
        conditions,
        snacks.id,
        RulePriority.HIGH,
        RuleMode.AUTOMATIC,
        is_active=False,
    )

    saved = settings.add_rule(new)

    again = open_settings(tmp_path)
    [read] = again.for_user(again.local_user_id).rules()
    assert read == saved
    assert replace(saved, id="", revision=0) == replace(read, id="", revision=0)
    assert (read.conditions, read.account_id, read.category_id) == (
        conditions,
        account.id,
        snacks.id,
    )
    assert (read.priority, read.mode, read.is_active) == (
        RulePriority.HIGH,
        RuleMode.AUTOMATIC,
        False,
    )
    assert read.revision == 1


def test_an_amount_is_saved_as_decimal_text(
    settings: UserSettings, snacks: Category, database: sqlite3.Connection
) -> None:
    settings.add_rule(a_rule(snacks))

    assert database.execute("SELECT conditions ->> '$[1].value' FROM rules").fetchone() == (
        "15.00",
    )
    assert database.execute("SELECT conditions ->> '$[1].upper' FROM rules").fetchone() == (None,)


def test_the_list_has_the_order_in_which_rules_win(
    settings: UserSettings, snacks: Category, account: Account
) -> None:
    low, normal, high = RulePriority.LOW, RulePriority.NORMAL, RulePriority.HIGH
    for name, account_id, priority in (
        ("general b", None, normal),
        ("General A", None, normal),
        ("general high", None, high),
        ("account low", account.id, low),
        ("account normal", account.id, normal),
    ):
        new = replace(a_rule(snacks, name), account_id=account_id, priority=priority)
        settings.add_rule(new)

    assert [one.name for one in settings.rules()] == [
        "account normal",
        "account low",
        "general high",
        "General A",
        "general b",
    ]


def test_a_change_keeps_the_rest(settings: UserSettings, snacks: Category, fun: Category) -> None:
    saved = settings.add_rule(a_rule(snacks))

    changed = settings.change_rule(saved.id, 1, {"category_id": fun.id, "is_active": False})

    assert changed == replace(saved, category_id=fun.id, is_active=False, revision=2)
    assert settings.rules() == [changed]


def test_only_the_newest_state_can_be_changed_or_deleted(
    settings: UserSettings, snacks: Category
) -> None:
    saved = settings.add_rule(a_rule(snacks))
    settings.change_rule(saved.id, 1, {"mode": RuleMode.AUTOMATIC})

    with pytest.raises(OldRevisionError):
        settings.change_rule(saved.id, 1, {"mode": RuleMode.SUGGEST})
    with pytest.raises(OldRevisionError):
        settings.delete_rule(saved.id, 1)
    assert settings.rules()[0].mode is RuleMode.AUTOMATIC

    settings.delete_rule(saved.id, 2)
    assert settings.rules() == []
    with pytest.raises(RuleNotFoundError):
        settings.change_rule(saved.id, 2, {})
    with pytest.raises(RuleNotFoundError):
        settings.delete_rule(saved.id, 2)


def test_a_name_is_there_once(settings: UserSettings, snacks: Category) -> None:
    first = settings.add_rule(a_rule(snacks, "Éxample Rule"))
    other = settings.add_rule(a_rule(snacks, "Other"))

    with pytest.raises(RuleNameTakenError):
        settings.add_rule(a_rule(snacks, "éxample  RULE"))
    with pytest.raises(RuleNameTakenError):
        settings.change_rule(other.id, 1, {"name": "ÉXAMPLE RULE"})

    # Its own name in other capitals is not taken.
    assert settings.change_rule(first.id, 1, {"name": "éxample rule"}).name == "éxample rule"


# --- What a rule names


def test_a_rule_names_only_what_is_there(settings: UserSettings, snacks: Category) -> None:
    good = a_rule(snacks)
    for wrong, error in (
        (replace(good, category_id="nowhere"), UnknownCategoryError),
        (replace(good, account_id="nowhere"), AccountCannotBeUsedError),
        (replace(good, conditions=(OneOf(ValueField.PAYEE, ("nobody",)),)), WrongRuleError),
        (replace(good, conditions=(OneOf(ValueField.ACCOUNT, ("nowhere",)),)), WrongRuleError),
        (replace(good, conditions=()), WrongRuleError),
    ):
        with pytest.raises(error):
            settings.add_rule(wrong)
    assert settings.rules() == []


def test_the_category_suits_the_types_of_the_rule(settings: UserSettings, snacks: Category) -> None:
    income = OneOf(ValueField.TRANSACTION_TYPE, ("income",))

    with pytest.raises(WrongRuleError) as caught:
        settings.add_rule(replace(a_rule(snacks), conditions=(income,)))
    assert caught.value.problem is RuleProblem.UNSUITABLE_CATEGORY

    saved = settings.add_rule(a_rule(snacks))
    with pytest.raises(WrongRuleError):  # the category that it has already
        settings.change_rule(saved.id, 1, {"conditions": (income,)})


def test_what_is_out_of_use_can_stay_but_not_be_chosen(
    settings: UserSettings, snacks: Category, fun: Category, account: Account, store: Payee
) -> None:
    saved = settings.add_rule(
        replace(a_rule(snacks), account_id=account.id, conditions=(about(store),))
    )
    other = settings.add_rule(a_rule(fun, "Other"))
    settings.change_category(snacks.id, 1, {"is_active": False})
    settings.change_account(account.id, 1, {"is_active": False})
    settings.change_payee(store.id, 1, {"is_active": False})

    assert settings.change_rule(saved.id, 1, {"name": "New name"}).category_id == snacks.id
    with pytest.raises(ArchivedCategoryError):
        settings.change_rule(other.id, 1, {"category_id": snacks.id})
    with pytest.raises(AccountCannotBeUsedError):
        settings.change_rule(other.id, 1, {"account_id": account.id})


def test_an_account_without_bank_files_has_no_rules(
    settings: UserSettings, snacks: Category
) -> None:
    cash = settings.add_account(NewAccount("cash", "Cash", "", "CAD", is_imported=False))

    with pytest.raises(AccountCannotBeUsedError):
        settings.add_rule(replace(a_rule(snacks), account_id=cash.id))


# --- Deleting and merging


def test_a_payee_of_a_rule_is_not_deleted(
    settings: UserSettings, snacks: Category, store: Payee
) -> None:
    """The message names the rules. Switching the payee off still works."""
    other = settings.add_payee(NewPayee("Other", PayeeKind.MERCHANT))
    both = OneOf(ValueField.PAYEE, (other.id, store.id))
    settings.add_rule(replace(a_rule(snacks, "Second"), conditions=(both,), is_active=False))
    first = settings.add_rule(replace(a_rule(snacks, "First"), conditions=(GAS, about(store))))
    settings.add_rule(a_rule(snacks, "Without a payee"))

    with pytest.raises(PayeeUsedByRuleError) as caught:
        settings.delete_payee(store.id, 1)

    assert caught.value.names == ("First", "Second")
    assert str(caught.value) == ""  # it can be logged
    assert store in settings.payees()  # also its revision is the same
    assert settings.change_payee(store.id, 1, {"is_active": False}).is_active is False

    settings.delete_rule(first.id, 1)
    settings.change_rule(settings.rules()[0].id, 1, {"conditions": (about(other),)})
    settings.delete_payee(store.id, 2)
    assert [one.name for one in settings.payees()] == ["Other"]


def test_a_text_like_the_id_of_a_payee_is_no_condition_about_it(
    settings: UserSettings, snacks: Category, store: Payee
) -> None:
    text = TextIs(TextField.CLEANED_TEXT, TextMatch.EXACT, (store.id,))
    settings.add_rule(replace(a_rule(snacks), conditions=(text,)))

    settings.delete_payee(store.id, 1)
    assert settings.payees() == []


def test_a_category_of_a_rule_is_not_deleted(settings: UserSettings, snacks: Category) -> None:
    settings.add_rule(a_rule(snacks))

    with pytest.raises(CategoryInUseError):
        settings.delete_category(snacks.id, 1)


def test_a_merge_moves_the_rules(settings: UserSettings, snacks: Category, fun: Category) -> None:
    first = settings.add_rule(a_rule(snacks, "First"))
    second = settings.add_rule(replace(a_rule(snacks, "Second"), is_active=False))
    other = settings.add_rule(a_rule(fun, "Third"))

    assert settings.merge_category(snacks.id, 1, fun.id) == Merged(0, 0, 0, 2)

    assert settings.rules() == [
        replace(first, category_id=fun.id, revision=2),
        replace(second, category_id=fun.id, revision=2),
        other,
    ]


def test_a_refused_merge_leaves_the_rules(
    settings: UserSettings, snacks: Category, fun: Category
) -> None:
    settings.add_category(NewCategory("Below", parent_id=snacks.id))
    saved = settings.add_rule(a_rule(snacks))

    with pytest.raises(CannotMergeError):
        settings.merge_category(snacks.id, 1, fun.id)
    assert settings.rules() == [saved]


def test_open_rows_are_looked_at_again(settings: UserSettings, snacks: Category) -> None:
    changes = [settings.row_changes()]
    saved = settings.add_rule(a_rule(snacks))
    changes.append(settings.row_changes())
    settings.change_rule(saved.id, 1, {"is_active": False})
    changes.append(settings.row_changes())
    settings.delete_rule(saved.id, 2)
    changes.append(settings.row_changes())

    assert changes == sorted(set(changes))


# --- Users and the database


def test_every_user_has_own_rules(
    opened: SettingsFile,
    settings: UserSettings,
    snacks: Category,
    store: Payee,
    database: sqlite3.Connection,
) -> None:
    database.execute("INSERT INTO users (id) VALUES ('second-user')")
    second = opened.for_user("second-user")
    theirs = second.add_category(NewCategory("Theirs", kind=CategoryKind.EXPENSE))
    mine = settings.add_rule(a_rule(snacks))

    assert second.rules() == []
    second.add_rule(a_rule(theirs))  # the same name
    for wrong in (
        a_rule(snacks, "Wrong"),
        replace(a_rule(theirs, "Wrong"), conditions=(about(store),)),
    ):
        with pytest.raises((UnknownCategoryError, WrongRuleError)):
            second.add_rule(wrong)
    with pytest.raises(RuleNotFoundError):
        second.change_rule(mine.id, 1, {"is_active": False})
    with pytest.raises(RuleNotFoundError):
        second.delete_rule(mine.id, 1)
    assert settings.rules() == [mine]


@pytest.mark.parametrize(
    "change",
    [
        "category_id = 'nowhere'",
        "account_id = 'nowhere'",
        "name = ' Rule'",
        "name = ''",
        "name_key = ''",
        "name_key = 'other'",
        "conditions = 'not json'",
        "conditions = '{}'",
        "priority = 'highest'",
        "mode = 'sometimes'",
        "is_active = 2",
        "revision = 0",
        "user_id = 'nobody'",
    ],
)
def test_the_database_refuses_wrong_values(
    settings: UserSettings, snacks: Category, database: sqlite3.Connection, change: str
) -> None:
    saved = settings.add_rule(a_rule(snacks))
    settings.add_rule(a_rule(snacks, "Other"))

    with pytest.raises(sqlite3.IntegrityError):
        database.execute(f"UPDATE rules SET {change} WHERE id = ?", (saved.id,))  # noqa: S608


def test_descriptions_show_no_names_and_texts(settings: UserSettings, snacks: Category) -> None:
    text = TextIs(TextField.CLEANED_TEXT, TextMatch.EXACT, ("marker text",))
    saved = settings.add_rule(replace(a_rule(snacks, "Marker name"), conditions=(text, SMALL)))

    assert "marker" not in repr(saved).lower()
    assert "15.00" not in repr(saved)


# --- Through the API


def revision(number: int) -> dict[str, str]:
    return {"If-Match": f'"{number}"'}


@pytest.fixture
def category_id(page: TestClient) -> str:
    """A category for spending."""
    category_id: str = page.post(
        "/api/v1/categories", json={"name": "Snacks", "kind": "expense"}
    ).json()["id"]
    return category_id


def test_the_page_manages_a_rule(page: TestClient, category_id: str) -> None:
    conditions: list[dict[str, object]] = [
        WRITTEN_GAS,
        {"field": "cleaned_text", "op": "prefix", "values": ["Example  GAS"]},
        {"field": "expense_amount", "op": "lt", "currency": "CAD", "value": "15.00"},
        {"field": "date", "op": "between", "value": "2026-01-01", "upper": "2026-12-31"},
    ]
    new = {
        "name": " Small ",
        "account_id": None,
        "conditions": conditions,
        "category_id": category_id,
    }

    added = page.post(PATH, json=new)
    rule = added.json()

    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    assert rule == {
        "id": rule["id"],
        "name": "Small",
        "account_id": None,
        "conditions": [
            conditions[0],
            {**conditions[1], "values": ["example gas"]},
            {**conditions[2], "upper": None},
            conditions[3],
        ],
        "category_id": category_id,
        "priority": "normal",
        "mode": "suggest",
        "is_active": True,
        "revision": 1,
    }

    path = f"{PATH}/{rule['id']}"
    change = {"conditions": rule["conditions"][:1], "mode": "automatic", "priority": "high"}
    changed = page.patch(path, json=change, headers=revision(1))

    assert (changed.status_code, changed.headers["etag"]) == (200, '"2"')
    assert changed.json() == {**rule, **change, "revision": 2}
    assert page.get(PATH).json() == [changed.json()]
    assert page.delete(path, headers=revision(1)).json()["code"] == "OLD_REVISION"
    assert page.delete(path, headers=revision(2)).status_code == 204
    assert page.get(PATH).json() == []


@pytest.mark.parametrize(
    ("conditions", "field", "code"),
    [
        ([], "body.conditions", "no_conditions"),
        ([WRITTEN_GAS] * 21, "body.conditions", "too_many_conditions"),
        (
            [WRITTEN_GAS, {"field": "payee", "values": []}],
            "body.conditions.1",
            "no_values",
        ),
        ([{"field": "payee", "values": ["nobody"]}], "body.conditions", "unknown_value"),
        (
            [{"field": "merchant_type", "values": ["example"]}],
            "body.conditions.0",
            "unknown_value",
        ),
        (
            [{"field": "cleaned_text", "op": "contains", "values": ["x"]}],
            "body.conditions.0",
            "text_too_short",
        ),
        (
            [{"field": "transaction_type", "values": ["income"]}],
            "body.category_id",
            "unsuitable_category",
        ),
    ],
)
def test_a_wrong_rule_is_explained(
    page: TestClient,
    category_id: str,
    conditions: list[dict[str, object]],
    field: str,
    code: str,
) -> None:
    new = {
        "name": "Rule",
        "account_id": None,
        "conditions": conditions,
        "category_id": category_id,
    }
    answer = page.post(PATH, json=new)

    assert (answer.status_code, answer.json()["code"]) == (422, "WRONG_RULE")
    assert answer.json()["errors"] == [{"field": field, "code": code}]
    assert page.get(PATH).json() == []


@pytest.mark.parametrize(
    "condition",
    [
        {"field": "expense_amount", "op": "lt", "currency": "CAD", "value": 15.0},
        {"field": "expense_amount", "op": "lt", "currency": "CAD", "value": "1e3"},
        {"field": "expense_amount", "op": "lt", "currency": "CAD", "value": "NaN"},
        {"field": "expense_amount", "op": "lt", "value": "15.00"},
        {"field": "date", "op": "eq", "value": 1767225600},
        {"field": "date", "op": "eq", "value": "2026-02-30"},
        {"field": "cleaned_text", "op": "regex", "values": [".*"]},
        {"field": "note", "values": ["example"]},
        {"field": "payee", "values": ["example"], "not": True},
        {"field": "payee", "values": ["x" * 201]},
        "merchant_type is gas_station",
    ],
)
def test_nothing_but_the_known_conditions_is_accepted(
    page: TestClient, category_id: str, condition: object
) -> None:
    """SEC-08: a rule is data. Amounts are never floating-point numbers."""
    new = {
        "name": "Rule",
        "account_id": None,
        "conditions": [condition],
        "category_id": category_id,
    }
    answer = page.post(PATH, json=new)

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")


def test_the_account_must_not_be_forgotten(page: TestClient, category_id: str) -> None:
    new = {"name": "Rule", "conditions": [WRITTEN_GAS], "category_id": category_id}

    assert page.post(PATH, json=new).json()["code"] == "INVALID_INPUT"


def test_the_page_learns_which_rule_uses_a_payee(page: TestClient, category_id: str) -> None:
    payee = page.post("/api/v1/payees", json={"name": "Example Store", "kind": "merchant"}).json()
    new = {
        "name": "Example rule",
        "account_id": None,
        "conditions": [{"field": "payee", "values": [payee["id"]]}],
        "category_id": category_id,
    }
    assert page.post(PATH, json=new).status_code == 201
    taken = page.post(PATH, json=new)

    refused = page.delete(f"/api/v1/payees/{payee['id']}", headers=revision(1))

    assert (taken.status_code, taken.json()["code"]) == (409, "RULE_NAME_TAKEN")
    assert (refused.status_code, refused.json()["code"]) == (409, "PAYEE_USED_BY_RULE")
    assert refused.json()["rule_names"] == ["Example rule"]
    assert len(page.get("/api/v1/payees").json()) == 1


def test_a_change_without_a_revision_is_refused(page: TestClient, category_id: str) -> None:
    new = {
        "name": "Rule",
        "account_id": None,
        "conditions": [WRITTEN_GAS],
        "category_id": category_id,
    }
    path = f"{PATH}/{page.post(PATH, json=new).json()['id']}"

    assert page.patch(path, json={"is_active": False}).status_code == 428
    assert page.delete(path).status_code == 428
    assert page.delete(f"{PATH}/nowhere", headers=revision(1)).status_code == 404


def test_a_merge_says_how_many_rules_changed(page: TestClient, category_id: str) -> None:
    other = page.post("/api/v1/categories", json={"name": "Fun", "kind": "expense"}).json()
    new = {
        "name": "Rule",
        "account_id": None,
        "conditions": [WRITTEN_GAS],
        "category_id": category_id,
    }
    page.post(PATH, json=new)

    merged = page.post(
        f"/api/v1/categories/{category_id}/merge",
        json={"into_id": other["id"]},
        headers=revision(1),
    )

    assert merged.json() == {"payees": 0, "bank_categories": 0, "payee_defaults": 0, "rules": 1}
