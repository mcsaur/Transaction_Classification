"""Known brands: the search in them, their files and the script that makes the long one.

All names in the tests of the search are invented.
"""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from transaction_classification.adapters.brand_files import (
    OUTSIDE_LIST,
    OWN_LIST,
    WORDS,
    load_brand_finder,
    load_brands,
)
from transaction_classification.adapters.profile_files import ProfileFileError, read_pack_file
from transaction_classification.application.brand_list import (
    BrandList,
    BrandWordList,
    ListedBrand,
    as_line,
    checksum_of,
)
from transaction_classification.core.brands import (
    BRANDS_SHOWN,
    Brand,
    BrandFinder,
    BrandWords,
    brand_key,
)
from transaction_classification.core.merchants import MerchantType
from transaction_classification.main import PACKS_FOLDER

CAR, CLOTHING = MerchantType.CAR_SERVICE, MerchantType.CLOTHING
DEPARTMENT, GAS = MerchantType.DEPARTMENT_STORE, MerchantType.GAS_STATION
DRUGSTORE, GROCERIES = MerchantType.DRUGSTORE, MerchantType.GROCERIES

# Like the file, but short.
ONLY_TEST_WORDS = BrandWords(
    {
        GROCERIES: ("épicerie",),
        CAR: ("tire",),
        DRUGSTORE: ("pharmacy", "pharmacie"),
        GAS: ("gas", "gasoline", "essence"),
        DEPARTMENT: ("wholesale",),
    },
    ("canada", "of canada", "ca", "usa", "inc", "store", "stores"),
)
CLUB = Brand("Example Club", (CAR, DEPARTMENT, DRUGSTORE, GAS))
FINDER = BrandFinder(
    (
        CLUB,
        Brand("The Mapleford Depot", (MerchantType.HARDWARE_STORE,)),
        Brand("Zorblat's Café & Co", (MerchantType.CAFE,)),
        Brand("Zorblat", (GROCERIES,)),
        Brand("Qib", (CLOTHING,)),
        Brand("8-Twelvo", (MerchantType.CONVENIENCE_STORE,)),
        Brand("Lantern", (GAS,), stands_alone=True),
        *(Brand(f"Brandomat {one}", (GROCERIES,)) for one in ("A", "B", "C", "D", "E", "F")),
    ),
    ONLY_TEST_WORDS,
)


def names(text: str) -> list[str]:
    return [one.name for one in FINDER.find(text)]


# --- The search


@pytest.mark.parametrize(
    "text",
    [
        "zorblat's café & co",
        "zorblats cafe & co",
        "zorblat\u2019s cafe&co",
        "zorblats cafe co 123",
        "the zorblats cafe co #123",
    ],
)
def test_the_way_a_name_is_written_does_not_count(text: str) -> None:
    assert names(text)[0] == "Zorblat's Café & Co"


def test_the_at_the_start_does_not_count() -> None:
    assert names("mapleford depot") == names("the mapleford depot") == ["The Mapleford Depot"]
    assert brand_key("The") == "the"


@pytest.mark.parametrize("text", ["mapleford dep", "mapleford", "maple", "the maplefo"])
def test_a_name_that_the_bank_cut_short_is_found(text: str) -> None:
    assert names(text) == ["The Mapleford Depot"]


def test_an_accent_inside_a_word_does_not_count() -> None:
    assert brand_key("Z\u00f6rblat") == brand_key("Zo\u0308rblat") == "zorblat"


def test_too_few_letters_are_not_a_cut_name() -> None:
    assert names("mapl") == []


def test_a_name_is_found_at_the_start_of_a_longer_text() -> None:
    assert names("mapleford depot windsor on") == ["The Mapleford Depot"]
    assert names("8-twelvo 12345 windsor") == ["8-Twelvo"]
    assert names("windsor mapleford depot") == []


def test_a_name_with_up_to_three_letters_always_stands_alone() -> None:
    brands = [Brand(one, (GAS,)) for one in ("Qib", "Z&W", "9 Ox", "Quib")]
    finder = BrandFinder(brands, ONLY_TEST_WORDS)

    for name in ("qib", "z&w", "9 ox"):
        assert len(finder.find(f"{name} 12")) == 1
        assert finder.find(f"{name} windsor") == ()
    assert len(finder.find("quib windsor")) == 1
    assert names("qibble") == names("qi") == []


def test_the_same_name_comes_first_then_cut_names_then_starts() -> None:
    assert names("zorblat") == ["Zorblat", "Zorblat's Café & Co"]
    assert names("zorblats cafe") == ["Zorblat's Café & Co"]
    assert names("zorblat 12") == ["Zorblat", "Zorblat's Café & Co"]


def test_a_cut_name_comes_before_a_start_and_the_shortest_cut_name_first() -> None:
    brands = [Brand(one, (GAS,)) for one in ("Quandle", "Quandle Gas Stop", "Quandle Gasoline")]
    finder = BrandFinder([*brands, Brand("Quandle Gas and More", (GAS,))], ONLY_TEST_WORDS)

    assert [one.name for one in finder.find("quandle gas 12")] == [
        "Quandle Gas Stop",
        "Quandle Gasoline",
        "Quandle Gas and More",
        "Quandle",
    ]


def test_the_same_name_comes_before_a_cut_name_with_another_number() -> None:
    brands = [Brand(one, (GAS,)) for one in ("Ovo 12 Long", "Ovo")]

    found = BrandFinder(brands, ONLY_TEST_WORDS).find("ovo 12")

    assert [one.name for one in found] == ["Ovo", "Ovo 12 Long"]


def test_a_brand_with_a_country_in_its_name_is_not_the_one_without() -> None:
    brands = [Brand("Ovolo", (GAS,), stands_alone=True), Brand("Ovolo-Canada", (GAS,))]
    finder = BrandFinder(brands, ONLY_TEST_WORDS)

    assert [one.name for one in finder.find("ovolo canada 12")] == ["Ovolo-Canada"]
    assert [one.name for one in finder.find("ovolo can")] == ["Ovolo-Canada", "Ovolo"]


def test_a_number_that_belongs_to_the_name_is_not_the_number_of_a_store() -> None:
    brands = [Brand(one, (GAS,), stands_alone=True) for one in ("Ovolo", "Ovolo 21")]

    found = BrandFinder(brands, ONLY_TEST_WORDS).find("ovolo 21")

    assert [one.name for one in found] == ["Ovolo 21"]


def test_a_short_everyday_word_and_one_with_a_number() -> None:
    finder = BrandFinder(
        [Brand(one, (GAS,), stands_alone=True) for one in ("Ovo", "Route 9")], ONLY_TEST_WORDS
    )

    assert [one.name for one in finder.find("ovo x12")] == ["Ovo"]
    assert [one.name for one in finder.find("route 9 #12")] == ["Route 9"]
    assert finder.find("route 9 cleaners") == ()


def test_the_part_after_a_star_is_only_tried_if_nothing_matches_before() -> None:
    assert names("zorblat *mapleford depot") == ["Zorblat"]
    assert names("paybrand *mapleford depot") == ["The Mapleford Depot"]


def test_a_code_after_a_star_is_no_name() -> None:
    finder = BrandFinder([Brand("Quandle", (GAS,)), Brand("2K4AB Club", (GAS,))], ONLY_TEST_WORDS)

    assert finder.find("paybrand *2k4ab") == finder.find("paybrand * 2K4AB") == ()
    assert len(finder.find("paybrand *2k4ab club")) == 1
    assert len(finder.find("paybrand *quandle")) == 1


def test_what_follows_a_star_counts_too() -> None:
    assert names("payservice *mapleford depot") == ["The Mapleford Depot"]
    assert names("payservice *maplefo") == ["The Mapleford Depot"]
    assert names("zorblat.com*2k4ab1") == ["Zorblat"]
    assert names("zorblat *") == ["Zorblat", "Zorblat's Café & Co"]


def test_there_are_at_most_five() -> None:
    assert len(names("brandomat")) == BRANDS_SHOWN == 5


@pytest.mark.parametrize("text", ["", "*", "  ", "#12", "!", "12345"])
def test_a_text_without_a_name_finds_nothing(text: str) -> None:
    assert names(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "lantern",
        "lantern 12",
        "lantern x12345",
        "lantern 12a",
        "lantern #x12345",
        "lantern # 12",
        "lantern @ - 4133",
        "lantern@12",
        "lantern 12-34",
        "lantern 12 -",
        "lantern*12",
        "lantern canada",
        "lantern of canada",
        "lantern of canada 12",
        "lantern ca x12345",
        "lantern, inc.",
        "lantern stores #12",
        "lantern of can",  # cut short
        "lantern of c",
        "lantern cana",
        "lantern canada inc",  # two words
        "lantern of canada store 12",
        "lantern inc of canada x12345",
        "lantern of canada sto",  # the second one cut short
        "lantern stores of can",
        "payservice *lantern usa",
        "payservice *lantern 12",
        "the lantern",
        "lante",
    ],
)
def test_countries_company_words_and_a_code_can_follow_an_everyday_word(text: str) -> None:
    assert names(text) == ["Lantern"]


@pytest.mark.parametrize(
    "text",
    [
        "lantern cleaners",
        "lantern cleaners 12",
        "lantern 12 cleaners",
        "lantern x",
        "lantern 12 34",
        "lantern 12 canada",
        "lantern of",  # too short
        "lantern st",
        "lantern of can 12",  # only the end can be cut short
        "lantern canada cleaners",
        "lantern canada pizza",
        "lantern pizza canada",
        "lantern canada st",  # too short
        "lantern can inc",  # only the last word can be cut short
        "lantern of canada sto 12",
        "lantern of canada store inc",  # three words
        "lantern canadian",
        "red lantern",
        "lanterns",
    ],
)
def test_nothing_else_can_follow_an_everyday_word(text: str) -> None:
    assert names(text) == []


# --- Which type comes first


@pytest.mark.parametrize(
    ("text", "first"),
    [
        ("example club gas 123", GAS),
        ("example club #12 gas", GAS),
        ("example club gasol", GAS),  # cut short
        ("example club phar", DRUGSTORE),  # cut short
        ("example club tire", CAR),
        ("example club wholesal", DEPARTMENT),  # cut short
        ("payservice *example club gas", GAS),
    ],
)
def test_a_word_in_the_rest_of_the_text_puts_its_type_first(text: str, first: MerchantType) -> None:
    (found,) = FINDER.find(text)

    assert found.types == (first, *(one for one in CLUB.types if one is not first))


@pytest.mark.parametrize(
    "text",
    [
        "example club",
        "example club 123",
        "example club windsor",
        "example club pha",  # too short for a cut word
        "example club gasworks",
        "example club gasol 12",
        "example club phar windsor",  # only the last word can be cut short
        "gas example club",
    ],
)
def test_otherwise_the_order_of_the_types_stays(text: str) -> None:
    assert all(one.types == CLUB.types for one in FINDER.find(text))


def test_a_type_that_the_text_names_is_offered_even_if_the_list_does_not_have_it() -> None:
    (found,) = FINDER.find("mapleford depot gas 123")
    (two,) = FINDER.find("mapleford depot gas pharmacy")

    assert found.types == (GAS, MerchantType.HARDWARE_STORE)
    assert two.types == (DRUGSTORE, GAS, MerchantType.HARDWARE_STORE)


def test_types_of_the_brand_come_before_others_that_the_text_names() -> None:
    (found,) = FINDER.find("example club epicerie gas")

    assert found.types == (GAS, GROCERIES, CAR, DEPARTMENT, DRUGSTORE)


@pytest.mark.parametrize("word", ["épicerie", "epicerie", "ÉPICERIE", "epice"])
def test_accents_of_the_words_do_not_count(word: str) -> None:
    (found,) = FINDER.find(f"mapleford depot {word}")

    assert found.types[0] is GROCERIES


# --- The files


def write_lists(folder: Path, own: object, outside: object) -> None:
    (folder / "brands").mkdir()
    for name, content in ((OWN_LIST, own), (OUTSIDE_LIST, outside)):
        (folder / "brands" / name).write_text(json.dumps(content), encoding="utf-8")


LINE: dict[str, object] = {"name": "Mapleford", "types": ["groceries"]}
OTHER: dict[str, object] = {"name": "Zorblat", "types": ["cafe"]}
SOURCE = {
    "name": "Example Index",
    "address": "https://example.com",
    "version": "v1",
    "commit": "0" * 40,
    "license": "Example",
    "license_file": "LICENSE.example.md",
    "checksum": "0" * 64,
}


def a_list(*lines: object, **fields: object) -> dict[str, object]:
    return {"schema_version": 1, "brands": lines, **fields}


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ({**a_list(LINE), "schema_version": 2}, "schema_version"),
        (a_list(), "brands"),
        (a_list(LINE, extra=1), "extra"),
        (a_list({**LINE, "extra": 1}), "extra"),
        (a_list({**LINE, "types": ["space_port"]}), "types"),
        (a_list({**LINE, "types": []}), "types"),
        (a_list({**LINE, "types": ["cafe", "cafe"]}), "type is there twice"),
        (a_list({**LINE, "name": "*"}), "letters or digits"),
        (a_list({**LINE, "name": "Maple  ford"}), "single spaces"),
        (a_list({**LINE, "name": "Maple\u202eford"}), "control characters"),
        (a_list({**LINE, "name": "M" * 101}), "name"),
        (a_list(LINE, {**LINE, "name": "The MAPLEFORD"}), "brand is there twice"),
        (a_list(LINE, source=SOURCE), "checksum"),
        (a_list(LINE, source={**SOURCE, "commit": "main"}), "commit"),
    ],
)
def test_a_wrong_list_is_explained(tmp_path: Path, content: object, problem: str) -> None:
    write_lists(tmp_path, content, a_list(OTHER))

    with pytest.raises(ProfileFileError, match=rf"online\.json.*{problem}"):
        load_brands(tmp_path)


def test_a_brand_in_both_lists_is_refused(tmp_path: Path) -> None:
    write_lists(tmp_path, a_list(LINE), a_list({**LINE, "name": "The Mapleford"}))

    with pytest.raises(ProfileFileError, match=r"also in online\.json"):
        load_brands(tmp_path)


def test_both_lists_are_used(tmp_path: Path) -> None:
    write_lists(tmp_path, a_list({**LINE, "stands_alone": True}), a_list(OTHER))

    assert load_brands(tmp_path) == (
        Brand("Mapleford", (GROCERIES,), stands_alone=True),
        Brand("Zorblat", (MerchantType.CAFE,)),
    )


def test_the_checksum_notices_every_change() -> None:
    line = ListedBrand(name="Mapleford", types=(GROCERIES,))
    others = [
        line.model_copy(update={"name": "Maplefort"}),
        line.model_copy(update={"types": (GAS,)}),
        line.model_copy(update={"stands_alone": True}),
    ]

    assert checksum_of([line]) not in {checksum_of([one]) for one in others}


def test_the_shipped_lists_can_be_used() -> None:
    folder = PACKS_FOLDER / "brands"
    outside = read_pack_file(folder / OUTSIDE_LIST, BrandList)
    brands = load_brands(PACKS_FOLDER)  # also checks the checksum

    assert read_pack_file(folder / OWN_LIST, BrandList).source is None
    assert outside.source is not None
    assert outside.source.license == "BSD-3-Clause"
    license_text = (folder / outside.source.license_file).read_text(encoding="utf-8")
    assert "Redistributions in binary form" in license_text
    assert len(brands) > 3000
    assert max(len(one.types) for one in brands) <= 3


def test_nearly_every_shipped_name_is_found_when_it_is_cut_short() -> None:
    brands = load_brands(PACKS_FOLDER)
    finder = load_brand_finder(PACKS_FOLDER)
    long = [one for one in brands if len(brand_key(one.name)) > 15]

    missing = [
        one.name
        for one in long
        if one.name not in {found.name for found in finder.find(brand_key(one.name)[:15])}
    ]

    assert len(long) > 500
    assert len(missing) <= len(long) / 50


WORD_FILE: dict[str, object] = {
    "schema_version": 1,
    "words_of_types": {"gas_station": ["gas"]},
    "after_everyday_names": ["canada"],
}


def of_type(*words: str) -> dict[str, object]:
    return {**WORD_FILE, "words_of_types": {"gas_station": words}}


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ({**WORD_FILE, "schema_version": 2}, "schema_version"),
        ({**WORD_FILE, "extra": 1}, "extra"),
        ({**WORD_FILE, "words_of_types": {"space_port": ["rocket"]}}, "words_of_types"),
        (of_type(), "gas_station"),
        (of_type("gas", "GAS"), "twice"),
        (of_type("épicerie", "epicerie"), "twice"),
        (of_type("ga"), "gas_station"),
        (of_type("g" * 31), "gas_station"),
        (of_type("gas bar"), "gas_station"),
        (of_type("gas*"), "only letters"),
        (of_type(*("gas" + chr(97 + n // 26) + chr(97 + n % 26) for n in range(51))), "at most 50"),
        ({**WORD_FILE, "after_everyday_names": ["inc", "Inc"]}, "twice"),
        ({**WORD_FILE, "after_everyday_names": ["of  canada"]}, "only letters"),
        ({**WORD_FILE, "after_everyday_names": ["c"]}, "after_everyday_names"),
    ],
)
def test_a_wrong_file_of_words_is_explained(tmp_path: Path, content: object, problem: str) -> None:
    write_lists(tmp_path, a_list(LINE), a_list(OTHER))
    (tmp_path / "brands" / WORDS).write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(ProfileFileError, match=rf"words\.json.*{problem}"):
        load_brand_finder(tmp_path)


def test_the_words_of_the_file_are_used(tmp_path: Path) -> None:
    write_lists(tmp_path, a_list(LINE), a_list({**OTHER, "stands_alone": True}))
    (tmp_path / "brands" / WORDS).write_text(json.dumps(WORD_FILE), encoding="utf-8")
    finder = load_brand_finder(tmp_path)

    assert finder.find("mapleford gas") == (Brand("Mapleford", (GAS, GROCERIES)),)
    assert len(finder.find("zorblat canada")) == 1


def test_the_shipped_words_can_be_used() -> None:
    words = read_pack_file(PACKS_FOLDER / "brands" / WORDS, BrandWordList).as_words()

    french = {"essence", "pharmacie", "épicerie", "dépanneur", "quincaillerie", "boulangerie"}
    assert french <= {one for several in words.of_types.values() for one in several}
    assert {"canada", "of canada", "inc", "stores"} <= set(words.after_names)


# --- The script


@pytest.fixture(scope="module")
def script() -> ModuleType:
    """The script, which is only loaded. It reads nothing from the internet."""
    file = Path(__file__).parents[2] / "scripts" / "make_brand_list.py"
    spec = importlib.util.spec_from_file_location("make_brand_list", file)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("places", "here"),
    [
        ({}, True),
        ({"include": ["001"]}, True),
        ({"include": ["fr", "ca"]}, True),
        ({"include": ["us-tx.geojson"]}, True),
        ({"include": ["001"], "exclude": ["us"]}, True),
        ({"include": ["001"], "exclude": ["US", "ca"]}, False),
        ({"include": ["fr"]}, False),
        ({"include": ["cat"]}, False),
        ({"include": [[1.5, 2.5]]}, False),
    ],
)
def test_the_script_takes_only_brands_from_here(
    script: ModuleType, places: object, here: bool
) -> None:
    assert script.is_here(places) is here


def test_the_script_takes_the_names_of_a_store_but_not_of_its_owner(script: ModuleType) -> None:
    items = [
        {"displayName": "Mapleford (Canada)", "tags": {"name": "Mapleford", "brand": "Zorblat"}},
        {"displayName": "例え Zorblat & Co", "tags": {}},
        {"displayName": "Elsewhere", "locationSet": {"include": ["fr"]}},
        {"templateSource": "no name"},
    ]

    assert set(script.names_in(items)) == {"Mapleford", "Zorblat & Co"}


def test_the_script_writes_a_list_that_can_be_read(script: ModuleType) -> None:
    lines = (ListedBrand(name="Zorblat's Café", types=(GROCERIES,), stands_alone=True),)
    source = script.BrandSource(**{**SOURCE, "checksum": checksum_of(lines)})

    text = script.as_file(source, lines)

    assert BrandList.model_validate_json(text) == BrandList(
        schema_version=1, source=source, brands=lines
    )
    assert f"    {as_line(lines[0])}\n" in text
