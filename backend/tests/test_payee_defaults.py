"""The "always" choices in the settings: DB-04, TAX-07, part of CE-23. All names are invented."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters import payee_default_table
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
from transaction_classification.application.decisions import CategoryDoesNotSuitError
from transaction_classification.application.payee_defaults import (
    NewPayeeDefault,
    PayeeDefaultChange,
    PayeeDefaultNotFoundError,
)
from transaction_classification.application.payees import (
    NewPayee,
    Payee,
    PayeeKind,
    PayeeNotFoundError,
)
from transaction_classification.application.session import AccountCannotBeUsedError
from transaction_classification.application.settings import (
    Account,
    NewAccount,
    OldRevisionError,
)
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.types import Direction, TransactionType

OUT, IN = Direction.MONEY_OUT, Direction.MONEY_IN
SPENDING, REFUND = TransactionType.EXPENSE, TransactionType.REFUND
DEFAULTS = "/api/v1/payee-defaults"
NOTHING = {"rows_back_to_review": 0, "became_ready": 0, "back_because": []}


@pytest.fixture(autouse=True)
def today(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The day of the test. A test can change it."""
    day = ["2026-12-15"]
    monkeypatch.setattr(payee_default_table, "_today", lambda: day[0])
    return day


@pytest.fixture
def opened(tmp_path: Path) -> SettingsFile:
    """A new settings file."""
    return open_settings(tmp_path)


@pytest.fixture
def settings(opened: SettingsFile) -> UserSettings:
    """The settings of the local user."""
    return opened.for_user(opened.local_user_id)


@pytest.fixture
def food(settings: UserSettings) -> Category:
    """A category for spending."""
    return settings.add_category(NewCategory("Food", kind=CategoryKind.EXPENSE))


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


def always(payee: Payee, category: Category, direction: Direction = OUT) -> NewPayeeDefault:
    row_type = SPENDING if direction is OUT else REFUND
    return NewPayeeDefault(payee.id, direction, None, row_type, category.id, row_type)


def payee_revision(settings: UserSettings, payee: Payee) -> int:
    return next(one.revision for one in settings.payees() if one.id == payee.id)


# --- Saving


def test_choices_survive_a_restart(
    tmp_path: Path,
    settings: UserSettings,
    store: Payee,
    food: Category,
    fun: Category,
    account: Account,
) -> None:
    """One for each direction, and one for a certain account besides the general one."""
    transfer = TransactionType.TRANSFER_CANDIDATE
    refund = settings.save_payee_default(1, always(store, food, IN))
    one = replace(always(store, fun), account_id=account.id, layout_type=transfer)
    only_one = settings.save_payee_default(2, one)
    general = settings.save_payee_default(3, always(store, food))

    again = open_settings(tmp_path)
    saved = again.for_user(again.local_user_id).payee_defaults()

    assert [one.id for one in saved] == [general.id, only_one.id, refund.id]
    assert saved == settings.payee_defaults()
    assert (saved[1].layout_type, saved[1].account_id) == (transfer, account.id)
    assert {(one.is_active, one.created_on.isoformat()) for one in saved} == {(True, "2026-12-15")}
    assert {one.payee_revision for one in saved} == {4}
    assert payee_revision(settings, store) == 4


def test_a_new_choice_replaces_only_the_one_for_the_same_place(
    settings: UserSettings,
    store: Payee,
    food: Category,
    fun: Category,
    account: Account,
    today: list[str],
) -> None:
    other = settings.add_payee(NewPayee("Other", PayeeKind.MERCHANT))
    settings.save_payee_default(1, always(other, food))
    only_one = replace(always(store, food), account_id=account.id)
    for number, new in enumerate((always(store, food), always(store, food, IN), only_one), 1):
        settings.save_payee_default(number, new)

    today[0] = "2026-12-16"
    settings.save_payee_default(4, always(store, fun))
    settings.save_payee_default(5, replace(only_one, category_id=fun.id))

    assert [
        (one.payee_id, one.direction, one.account_id, one.category_id, one.created_on.day)
        for one in settings.payee_defaults()
    ] == [
        (store.id, OUT, None, fun.id, 16),
        (store.id, OUT, account.id, fun.id, 16),
        (store.id, IN, None, food.id, 15),
        (other.id, OUT, None, food.id, 15),
    ]


def test_a_choice_of_another_tab_is_not_replaced_unseen(
    settings: UserSettings, store: Payee, food: Category, fun: Category
) -> None:
    saved = settings.save_payee_default(1, always(store, food))

    with pytest.raises(OldRevisionError):
        settings.save_payee_default(1, always(store, fun))
    with pytest.raises(OldRevisionError):
        settings.change_payee_default(saved.id, 1, {"is_active": False})
    with pytest.raises(OldRevisionError):
        settings.delete_payee_default(saved.id, 1)
    assert settings.payee_defaults() == [saved]


def test_a_wrong_choice_saves_nothing(
    settings: UserSettings, store: Payee, food: Category, fun: Category, account: Account
) -> None:
    before = settings.save_payee_default(1, always(store, food))
    pay = settings.add_category(NewCategory("Pay", kind=CategoryKind.INCOME))
    settings.change_category(fun.id, 1, {"is_active": False})
    not_imported = settings.add_account(NewAccount("two", "Two", "", "CAD", is_imported=False))
    settings.change_account(account.id, 1, {"is_active": False})
    good = always(store, food)

    for wrong, error in (
        (replace(good, payee_id="nobody"), PayeeNotFoundError),
        (replace(good, category_id="nothing"), UnknownCategoryError),
        (replace(good, category_id=fun.id), ArchivedCategoryError),
        (replace(good, category_id=pay.id), CategoryDoesNotSuitError),
        # Income never leaves an account, and an unknown type says nothing.
        (
            replace(good, category_id=pay.id, type=TransactionType.INCOME),
            CategoryDoesNotSuitError,
        ),
        (replace(good, type=TransactionType.UNKNOWN), CategoryDoesNotSuitError),
        (replace(good, account_id="nowhere"), AccountCannotBeUsedError),
        (replace(good, account_id=not_imported.id), AccountCannotBeUsedError),
        (replace(good, account_id=account.id), AccountCannotBeUsedError),
    ):
        with pytest.raises(error):
            settings.save_payee_default(2, wrong)
    assert settings.payee_defaults() == [before]
    assert payee_revision(settings, store) == 2


# --- Changing and deleting


def test_a_changed_choice_is_one_of_today(
    settings: UserSettings, store: Payee, food: Category, fun: Category, today: list[str]
) -> None:
    """CE-23: switching it off works. That alone does not change when the user chose it."""
    saved = settings.save_payee_default(1, always(store, food))
    today[0] = "2026-12-16"

    off = settings.change_payee_default(saved.id, 2, {"is_active": False})
    assert off == replace(saved, is_active=False, payee_revision=3)
    same: PayeeDefaultChange = {"category_id": food.id, "is_active": True}
    assert settings.change_payee_default(saved.id, 3, same) == replace(saved, payee_revision=4)
    fee: PayeeDefaultChange = {"category_id": fun.id, "type": TransactionType.FEE}
    changed = settings.change_payee_default(saved.id, 4, fee)

    assert (changed.type, changed.category_id) == (TransactionType.FEE, fun.id)
    assert (changed.created_on.day, changed.layout_type) == (16, SPENDING)
    assert settings.payee_defaults() == [changed]


def test_a_choice_can_keep_an_archived_category_but_not_get_one(
    settings: UserSettings, store: Payee, food: Category, fun: Category
) -> None:
    saved = settings.save_payee_default(1, always(store, food))
    for one in (food, fun):
        settings.change_category(one.id, 1, {"is_active": False})

    kept = settings.change_payee_default(saved.id, 2, {"type": TransactionType.FEE})
    with pytest.raises(ArchivedCategoryError):
        settings.change_payee_default(saved.id, 3, {"category_id": fun.id})
    with pytest.raises(CategoryDoesNotSuitError):
        settings.change_payee_default(saved.id, 3, {"type": TransactionType.TRANSFER_CANDIDATE})
    assert settings.payee_defaults() == [kept]


def test_a_deleted_choice_is_gone(settings: UserSettings, store: Payee, food: Category) -> None:
    saved = settings.save_payee_default(1, always(store, food))
    kept = settings.save_payee_default(2, always(store, food, IN))

    settings.delete_payee_default(saved.id, 3)

    assert settings.payee_defaults() == [replace(kept, payee_revision=4)]
    with pytest.raises(PayeeDefaultNotFoundError):
        settings.delete_payee_default(saved.id, 4)
    with pytest.raises(PayeeDefaultNotFoundError):
        settings.change_payee_default(saved.id, 4, {})


def test_deleting_a_payee_deletes_its_choices(
    settings: UserSettings, store: Payee, food: Category
) -> None:
    other = settings.add_payee(NewPayee("Other", PayeeKind.MERCHANT))
    settings.save_payee_default(1, always(store, food))
    kept = settings.save_payee_default(1, always(other, food))

    settings.delete_payee(store.id, 2)

    assert settings.payee_defaults() == [kept]


def test_each_change_concerns_open_rows(
    settings: UserSettings, store: Payee, food: Category
) -> None:
    """Otherwise the review would keep showing the old result."""
    before = settings.row_changes()
    saved = settings.save_payee_default(1, always(store, food))
    settings.change_payee_default(saved.id, 2, {"is_active": False})
    settings.delete_payee_default(saved.id, 3)
    assert settings.row_changes() == before + 3


# --- DB-04 and TAX-07: the category of a choice


def test_a_category_with_a_choice_cannot_be_deleted(
    settings: UserSettings, store: Payee, food: Category
) -> None:
    """Also not if the choice is switched off."""
    saved = settings.save_payee_default(1, always(store, food))
    settings.change_payee_default(saved.id, 2, {"is_active": False})

    with pytest.raises(CategoryInUseError):
        settings.delete_category(food.id, 1)


def test_a_merge_moves_the_choices(
    settings: UserSettings, food: Category, fun: Category, today: list[str]
) -> None:
    """Each payee counts one change, also if it had the category in two ways."""
    both, choice_only = (
        settings.add_payee(NewPayee(name, PayeeKind.MERCHANT, category_ids=ids))
        for name, ids in (("Both", (food.id,)), ("Choice only", ()))
    )
    none = settings.add_payee(NewPayee("None", PayeeKind.MERCHANT, category_ids=(fun.id,)))
    settings.save_payee_default(1, always(both, food))
    settings.save_payee_default(2, always(both, food, IN))
    settings.save_payee_default(1, always(choice_only, food))
    today[0] = "2026-12-16"

    assert settings.merge_category(food.id, 1, fun.id) == Merged(1, 0, 3, 0)

    assert {one.category_id for one in settings.payee_defaults()} == {fun.id}
    assert {one.created_on.day for one in settings.payee_defaults()} == {15}
    revisions = [payee_revision(settings, one) for one in (both, choice_only, none)]
    assert revisions == [4, 3, 1]


def test_a_refused_merge_leaves_the_choices(
    settings: UserSettings, store: Payee, food: Category, fun: Category
) -> None:
    settings.add_category(NewCategory("Snacks", parent_id=food.id))
    saved = settings.save_payee_default(1, always(store, food))

    with pytest.raises(CannotMergeError):  # there is another category below it
        settings.merge_category(food.id, 1, fun.id)
    assert settings.payee_defaults() == [saved]


# --- The file


def test_choices_belong_to_one_user(
    opened: SettingsFile,
    settings: UserSettings,
    database: sqlite3.Connection,
    store: Payee,
    food: Category,
) -> None:
    saved = settings.save_payee_default(1, always(store, food))
    database.execute("INSERT INTO users (id) VALUES ('second')")
    second = opened.for_user("second")

    assert second.payee_defaults() == []
    with pytest.raises(PayeeNotFoundError):
        second.save_payee_default(2, always(store, food))
    with pytest.raises(PayeeDefaultNotFoundError):
        second.change_payee_default(saved.id, 2, {"is_active": False})
    with pytest.raises(PayeeDefaultNotFoundError):
        second.delete_payee_default(saved.id, 2)
    theirs = second.add_payee(NewPayee("Theirs", PayeeKind.MERCHANT))
    with pytest.raises(UnknownCategoryError):
        second.save_payee_default(1, always(theirs, food))
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        database.execute("UPDATE payee_defaults SET user_id = 'second'")
    assert settings.payee_defaults() == [saved]


def test_the_same_ids_of_another_user_are_not_touched(
    opened: SettingsFile,
    settings: UserSettings,
    database: sqlite3.Connection,
    store: Payee,
    food: Category,
    fun: Category,
) -> None:
    """For example after both used the same exported settings."""
    saved = settings.save_payee_default(1, always(store, food))
    database.execute("INSERT INTO users (id) VALUES ('second')")
    for table in ("payees", "categories", "payee_defaults"):
        columns = [row[1] for row in database.execute(f"PRAGMA table_info({table})")]
        others = ", ".join(one for one in columns if one != "user_id")
        copy = "INSERT INTO {0} (user_id, {1}) SELECT 'second', {1} FROM {0}"
        database.execute(copy.format(table, others))
    second = opened.for_user("second")

    second.change_payee_default(saved.id, 2, {"is_active": False})
    second.merge_category(food.id, 1, fun.id)
    assert settings.payee_defaults() == [saved]
    second.delete_payee_default(saved.id, 4)
    assert second.payee_defaults() == []
    assert settings.payee_defaults() == [saved]


@pytest.mark.parametrize("is_for_one", [True, False])
def test_the_database_refuses_two_choices_for_one_place(
    settings: UserSettings,
    database: sqlite3.Connection,
    store: Payee,
    food: Category,
    account: Account,
    is_for_one: bool,
) -> None:
    account_id = account.id if is_for_one else None
    settings.save_payee_default(1, replace(always(store, food), account_id=account_id))

    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        database.execute(
            "INSERT INTO payee_defaults SELECT user_id, 'another', payee_id, direction,"
            " account_id, transaction_type, category_id, layout_type, 0, created_on"
            " FROM payee_defaults"
        )


@pytest.mark.parametrize(
    "change",
    [
        "payee_defaults SET direction = 'both'",
        "payee_defaults SET transaction_type = 'unknown'",
        "payee_defaults SET layout_type = 'other'",
        "payee_defaults SET is_active = 2",
        "payee_defaults SET created_on = 'today'",
        "payee_defaults SET account_id = 'nowhere'",
        "payee_defaults SET category_id = 'nothing'",
        "payee_defaults SET payee_id = 'nobody'",
    ],
)
def test_the_database_refuses_wrong_values(
    settings: UserSettings,
    database: sqlite3.Connection,
    store: Payee,
    food: Category,
    change: str,
) -> None:
    settings.save_payee_default(1, always(store, food))
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(f"UPDATE {change}")


# --- For the page


def test_the_page_saves_changes_and_deletes_a_choice(page: TestClient) -> None:
    payee = page.post("/api/v1/payees", json={"name": "Store", "kind": "merchant"}).json()
    food, fun = (
        page.post("/api/v1/categories", json={"name": name, "kind": "expense"}).json()["id"]
        for name in ("Food", "Fun")
    )
    new = {
        "payee_id": payee["id"],
        "direction": "money_out",
        "account_id": None,
        "type": "expense",
        "category_id": food,
        "layout_type": "transfer_candidate",
    }

    def match(number: int) -> dict[str, str]:
        return {"If-Match": f'"{number}"'}

    saved = page.post(DEFAULTS, json=new, headers=match(1))
    choice = saved.json()
    path = f"{DEFAULTS}/{choice['id']}"

    assert (saved.status_code, saved.headers["ETag"]) == (201, '"2"')
    more = {"is_active": True, "created_on": "2026-12-15", "payee_revision": 2}
    types = {
        "expense": ["expense", "fee", "refund"],
        "income": [],  # money went out
        "transfer": ["transfer_candidate"],
        "neutral": ["expense", "transfer_candidate"],
    }
    assert choice == {**new, "id": choice["id"], **more, "suitable_types": types}
    assert page.get(DEFAULTS).json() == [choice]

    without_account = {name: value for name, value in new.items() if name != "account_id"}
    for body, headers, expected in (
        (without_account, match(2), (422, "INVALID_INPUT")),
        ({**new, "type": "gift"}, match(2), (422, "INVALID_INPUT")),
        ({**new, "more": 1}, match(2), (422, "INVALID_INPUT")),
        (new, {}, (428, "MISSING_REVISION")),
        (new, match(1), (412, "OLD_REVISION")),
        ({**new, "type": "income"}, match(2), (409, "CATEGORY_DOES_NOT_SUIT")),
        ({**new, "account_id": "nowhere"}, match(2), (409, "ACCOUNT_CANNOT_BE_USED")),
    ):
        answer = page.post(DEFAULTS, json=body, headers=headers)
        assert (answer.status_code, answer.json()["code"]) == expected

    changed = page.patch(path, json={"category_id": fun, "is_active": False}, headers=match(2))
    assert changed.json() == {
        **choice,
        "category_id": fun,
        "is_active": False,
        "payee_revision": 3,
        **NOTHING,
    }
    for wrong in ({"is_active": 1}, {"direction": "money_in"}, {"account_id": None}):
        assert page.patch(path, json=wrong, headers=match(3)).status_code == 422
    merged = page.post(f"/api/v1/categories/{fun}/merge", json={"into_id": food}, headers=match(1))
    assert merged.json() == {"payees": 0, "bank_categories": 0, "payee_defaults": 1, "rules": 0}

    deleted = page.delete(path, headers=match(4))
    assert (deleted.status_code, deleted.json()) == (200, NOTHING)
    assert page.get(DEFAULTS).json() == []
    again = page.delete(path, headers=match(5))
    assert (again.status_code, again.json()["code"]) == (404, "NOT_FOUND")
