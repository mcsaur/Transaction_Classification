"""Another bank name for an account, and the texts of the old one. All names are invented."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from transaction_classification.adapters.settings_file import (
    FILE_NAME,
    SettingsFile,
    UserSettings,
    open_settings,
)
from transaction_classification.application.payees import NewAlias, NewPayee, Payee, PayeeKind
from transaction_classification.application.settings import (
    Account,
    AccountNotFoundError,
    NameTakenError,
    NewAccount,
    OldRevisionError,
)
from transaction_classification.core.payees import TextMatch

from .conftest import new_session

EXACT, PREFIX = TextMatch.EXACT, TextMatch.PREFIX
OLD, NEW = "Example Bank", "Example Union"


@pytest.fixture
def opened(tmp_path: Path) -> SettingsFile:
    """A new settings file."""
    return open_settings(tmp_path)


@pytest.fixture
def settings(opened: SettingsFile) -> UserSettings:
    """The settings of the local user."""
    return opened.for_user(opened.local_user_id)


@pytest.fixture
def database(tmp_path: Path, settings: UserSettings) -> Iterator[sqlite3.Connection]:
    """The file itself, to make the database refuse something."""
    assert settings.accounts() == []
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        yield connection


def account(settings: UserSettings, name: str, bank: str = OLD) -> Account:
    return settings.add_account(NewAccount(f"example-{name}", name, bank, "CAD"))


def payee(settings: UserSettings, name: str, *texts: tuple[str, str | None]) -> Payee:
    aliases = tuple(NewAlias(EXACT, text, bank) for text, bank in texts)
    return settings.add_payee(NewPayee(name, PayeeKind.MERCHANT, aliases=aliases))


def state(settings: UserSettings) -> dict[str, tuple[int, set[tuple[str, str | None]]]]:
    """Return the revision and the texts of each payee."""
    return {
        one.name: (one.revision, {(alias.text, alias.institution) for alias in one.aliases})
        for one in settings.payees()
    }


# --- Moving and copying


def test_texts_are_moved_if_no_other_account_has_the_old_bank(settings: UserSettings) -> None:
    mine = account(settings, "one")
    account(settings, "two", "Another Bank")
    pets = payee(settings, "Pets", ("pets", OLD), ("pets online", OLD), ("all", None))
    payee(settings, "Toys", ("toys", "Another Bank"))
    settings.change_payee(pets.id, 1, {"is_active": False})

    saved, rename = settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert (saved.institution, saved.revision) == (NEW, 2)
    assert (len(rename.taken), rename.is_copied, rename.left) == (2, False, ())
    assert state(settings) == {
        "Pets": (3, {("pets", "example union"), ("pets online", "example union"), ("all", None)}),
        "Toys": (1, {("toys", "another bank")}),
    }
    ids = {alias.id for alias in pets.aliases}
    assert {alias.id for alias in settings.payees()[0].aliases} == ids


def test_texts_are_copied_if_another_account_has_the_old_bank(settings: UserSettings) -> None:
    """Also one that is switched off: it would have no texts when it is used again."""
    mine = account(settings, "one")
    other = account(settings, "two", " example  BANK")
    settings.change_account(other.id, 1, {"is_active": False})
    payee(settings, "Pets", ("pets", OLD))

    _, rename = settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert rename.is_copied
    assert state(settings) == {"Pets": (2, {("pets", "example bank"), ("pets", "example union")})}


@pytest.mark.parametrize("is_copied", [True, False])
def test_a_text_of_another_payee_is_never_overwritten(
    settings: UserSettings, is_copied: bool
) -> None:
    mine = account(settings, "one")
    if is_copied:
        account(settings, "two")
    payee(settings, "Pets", ("pets", OLD), ("shop", OLD), ("books", OLD))
    payee(settings, "Shop", ("shop", NEW))
    books = payee(settings, "Books", ("books", NEW))
    settings.change_payee(books.id, 1, {"is_active": False})

    saved, rename = settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert saved.institution == NEW  # the rest is still saved
    assert [
        (one.payee_name, one.alias.text, one.owner_name, one.owner_is_active) for one in rename.left
    ] == [("Pets", "books", "Books", False), ("Pets", "shop", "Shop", True)]
    pets = {("shop", "example bank"), ("books", "example bank"), ("pets", "example union")}
    assert state(settings) == {
        "Pets": (2, pets | ({("pets", "example bank")} if is_copied else set())),
        "Shop": (1, {("shop", "example union")}),
        "Books": (2, {("books", "example union")}),
    }


def test_the_same_text_with_another_comparison_is_no_conflict(settings: UserSettings) -> None:
    mine = account(settings, "one")
    payee(settings, "Pets", ("example", OLD))
    aliases = (NewAlias(PREFIX, "example", NEW),)
    settings.add_payee(NewPayee("Other", PayeeKind.OTHER, aliases=aliases))

    _, rename = settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert (len(rename.taken), rename.left) == (1, ())


def test_a_text_that_the_payee_has_at_both_banks_stays_once(settings: UserSettings) -> None:
    mine = account(settings, "one")
    payee(settings, "Pets", ("pets", OLD), ("pets", NEW))

    _, rename = settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert (len(rename.taken), len(rename.doubles)) == (0, 1)
    assert state(settings) == {"Pets": (2, {("pets", "example union")})}


def test_a_copy_that_is_there_already_changes_nothing(settings: UserSettings) -> None:
    mine = account(settings, "one")
    account(settings, "two")
    payee(settings, "Pets", ("pets", OLD), ("pets", NEW))
    before = state(settings)

    settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert state(settings) == before


@pytest.mark.parametrize(
    ("old", "change", "unused"),
    [
        (OLD, {"institution": " EXAMPLE  bank "}, 0),
        (OLD, {"institution": ""}, 1),
        (OLD, {"name": "Renamed"}, 0),
        ("", {"institution": NEW}, 0),
    ],
)
def test_other_changes_leave_all_texts_alone(
    settings: UserSettings, old: str, change: dict[str, str], unused: int
) -> None:
    mine = account(settings, "one", old)
    account(settings, "two", "")
    payee(settings, "Pets", ("pets", OLD), ("all", None))
    before = state(settings)

    saved, rename = settings.change_account_with_texts(mine.id, 1, change)  # type: ignore[arg-type]

    assert saved.revision == 2
    assert (rename.taken, rename.doubles, rename.left, rename.unused) == ((), (), (), unused)
    assert not rename.is_copied
    assert state(settings) == before


def test_without_the_choice_the_texts_stay(settings: UserSettings) -> None:
    mine = account(settings, "one")
    payee(settings, "Pets", ("pets", OLD))

    settings.change_account(mine.id, 1, {"institution": NEW})

    assert state(settings) == {"Pets": (1, {("pets", "example bank")})}


# --- All or nothing


@pytest.mark.parametrize("is_copied", [True, False])
@pytest.mark.parametrize("table", ["payee_aliases", "payees"])
def test_an_error_while_taking_texts_along_takes_everything_back(
    tmp_path: Path,
    settings: UserSettings,
    database: sqlite3.Connection,
    is_copied: bool,
    table: str,
) -> None:
    mine = account(settings, "one")
    if is_copied:
        account(settings, "two")
    payee(settings, "Pets", ("a first", OLD), ("b double", OLD), ("b double", NEW))
    payee(settings, "Toys", ("z last", OLD))
    before = (settings.accounts(), settings.payees())
    # Fails at the last text, or when the last payee gets its new revision. The first ones worked.
    is_text = table == "payee_aliases"
    action = "INSERT" if is_copied and is_text else "UPDATE"
    condition = "NEW.text = 'z last'" if is_text else "NEW.name = 'Toys'"
    database.execute(
        f"CREATE TRIGGER forced BEFORE {action} ON {table} WHEN {condition} "
        "BEGIN SELECT RAISE(ABORT, 'forced'); END"
    )

    with pytest.raises(sa.exc.IntegrityError, match="forced"):
        settings.change_account_with_texts(mine.id, 1, {"name": "Renamed", "institution": NEW})

    assert (settings.accounts(), settings.payees()) == before
    # Also in the file, as the next start reads it.
    again = open_settings(tmp_path)
    saved = again.for_user(again.local_user_id)
    assert (saved.accounts(), saved.payees()) == before

    database.execute("DROP TRIGGER forced")
    settings.change_account_with_texts(mine.id, 1, {"institution": NEW})
    assert ("z last", "example union") in state(settings)["Toys"][1]


def test_a_refused_change_leaves_the_texts_alone(settings: UserSettings) -> None:
    mine = account(settings, "one")
    account(settings, "two", "Another Bank")
    payee(settings, "Pets", ("pets", OLD))
    before = (settings.accounts(), settings.payees())

    with pytest.raises(OldRevisionError):
        settings.change_account_with_texts(mine.id, 2, {"institution": NEW})
    with pytest.raises(NameTakenError):
        settings.change_account_with_texts(mine.id, 1, {"institution": NEW, "name": "two"})
    with pytest.raises(AccountNotFoundError):
        settings.change_account_with_texts("unknown", 1, {"institution": NEW})

    assert (settings.accounts(), settings.payees()) == before


def test_the_texts_of_another_user_do_not_count(
    opened: SettingsFile, settings: UserSettings, database: sqlite3.Connection
) -> None:
    mine = account(settings, "one")
    payee(settings, "Pets", ("pets", OLD))
    # The same ids, so that only the user tells them apart.
    database.execute("INSERT INTO users (id) VALUES ('second')")
    for table in ("accounts", "payees", "payee_aliases"):
        columns = [row[1] for row in database.execute(f"PRAGMA table_info({table})")][1:]
        names = ", ".join(f'"{one}"' for one in columns)
        database.execute(
            f"INSERT INTO {table} (user_id, {names}) "  # noqa: S608 - fixed names
            f"SELECT 'second', {names} FROM {table}"
        )
    second = opened.for_user("second")
    account(second, "two")
    before = (second.accounts(), second.payees())

    _, rename = settings.change_account_with_texts(mine.id, 1, {"institution": NEW})

    assert not rename.is_copied
    assert (second.accounts(), second.payees()) == before
    with pytest.raises(AccountNotFoundError):
        settings.try_bank(second.accounts()[1].id, NEW)


# --- Through the API


def add(page: TestClient, path: str, **body: object) -> dict[str, object]:
    answer = page.post(f"/api/v1{path}", json=body)
    assert answer.status_code == 201
    return dict(answer.json())


def api_payee(page: TestClient, name: str, bank: str) -> dict[str, object]:
    text = {"match": "exact", "text": "example pets", "institution": bank}
    return add(page, "/payees", name=name, kind="merchant", aliases=[text])


def api_account(page: TestClient) -> dict[str, object]:
    return add(
        page,
        "/accounts",
        reference_key="example-one",
        name="one",
        institution=OLD,
        currency_code="CAD",
    )


def test_the_page_can_ask_first_and_then_take_the_texts_along(page: TestClient) -> None:
    mine = api_account(page)
    api_payee(page, "Pets", OLD)
    path = f"/api/v1/accounts/{mine['id']}"

    asked = page.post(f"{path}/try-bank", json={"institution": NEW})

    no_categories = {"categories_taken": 0, "categories_left": [], "categories_unused": 0}
    expected = {"taken": 1, "is_copied": False, "left": [], "unused": 0, **no_categories}
    assert (asked.status_code, asked.json()) == (200, expected)
    assert page.post(f"{path}/try-bank", json={"institution": ""}).json() == {
        **expected,
        "taken": 0,
        "unused": 1,
        **no_categories,
    }
    assert page.get("/api/v1/accounts").json() == [mine]
    assert page.get("/api/v1/payees").json()[0]["aliases"][0]["institution"] == "example bank"

    # In the meantime, another tab gives the text to another payee.
    api_payee(page, "Other", NEW)
    changed = page.patch(
        path, json={"institution": NEW, "take_texts": True}, headers={"If-Match": '"1"'}
    )

    left = {
        "payee_name": "Pets",
        "match": "exact",
        "text": "example pets",
        "owner_name": "Other",
        "owner_is_active": True,
    }
    assert changed.status_code == 200
    assert changed.json() == {
        **mine,
        "institution": NEW,
        "revision": 2,
        "texts": {**expected, "taken": 0, "left": [left]},
    }


def test_the_answer_counts_texts_that_are_at_the_new_bank_already(page: TestClient) -> None:
    mine = api_account(page)
    texts = [{"match": "exact", "text": "pets", "institution": bank} for bank in (OLD, NEW)]
    texts.append({"match": "exact", "text": "books", "institution": OLD})
    add(page, "/payees", name="Pets", kind="merchant", aliases=texts)

    asked = page.post(f"/api/v1/accounts/{mine['id']}/try-bank", json={"institution": NEW})

    assert asked.json()["taken"] == 2


def test_without_the_choice_the_answer_has_no_texts(page: TestClient) -> None:
    mine = api_account(page)
    path = f"/api/v1/accounts/{mine['id']}"

    for number, more in enumerate(({}, {"take_texts": False}), 1):
        answer = page.patch(
            path, json={"institution": NEW, **more}, headers={"If-Match": f'"{number}"'}
        )
        assert (answer.status_code, "texts" in answer.json()) == (200, False)


def test_wrong_requests_change_nothing(page: TestClient) -> None:
    mine = api_account(page)
    path = f"/api/v1/accounts/{mine['id']}"
    match = {"If-Match": '"1"'}

    assert page.post(f"{path}/try-bank", json={}).status_code == 422
    assert page.post(f"{path}/try-bank", json={"institution": "a\nb"}).status_code == 422
    unknown = page.post("/api/v1/accounts/unknown/try-bank", json={"institution": NEW})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")
    assert page.patch(path, json={"take_texts": 1}, headers=match).status_code == 422
    assert page.get("/api/v1/accounts").json() == [mine]


def test_open_rows_keep_their_payee_and_their_number(
    page: TestClient, local_settings: UserSettings
) -> None:
    """FIN-30."""
    mine = str(api_account(page)["id"])
    api_payee(page, "Pets", OLD)
    session = new_session(local_settings)
    content = b"Date,Transaction Details,Funds Out,Funds In\n10/02/2026,EXAMPLE PETS,3.50,\n"
    opened = session.open("a.csv", content)
    session.set_account(opened.files[0].file.id, mine, opened.revision)
    before = (session.names_without_payee(), session.numbered_rows())
    assert before[0].names == ()

    local_settings.change_account_with_texts(mine, 1, {"institution": NEW})

    assert (session.names_without_payee(), session.numbered_rows()) == before
