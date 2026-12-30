"""The user's own target profiles: saved, changed, switched off and used (M5-05). All invented."""

import json
import sqlite3
import traceback
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.profile_files import load_target_profiles
from transaction_classification.adapters.settings_file import FILE_NAME, UserSettings, open_settings
from transaction_classification.application.own_targets import (
    BuiltInTargetError,
    FixedInTargetError,
    NotTestedError,
    Targets,
)
from transaction_classification.application.settings import (
    OldRevisionError,
    TargetKeyTakenError,
    TargetNameTakenBySwitchedOffError,
    TargetNameTakenError,
    TargetNotFoundError,
)
from transaction_classification.application.targets import TargetProfile
from transaction_classification.main import PACKS_FOLDER

from .test_export import SESSION, preview
from .test_export_address import one_shop
from .test_targets import QIF, SECOND, changed

SHIPPED = load_target_profiles(PACKS_FOLDER)
PATH = "/api/v1/target-profiles"
OWN: dict[str, Any] = {**SECOND, "tested_versions": []}


def own(**changes: object) -> TargetProfile:
    return TargetProfile.model_validate({**OWN, **changes})


@pytest.fixture
def targets(local_settings: UserSettings) -> Targets:
    return Targets(local_settings, SHIPPED)


# --- Saving in the settings file (DB-03)


def test_a_saved_profile_survives_a_restart(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)

    saved = Targets(opened.for_user(opened.local_user_id), SHIPPED).add(own())

    assert (saved.key, saved.program, saved.format, saved.version, saved.revision) == (
        "example-budget",
        "Example Budget",
        "csv",
        1,
        1,
    )
    assert (saved.is_builtin, saved.is_active, saved.profile) == (False, True, own())
    reopened = open_settings(tmp_path)
    again = Targets(reopened.for_user(reopened.local_user_id), SHIPPED)
    assert [one.key for one in again.all()] == [*(one.key for one in SHIPPED), "example-budget"]
    assert again.all()[-1] == saved
    assert again.to_use("example-budget").profile == own()


@pytest.mark.parametrize("shipped", SHIPPED, ids=lambda one: one.key)
def test_every_shipped_profile_can_be_copied(targets: Targets, shipped: TargetProfile) -> None:
    copy = shipped.model_copy(update={"key": "a-copy", "program": "A copy", "tested_versions": ()})

    targets.add(copy)

    assert targets.to_use("a-copy").profile == copy
    assert targets.to_use(shipped.key).profile == shipped


def test_a_change_is_a_new_version(targets: Targets) -> None:
    targets.add(own())

    renamed = targets.change("example-budget", 1, profile=own(program="My Budget"))
    off = targets.change("example-budget", 2, is_active=False)

    assert (renamed.program, renamed.version, renamed.revision) == ("My Budget", 2, 2)
    assert (off.version, off.revision, off.is_active) == (2, 3, False)
    assert off.profile == own(program="My Budget")


def test_saved_versions_keys_and_formats_never_change(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    Targets(opened.for_user(opened.local_user_id), SHIPPED).add(own())

    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        for change in (
            "UPDATE target_profile_versions SET definition = '{}'",
            "UPDATE target_profile_versions SET version = 2",
            "UPDATE target_profiles SET key = 'other-key'",
            "UPDATE target_profiles SET format = 'qif'",
        ):
            with pytest.raises(sqlite3.IntegrityError, match="never change"):
                connection.execute(change)


@pytest.mark.parametrize(
    "change",
    [
        "INSERT INTO target_profiles VALUES ('{user}', 'Upper', 'A', 'a', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', '', 'A', 'a', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', ' A', 'a', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', '', 'a', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', '', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', 'a ', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', 'a', '', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', 'a', 'CSV', 1, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', 'a', 'csv', 2, 1)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', 'a', 'csv', 1, 0)",
        "INSERT INTO target_profiles VALUES ('{user}', 'new', 'A', 'example budget', 'csv', 1, 1)",
        "INSERT INTO target_profiles VALUES ('nobody', 'new', 'A', 'a', 'csv', 1, 1)",
        "INSERT INTO target_profile_versions VALUES ('{user}', 'example-budget', 0, '{{}}')",
        "INSERT INTO target_profile_versions VALUES ('{user}', 'example-budget', 3, 'no json')",
        "INSERT INTO target_profile_versions VALUES ('{user}', 'example-budget', 3, '[]')",
        "INSERT INTO target_profile_versions VALUES ('{user}', 'unknown', 1, '{{}}')",
        "INSERT INTO target_profile_versions VALUES ('nobody', 'example-budget', 3, '{{}}')",
    ],
)
def test_the_database_refuses_wrong_profiles(tmp_path: Path, change: str) -> None:
    opened = open_settings(tmp_path)
    Targets(opened.for_user(opened.local_user_id), SHIPPED).add(own())

    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(change.format(user=opened.local_user_id))


def test_one_user_neither_sees_nor_changes_the_profiles_of_another(tmp_path: Path) -> None:
    opened = open_settings(tmp_path)
    with closing(sqlite3.connect(tmp_path / FILE_NAME, autocommit=True)) as connection:
        connection.execute("INSERT INTO users (id) VALUES ('second-user')")
    first = Targets(opened.for_user(opened.local_user_id), SHIPPED)
    second = Targets(opened.for_user("second-user"), SHIPPED)
    first.add(own())

    assert len(second.all()) == len(SHIPPED)
    with pytest.raises(TargetNotFoundError):
        second.to_use("example-budget")
    for change in ({"is_active": False}, {"profile": own()}):
        with pytest.raises(TargetNotFoundError):
            second.change("example-budget", 1, **change)
    # The same key and name belong to someone else. Versions are counted for each user.
    theirs = second.add(own())
    newer = first.change("example-budget", 1, profile=own(program="My Budget"))

    assert first.all()[len(SHIPPED) :] == [newer]
    assert second.all()[len(SHIPPED) :] == [theirs]
    assert (newer.version, theirs.version) == (2, 1)


# --- What can be saved


@pytest.mark.parametrize(
    ("profile", "error"),
    [
        (own(), TargetKeyTakenError),
        (own(program="Another"), TargetKeyTakenError),
        (own(key="mmex-csv", program="Another"), TargetKeyTakenError),
        (own(key="another"), TargetNameTakenError),
        (own(key="another", program=" example  BUDGET "), TargetNameTakenError),
        (own(key="another", program="money  manager EX"), TargetNameTakenError),
    ],
)
def test_a_key_or_name_is_used_once(
    targets: Targets, profile: TargetProfile, error: type[Exception]
) -> None:
    targets.add(own())

    with pytest.raises(error) as raised:
        targets.add(profile)

    assert "xample" not in "".join(traceback.format_exception(raised.value))
    assert len(targets.all()) == len(SHIPPED) + 1


def test_a_name_can_be_used_once_for_each_format(targets: Targets) -> None:
    targets.add(own())
    assert QIF["program"] == OWN["program"]

    targets.add(TargetProfile.model_validate(QIF))

    assert [one.format for one in targets.all()[-2:]] == ["csv", "qif"]


@pytest.mark.parametrize("program", ["Example\u200bBudget", "Example\u00a0Budget", "A\nB"])
def test_a_name_with_an_unseen_character_is_refused(program: str) -> None:
    """Otherwise two names that look the same could both be saved."""
    with pytest.raises(ValueError, match="invisible"):
        own(program=program)


def test_a_new_version_cannot_take_another_name(targets: Targets) -> None:
    targets.add(own())
    other = targets.add(own(key="other", program="Other"))

    for name in ("example  budget", "MONEY MANAGER EX"):
        with pytest.raises(TargetNameTakenError):
            targets.change("other", 1, profile=own(key="other", program=name))

    assert targets.all()[-1] == other
    # Its own name in another way of writing is no conflict.
    assert targets.change("other", 1, profile=own(key="other", program="OTHER")).program == "OTHER"


def test_a_name_taken_by_a_switched_off_profile_is_told_apart(targets: Targets) -> None:
    """The user does not find that name among the programs of the page Export."""
    targets.add(own())
    targets.add(own(key="other", program="Other"))
    targets.change("example-budget", 1, is_active=False)

    with pytest.raises(TargetNameTakenBySwitchedOffError):
        targets.add(own(key="another", program="EXAMPLE  budget"))
    with pytest.raises(TargetNameTakenBySwitchedOffError):
        targets.change("other", 1, profile=own(key="other"))
    # The other format has names of its own, and a profile never stands in its own way.
    targets.add(TargetProfile.model_validate(QIF))
    assert targets.change("example-budget", 2, profile=own()).version == 2


def test_what_is_fixed_cannot_be_changed(targets: Targets) -> None:
    targets.add(own())

    with pytest.raises(BuiltInTargetError):
        targets.change("mmex-qif", 1, is_active=False)
    with pytest.raises(FixedInTargetError):
        targets.change("example-budget", 1, profile=own(key="other"))
    qif = TargetProfile.model_validate({**QIF, "key": "example-budget"})
    with pytest.raises(FixedInTargetError):
        targets.change("example-budget", 1, profile=qif)
    with pytest.raises(OldRevisionError):
        targets.change("example-budget", 2, is_active=False)
    with pytest.raises(TargetNotFoundError):
        targets.change("unknown", 1, is_active=False)

    assert targets.all()[-1].revision == 1


def test_an_own_profile_is_never_called_tested(targets: Targets) -> None:
    with pytest.raises(NotTestedError):
        targets.add(own(tested_versions=["1.0"]))
    targets.add(own())
    with pytest.raises(NotTestedError):
        targets.change("example-budget", 1, profile=own(tested_versions=["1.0"]))

    assert targets.all()[-1].version == 1


def test_a_saved_profile_that_cannot_be_used_is_only_listed(local_settings: UserSettings) -> None:
    for key, definition in {
        "a-newer-rule": {**OWN, "key": "a-newer-rule", "options": {}},
        "b-other-key": OWN,
        "c-other-format": {**QIF, "key": "c-other-format"},
        "d-tested": {**OWN, "key": "d-tested", "tested_versions": ["1.0"]},
    }.items():
        local_settings.add_target(key, key, "csv", json.dumps(definition))

    targets = Targets(local_settings, SHIPPED)

    assert [one.profile for one in targets.all()[-4:]] == [None] * 4
    for one in targets.all()[-4:]:
        with pytest.raises(TargetNotFoundError):
            targets.to_use(one.key)


# --- Where a copy comes from, and whether its steps are still to be checked

NOTES: dict[str, Any] = {"copied_from": "Example Original", "steps_to_check": True}


def test_both_notes_are_optional_and_are_saved(
    targets: Targets, local_settings: UserSettings
) -> None:
    local_settings.add_target("older", "Older", "csv", json.dumps({**OWN, "key": "older"}))

    older = targets.to_use("older").profile
    targets.add(own(**NOTES))
    copy = targets.to_use("example-budget").profile

    assert (older.copied_from, older.steps_to_check) == (None, False)
    assert (copy.copied_from, copy.steps_to_check) == ("Example Original", True)


@pytest.mark.parametrize("wrong", [{"copied_from": "A\u200bB"}, {"steps_to_check": "yes"}])
def test_wrong_notes_are_refused(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="1 validation error"):
        own(**wrong)


@pytest.mark.parametrize("shipped", SHIPPED, ids=lambda one: one.key)
def test_a_shipped_profile_has_neither_note(shipped: TargetProfile) -> None:
    assert not {"copied_from", "steps_to_check"} & shipped.model_fields_set


def test_the_notes_change_neither_the_file_nor_what_was_saved(
    page: TestClient, ready: dict[str, Any]
) -> None:
    before = save(page, ready)
    rows = page.get(SESSION).json()

    switch(page, {"definition": {**OWN, **NOTES}})

    after = page.get(SESSION).json()
    assert after == rows
    assert save(page, preview(page, OWN["key"])).content == before.content


# --- The addresses


def test_the_page_adds_changes_and_switches_off_a_profile(page: TestClient) -> None:
    added = page.post(PATH, json={"definition": OWN})
    assert (added.status_code, added.headers["etag"]) == (201, '"1"')
    expected = {
        "key": "example-budget",
        "program": "Example Budget",
        "format": "csv",
        "version": 1,
        "is_builtin": False,
        "is_active": True,
        "revision": 1,
        "definition": own().model_dump(mode="json"),
    }
    assert added.json() == expected

    renamed = {**OWN, "program": "My Budget"}
    path = f"{PATH}/example-budget"
    newer = page.patch(path, json={"definition": renamed}, headers={"If-Match": '"1"'})
    off = page.patch(path, json={"is_active": False}, headers={"If-Match": '"2"'})

    assert newer.json()["version"] == 2
    assert off.headers["etag"] == '"3"'
    assert off.json() == {
        **expected,
        "program": "My Budget",
        "version": 2,
        "is_active": False,
        "revision": 3,
        "definition": newer.json()["definition"],
    }
    assert page.get(PATH).json()[-1] == off.json()


@pytest.mark.parametrize(
    ("path", "body", "headers", "status", "code"),
    [
        ("", {"definition": {**OWN, "key": "mmex-qif"}}, {}, 409, "TARGET_KEY_TAKEN"),
        ("", {"definition": {**OWN, "key": "other"}}, {}, 409, "TARGET_NAME_TAKEN"),
        (
            "",
            {"definition": {**OWN, "key": "other", "program": "PRIVATE", "tested_versions": ["1"]}},
            {},
            422,
            "INVALID_INPUT",
        ),
        (
            "",
            {"definition": {**OWN, "key": "other", "PRIVATE": "eval('1')"}},
            {},
            422,
            "INVALID_INPUT",
        ),
        ("", {}, {}, 422, "INVALID_INPUT"),
        ("/mmex-qif", {"is_active": False}, {"If-Match": '"1"'}, 409, "BUILT_IN_TARGET"),
        ("/unknown", {"is_active": False}, {"If-Match": '"1"'}, 404, "NOT_FOUND"),
        ("/example-budget", {"is_active": False}, {}, 428, "MISSING_REVISION"),
        ("/example-budget", {"is_active": False}, {"If-Match": '"2"'}, 412, "OLD_REVISION"),
        ("/example-budget", {}, {"If-Match": '"1"'}, 422, "INVALID_INPUT"),
        ("/example-budget", {"is_active": "no"}, {"If-Match": '"1"'}, 422, "INVALID_INPUT"),
        (
            "/example-budget",
            {"definition": {**OWN, "key": "other"}},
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
    page.post(PATH, json={"definition": OWN})
    before = page.get(PATH).json()

    answer = (page.patch if path else page.post)(f"{PATH}{path}", json=body, headers=headers)

    assert (answer.status_code, answer.json()["code"]) == (status, code)
    assert "PRIVATE" not in answer.text
    assert page.get(PATH).json() == before


def test_profiles_cannot_be_deleted(page: TestClient) -> None:
    page.post(PATH, json={"definition": OWN})

    assert page.delete(f"{PATH}/example-budget").status_code == 405


# --- The file is what was checked


def switch(
    page: TestClient, body: dict[str, Any], revision: int = 1, key: str = OWN["key"]
) -> None:
    match = {"If-Match": f'"{revision}"'}
    assert page.patch(f"{PATH}/{key}", json=body, headers=match).is_success


@pytest.fixture
def ready(page: TestClient, accounts: dict[str, str]) -> dict[str, Any]:
    """Return the check for the own profile. One row is ready, so a file can be written."""
    page.post(PATH, json={"definition": OWN})
    one_shop(page, accounts["chequing"])
    checked = preview(page, OWN["key"])
    assert (checked["stopped_by"], checked["entries"]) == ([], 1)
    return checked


def save(page: TestClient, checked: dict[str, Any], **changes: object) -> Any:  # noqa: ANN401
    body = {
        "target_profile": OWN["key"],
        "target_revision": checked["target_revision"],
        **changes,
    }
    match = {"If-Match": f'"{checked["revision"]}"'}
    return page.post(f"{SESSION}/export", json=body, headers=match)


@pytest.mark.parametrize(
    "change",
    [
        {"definition": changed(OWN, options={"decimal_character": "."})},
        {"definition": changed(OWN, program="Renamed")},
        {"definition": changed(OWN, options={"delimiter": ","}), "is_active": True},
    ],
)
def test_after_a_change_in_another_tab_the_export_is_refused(
    page: TestClient, ready: dict[str, Any], change: dict[str, Any]
) -> None:
    """Both tabs have the same cookie. The second one saves the profile after the check."""
    switch(page, change)

    refused = save(page, ready)

    assert (refused.status_code, refused.json()["code"]) == (412, "OLD_REVISION")
    again = preview(page, OWN["key"])
    assert (ready["target_revision"], again["target_revision"]) == (1, 2)
    assert save(page, again).status_code == 200


def test_a_switched_off_profile_writes_no_file(page: TestClient, ready: dict[str, Any]) -> None:
    switch(page, {"is_active": False})

    refused = save(page, ready)

    assert (refused.status_code, refused.json()["code"]) == (404, "NOT_FOUND")
    switch(page, {"is_active": True}, 2)
    # On again, but nobody has checked what it says now.
    assert save(page, ready).status_code == 412
    assert save(page, preview(page, OWN["key"])).status_code == 200


def test_a_change_of_another_profile_does_not_matter(
    page: TestClient, ready: dict[str, Any]
) -> None:
    page.post(PATH, json={"definition": {**QIF, "key": "other"}})
    switch(page, {"definition": {**QIF, "key": "other", "program": "Renamed"}}, 1, "other")
    switch(page, {"is_active": False}, 2, "other")

    assert save(page, ready).status_code == 200


def test_the_review_stays_as_it_is_when_a_profile_changes(
    page: TestClient, ready: dict[str, Any]
) -> None:
    """A profile cannot change a row, so an open review is not old."""
    switch(page, {"definition": changed(OWN, program="Renamed")})
    switch(page, {"is_active": False}, 2)

    assert page.get(SESSION).json()["revision"] == ready["revision"]
    match = {"If-Match": f'"{ready["revision"]}"'}
    assert page.post(f"{SESSION}/undo", headers=match).is_success


def test_an_own_profile_needs_the_revision_that_was_checked(
    page: TestClient, ready: dict[str, Any]
) -> None:
    for wrong in (None, 0, 2):
        assert save(page, ready, target_revision=wrong).status_code == 412
    body = {"target_profile": OWN["key"]}
    match = {"If-Match": f'"{ready["revision"]}"'}
    assert page.post(f"{SESSION}/export", json=body, headers=match).status_code == 412


def test_a_shipped_profile_has_no_revision(page: TestClient, ready: dict[str, Any]) -> None:
    checked = preview(page)

    assert checked["target_revision"] is None
    assert checked["revision"] == ready["revision"]
    assert save(page, checked, target_profile="mmex-qif").status_code == 200
    # The check of another profile is not enough.
    assert save(page, ready, target_profile="mmex-qif").status_code == 412


def test_the_page_learns_that_the_name_belongs_to_a_switched_off_profile(page: TestClient) -> None:
    page.post(PATH, json={"definition": OWN})
    switch(page, {"is_active": False})

    answer = page.post(PATH, json={"definition": {**OWN, "key": "other"}})

    assert (answer.status_code, answer.json()["code"]) == (409, "TARGET_NAME_TAKEN_BY_SWITCHED_OFF")
    assert "Example" not in answer.text
