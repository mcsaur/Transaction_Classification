"""The preview of a target profile, with invented entries (M5-05). All programs are invented."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.profile_files import load_target_profiles
from transaction_classification.application.target_preview import preview_target
from transaction_classification.application.targets import TargetProfile
from transaction_classification.main import PACKS_FOLDER

from .test_targets import QIF, SECOND, changed

PREVIEW = "/api/v1/target-profiles/preview"


def text_of(definition: dict[str, Any]) -> str:
    found = preview_target(definition, WRITERS)
    assert found.problems == ()
    assert found.text is not None
    return found.text


def test_a_csv_file_looks_as_its_profile_says() -> None:
    assert text_of(SECOND).splitlines() == [
        "Betrag;Konto;Tag;Kategorie;Name",
        "4,50;Example Checking;02.10.2026;Food > Coffee/Tea;Example Café",
        "1234,50;Example Checking;02.10.2026;Home > Furniture;Example Furniture",
        "-34,50;Example Checking;31.10.2026;Home > Furniture;Example Furniture",
        "200,00;Example Checking;31.10.2026;Transfer > Own Accounts;Example Savings",
        "-200,00;Example Savings;31.10.2026;Transfer > Own Accounts;Example Checking",
    ]


def test_a_qif_file_has_a_linked_transfer_only_if_the_program_links_them() -> None:
    linked = text_of(QIF)
    unlinked = text_of(changed(QIF, can={"linked_transfers": "none"}))

    assert "L[Example Savings]" in linked
    assert linked.count("\r\n^") == 1 + 4  # the account and its entries
    assert "[Example" not in unlinked
    assert unlinked.count("\r\n^") == 2 + 5
    assert "D10/31/2026" in linked


def test_a_character_of_a_category_is_replaced() -> None:
    style = {"separator": ":", "replace": {"/": "-"}}

    assert "LFood:Coffee-Tea" in text_of(changed(QIF, options={"category_style": style}))


def test_a_file_with_one_account_shows_one() -> None:
    without = [one for one in SECOND["options"]["columns"] if one["content"] != "account"]
    text = text_of(changed(SECOND, options={"accounts_per_file": "one", "columns": without}))

    assert len(text.splitlines()) == 1 + 4


def test_what_could_run_as_a_formula_is_a_text_in_the_preview_too() -> None:
    general = next(one for one in load_target_profiles(PACKS_FOLDER) if one.key == "general-csv")

    assert ",'=EXAMPLE CAFÉ 12\r\n" in text_of(general.model_dump(mode="json"))


@pytest.mark.parametrize("shipped", load_target_profiles(PACKS_FOLDER), ids=lambda one: one.key)
def test_every_shipped_profile_has_a_preview(shipped: TargetProfile) -> None:
    assert "Example Café" in text_of(shipped.model_dump(mode="json"))


def test_the_page_gets_the_preview_and_nothing_is_saved(page: TestClient) -> None:
    before = page.get("/api/v1/target-profiles").json()
    unnamed = {key: value for key, value in QIF.items() if key not in {"key", "program"}}

    answer = page.post(PREVIEW, json={"definition": unnamed})

    assert answer.status_code == 200
    assert answer.json() == {"problems": [], "text": text_of(QIF)}
    assert page.get("/api/v1/target-profiles").json() == before


def test_the_notes_of_a_copy_do_not_change_the_preview() -> None:
    assert text_of({**QIF, "copied_from": "Example", "steps_to_check": True}) == text_of(QIF)


def test_a_draft_that_does_not_fit_together_says_why(page: TestClient) -> None:
    wrong = changed(SECOND, options={"date_format": "PRIVATE"})
    no_payee = [one for one in SECOND["options"]["columns"] if one["content"] != "payee"]

    first = page.post(PREVIEW, json={"definition": wrong})
    second = page.post(PREVIEW, json={"definition": changed(SECOND, options={"columns": no_payee})})

    assert first.status_code == second.status_code == 200
    assert first.json()["text"] is None
    assert [one["field"] for one in first.json()["problems"]] == ["options.date_format"]
    assert "PRIVATE" not in first.text
    (problem,) = second.json()["problems"]
    assert "needs a column with the content payee" in problem["message"]


def test_a_preview_leaves_nothing_in_the_folder_of_the_settings(
    page: TestClient, tmp_path: Path
) -> None:
    before = {one: one.stat().st_size for one in tmp_path.rglob("*") if one.is_file()}

    assert page.post(PREVIEW, json={"definition": SECOND}).status_code == 200

    after = {one: one.stat().st_size for one in tmp_path.rglob("*") if one.is_file()}
    assert after == before
