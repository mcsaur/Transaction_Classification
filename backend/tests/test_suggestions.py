"""Suggesting payees and known brands for unknown stores: FR-042, M6-04. All names are invented."""

from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.adapters.file_writers import WRITERS
from transaction_classification.adapters.profile_files import load_import_profiles
from transaction_classification.adapters.settings_file import UserSettings
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.payees import Payee, PayeeKind
from transaction_classification.application.session import Session
from transaction_classification.application.suggestions import PayeeSuggestions
from transaction_classification.core.brands import Brand, BrandFinder, BrandWords
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import PayeeReason
from transaction_classification.core.review import RowState
from transaction_classification.core.types import (
    PatternField,
    PatternTest,
    SuggestedKind,
    TransactionType,
    TypePattern,
)
from transaction_classification.main import PACKS_FOLDER

from .test_decisions import decide, open_amounts, row
from .test_review import add_category, find, revision
from .test_row_payees import PAYEES, add_payee, change, text
from .test_rules_in_review import add_rule

GAS, CAR, CAFE = MerchantType.GAS_STATION, MerchantType.CAR_SERVICE, MerchantType.CAFE
BRANDS = BrandFinder(
    [
        Brand("Example Tire", (CAR, GAS)),
        Brand("Example Tire Depot", (CAR,)),
        Brand("Lantern", (GAS,), stands_alone=True),
        *(Brand(f"Zorblat {one}", (CAFE,)) for one in "abcdef"),
    ],
    BrandWords({GAS: ("gas",)}, ("canada",)),
)


def payee(name: str, **other: Any) -> Payee:  # noqa: ANN401
    """Return a saved store whose ID is its name."""
    store = Payee(
        id=name,
        name=name,
        kind=PayeeKind.MERCHANT,
        ask_each_time=False,
        is_active=True,
        aliases=(),
        category_ids=(),
        revision=1,
    )
    return replace(store, **other)


def suggested(cleaned_text: str, *payees: Payee) -> list[tuple[str | None, str]]:
    """Return the ID and the name of each suggestion."""
    found = PayeeSuggestions(payees, BRANDS).of(cleaned_text)
    return [(one.payee_id, one.name) for one in found]


# --- Which names


def test_saved_payees_come_before_brands() -> None:
    assert suggested("example tire depot 12", payee("Example")) == [
        ("Example", "Example"),
        (None, "Example Tire Depot"),
        (None, "Example Tire"),
    ]


def test_a_saved_payee_is_found_like_a_brand() -> None:
    for written in ("mapleford #12", "maplef", "payservice *mapleford", "MAPLEFORD gas"):
        assert suggested(written, payee("Mapleford")) == [("Mapleford", "Mapleford")]


def test_a_payee_named_like_an_everyday_word_stands_alone_too() -> None:
    assert suggested("lantern canada 12", payee("Lantern")) == [("Lantern", "Lantern")]
    assert suggested("lantern cleaners", payee("Lantern")) == []


def test_a_saved_payee_has_only_its_own_type() -> None:
    def types(*merchant_types: MerchantType) -> list[tuple[MerchantType, ...]]:
        saved = payee("Example Tire", merchant_type=next(iter(merchant_types), None))
        return [
            one.merchant_types for one in PayeeSuggestions([saved], BRANDS).of("example tire gas")
        ]

    assert types(CAFE) == [(CAFE,)]
    assert types() == [()]  # the page does not offer to add one


def test_a_brand_has_the_type_first_that_the_text_names() -> None:
    (found,) = PayeeSuggestions([], BRANDS).of("example tire gas")
    assert (found.payee_id, found.merchant_types) == (None, (GAS, CAR))


@pytest.mark.parametrize("kind", [PayeeKind.PERSON, PayeeKind.OWN_ACCOUNT, PayeeKind.CASH])
def test_people_own_accounts_and_cash_are_never_suggested(kind: PayeeKind) -> None:
    """A store can have a first name or a surname in its name."""
    assert suggested("sam sample hardware", payee("Sam Sample", kind=kind)) == []


@pytest.mark.parametrize("kind", [PayeeKind.PAYMENT_SERVICE, PayeeKind.OTHER])
def test_other_kinds_are_suggested_even_if_they_are_asked_about(kind: PayeeKind) -> None:
    saved = payee("Mapleford", kind=kind, ask_each_time=True)
    assert suggested("mapleford 12", saved) == [("Mapleford", "Mapleford")]


@pytest.mark.parametrize(
    "other",
    [{"is_active": False}, {"kind": PayeeKind.PERSON}, {"name": "The Lántern"}],
)
def test_no_brand_has_a_name_that_is_taken(other: dict[str, Any]) -> None:
    """It could not be saved. Of these, only the last one is suggested itself."""
    found = suggested("lantern 12", replace(payee("Lantern"), **other))
    assert found == ([("Lantern", "The Lántern")] if "name" in other else [])


def test_payees_whose_names_differ_only_in_signs_are_both_suggested() -> None:
    saved = (payee("Café Mapleford"), payee("Cafe-Mapleford"), payee("***"))
    assert suggested("cafe mapleford 12", *saved) == [
        ("Café Mapleford", "Café Mapleford"),
        ("Cafe-Mapleford", "Cafe-Mapleford"),
    ]


def test_a_name_without_letters_is_never_suggested() -> None:
    assert suggested("---", payee("***")) == []


def test_there_are_never_more_than_five() -> None:
    assert len(suggested("zorblat")) == 5
    found = suggested("zorblat", payee("Zorblat Xyz"), payee("Zorblat Xy"))
    assert [one[0] is None for one in found] == [False, False, True, True, True]


def test_without_the_list_of_brands_payees_are_still_suggested() -> None:
    found = PayeeSuggestions([payee("Example Tire")], None)
    assert not found.has_brands
    assert [one.name for one in found.of("example tire 12")] == ["Example Tire"]
    assert found.of("lantern") == ()


def test_repr_shows_no_name() -> None:
    (found,) = PayeeSuggestions([payee("Mapleford", id="1")], BRANDS).of("mapleford")
    assert "Mapleford" not in repr(found)


# --- Which rows


@pytest.fixture
def session(local_settings: UserSettings) -> Session:
    """The session behind the page, with invented brands."""
    layouts = Layouts(local_settings, load_import_profiles(PACKS_FOLDER))
    return Session(local_settings, CsvReader(), layouts, WRITERS, BRANDS)


def names(one: dict[str, Any]) -> list[str]:
    return [suggestion["name"] for suggestion in one["suggestions"]]


def test_a_row_without_a_payee_comes_with_suggestions(page: TestClient) -> None:
    saved = add_payee(page, "Example", kind="merchant")
    open_amounts(page, ("EXAMPLE TIRE GAS 12", "5.00", ""), ("SOMETHING", "6.00", ""))

    answer = find(page)

    assert answer["has_brands"] is True
    assert [one["suggestions"] for one in answer["rows"]] == [
        [
            {"payee_id": saved["id"], "name": "Example", "merchant_types": []},
            {
                "payee_id": None,
                "name": "Example Tire",
                "merchant_types": ["gas_station", "car_service"],
            },
        ],
        [],
    ]
    # Nothing was chosen or saved by it.
    assert answer["rows"][0]["payee"]["reason"] == "no_match"
    assert [one["id"] for one in page.get(PAYEES).json()] == [saved["id"]]


def test_the_page_learns_that_the_list_of_brands_is_damaged(
    page: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session, "_brands", None)
    add_payee(page, "Lantern")
    open_amounts(page, ("LANTERN 1", "5.00", ""), ("EXAMPLE TIRE", "6.00", ""))
    answer = find(page)
    assert answer["has_brands"] is False
    assert [names(one) for one in answer["rows"]] == [["Lantern"], []]


def test_a_changed_payee_changes_the_suggestions_at_once(page: TestClient) -> None:
    saved = add_payee(page, "Mapleford")
    open_amounts(page, ("MAPLEFORD 12", "5.00", ""))
    assert names(row(page, "MAPLEFORD 12")) == ["Mapleford"]
    change(page, saved, is_active=False)
    assert names(row(page, "MAPLEFORD 12")) == []


def test_only_rows_that_wait_for_a_payee_have_suggestions(page: TestClient) -> None:
    food = add_category(page, "Food")
    open_amounts(page, ("LANTERN 1", "5.00", ""), ("EXAMPLE TIRE", "6.00", ""))
    add_payee(page, "Tires", text("example tire"))
    assert names(row(page, "EXAMPLE TIRE")) == []  # it has a payee

    one = [row(page, "LANTERN 1")]
    for action, expected in (("unknown", ["Lantern"]), ("leave_out", [])):
        decide(page, one, action)
        assert names(row(page, "LANTERN 1")) == expected
    decide(page, one, "put_back")
    decide(page, one, "correct", payee={"name": "Other"}, category_id=food)
    assert names(row(page, "LANTERN 1")) == []


def test_a_possible_transfer_has_no_suggestions(page: TestClient, session: Session) -> None:
    """The text alone would find the brand."""
    open_amounts(page, ("LANTERN", "5.00", ""))
    (found,) = session.review().rows
    decision = found.transaction.type_decision
    assert found.is_unknown_store

    def is_store(**other: Any) -> bool:  # noqa: ANN401
        changed = replace(found.transaction, type_decision=replace(decision, **other))
        now = replace(found, transaction=changed)
        assert bool(session.review().suggestions_for(now)) is now.is_unknown_store
        return now.is_unknown_store

    # As a layout can say it. Which text it looks for does not matter here.
    plain = TypePattern(
        PatternField.ORIGINAL_DESCRIPTION, PatternTest.STARTS_WITH, "", TransactionType.EXPENSE
    )
    assert is_store(pattern=plain)
    assert not is_store(type=TransactionType.TRANSFER_CANDIDATE)
    assert not is_store(pattern=replace(plain, asks_each_time=True))
    assert not is_store(pattern=replace(plain, suggested_kind=SuggestedKind.PERSON))
    # Cash has a reason of its own.
    cash = replace(found, payee=replace(found.payee, reason=PayeeReason.NO_CASH_PAYEE))
    assert not cash.is_unknown_store
    assert not replace(found, state=RowState.BEFORE_CHANGEOVER).is_unknown_store


# --- The merchant type with an "always" choice


def remember(food: str, kind: str = "merchant", **other: object) -> dict[str, Any]:
    wish = {"kind": kind, "text": text("lantern"), "merchant_type": "gas_station"}
    return {"payee": {"name": "Lantern"}, "category_id": food, "remember": wish | other}


def test_a_new_payee_is_saved_with_its_merchant_type(page: TestClient) -> None:
    """And a rule about the type decides the other rows at once."""
    food, fun = add_category(page, "Food"), add_category(page, "Fun")
    add_rule(page, fun, {"field": "merchant_type", "values": ["gas_station"]})
    open_amounts(page, ("LANTERN 1", "5.00", ""), ("LANTERN 2", "6.00", ""))

    done = decide(page, [row(page, "LANTERN 1")], "correct", **remember(food))

    (saved,) = page.get(PAYEES).json()
    assert (saved["name"], saved["merchant_type"]) == ("Lantern", "gas_station")
    assert done["became_ready"] == 1
    assert row(page, "LANTERN 2")["category"]["candidates"][0]["name"] == "Fun"


@pytest.mark.parametrize("kind", ["person", "own_account", "cash"])
def test_a_kind_without_a_merchant_type_is_saved_without(page: TestClient, kind: str) -> None:
    food = add_category(page, "Food")
    open_amounts(page, ("LANTERN 1", "5.00", ""))
    decide(page, [row(page, "LANTERN 1")], "correct", **remember(food, kind))
    (saved,) = page.get(PAYEES).json()
    assert (saved["kind"], saved["merchant_type"]) == (kind, None)


def test_a_saved_payee_keeps_its_merchant_type(page: TestClient) -> None:
    food, saved = add_category(page, "Food"), add_payee(page, "Lantern", kind="merchant")
    change(page, saved, merchant_type="cafe")
    open_amounts(page, ("LANTERN 1", "5.00", ""))
    correction = remember(food) | {"payee": {"id": saved["id"]}}
    decide(page, [row(page, "LANTERN 1")], "correct", **correction)
    (now,) = page.get(PAYEES).json()
    assert (now["merchant_type"], len(now["aliases"])) == ("cafe", 1)


def test_an_unknown_merchant_type_is_refused_and_nothing_is_saved(page: TestClient) -> None:
    food = add_category(page, "Food")
    open_amounts(page, ("LANTERN 1", "5.00", ""))
    body = {
        "row_ids": [row(page, "LANTERN 1")["id"]],
        "action": "correct",
        **remember(food, merchant_type="lighthouse"),
    }
    match = {"If-Match": f'"{revision(page)}"'}
    answer = page.post("/api/v1/session/decisions", json=body, headers=match)
    assert (answer.status_code, "lighthouse" in answer.text) == (422, False)
    assert page.get(PAYEES).json() == []
    assert row(page, "LANTERN 1")["state"] == "needs_review"
