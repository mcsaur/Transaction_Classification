"""Target profiles: TGT-01, TGT-03 and the profile of TGT-02. All programs here are invented."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.profile_files import (
    ProfileFileError,
    load_target_profiles,
)
from transaction_classification.application.targets import AccountNames, TargetProfile
from transaction_classification.main import PACKS_FOLDER

SHIPPED = {one.key: one for one in load_target_profiles(PACKS_FOLDER)}

# TGT-02: another program with another date format, separator and order, and no linked transfers.
SECOND: dict[str, Any] = {
    "schema_version": 1,
    "key": "example-budget",
    "program": "Example Budget",
    "tested_versions": ["1.0"],
    "format": "csv",
    "options": {
        "date_format": "DD.MM.YYYY",
        "accounts_per_file": "many",
        "money_out": "positive",
        "decimal_character": ",",
        "category_style": {"separator": " > ", "replace": {"&": "and"}},
        "delimiter": ";",
        "columns": [
            {"name": "Betrag", "content": "amount"},
            {"name": "Konto", "content": "account"},
            {"name": "Tag", "content": "date"},
            {"name": "Kategorie", "content": "category"},
            {"name": "Name", "content": "payee"},
        ],
    },
    "capabilities": {
        "categories": True,
        "linked_transfers": "none",
        "duplicates": "by_content",
    },
}
QIF: dict[str, Any] = {
    "schema_version": 1,
    "key": "example-qif",
    "program": "Example Budget",
    "tested_versions": [],
    "format": "qif",
    "options": {
        "date_format": "MM/DD/YYYY",
        "accounts_per_file": "many",
        "category_style": {"separator": ":"},
    },
    "capabilities": {
        "categories": True,
        "linked_transfers": "same_currency",
        "duplicates": "by_number",
    },
}


def changed(
    profile: dict[str, Any],
    *,
    options: dict[str, Any] | None = None,
    can: dict[str, Any] | None = None,
    **top: object,
) -> dict[str, Any]:
    """Return the profile with other values. None leaves an option out."""
    both = {**profile["options"], **(options or {})}
    return {
        **profile,
        "options": {key: value for key, value in both.items() if value is not None},
        "capabilities": {**profile["capabilities"], **(can or {})},
        **top,
    }


def columns(*contents: str) -> list[dict[str, str]]:
    return [{"name": f"Column {one}", "content": one} for one in contents]


def load(folder: Path, profile: dict[str, Any]) -> TargetProfile:
    (folder / "target-profiles").mkdir()
    file = folder / "target-profiles" / f"{profile['key']}.json"
    file.write_text(json.dumps(profile), encoding="utf-8")
    (loaded,) = load_target_profiles(folder)
    return loaded


# --- The profiles that come with the program


def test_these_profiles_come_with_the_program() -> None:
    found = {
        key: (
            one.format,
            one.options.accounts_per_file,
            one.capabilities.linked_transfers,
            one.capabilities.duplicates,
        )
        for key, one in SHIPPED.items()
    }

    assert found == {
        "general-csv": ("csv", "many", "none", "none"),
        "mmex-csv": ("csv", "one", "none", "none"),
        "mmex-qif": ("qif", "many", "same_currency", "by_number"),
    }
    assert all(one.capabilities.categories for one in SHIPPED.values())


def test_only_one_of_them_ignores_capitals_in_account_names() -> None:
    names = {key: one.capabilities.account_names.value for key, one in SHIPPED.items()}
    assert names == {
        "general-csv": "exact",
        "mmex-csv": "exact",
        "mmex-qif": "any_case_a_to_z",
    }


def test_account_names_are_exact_if_the_profile_says_nothing(tmp_path: Path) -> None:
    assert load(tmp_path, SECOND).capabilities.account_names is AccountNames.EXACT


@pytest.mark.parametrize("wrong", ["any_case", "", None, True])
def test_an_unknown_rule_for_account_names_is_refused(tmp_path: Path, wrong: object) -> None:
    with pytest.raises(ProfileFileError, match="account_names"):
        load(tmp_path, changed(SECOND, can={"account_names": wrong}))


def test_hints_say_what_a_program_does() -> None:
    hints = {key: one.hints for key, one in SHIPPED.items()}
    assert "Unknown" in (hints["mmex-csv"].without_category or "")
    assert "From Text/CSV" in (hints["general-csv"].saved_file or "")
    assert (hints["mmex-qif"].without_category, hints["mmex-qif"].saved_file) == (None, None)


@pytest.mark.parametrize(
    "character",
    [
        "\n",
        "\r",
        "\t",
        "\x00",
        "\x7f",
        "\x85",
        "\u2028",
        "\u2029",
        "\u200b",  # a space without width
        "\u202e",  # turns the direction of the text
        "\u2066",
        "\ufeff",
        "\u00ad",  # a hyphen that is not shown
        "\u00a0",
        "\u3000",
        "\u3164",  # letters that look empty
        "\u2800",
        "\ufe0f",
        "\U000e0041",
        "\U000e0100",
    ],
)
@pytest.mark.parametrize("hint", ["without_category", "saved_file"])
def test_a_hint_has_nothing_that_the_user_cannot_see(
    tmp_path: Path, hint: str, character: str
) -> None:
    with pytest.raises(ProfileFileError) as error:
        load(tmp_path, changed(SECOND, hints={hint: f"Exam{character}ple"}))
    assert "invisible character" in str(error.value)
    assert "Exam" not in str(error.value)


def test_a_hint_can_be_written_in_any_language(tmp_path: Path) -> None:
    text = "Über <b>Größe</b> & 例え: a > b, https://example.com"
    assert load(tmp_path, changed(SECOND, hints={"saved_file": text})).hints.saved_file == text


def test_every_shipped_profile_has_import_steps() -> None:
    for one in SHIPPED.values():
        assert "copy" in one.hints.import_steps[0]
        assert len(one.hints.import_steps) >= 3
    # A balance says nothing if it began wrong.
    assert all(
        any("opening balance" in step for step in one.hints.import_steps)
        for one in SHIPPED.values()
    )
    # With one of these ticked, entries go into the wrong account.
    unticked = [one for one in SHIPPED["mmex-qif"].hints.import_steps if "unticked" in one]
    assert ["Account" in unticked[0], "account number" in unticked[1]] == [True, True]
    # Without these two, the program would add everything again.
    assert any("Duplicates" in one for one in SHIPPED["mmex-qif"].hints.import_steps)
    for key in ("mmex-csv", "general-csv"):
        assert any("same days twice" in one for one in SHIPPED[key].hints.import_notes)


LONGEST = ["x" * 300] * 10


@pytest.mark.parametrize("hint", ["import_steps", "import_notes"])
def test_import_steps_can_be_long(tmp_path: Path, hint: str) -> None:
    hints = load(tmp_path, changed(SECOND, hints={hint: LONGEST})).hints
    assert getattr(hints, hint) == tuple(LONGEST)


@pytest.mark.parametrize("wrong", [[*LONGEST, "x"], ["x" * 301], [""], ["A\nB"], ["A\u202eB"], "A"])
@pytest.mark.parametrize("hint", ["import_steps", "import_notes"])
def test_import_steps_have_the_limits_of_a_hint(tmp_path: Path, hint: str, wrong: object) -> None:
    with pytest.raises(ProfileFileError, match=f"hints.{hint}"):
        load(tmp_path, changed(SECOND, hints={hint: wrong}))


def test_the_page_gets_the_hints(page: TestClient) -> None:
    found = {
        one["key"]: one["definition"]["hints"] for one in page.get("/api/v1/target-profiles").json()
    }
    assert found == {key: one.hints.model_dump(mode="json") for key, one in SHIPPED.items()}


def test_no_version_is_called_tested_without_a_recorded_import() -> None:
    """The record is in MMEX Integration, section 7."""
    found = {key: one.tested_versions for key, one in SHIPPED.items()}
    assert found == {"general-csv": (), "mmex-csv": (), "mmex-qif": ("1.9.5",)}


def test_the_columns_are_those_of_the_documents() -> None:
    """MMEX Integration, section 3. The import there is saved with this order."""
    found = SHIPPED["mmex-csv"].options.columns

    assert found is not None
    assert [one.name for one in found] == [
        "Date",
        "Payee",
        "Amount",
        "Category",
        "Number",
        "Notes",
    ]


def test_the_general_csv_says_the_currency_and_the_number_of_each_entry() -> None:
    """One file can contain accounts in CAD and USD. Its reader may not notice duplicates."""
    found = SHIPPED["general-csv"].options.columns

    assert found is not None
    assert [(one.name, one.content) for one in found] == [
        ("Date", "date"),
        ("Account", "account"),
        ("Payee", "payee"),
        ("Amount", "amount"),
        ("Currency", "currency"),
        ("Category", "category"),
        ("Number", "number"),
        ("Notes", "note"),
    ]


# --- TGT-02: a profile is enough for another program


@pytest.mark.parametrize("profile", [SECOND, QIF], ids=["csv", "qif"])
def test_an_invented_program_needs_only_a_profile(tmp_path: Path, profile: dict[str, Any]) -> None:
    loaded = load(tmp_path, profile)

    assert loaded.model_dump(mode="json", exclude_unset=True) == profile


def test_what_a_program_does_not_keep_can_be_left_out(tmp_path: Path) -> None:
    contents = columns("date", "payee", "money_out", "money_in", "account")
    options = {"category_style": None, "columns": contents, "money_out": None}

    loaded = load(tmp_path, changed(SECOND, options=options, can={"categories": False}))

    assert not loaded.capabilities.categories
    assert loaded.options.note is None


# --- TGT-03: a wrong profile is refused with its reason

ALL = ("date", "payee", "amount", "category", "account", "number")
WRONG: dict[str, tuple[dict[str, Any], str]] = {
    "unknown field": (changed(SECOND, script="print(1)"), "script: Extra inputs"),
    "unknown option": (changed(SECOND, options={"run": "x"}), "options.run: Extra inputs"),
    "unknown capability": (changed(SECOND, can={"tags": True}), "capabilities.tags: Extra"),
    "unknown hint": (changed(SECOND, hints={"run": "x"}), "hints.run: Extra inputs"),
    "a line break in a hint": (changed(SECOND, hints={"saved_file": "A\nB"}), "hints.saved_file"),
    "a hint without a use": (
        changed(
            SECOND,
            options={
                "category_style": None,
                "columns": columns("date", "payee", "amount", "account"),
            },
            can={"categories": False},
            hints={"without_category": "Example"},
        ),
        "can miss one",
    ),
    "newer version": (changed(SECOND, schema_version=2), "schema_version"),
    "format without a writer": (changed(SECOND, format="ofx"), "format: Input should be"),
    "code as a format": (changed(SECOND, format="os.system"), "format: Input should be"),
    "code as a date": (changed(SECOND, options={"date_format": "%Y{0.__class__}"}), "date_format"),
    "code as a content": (
        changed(SECOND, options={"columns": columns(*ALL, "payee.upper()")}),
        "options.columns.6.content",
    ),
    "transfers between currencies": (
        changed(QIF, can={"linked_transfers": "all"}),
        "capabilities.linked_transfers",
    ),
    "a word for yes": (changed(SECOND, can={"categories": "yes"}), "capabilities.categories"),
    "a line break in the program": (changed(SECOND, program="A\nB"), "program"),
    "categories without a style": (changed(QIF, options={"category_style": None}), "only then"),
    "a style without categories": (changed(QIF, can={"categories": False}), "only then"),
    "links with one account": (
        changed(QIF, options={"accounts_per_file": "one"}),
        "one account cannot contain linked",
    ),
    "links in CSV": (
        changed(SECOND, can={"linked_transfers": "same_currency"}),
        "a CSV file cannot contain linked",
    ),
    "columns in QIF": (changed(QIF, options={"columns": columns(*ALL)}), "only a CSV file"),
    "delimiter in QIF": (changed(QIF, options={"delimiter": ","}), "only a CSV file"),
    "positive money out in QIF": (
        changed(QIF, options={"money_out": "positive"}),
        "money out is negative",
    ),
    "separator in QIF": (
        changed(QIF, options={"category_style": {"separator": "/"}}),
        "a colon separates",
    ),
    "no columns": (changed(SECOND, options={"columns": None}), "needs columns and a delimiter"),
    "no delimiter": (changed(SECOND, options={"delimiter": None}), "needs columns and a"),
    "the same content twice": (
        changed(SECOND, options={"columns": [*columns(*ALL), {"name": "x", "content": "date"}]}),
        "the same content",
    ),
    "the same name twice": (
        changed(
            SECOND,
            options={"columns": [*columns(*ALL), {"name": "column DATE", "content": "currency"}]},
        ),
        "the same name",
    ),
    "a formula as a name": (
        changed(SECOND, options={"columns": [{"name": "=1+1", "content": "date"}]}),
        "could run as a formula",
    ),
    "a formula with a wide sign": (
        changed(SECOND, options={"columns": [{"name": "\uff1d1+1", "content": "date"}]}),
        "could run as a formula",
    ),
    "a formula after a semicolon": (
        changed(SECOND, options={"columns": [{"name": "A;=1+1", "content": "date"}]}),
        "could run as a formula",
    ),
    "a currency without a place in CSV": (
        changed(SECOND, options={"account_currency": "in_description"}),
        "only a QIF file has a description",
    ),
    "two kinds of amounts": (
        changed(SECOND, options={"columns": columns(*ALL, "money_in", "money_out")}),
        "needs either amount",
    ),
    "a sign for two columns": (
        changed(
            SECOND,
            options={
                "columns": columns("date", "payee", "category", "account", "money_in", "money_out")
            },
        ),
        "amounts without a sign",
    ),
    "half of an amount": (
        changed(
            SECOND, options={"columns": columns("date", "payee", "category", "account", "money_in")}
        ),
        "needs either amount",
    ),
    "no date": (
        changed(SECOND, options={"columns": columns(*ALL[1:])}),
        "needs a column with the content date",
    ),
    "no payee": (
        changed(SECOND, options={"columns": columns("date", *ALL[2:])}),
        "needs a column with the content payee",
    ),
    "no category": (
        changed(SECOND, options={"columns": columns(*ALL[:3], *ALL[4:])}),
        "needs a column with the content category",
    ),
    "a category that the program does not read": (
        changed(
            SECOND,
            options={"category_style": None, "columns": columns(*ALL)},
            can={"categories": False},
        ),
        "cannot have a column with the content category",
    ),
    "no place for the note": (
        changed(SECOND, options={"note": "original_text"}),
        "needs a column with the content note",
    ),
    "a note without content": (
        changed(SECOND, options={"columns": columns(*ALL, "note")}),
        "cannot have a column with the content note",
    ),
    "several accounts without their name": (
        changed(SECOND, options={"columns": columns(*ALL[:4])}),
        "needs a column with the account",
    ),
    "no number to compare": (
        changed(SECOND, can={"duplicates": "by_number"}),
        "needs a column with the number",
    ),
    "a replacement with a level": (
        changed(QIF, options={"category_style": {"separator": ":", "replace": {"/": ":"}}}),
        "contains a colon",
    ),
    "a replacement with an account": (
        changed(QIF, options={"category_style": {"separator": ":", "replace": {"(": "["}}}),
        "square bracket",
    ),
    "a replacement with the separator": (
        changed(SECOND, options={"category_style": {"separator": "-", "replace": {"/": "-"}}}),
        "the separator of the levels",
    ),
    "two characters replaced at once": (
        changed(SECOND, options={"category_style": {"separator": ">", "replace": {"ab": "c"}}}),
        "category_style.replace",
    ),
}


@pytest.mark.parametrize(("profile", "reason"), WRONG.values(), ids=WRONG)
def test_a_wrong_target_profile_is_refused_with_its_reason(
    tmp_path: Path, profile: dict[str, Any], reason: str
) -> None:
    with pytest.raises(ProfileFileError) as error:
        load(tmp_path, profile)

    assert f"{profile['key']}.json" in str(error.value)
    assert reason in str(error.value)


def test_the_name_of_the_file_is_the_key(tmp_path: Path) -> None:
    (tmp_path / "target-profiles").mkdir()
    (tmp_path / "target-profiles" / "other.json").write_text(json.dumps(QIF), encoding="utf-8")

    with pytest.raises(ProfileFileError, match=r"other\.json: the file must be named after"):
        load_target_profiles(tmp_path)


def test_missing_target_profiles_are_noticed(tmp_path: Path) -> None:
    with pytest.raises(ProfileFileError, match="no target-profiles"):
        load_target_profiles(tmp_path)


def test_the_name_of_a_column_is_safe_for_its_separator() -> None:
    """In a file with commas, the name is in quotation marks. In another one it could be split."""
    named = [{"name": "Tag,=1", "content": "date"}, *SECOND["options"]["columns"][:2]]
    named += SECOND["options"]["columns"][3:]

    TargetProfile.model_validate(changed(SECOND, options={"columns": named, "delimiter": ","}))
    with pytest.raises(ValueError, match="could run as a formula"):
        TargetProfile.model_validate(changed(SECOND, options={"columns": named}))
