"""The user's own bank layouts: saved, changed, switched off and used (M2-03). All invented."""

import json
import sqlite3
import traceback
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.profile_files import load_import_profiles
from transaction_classification.adapters.settings_file import FILE_NAME, UserSettings, open_settings
from transaction_classification.application.layouts import (
    BuiltInLayoutError,
    KeyChangedError,
    Layouts,
)
from transaction_classification.application.profiles import ImportProfile
from transaction_classification.application.session import LayoutDoesNotFitError, Session
from transaction_classification.application.settings import (
    LayoutKeyTakenError,
    LayoutNameTakenError,
    LayoutNotFoundError,
    OldRevisionError,
)
from transaction_classification.main import PACKS_FOLDER

SHIPPED = load_import_profiles(PACKS_FOLDER)
PATH = "/api/v1/import-profiles"
CARD: dict[str, Any] = {
    "schema_version": 1,
    "key": "example-card",
    "name": "Example Card",
    "format_key": "csv",
    "delimiter": ";",
    "decimal_character": ",",
    # Some banks end the header with a delimiter. The column without a name is not used.
    "header": ["Tag", "Text", "Betrag", ""],
    "columns": {
        "transaction_date": {"name": "Tag", "format": "DD.MM.YYYY"},
        "original_description": {"name": "Text"},
        "amount": {"name": "Betrag", "money_out": "positive"},
    },
}
CARD_FILE = "Tag;Text;Betrag;\n01.02.2026;CAFÉ;12,50;\n02.02.2026;REFUND;-2,00;\n".encode()


def card(**changes: object) -> ImportProfile:
    return ImportProfile.model_validate({**CARD, **changes})


@pytest.fixture
def layouts(local_settings: UserSettings) -> Layouts:
    return Layouts(local_settings, SHIPPED)


# --- Saving in the settings file


def test_a_saved_layout_survives_a_restart(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    layouts = Layouts(opened.for_user(opened.local_user_id), SHIPPED)

    saved = layouts.add(card())

    assert (saved.key, saved.name, saved.version, saved.revision) == (
        "example-card",
        "Example Card",
        1,
        1,
    )
    assert (saved.is_builtin, saved.is_active, saved.profile) == (False, True, card())
    reopened = open_settings(tmp_path)
    again = Layouts(reopened.for_user(reopened.local_user_id), SHIPPED).all()
    assert [one.key for one in again] == [*sorted(one.key for one in SHIPPED), "example-card"]
    assert again[-1] == saved


def test_a_change_is_a_new_version_and_old_versions_stay(
    tmp_path: Path, layouts: Layouts, local_settings: UserSettings
) -> None:
    layouts.add(card())

    renamed = layouts.change("example-card", 1, profile=card(name="Example Visa"))
    off = layouts.change("example-card", 2, is_active=False)

    assert (renamed.name, renamed.version, renamed.revision) == ("Example Visa", 2, 2)
    assert (off.name, off.version, off.revision, off.is_active) == ("Example Visa", 2, 3, False)
    assert off.profile == card(name="Example Visa")


def test_saved_versions_never_change(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    Layouts(opened.for_user(opened.local_user_id), SHIPPED).add(card())

    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        for change in (
            "UPDATE import_profile_versions SET definition = '{}'",
            "UPDATE import_profile_versions SET version = 2",
            "UPDATE import_profiles SET key = 'other-key'",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="never change"):
                connection.execute(change)


@pytest.mark.parametrize(
    "change",
    [
        "INSERT INTO import_profiles VALUES ('{user}', 'Upper', 'A', 1, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', 'a b', 'A', 1, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', '', 'A', 1, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', 'new', ' A', 1, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', 'new', '', 1, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', 'new', 'A', 2, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', 'new', 'A', 1, 0, 'bank')",
        "INSERT INTO import_profiles VALUES ('nobody', 'new', 'A', 1, 1, 'bank')",
        "INSERT INTO import_profiles VALUES ('{user}', 'new', 'A', 1, 1, 'other')",
        "INSERT INTO import_profiles VALUES ('{user}', 'new', 'A', 1, 1, NULL)",
        "UPDATE import_profiles SET kind = 'history'",
        "INSERT INTO import_profile_versions VALUES ('{user}', 'example-card', 0, '{{}}')",
        "INSERT INTO import_profile_versions VALUES ('{user}', 'example-card', 3, 'no json')",
        "INSERT INTO import_profile_versions VALUES ('{user}', 'example-card', 3, '[]')",
        "INSERT INTO import_profile_versions VALUES ('{user}', 'unknown', 1, '{{}}')",
        "INSERT INTO import_profile_versions VALUES ('nobody', 'example-card', 3, '{{}}')",
    ],
)
def test_the_database_refuses_wrong_layouts(tmp_path: Path, change: str) -> None:
    opened = open_settings(tmp_path)
    Layouts(opened.for_user(opened.local_user_id), SHIPPED).add(card())

    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(change.format(user=opened.local_user_id))


def test_one_user_neither_sees_nor_changes_the_layouts_of_another(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("INSERT INTO users (id) VALUES ('second-user')")
    first = Layouts(opened.for_user(opened.local_user_id), SHIPPED)
    second = Layouts(opened.for_user("second-user"), SHIPPED)
    first.add(card())

    assert [one.key for one in second.all()] == [one.key for one in first.all()][:-1]
    with pytest.raises(LayoutNotFoundError):
        second.change("example-card", 1, is_active=False)
    # The same key belongs to someone else. Versions are counted for each user.
    theirs = second.add(card(name="Their Card"))
    newer = first.change("example-card", 1, profile=card(name="My Card"))

    assert first.all()[len(SHIPPED) :] == [newer]
    assert second.all()[len(SHIPPED) :] == [theirs]
    assert (newer.version, theirs.version) == (2, 1)


# --- What can be saved


@pytest.mark.parametrize(
    ("profile", "error"),
    [
        (card(), LayoutKeyTakenError),
        (card(name="Another"), LayoutKeyTakenError),
        (card(key="another"), LayoutNameTakenError),
        (card(key="another", name=" example CARD "), LayoutNameTakenError),
        (card(key="simplii-bank-csv", name="Another"), LayoutKeyTakenError),
        (card(key="another", name="usaa"), LayoutNameTakenError),
    ],
)
def test_a_key_or_name_is_used_once(
    layouts: Layouts, profile: ImportProfile, error: type[Exception]
) -> None:
    layouts.add(card())

    with pytest.raises(error) as raised:
        layouts.add(profile)

    assert "xample" not in "".join(traceback.format_exception(raised.value))
    assert len(layouts.all()) == len(SHIPPED) + 1


def test_a_new_version_cannot_take_another_name(layouts: Layouts) -> None:
    layouts.add(card())
    other = layouts.add(card(key="other", name="Other"))

    for name in ("example card", "Simplii"):
        with pytest.raises(LayoutNameTakenError):
            layouts.change("other", 1, profile=card(key="other", name=name))

    assert layouts.all()[-1] == other


def test_shipped_layouts_and_keys_cannot_be_changed(layouts: Layouts) -> None:
    layouts.add(card())

    with pytest.raises(BuiltInLayoutError):
        layouts.change("usaa-bank-csv", 1, is_active=False)
    with pytest.raises(KeyChangedError):
        layouts.change("example-card", 1, profile=card(key="other"))
    with pytest.raises(OldRevisionError):
        layouts.change("example-card", 2, is_active=False)
    with pytest.raises(LayoutNotFoundError):
        layouts.change("unknown", 1, is_active=False)

    assert layouts.all()[-1].revision == 1


def test_a_saved_layout_that_breaks_a_newer_rule_is_shown_but_not_used(
    tmp_path: Path,
) -> None:
    opened = open_settings(tmp_path)
    settings = opened.for_user(opened.local_user_id)
    settings.add_layout("example-card", "Example Card", json.dumps({**CARD, "header": ["5.00"]}))
    settings.add_layout("other-key", "Other", json.dumps(CARD))  # its key is another one

    layouts = Layouts(settings, SHIPPED)

    assert [(one.key, one.profile) for one in layouts.all()[-2:]] == [
        ("example-card", None),
        ("other-key", None),
    ]
    assert layouts.to_recognize() == SHIPPED


# --- Opening files with them


def open_card_file(session: Session) -> str | None:
    file = session.open("card.csv", CARD_FILE).files[-1]
    return file.file.profile.key if file.file.profile else None


def test_a_file_is_recognized_with_a_layout_saved_a_moment_ago(
    local_settings: UserSettings, layouts: Layouts
) -> None:
    session = Session(local_settings, CsvReader(), layouts, WRITERS)
    assert open_card_file(session) is None

    layouts.add(card())

    assert open_card_file(session) == "example-card"


def test_a_switched_off_layout_is_not_used(local_settings: UserSettings, layouts: Layouts) -> None:
    session = Session(local_settings, CsvReader(), layouts, WRITERS)
    layouts.add(card())
    layouts.add(card(key="twin", name="Twin"))
    assert open_card_file(session) is None  # two layouts fit, so the program does not choose
    assert [one.key for one in session.state().files[0].file.choices] == ["example-card", "twin"]

    layouts.change("twin", 1, is_active=False)

    assert open_card_file(session) == "example-card"


def test_a_layout_switched_off_meanwhile_cannot_be_chosen(
    local_settings: UserSettings, layouts: Layouts
) -> None:
    session = Session(local_settings, CsvReader(), layouts, WRITERS)
    layouts.add(card())
    layouts.add(card(key="twin", name="Twin"))
    open_card_file(session)
    (file,) = session.state().files
    layouts.change("twin", 1, is_active=False)

    with pytest.raises(LayoutDoesNotFitError):
        session.change(file.file.id, session.state().revision, profile_key="twin")

    state = session.change(file.file.id, session.state().revision, profile_key="example-card")
    assert open_card_file(session) == "example-card"
    assert state.files[0].file.profile == card()


def test_an_open_file_keeps_its_version(local_settings: UserSettings, layouts: Layouts) -> None:
    session = Session(local_settings, CsvReader(), layouts, WRITERS)
    layouts.add(card())
    open_card_file(session)

    layouts.change("example-card", 1, profile=card(name="Renamed"))
    layouts.change("example-card", 2, is_active=False)

    (file,) = session.state().files
    assert file.file.profile == card()


# --- The API


def test_the_page_adds_changes_and_switches_off_a_layout(page: TestClient) -> None:
    listed = page.get(PATH).json()
    assert [(one["key"], one["is_builtin"], one["revision"]) for one in listed] == [
        ("simplii-bank-csv", True, None),
        ("usaa-bank-csv", True, None),
    ]
    assert listed[1]["definition"]["columns"]["status"]["import"] == ["Posted"]

    added = page.post(PATH, json={"definition": CARD})
    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    expected = {
        "key": "example-card",
        "name": "Example Card",
        "version": 1,
        "is_builtin": False,
        "is_active": True,
        "revision": 1,
        "definition": added.json()["definition"],
    }
    assert added.json() == expected
    assert ImportProfile.model_validate(added.json()["definition"]) == card()

    changed = page.patch(
        f"{PATH}/example-card",
        json={"definition": {**CARD, "name": "Example Visa"}},
        headers={"If-Match": '"1"'},
    )
    off = page.patch(f"{PATH}/example-card", json={"is_active": False}, headers={"If-Match": '"2"'})

    assert changed.json()["version"] == 2
    assert off.headers["etag"] == '"3"'
    assert off.json() == {
        **expected,
        "name": "Example Visa",
        "version": 2,
        "is_active": False,
        "revision": 3,
        "definition": changed.json()["definition"],
    }
    assert page.get(PATH).json()[-1] == off.json()


@pytest.mark.parametrize(
    ("path", "body", "headers", "status", "code"),
    [
        ("", {"definition": {**CARD, "key": "usaa-bank-csv"}}, {}, 409, "LAYOUT_KEY_TAKEN"),
        (
            "",
            {"definition": {**CARD, "key": "other", "name": "Simplii"}},
            {},
            409,
            "LAYOUT_NAME_TAKEN",
        ),
        (
            "",
            {"definition": {**CARD, "header": ["PRIVATE 12.34", *CARD["header"]]}},
            {},
            422,
            "INVALID_INPUT",
        ),
        ("", {"definition": CARD, "is_active": True}, {}, 422, "INVALID_INPUT"),
        ("", {}, {}, 422, "INVALID_INPUT"),
        ("/usaa-bank-csv", {"is_active": False}, {"If-Match": '"1"'}, 409, "BUILT_IN_LAYOUT"),
        ("/unknown", {"is_active": False}, {"If-Match": '"1"'}, 404, "NOT_FOUND"),
        ("/example-card", {"is_active": False}, {}, 428, "MISSING_REVISION"),
        ("/example-card", {"is_active": False}, {"If-Match": '"2"'}, 412, "OLD_REVISION"),
        ("/example-card", {}, {"If-Match": '"1"'}, 422, "INVALID_INPUT"),
        ("/example-card", {"is_active": "no"}, {"If-Match": '"1"'}, 422, "INVALID_INPUT"),
        (
            "/example-card",
            {"definition": {**CARD, "key": "other"}},
            {"If-Match": '"1"'},
            422,
            "INVALID_INPUT",
        ),
    ],
)
def test_wrong_changes_are_refused_and_not_repeated(
    page: TestClient,
    path: str,
    body: dict[str, Any],
    headers: dict[str, str],
    status: int,
    code: str,
) -> None:
    page.post(PATH, json={"definition": CARD})
    before = page.get(PATH).json()

    method = page.patch if path else page.post
    answer = method(f"{PATH}{path}", json=body, headers=headers)

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert "PRIVATE" not in answer.text
    assert page.get(PATH).json() == before


def test_layouts_cannot_be_deleted(page: TestClient) -> None:
    page.post(PATH, json={"definition": CARD})

    assert page.delete(f"{PATH}/example-card").status_code == 405
