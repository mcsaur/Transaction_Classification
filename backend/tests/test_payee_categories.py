"""The possible categories of a payee, and merging: DB-04 and TAX-07. All names are invented."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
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
    CategoryNotFoundError,
    Merged,
    NewCategory,
    UnknownCategoryError,
)
from transaction_classification.application.payees import NewPayee, Payee, PayeeKind
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.categories import CategoryKind

EXPENSE, INCOME = CategoryKind.EXPENSE, CategoryKind.INCOME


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
    """A main category."""
    return settings.add_category(NewCategory("Food", kind=EXPENSE))


@pytest.fixture
def snacks(settings: UserSettings, food: Category) -> Category:
    """A category below it."""
    return settings.add_category(NewCategory("Snacks", parent_id=food.id))


@pytest.fixture
def pets(settings: UserSettings) -> Category:
    """Another main category."""
    return settings.add_category(NewCategory("Pets", kind=EXPENSE))


@pytest.fixture
def database(tmp_path: Path, opened: SettingsFile) -> Iterator[sqlite3.Connection]:
    """The file itself."""
    assert opened
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def add(settings: UserSettings, name: str, *categories: Category) -> Payee:
    ids = tuple(one.id for one in categories)
    return settings.add_payee(NewPayee(name, PayeeKind.MERCHANT, category_ids=ids))


def everything(settings: UserSettings) -> tuple[list[Category], list[Payee]]:
    return settings.categories(), settings.payees()


# --- Possible categories


def test_possible_categories_survive_a_restart_in_the_usual_order(
    tmp_path: Path, settings: UserSettings, food: Category, snacks: Category, pets: Category
) -> None:
    store = add(settings, "Store", pets, snacks, food, pets)  # one of them twice
    none = add(settings, "None")

    assert store.category_ids == (food.id, snacks.id, pets.id)
    assert none.category_ids == ()
    again = open_settings(tmp_path)
    assert again.for_user(again.local_user_id).payees() == [none, store]


def test_a_change_replaces_them_and_counts_as_a_revision(
    settings: UserSettings, food: Category, snacks: Category, pets: Category
) -> None:
    store = add(settings, "Store", food, snacks)
    other = add(settings, "Other", food)

    changed = settings.change_payee(store.id, 1, {"category_ids": (snacks.id, pets.id)})
    renamed = settings.change_payee(store.id, 2, {"name": "Shop"})
    empty = settings.change_payee(store.id, 3, {"category_ids": ()})

    assert (changed.category_ids, changed.revision) == ((snacks.id, pets.id), 2)
    assert renamed.category_ids == changed.category_ids
    assert empty.category_ids == ()
    assert other in settings.payees()
    with pytest.raises(OldRevisionError):
        settings.change_payee(store.id, 3, {"category_ids": (food.id,)})


def test_an_archived_category_can_stay_but_not_be_chosen(
    settings: UserSettings, food: Category, pets: Category
) -> None:
    store = add(settings, "Store", pets)
    settings.change_category(pets.id, 1, {"is_active": False})
    other = add(settings, "Other")

    kept = settings.change_payee(store.id, 1, {"category_ids": (pets.id, food.id)})
    assert kept.category_ids == (food.id, pets.id)

    before = everything(settings)
    with pytest.raises(ArchivedCategoryError):
        settings.change_payee(other.id, 1, {"name": "New", "category_ids": (pets.id,)})
    with pytest.raises(ArchivedCategoryError):
        add(settings, "New", pets)
    assert everything(settings) == before


def test_an_unknown_category_saves_nothing(settings: UserSettings, food: Category) -> None:
    store = add(settings, "Store", food)
    before = everything(settings)

    with pytest.raises(UnknownCategoryError):
        settings.add_payee(NewPayee("New", PayeeKind.OTHER, category_ids=(food.id, "unknown")))
    with pytest.raises(UnknownCategoryError):
        settings.change_payee(store.id, 1, {"name": "New", "category_ids": ("unknown",)})

    assert everything(settings) == before


def test_a_category_of_a_payee_cannot_be_deleted_until_the_payee_is(
    settings: UserSettings, pets: Category
) -> None:
    store = add(settings, "Store", pets)
    with pytest.raises(CategoryInUseError):
        settings.delete_category(pets.id, 1)

    settings.delete_payee(store.id, 1)
    settings.delete_category(pets.id, 1)

    assert everything(settings) == ([], [])


# --- Merging


def test_renaming_and_moving_keep_every_use(
    settings: UserSettings, snacks: Category, pets: Category
) -> None:
    """The renaming part of DB-04 and TAX-07."""
    store = add(settings, "Store", snacks)

    settings.change_category(snacks.id, 1, {"name": "Sweets", "parent_id": pets.id})

    assert settings.payees() == [store]


def test_a_merge_moves_every_use(
    settings: UserSettings, food: Category, snacks: Category, pets: Category
) -> None:
    """The merging part of DB-04 and TAX-07, for the settings that exist so far."""
    one = add(settings, "One", snacks)
    both = add(settings, "Two", snacks, pets)
    other = add(settings, "Three", food)
    already = add(settings, "Four", pets)

    assert settings.merge_category(snacks.id, 1, pets.id) == Merged(2, 0, 0, 0)

    assert settings.categories() == [food, pets]
    payees = {payee.id: payee for payee in settings.payees()}
    assert (payees[one.id].category_ids, payees[one.id].revision) == ((pets.id,), 2)
    assert (payees[both.id].category_ids, payees[both.id].revision) == ((pets.id,), 2)
    assert payees[other.id] == other
    assert payees[already.id] == already


def test_a_category_can_be_merged_into_the_one_above_it(
    settings: UserSettings, food: Category, snacks: Category
) -> None:
    settings.change_category(snacks.id, 1, {"is_active": False})  # also an archived one

    assert settings.merge_category(snacks.id, 2, food.id) == Merged(0, 0, 0, 0)
    assert settings.categories() == [food]


def test_a_merge_that_does_not_fit_changes_nothing(
    settings: UserSettings, food: Category, snacks: Category, pets: Category
) -> None:
    pay = settings.add_category(NewCategory("Pay", kind=INCOME))
    old = settings.add_category(NewCategory("Old", kind=EXPENSE))
    settings.change_category(old.id, 1, {"is_active": False})
    add(settings, "Store", food, snacks, pets)
    before = everything(settings)

    for source, target, reason in (
        (food.id, pets.id, CannotMergeError),  # it has a category below it
        (pets.id, pay.id, CannotMergeError),
        (pets.id, pets.id, CannotMergeError),
        (pets.id, "unknown", CannotMergeError),
        (pets.id, old.id, ArchivedCategoryError),
        ("unknown", pets.id, CategoryNotFoundError),
    ):
        with pytest.raises(reason):
            settings.merge_category(source, 1, target)
    with pytest.raises(OldRevisionError):
        settings.merge_category(pets.id, 2, food.id)

    assert everything(settings) == before


def test_a_merge_is_saved_completely_or_not_at_all(
    settings: UserSettings, database: sqlite3.Connection, food: Category, pets: Category
) -> None:
    add(settings, "One", pets)
    add(settings, "Two", pets, food)
    before = everything(settings)
    # The last step fails, when all payees have changed already.
    database.execute(
        "CREATE TRIGGER broken BEFORE DELETE ON categories BEGIN SELECT RAISE(ABORT, 'full'); END"
    )

    with pytest.raises(Exception):  # noqa: B017, PT011 - whatever it is, nothing may be saved
        settings.merge_category(pets.id, 1, food.id)

    assert everything(settings) == before


# --- ADR-020 and what the database refuses by itself


def test_one_user_neither_sees_nor_changes_what_another_has(
    opened: SettingsFile, database: sqlite3.Connection, food: Category, pets: Category
) -> None:
    first = opened.for_user(opened.local_user_id)
    store = add(first, "Store", pets)
    # The same ids and names, so that only the user tells them apart.
    database.execute("INSERT INTO users (id) VALUES ('second')")
    for table in ("payees", "categories", "payee_categories"):
        columns = [row[1] for row in database.execute(f"PRAGMA table_info({table})")][1:]
        names = ", ".join(columns)
        database.execute(f"INSERT INTO {table} SELECT 'second', {names} FROM {table}")  # noqa: S608
    before = everything(first)
    second = opened.for_user("second")

    second.change_payee(store.id, 1, {"category_ids": (food.id, pets.id)})
    assert everything(first) == before
    second.change_payee(store.id, 2, {"category_ids": (food.id,)})
    assert everything(first) == before
    second.change_payee(store.id, 3, {"category_ids": (pets.id,)})
    assert second.merge_category(pets.id, 1, food.id) == Merged(1, 0, 0, 0)
    assert everything(first) == before
    second.delete_payee(store.id, 5)
    assert everything(first) == before

    own = first.add_category(NewCategory("Own", kind=EXPENSE))
    with pytest.raises(UnknownCategoryError):
        second.add_payee(NewPayee("New", PayeeKind.OTHER, category_ids=(own.id,)))
    with pytest.raises(CannotMergeError):
        second.merge_category(food.id, 1, own.id)


@pytest.mark.parametrize("column", ["user_id", "payee_id", "category_id"])
def test_the_database_refuses_unknown_links(
    settings: UserSettings, database: sqlite3.Connection, food: Category, column: str
) -> None:
    add(settings, "Store", food)
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(f"UPDATE payee_categories SET {column} = 'unknown'")  # noqa: S608


# --- The API

CATEGORIES, PAYEES = "/api/v1/categories", "/api/v1/payees"


def revision(number: int) -> dict[str, str]:
    return {"If-Match": f'"{number}"'}


@pytest.fixture
def ids(page: TestClient) -> dict[str, str]:
    """The ids of some saved categories."""
    kinds = {"Food": "expense", "Pets": "expense", "Pay": "income"}
    return {
        name: page.post(CATEGORIES, json={"name": name, "kind": kind}).json()["id"]
        for name, kind in kinds.items()
    }


def test_the_page_chooses_possible_categories(page: TestClient, ids: dict[str, str]) -> None:
    new = {"name": "Store", "kind": "merchant", "category_ids": [ids["Pets"], ids["Food"]]}
    store = page.post(PAYEES, json=new).json()
    assert store["category_ids"] == [ids["Food"], ids["Pets"]]

    path = f"{PAYEES}/{store['id']}"
    changed = page.patch(path, json={"category_ids": [ids["Pay"]]}, headers=revision(1))

    assert changed.json() == {**store, "category_ids": [ids["Pay"]], "revision": 2}
    assert page.get(PAYEES).json() == [changed.json()]


def test_the_page_merges_categories(page: TestClient, ids: dict[str, str]) -> None:
    new = {"name": "Store", "kind": "merchant", "category_ids": [ids["Pets"]]}
    page.post(PAYEES, json=new)

    answer = page.post(
        f"{CATEGORIES}/{ids['Pets']}/merge", json={"into_id": ids["Food"]}, headers=revision(1)
    )

    assert (answer.status_code, answer.json()) == (
        200,
        {"payees": 1, "bank_categories": 0, "payee_defaults": 0, "rules": 0},
    )
    assert [one["name"] for one in page.get(CATEGORIES).json()] == ["Food", "Pay"]
    assert page.get(PAYEES).json()[0]["category_ids"] == [ids["Food"]]


def test_the_reasons_can_be_told_apart(page: TestClient, ids: dict[str, str]) -> None:
    pets = f"{CATEGORIES}/{ids['Pets']}"
    page.patch(f"{CATEGORIES}/{ids['Food']}", json={"is_active": False}, headers=revision(1))
    payee: dict[str, object] = {"name": "Store", "kind": "merchant"}

    def merge(into: str, headers: dict[str, str], path: str = pets) -> tuple[int, str]:
        answer = page.post(f"{path}/merge", json={"into_id": into}, headers=headers)
        return answer.status_code, answer.json()["code"]

    def give(category_id: str) -> tuple[int, str]:
        answer = page.post(PAYEES, json={**payee, "category_ids": [category_id]})
        return answer.status_code, answer.json()["code"]

    assert give("unknown") == (409, "UNKNOWN_CATEGORY")
    assert give(ids["Food"]) == (409, "ARCHIVED_CATEGORY")
    assert merge(ids["Pay"], revision(1)) == (409, "CANNOT_MERGE")
    assert merge(ids["Food"], revision(1)) == (409, "ARCHIVED_CATEGORY")
    assert merge(ids["Pay"], {}) == (428, "MISSING_REVISION")
    other = page.post(CATEGORIES, json={"name": "Other", "kind": "expense"}).json()["id"]
    assert merge(other, revision(7)) == (412, "OLD_REVISION")
    assert merge(other, revision(1), f"{CATEGORIES}/unknown") == (404, "NOT_FOUND")


@pytest.mark.parametrize("wrong", [None, "food", [1], ["x"] * 101])
def test_wrong_lists_are_refused(page: TestClient, wrong: object) -> None:
    answer = page.post(PAYEES, json={"name": "A", "kind": "other", "category_ids": wrong})

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert page.get(PAYEES).json() == []
