"""The user's categories: TAX-08, DB-03 and the API. All names are invented."""

import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.profile_files import ProfileFileError
from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    SettingsFile,
    UserSettings,
    open_settings,
)
from transaction_classification.adapters.starter_file import load_starter_categories
from transaction_classification.application.categories import (
    ArchivedParentError,
    CategoriesExistError,
    Category,
    CategoryInUseError,
    CategoryNameTakenByArchivedError,
    CategoryNameTakenError,
    CategoryNotFoundError,
    NewCategory,
    StarterCategory,
    WrongParentError,
)
from transaction_classification.application.settings import OldRevisionError
from transaction_classification.core.categories import CategoryKind
from transaction_classification.main import PACKS_FOLDER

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
    return settings.add_category(NewCategory("Snacks", "Between meals", parent_id=food.id))


@pytest.fixture
def database(tmp_path: Path, snacks: Category) -> Iterator[sqlite3.Connection]:
    """The file itself with two categories, to show what the database refuses without our code."""
    assert snacks.parent_id
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


# --- The starter list


def test_the_starter_list_installs_with_two_levels_and_correct_kinds(
    settings: UserSettings,
) -> None:
    """TAX-08. The list is the table in Taxonomy Design, section 6.1."""
    document = Path(__file__).parents[2].glob("docs/*Standards_and_Taxonomy_Design.md")
    rows = re.findall(
        r"^\| (expense|income|transfer|neutral) \| ([a-z_.]+) \| ([^|(]+?)(?: \(.*)? \|",
        next(document).read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert len(rows) == 43

    saved = settings.add_starter_categories(load_starter_categories(PACKS_FOLDER))

    names = {one.id: one.name for one in saved}
    paths = [
        (one.kind.value, one.template_key, f"{names[one.parent_id]}:{one.name}")
        if one.parent_id
        else (one.kind.value, one.template_key, one.name)
        for one in saved
    ]
    assert len(saved) == 57
    assert set(rows) <= set(paths)
    # The others are only the parents of these.
    parents = {key.partition(".")[0] for _, key, _ in rows if "." in key}
    assert {key for _, key, _ in set(paths) - set(rows)} == parents
    assert all(one.is_active and one.revision == 1 for one in saved)
    assert saved == settings.categories()


def test_the_starter_list_is_only_for_a_user_without_categories(settings: UserSettings) -> None:
    starter = load_starter_categories(PACKS_FOLDER)
    old = settings.add_category(NewCategory("My own", kind=EXPENSE))
    settings.change_category(old.id, 1, {"is_active": False})

    with pytest.raises(CategoriesExistError):
        settings.add_starter_categories(starter)

    assert [one.name for one in settings.categories()] == ["My own"]


def test_the_starter_list_is_saved_completely_or_not_at_all(settings: UserSettings) -> None:
    twice = StarterCategory("food", "Food", "", EXPENSE)

    with pytest.raises(CategoryNameTakenError):
        settings.add_starter_categories([twice, StarterCategory("other", "FOOD", "", INCOME)])

    assert settings.categories() == []


MAIN: dict[str, object] = {"key": "food", "name": "Food", "kind": "expense"}
CHILD = {"key": "food.snacks", "name": "Snacks"}


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ({"schema_version": 2, "categories": [MAIN]}, "schema_version"),
        ({"schema_version": 1, "categories": []}, "categories"),
        ({"schema_version": 1, "categories": [{**MAIN, "name": "A:B"}]}, "no colon"),
        ({"schema_version": 1, "categories": [{**MAIN, "name": "[A]"}]}, "square brackets"),
        ({"schema_version": 1, "categories": [{**MAIN, "name": "Food "}]}, "no spaces"),
        ({"schema_version": 1, "categories": [{**MAIN, "kind": "fee"}]}, "kind"),
        ({"schema_version": 1, "categories": [{**MAIN, "extra": 1}]}, "extra"),
        ({"schema_version": 1, "categories": [MAIN, {**MAIN, "key": "x"}]}, "twice"),
        ({"schema_version": 1, "categories": [MAIN, {**MAIN, "name": "x"}]}, "twice"),
        ({"schema_version": 1, "categories": [{**MAIN, "children": [CHILD, CHILD]}]}, "twice"),
        (
            {
                "schema_version": 1,
                "categories": [{**MAIN, "children": [{**CHILD, "key": "home.snacks"}]}],
            },
            "starts with the key",
        ),
    ],
)
def test_a_wrong_starter_list_is_explained(tmp_path: Path, content: object, problem: str) -> None:
    file = tmp_path / "starter-categories" / "personal.json"
    file.parent.mkdir()
    file.write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(ProfileFileError, match=rf"personal\.json.*{problem}"):
        load_starter_categories(tmp_path)


def test_a_missing_starter_list_is_explained(tmp_path: Path) -> None:
    with pytest.raises(ProfileFileError, match=r"personal\.json: cannot be read"):
        load_starter_categories(tmp_path)


# --- Saving


def test_categories_survive_a_restart(
    tmp_path: Path, settings: UserSettings, food: Category, snacks: Category
) -> None:
    pay = settings.add_category(NewCategory("Allowance", kind=INCOME))
    bakery = settings.add_category(NewCategory("bakery", parent_id=food.id))
    books = settings.add_category(NewCategory("books", kind=EXPENSE))

    assert (snacks.kind, snacks.parent_id, snacks.description) == (
        EXPENSE,
        food.id,
        "Between meals",
    )
    assert (food.template_key, food.is_active, food.revision) == (None, True, 1)
    again = open_settings(tmp_path)
    # By kind and name, each main category followed by those below it.
    assert again.for_user(again.local_user_id).categories() == [books, food, bakery, snacks, pay]


@pytest.mark.parametrize("name", ["Éxample", "ÉXAMPLE ", "E\u0301xample"])
def test_a_name_exists_once_in_the_same_place(settings: UserSettings, name: str) -> None:
    """Also for main categories, where SQLite alone would accept it twice, and for each kind."""
    main = settings.add_category(NewCategory("Éxample", kind=EXPENSE))
    settings.add_category(NewCategory("Éxample", parent_id=main.id))  # another place
    other = settings.add_category(NewCategory("Other", kind=EXPENSE))
    settings.add_category(NewCategory("Éxample", parent_id=other.id))
    before = settings.categories()

    for new in (
        NewCategory(name.strip(), kind=INCOME),
        NewCategory(name.strip(), parent_id=other.id),
    ):
        with pytest.raises(CategoryNameTakenError) as error:
            settings.add_category(new)
        assert type(error.value) is CategoryNameTakenError
    with pytest.raises(CategoryNameTakenError):
        settings.change_category(other.id, 1, {"name": name.strip()})

    assert settings.categories() == before
    # The same category can get other capitals.
    assert settings.change_category(main.id, 1, {"name": name.strip()}).name == name.strip()


def test_a_conflict_with_an_archived_category_is_said(
    settings: UserSettings, food: Category, snacks: Category
) -> None:
    settings.change_category(snacks.id, 1, {"is_active": False})
    main = settings.add_category(NewCategory("Snacks", kind=EXPENSE))
    drinks = settings.add_category(NewCategory("Drinks", parent_id=food.id))

    with pytest.raises(CategoryNameTakenByArchivedError):
        settings.add_category(NewCategory("snacks", parent_id=food.id))
    with pytest.raises(CategoryNameTakenByArchivedError):
        settings.change_category(drinks.id, 1, {"name": "SNACKS"})
    with pytest.raises(CategoryNameTakenByArchivedError):  # only the place changes
        settings.change_category(main.id, 1, {"parent_id": food.id})

    settings.change_category(snacks.id, 2, {"is_active": True})
    with pytest.raises(CategoryNameTakenError) as error:
        settings.change_category(main.id, 1, {"parent_id": food.id})
    assert type(error.value) is CategoryNameTakenError


def test_there_are_only_two_levels_of_one_kind(
    settings: UserSettings, food: Category, snacks: Category
) -> None:
    pay = settings.add_category(NewCategory("Pay", kind=INCOME))
    home = settings.add_category(NewCategory("Home", kind=EXPENSE))
    before = settings.categories()

    for parent in (snacks.id, "unknown"):
        with pytest.raises(WrongParentError):
            settings.add_category(NewCategory("New", parent_id=parent))
    with pytest.raises(WrongParentError):
        settings.add_category(NewCategory("New"))
    for one, parent in (
        (food, home.id),  # it has a category below it
        (home, snacks.id),
        (home, pay.id),
        (home, home.id),
        (home, "unknown"),
    ):
        with pytest.raises(WrongParentError):
            settings.change_category(one.id, 1, {"parent_id": parent})

    assert settings.categories() == before


def test_a_category_can_move(settings: UserSettings, snacks: Category) -> None:
    home = settings.add_category(NewCategory("Home", kind=EXPENSE))

    moved = settings.change_category(snacks.id, 1, {"parent_id": home.id})
    main = settings.change_category(snacks.id, 2, {"parent_id": None, "description": ""})

    assert (moved.parent_id, moved.name, moved.revision) == (home.id, "Snacks", 2)
    assert (main.parent_id, main.description, main.kind) == (None, "", EXPENSE)


# --- Archiving


def test_archiving_a_category_also_archives_those_below(
    settings: UserSettings, food: Category, snacks: Category
) -> None:
    old = settings.add_category(NewCategory("Old", parent_id=food.id))
    settings.change_category(old.id, 1, {"is_active": False})
    other = settings.add_category(NewCategory("Other", kind=EXPENSE))

    settings.change_category(food.id, 1, {"is_active": False})

    state = {one.name: (one.is_active, one.revision) for one in settings.categories()}
    # The one that was archived before did not change.
    assert state == {
        "Food": (False, 2),
        "Old": (False, 2),
        "Snacks": (False, 2),
        "Other": (True, 1),
    }

    for change in ({"is_active": True}, {"is_active": True, "name": "New"}):
        with pytest.raises(ArchivedParentError):
            settings.change_category(snacks.id, 2, change)  # type: ignore[arg-type]
    with pytest.raises(ArchivedParentError):
        settings.add_category(NewCategory("New", parent_id=food.id))
    with pytest.raises(ArchivedParentError):
        settings.change_category(other.id, 1, {"parent_id": food.id})
    assert settings.change_category(snacks.id, 2, {"name": "Sweets"}).name == "Sweets"

    settings.change_category(food.id, 2, {"is_active": True})
    assert settings.change_category(snacks.id, 3, {"is_active": True}).is_active
    assert {one.name: one.is_active for one in settings.categories()}["Old"] is False


def test_restoring_a_category_that_is_not_archived_leaves_those_below(
    settings: UserSettings, food: Category, snacks: Category
) -> None:
    settings.change_category(food.id, 1, {"is_active": True})

    assert snacks in settings.categories()


# --- Deleting


def test_only_an_unused_category_can_be_deleted(
    settings: UserSettings, food: Category, snacks: Category
) -> None:
    with pytest.raises(CategoryInUseError):
        settings.delete_category(food.id, 1)
    assert settings.categories() == [food, snacks]

    settings.delete_category(snacks.id, 1)
    settings.delete_category(food.id, 1)

    assert settings.categories() == []


def test_every_change_needs_the_current_revision(settings: UserSettings, food: Category) -> None:
    now = settings.change_category(food.id, 1, {"name": "Meals"})

    for revision in (0, 1, 3):
        with pytest.raises(OldRevisionError):
            settings.change_category(food.id, revision, {"name": "Other"})
        with pytest.raises(OldRevisionError):
            settings.delete_category(food.id, revision)
    with pytest.raises(CategoryNotFoundError):
        settings.change_category("unknown", 1, {"name": "Other"})
    with pytest.raises(CategoryNotFoundError):
        settings.delete_category("unknown", 1)

    assert settings.categories() == [now]


# --- What the database refuses by itself


@pytest.mark.parametrize(
    "change",
    [
        "SET name = ''",
        "SET name = ' x'",
        "SET name = 'a:b'",
        "SET name = '[a'",
        "SET name = 'a]'",
        "SET name_key = ''",
        "SET description = ' x'",
        "SET kind = 'fee'",
        "SET kind = 'income' WHERE parent_id IS NULL",
        "SET kind = 'income' WHERE parent_id IS NOT NULL",
        "SET parent_id = id",
        "SET parent_id = 'unknown'",
        "SET template_key = ''",
        "SET template_key = 'food'",  # both
        "SET is_active = 2",
        "SET revision = 0",
        "SET user_id = 'nobody'",
    ],
)
def test_the_database_refuses_wrong_values(database: sqlite3.Connection, change: str) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(f"UPDATE categories {change}")


@pytest.mark.parametrize("place", ["IS NULL", "IS NOT NULL"])
def test_the_database_refuses_the_same_name_twice(database: sqlite3.Connection, place: str) -> None:
    copy = (
        "INSERT INTO categories (user_id, id, parent_id, name, name_key, description, kind, "
        "is_active, revision) SELECT user_id, 'other', parent_id, name, name_key || ?, "
        "description, kind, is_active, revision FROM categories WHERE parent_id PLACE"
    ).replace("PLACE", place)
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(copy, ("",))
    database.execute(copy, ("x",))


# --- ADR-020: every setting belongs to one user


def test_one_user_neither_sees_nor_changes_the_categories_of_another(
    opened: SettingsFile, database: sqlite3.Connection
) -> None:
    database.execute("INSERT INTO users (id) VALUES ('second')")
    first, second = opened.for_user(opened.local_user_id), opened.for_user("second")
    before = first.categories()
    food, snacks = before

    assert second.categories() == []
    with pytest.raises(CategoryNotFoundError):
        second.change_category(food.id, 1, {"is_active": False})
    with pytest.raises(CategoryNotFoundError):
        second.delete_category(snacks.id, 1)
    with pytest.raises(WrongParentError):
        second.add_category(NewCategory("New", parent_id=food.id))
    # The same ids and names, so that only the user tells them apart.
    database.execute(
        "INSERT INTO categories SELECT 'second', id, template_key, parent_id, name, name_key, "
        "description, kind, is_active, revision FROM categories ORDER BY parent_id"
    )
    second.change_category(food.id, 1, {"is_active": False})
    second.delete_category(snacks.id, 2)

    assert first.categories() == before


# --- The API

PATH = "/api/v1/categories"


def revision(number: int) -> dict[str, str]:
    return {"If-Match": f'"{number}"'}


def test_the_page_manages_categories(page: TestClient) -> None:
    added = page.post(PATH, json={"name": " Food ", "kind": "expense"})
    food = added.json()
    snacks = page.post(PATH, json={"name": "Snacks", "parent_id": food["id"]}).json()

    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    assert food == {
        "id": food["id"],
        "name": "Food",
        "description": "",
        "kind": "expense",
        "parent_id": None,
        "template_key": None,
        "is_active": True,
        "revision": 1,
    }
    assert (snacks["kind"], snacks["parent_id"]) == ("expense", food["id"])
    path = f"{PATH}/{snacks['id']}"
    changed = page.patch(path, json={"description": " Sweet "}, headers=revision(1))
    assert (changed.status_code, changed.headers["etag"]) == (200, '"2"')
    assert changed.json() == {**snacks, "description": "Sweet", "revision": 2}
    main = page.patch(path, json={"parent_id": None}, headers=revision(2)).json()
    assert page.get(PATH).json() == [food, main]

    gone = page.delete(path, headers=revision(3))

    assert (gone.status_code, gone.content) == (204, b"")
    assert page.get(PATH).json() == [food]


def test_the_page_shows_the_starter_list_before_it_is_added(page: TestClient) -> None:
    shown = page.get("/api/v1/starter-categories").json()

    assert shown[0]["name"] == "Food"
    assert shown[0]["children"][0] == {
        "name": "Groceries",
        "description": "Food to prepare at home",
        "kind": "expense",
        "children": [],
    }
    assert page.get(PATH).json() == []

    added = page.post("/api/v1/starter-categories")
    again = page.post("/api/v1/starter-categories")

    assert (added.status_code, len(added.json())) == (201, 57)
    assert page.get(PATH).json() == added.json()
    assert (again.status_code, again.json()["code"]) == (409, "CATEGORIES_EXIST")


type Body = dict[str, object]
WRONG_NAMES = ["", " ", "a" * 81, "two\nlines", "Food:Snacks", "[Card]", "a[b", "a]b", None]
WRONG: list[tuple[Body, str]] = [
    ({"name": "Food", "kind": "fee"}, "body.kind"),
    ({"name": "Food"}, "body"),
    ({"name": "Food", "kind": "expense", "parent_id": "x"}, "body"),
    ({"name": "Food", "kind": "expense", "description": "a" * 201}, "body.description"),
    ({"name": "Food", "kind": "expense", "template_key": "food"}, "body"),
]


@pytest.mark.parametrize(
    ("body", "field"),
    [*WRONG, *(({"name": name, "kind": "expense"}, "body.name") for name in WRONG_NAMES)],
)
def test_wrong_values_are_refused(page: TestClient, body: dict[str, object], field: str) -> None:
    answer = page.post(PATH, json=body)

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert [error["field"] for error in answer.json()["errors"]] == [field]
    assert page.get(PATH).json() == []


@pytest.mark.parametrize(
    "change", [{"name": "a:b"}, {"name": "[a]"}, {"kind": "income"}, {"is_active": 0}]
)
def test_wrong_changes_are_refused(page: TestClient, change: dict[str, object]) -> None:
    food = page.post(PATH, json={"name": "Food", "kind": "expense"}).json()

    answer = page.patch(f"{PATH}/{food['id']}", json=change, headers=revision(1))

    assert (answer.status_code, answer.json()["code"]) == (422, "INVALID_INPUT")
    assert page.get(PATH).json() == [food]


def test_a_slash_and_other_characters_are_accepted(page: TestClient) -> None:
    """A target program can replace a slash (Export Design, section 2)."""
    for name in ("A/B", "A-B", "R&D (mine)"):
        assert page.post(PATH, json={"name": name, "kind": "expense"}).status_code == 201


def test_the_reasons_can_be_told_apart(page: TestClient) -> None:
    food = page.post(PATH, json={"name": "Food", "kind": "expense"}).json()
    snacks = page.post(PATH, json={"name": "Snacks", "parent_id": food["id"]}).json()
    path = f"{PATH}/{food['id']}"

    same = page.post(PATH, json={"name": "food", "kind": "income"})
    third = page.post(PATH, json={"name": "New", "parent_id": snacks["id"]})
    used = page.delete(path, headers=revision(1))
    page.patch(path, json={"is_active": False}, headers=revision(1))
    archived = page.post(PATH, json={"name": "food", "kind": "income"})
    below = page.post(PATH, json={"name": "New", "parent_id": food["id"]})

    answers = [
        (one.status_code, one.json()["code"]) for one in (same, third, used, archived, below)
    ]
    assert answers == [
        (409, "CATEGORY_NAME_TAKEN"),
        (409, "WRONG_PARENT"),
        (409, "CATEGORY_IN_USE"),
        (409, "CATEGORY_NAME_TAKEN_BY_ARCHIVED"),
        (409, "ARCHIVED_PARENT"),
    ]


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
def test_every_change_through_the_api_needs_a_revision(page: TestClient, method: str) -> None:
    path = f"{PATH}/{page.post(PATH, json={'name': 'Food', 'kind': 'expense'}).json()['id']}"
    body: Body | None = {} if method == "PATCH" else None

    missing = page.request(method, path, json=body)
    old = page.request(method, path, json=body, headers=revision(7))
    unknown = page.request(method, f"{PATH}/no", json=body, headers=revision(1))

    assert (missing.status_code, missing.json()["code"]) == (428, "MISSING_REVISION")
    assert (old.status_code, old.json()["code"]) == (412, "OLD_REVISION")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")
