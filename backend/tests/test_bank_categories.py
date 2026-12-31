"""The user's own categories for the categories of a bank: CE-25, DB-04. All names are invented."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    SettingsFile,
    UserSettings,
    open_settings,
)
from transaction_classification.application.bank_categories import (
    BANK_CATEGORIES_SHOWN,
    BankCategoryMapping,
    WrongBankCategoryError,
)
from transaction_classification.application.bank_names import LeftCategory
from transaction_classification.application.categories import (
    ArchivedCategoryError,
    CannotMergeError,
    Category,
    CategoryInUseError,
    Merged,
    NewCategory,
    UnknownCategoryError,
)
from transaction_classification.application.settings import NewAccount, OldRevisionError
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.review import (
    CategoryReason,
    PossibleCategory,
    RowCategory,
    suggest_category,
)
from transaction_classification.core.types import TransactionType

from .test_decisions import decide
from .test_review import add_category, find, revision
from .test_row_payees import BANK, add_payee, change, text

EXPENSE, INCOME = CategoryKind.EXPENSE, CategoryKind.INCOME
MAPPINGS = "/api/v1/bank-category-mappings"
OPEN = "/api/v1/session/bank-categories"
FILES = "/api/v1/session/files"
ACCOUNTS = "/api/v1/accounts"
HEADER = "Date,Description,Original Description,Category,Amount,Status\n"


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
    """A category."""
    return settings.add_category(NewCategory("Food", kind=EXPENSE))


@pytest.fixture
def fun(settings: UserSettings) -> Category:
    """Another category of the same kind."""
    return settings.add_category(NewCategory("Fun", kind=EXPENSE))


@pytest.fixture
def database(tmp_path: Path, opened: SettingsFile) -> Iterator[sqlite3.Connection]:
    """The file itself."""
    assert opened
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def mapping(category: Category, name: str = "Groceries", bank: str = BANK) -> BankCategoryMapping:
    return BankCategoryMapping(bank, name, category.id)


def saved(settings: UserSettings) -> list[tuple[str, str, str]]:
    names = {one.id: one.name for one in settings.categories()}
    return [
        (one.institution, one.bank_category, names[one.category_id])
        for one in settings.bank_categories().mappings
    ]


# --- The suggestion


def test_a_mapped_category_is_only_suggested_if_nothing_stronger_applies() -> None:
    """CE-25: also several possible categories of the payee are stronger."""
    food, snacks, bank = (
        PossibleCategory(one, EXPENSE, is_active=True) for one in ("food", "snacks", "bank")
    )
    pay = PossibleCategory("pay", INCOME, is_active=True)
    old = PossibleCategory("old", EXPENSE, is_active=False)
    spending = TransactionType.EXPENSE
    from_bank = RowCategory(CategoryReason.BANK_CATEGORY, ("bank",))

    assert suggest_category(spending, [food], bank).candidates == ("food",)
    assert suggest_category(spending, [food, snacks], bank).candidates == ("food", "snacks")
    for possible in (None, [], [pay], [old]):
        assert suggest_category(spending, possible, bank) == from_bank
        # An archived one is not suggested, only named, and only if it would have suited the type.
        found = suggest_category(spending, possible)
        assert not found.candidates
        assert suggest_category(spending, possible, old) == replace(found, archived_match="old")
        refund = suggest_category(TransactionType.INCOME, possible, old)
        assert refund.archived_match is None
        # It has to suit the type like any other: a refund never becomes income.
        assert suggest_category(TransactionType.REFUND, possible, pay).category_id is None
        assert suggest_category(TransactionType.UNKNOWN, possible, bank).category_id is None


# --- Saving


def test_mappings_survive_a_restart_and_ignore_capitals_and_spaces(
    tmp_path: Path, settings: UserSettings, food: Category, fun: Category
) -> None:
    answer = settings.save_bank_categories(
        1, [mapping(food, " Fast  FOOD "), mapping(fun, "Zoo"), mapping(fun, "Fast food", "Other")]
    )

    assert answer.revision == 2
    again = open_settings(tmp_path)
    assert again.for_user(again.local_user_id).bank_categories() == answer
    assert saved(settings) == [
        ("example bank", "fast food", "Food"),
        ("example bank", "zoo", "Fun"),
        ("other", "fast food", "Fun"),
    ]


def test_saving_replaces_all_others_but_not_a_newer_state(
    settings: UserSettings, food: Category, fun: Category
) -> None:
    settings.save_bank_categories(1, [mapping(food), mapping(fun, "Zoo")])

    with pytest.raises(OldRevisionError):
        settings.save_bank_categories(1, [])
    assert len(saved(settings)) == 2

    settings.save_bank_categories(2, [mapping(fun)])
    assert saved(settings) == [("example bank", "groceries", "Fun")]


def test_a_wrong_mapping_saves_nothing(
    settings: UserSettings, food: Category, fun: Category
) -> None:
    before = settings.save_bank_categories(1, [mapping(food)])
    changes = settings.row_changes()

    for wrong in (
        [mapping(food), mapping(fun, " GROCERIES")],
        [mapping(food, bank=" ")],
        [mapping(food, " ")],
    ):
        with pytest.raises(WrongBankCategoryError):
            settings.save_bank_categories(2, wrong)
    with pytest.raises(UnknownCategoryError):
        settings.save_bank_categories(2, [BankCategoryMapping(BANK, "Zoo", "nobody")])
    assert settings.bank_categories() == before
    assert settings.row_changes() == changes


def test_an_archived_category_can_only_stay(
    settings: UserSettings, food: Category, fun: Category
) -> None:
    settings.save_bank_categories(1, [mapping(food), mapping(fun, "Zoo")])
    settings.change_category(food.id, 1, {"is_active": False})

    settings.save_bank_categories(2, [mapping(food), mapping(fun, "Park")])
    for wrong in (mapping(food, "Park"), mapping(food, bank="Other")):
        with pytest.raises(ArchivedCategoryError):
            settings.save_bank_categories(3, [mapping(food), wrong])


def test_a_mapped_category_cannot_be_deleted(settings: UserSettings, food: Category) -> None:
    settings.save_bank_categories(1, [mapping(food)])

    with pytest.raises(CategoryInUseError):
        settings.delete_category(food.id, 1)


def test_a_merge_moves_the_mappings(settings: UserSettings, food: Category, fun: Category) -> None:
    """DB-04. A form that is open in another tab cannot bring the old one back."""
    settings.save_bank_categories(1, [mapping(food), mapping(food, "Zoo"), mapping(fun, "Park")])

    assert settings.merge_category(food.id, 1, fun.id) == Merged(0, 2, 0, 0)

    assert {category for *_, category in saved(settings)} == {"Fun"}
    assert settings.bank_categories().revision == 3
    # A merge that concerns none leaves the open form alone.
    other = settings.add_category(NewCategory("Other", kind=EXPENSE))
    assert settings.merge_category(other.id, 1, fun.id) == Merged(0, 0, 0, 0)
    assert settings.bank_categories().revision == 3


def test_a_refused_merge_changes_nothing(
    settings: UserSettings, food: Category, fun: Category
) -> None:
    settings.add_category(NewCategory("Snacks", parent_id=food.id))
    before = settings.save_bank_categories(1, [mapping(food)])

    with pytest.raises(CannotMergeError):  # there is another category below it
        settings.merge_category(food.id, 1, fun.id)
    assert settings.bank_categories() == before


def test_mappings_belong_to_one_user(
    opened: SettingsFile, database: sqlite3.Connection, settings: UserSettings, food: Category
) -> None:
    settings.save_bank_categories(1, [mapping(food)])
    database.execute("INSERT INTO users (id) VALUES ('second')")
    second = opened.for_user("second")

    assert second.bank_categories().mappings == ()
    with pytest.raises(UnknownCategoryError):
        second.save_bank_categories(1, [mapping(food)])
    second.save_bank_categories(1, [])
    assert len(saved(settings)) == 1
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        database.execute(
            "INSERT INTO bank_category_mappings VALUES ('second', 'a', 'b', ?)", (food.id,)
        )


# --- Another bank name of an account


@pytest.mark.parametrize("is_copied", [True, False])
def test_mappings_go_along_to_another_bank_name(
    settings: UserSettings, food: Category, fun: Category, is_copied: bool
) -> None:
    account = settings.add_account(NewAccount("one", "One", BANK, "CAD"))
    if is_copied:
        settings.add_account(NewAccount("two", "Two", BANK, "CAD"))
    settings.save_bank_categories(
        1,
        [
            mapping(food),
            mapping(food, "Same"),
            mapping(food, "Zoo"),
            mapping(food, "Same", "New"),
            mapping(fun, "Zoo", "New"),
        ],
    )

    tried = settings.try_bank(account.id, "New")
    _, rename = settings.change_account_with_texts(account.id, 1, {"institution": "New"})

    assert tried == rename
    assert (rename.categories_taken, rename.categories_left) == (
        2,
        (LeftCategory("zoo", food.id, fun.id),),
    )
    # What the new bank has stays, and nothing is lost silently.
    stays = ["groceries", "same", "zoo"] if is_copied else ["zoo"]
    assert saved(settings) == [
        *(("example bank", one, "Food") for one in stays),
        ("new", "groceries", "Food"),
        ("new", "same", "Food"),
        ("new", "zoo", "Fun"),
    ]
    assert settings.bank_categories().revision == 3


def test_mappings_stay_if_they_are_not_taken_along(settings: UserSettings, food: Category) -> None:
    account = settings.add_account(NewAccount("one", "One", BANK, "CAD"))
    before = settings.save_bank_categories(1, [mapping(food)])

    assert settings.try_bank(account.id, "").categories_unused == 1
    settings.change_account(account.id, 1, {"institution": "New"})
    settings.change_account_with_texts(account.id, 2, {"institution": ""})

    assert settings.bank_categories() == before


def test_an_error_while_taking_them_along_takes_everything_back(
    settings: UserSettings, database: sqlite3.Connection, food: Category
) -> None:
    account = settings.add_account(NewAccount("one", "One", BANK, "CAD"))
    before = settings.save_bank_categories(1, [mapping(food), mapping(food, "Zoo")])
    database.execute(
        "CREATE TRIGGER fails BEFORE INSERT ON bank_category_mappings"
        " WHEN new.bank_category = 'zoo' BEGIN SELECT RAISE(ABORT, 'invented'); END"
    )

    with pytest.raises(Exception, match="invented"):
        settings.change_account_with_texts(account.id, 1, {"institution": "New"})

    assert settings.bank_categories() == before
    assert settings.accounts() == [account]


# --- With open files


def open_file(page: TestClient, *rows: tuple[str, str, str], bank: str = BANK) -> str:
    """Open a file with these texts, categories and amounts for a new account."""
    number = len(page.get(ACCOUNTS).json()) + 1
    account = {
        "reference_key": f"example-{number}",
        "name": f"Account {number}",
        "institution": bank,
        "currency_code": "USD",
    }
    answer = page.post(ACCOUNTS, json=account)
    assert answer.status_code == 201
    lines = "".join(
        f"2026-12-0{number},{name},{name},{category},{amount},Posted\n"
        for name, category, amount in rows
    )
    state = page.post(FILES, content=HEADER + lines, headers={"X-File-Name": "one.csv"}).json()
    changed = page.patch(
        f"{FILES}/{state['files'][-1]['id']}",
        json={"account_id": answer.json()["id"]},
        headers={"If-Match": f'"{state["revision"]}"'},
    )
    assert changed.status_code == 200
    return cast("str", answer.json()["id"])


def save(page: TestClient, *wanted: tuple[str, str], bank: str = BANK) -> dict[str, Any]:
    body = [
        {"institution": bank, "bank_category": name, "category_id": category_id}
        for name, category_id in wanted
    ]
    match = page.get(MAPPINGS).headers["etag"]
    answer = page.put(MAPPINGS, json={"mappings": body}, headers={"If-Match": match})
    assert answer.status_code == 200
    assert answer.headers["etag"] == f'"{answer.json()["revision"]}"'
    return cast("dict[str, Any]", answer.json())


def test_a_mapped_category_is_suggested_and_never_confirmed(page: TestClient) -> None:
    """CE-25. The same category of another bank says nothing."""
    food = add_category(page, "Food")
    open_file(page, ("INVENTED SHOP", "Fast  Food", "-5.00"))
    open_file(page, ("INVENTED SHOP", "Fast Food", "-6.00"), bank="Other Bank")
    before = revision(page)
    assert save(page, ("fast food", food))["mappings"] == [
        {"institution": "example bank", "bank_category": "fast food", "category_id": food}
    ]

    assert revision(page) == before + 1  # a decision based on the old state is refused
    first, second = find(page)["rows"]
    assert first["category"] == {
        "reason": "bank_category",
        "candidates": [{"id": food, "name": "Food", "parent_name": None}],
        "archived_match": None,
        "day": None,
    }
    assert (first["state"], first["can_be_confirmed"]) == ("needs_review", False)
    assert second["category"]["reason"] == "no_payee"

    add_payee(page, "Shop", text("invented shop"))
    first, second = find(page)["rows"]
    assert (first["state"], first["can_be_confirmed"]) == ("needs_review", True)
    assert not second["can_be_confirmed"]
    decide(page, find(page, has_category=True)["rows"], "confirm")
    assert find(page)["rows"][0]["decision"]["category"]["id"] == food


def test_the_payee_is_stronger_than_the_bank(page: TestClient) -> None:
    food, fun = add_category(page, "Food"), add_category(page, "Fun")
    open_file(page, ("INVENTED SHOP", "Groceries", "-5.00"))
    save(page, ("Groceries", food))
    shop = add_payee(page, "Shop", text("invented shop"))
    assert find(page)["rows"][0]["category"]["reason"] == "bank_category"

    change(page, shop, category_ids=[fun])

    assert find(page)["rows"][0]["category"]["reason"] == "one_possible"


def test_an_archived_category_is_named_but_not_suggested(page: TestClient) -> None:
    """DB-04: archiving is possible while a match uses the category; deleting is not."""
    food = add_category(page, "Food")
    open_file(page, ("INVENTED SHOP", "Groceries", "-5.00"))
    save(page, ("Groceries", food))
    url, match = f"/api/v1/categories/{food}", {"If-Match": '"1"'}

    refused = page.delete(url, headers=match)
    assert (refused.status_code, refused.json()["code"]) == (409, "CATEGORY_IN_USE")
    assert page.patch(url, json={"is_active": False}, headers=match).status_code == 200

    assert find(page)["rows"][0]["category"] == {
        "reason": "no_payee",
        "candidates": [],
        "archived_match": {"id": food, "name": "Food", "parent_name": None},
        "day": None,
    }


def test_the_matches_that_stay_are_named(page: TestClient) -> None:
    food, fun = add_category(page, "Food"), add_category(page, "Fun")
    account = open_file(page, ("INVENTED SHOP", "Zoo", "-5.00"))
    body = [
        {"institution": bank, "bank_category": "Zoo", "category_id": category}
        for bank, category in ((BANK, food), ("New", fun))
    ]
    page.put(MAPPINGS, json={"mappings": body}, headers={"If-Match": '"1"'})
    left = [{"bank_category": "zoo", "category_id": food, "new_category_id": fun}]

    tried = page.post(f"{ACCOUNTS}/{account}/try-bank", json={"institution": "New"}).json()
    changed = page.patch(
        f"{ACCOUNTS}/{account}",
        json={"institution": "New", "take_texts": True},
        headers={"If-Match": '"1"'},
    ).json()

    assert tried["categories_left"] == left
    assert changed["texts"]["categories_left"] == left


def test_a_confirmed_row_keeps_its_category(page: TestClient) -> None:
    food, fun = add_category(page, "Food"), add_category(page, "Fun")
    open_file(page, ("INVENTED SHOP", "Groceries", "-5.00"))
    save(page, ("Groceries", food))
    decide(page, find(page)["rows"], "correct", payee={"name": "Someone"})

    save(page, ("Groceries", fun))

    assert find(page)["rows"][0]["decision"]["category"]["id"] == food


def test_the_categories_of_open_files_are_counted(page: TestClient) -> None:
    open_file(
        page,
        ("A", "Zoo", "-1.00"),
        ("B", "Fast Food", "-1.00"),
        ("C", "fast  food", "-1.00"),
        ("D", "Uncategorized", "-1.00"),  # the layout says that this is none
    )
    open_file(page, ("A", "Zoo", "-1.00"), bank="")
    page.post(FILES, content=HEADER + "x\n", headers={"X-File-Name": "two.csv"})

    assert page.get(OPEN).json() == {
        "found": [
            {"institution": "", "bank_category": "Zoo", "rows": 1},
            {"institution": BANK, "bank_category": "Fast Food", "rows": 2},
            {"institution": BANK, "bank_category": "Zoo", "rows": 1},
        ],
        "not_shown": 0,
        "files_not_counted": 1,
    }


def test_only_the_most_frequent_categories_are_shown(page: TestClient) -> None:
    rows = [(f"SHOP {n}", f"Category {n}", "-1.00") for n in range(BANK_CATEGORIES_SHOWN + 5)]
    open_file(page, *rows, ("LAST", f"Category {BANK_CATEGORIES_SHOWN + 4}", "-1.00"))

    answer = page.get(OPEN).json()

    assert (len(answer["found"]), answer["not_shown"]) == (BANK_CATEGORIES_SHOWN, 5)
    assert answer["found"][0]["rows"] == 2


@pytest.mark.parametrize(
    ("wanted", "status", "code"),
    [
        ([("Zoo", "nobody")], 409, "UNKNOWN_CATEGORY"),
        ([("Zoo", "food"), ("zoo", "food")], 422, "WRONG_BANK_CATEGORY"),
        ([("", "food")], 422, "INVALID_INPUT"),
    ],
)
def test_the_page_is_told_why_nothing_was_saved(
    page: TestClient, wanted: list[tuple[str, str]], status: int, code: str
) -> None:
    ids = {"food": add_category(page, "Food")}
    body = [
        {"institution": BANK, "bank_category": name, "category_id": ids.get(category, category)}
        for name, category in wanted
    ]
    answer = page.put(MAPPINGS, json={"mappings": body}, headers={"If-Match": '"1"'})

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert page.get(MAPPINGS).json() == {"revision": 1, "mappings": []}


def test_an_old_state_is_refused(page: TestClient) -> None:
    food = add_category(page, "Food")
    save(page, ("Zoo", food))

    answer = page.put(MAPPINGS, json={"mappings": []}, headers={"If-Match": '"1"'})

    assert (answer.status_code, answer.json()["code"]) == (412, "OLD_REVISION")
    assert len(page.get(MAPPINGS).json()["mappings"]) == 1
