"""Makes the list of known brands from the Name Suggestion Index (ADR-013).

Run by hand before a release, never by the program or by check.py. It needs the internet, and sends
nothing but the addresses of public files. Look at the changes before you commit them.

cd backend
uv run --locked python ../scripts/make_brand_list.py

For a newer version, change VERSION and COMMIT below.
"""

import json
import re
import unicodedata
import urllib.request
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from transaction_classification.adapters.brand_files import OUTSIDE_LIST, OWN_LIST
from transaction_classification.adapters.profile_files import read_pack_file
from transaction_classification.application.brand_list import (
    BrandList,
    BrandSource,
    ListedBrand,
    as_line,
    checksum_of,
)
from transaction_classification.core.brands import brand_key
from transaction_classification.core.merchants import MerchantType

VERSION = "v9.0.20261210"
COMMIT = "2e6def1c8c96b076dc0c4b62324c41ca4c18c747"
ADDRESS = "https://github.com/osmlab/name-suggestion-index"
FILES = f"https://raw.githubusercontent.com/osmlab/name-suggestion-index/{COMMIT}"

FOLDER = Path(__file__).parents[1] / "packs" / "brands"
LICENSE_FILE = "LICENSE.name-suggestion-index.md"

# The files of the source and the merchant type of their brands. Other files are not needed.
TYPES = {
    "groceries": "shop/supermarket shop/bakery shop/butcher shop/greengrocer shop/health_food "
    "shop/deli shop/frozen_food shop/confectionery shop/chocolate shop/pastry",
    "convenience_store": "shop/convenience shop/kiosk",
    "restaurant": "amenity/restaurant amenity/pub amenity/bar",
    "fast_food": "amenity/fast_food",
    "cafe": "amenity/cafe amenity/ice_cream shop/coffee shop/tea",
    "liquor_store": "shop/alcohol shop/wine",
    "cannabis_store": "shop/cannabis",
    "gas_station": "amenity/fuel",
    "parking_and_tolls": "amenity/parking",
    "car_service": "shop/car_repair shop/car_parts shop/tyres amenity/car_wash",
    "drugstore": "amenity/pharmacy shop/chemist",
    "health_care": "amenity/clinic amenity/dentist shop/optician shop/hearing_aids "
    "healthcare/laboratory",
    "beauty_supplies": "shop/cosmetics shop/perfumery shop/hairdresser_supply",
    "personal_care": "shop/hairdresser shop/beauty shop/massage",
    "clothing": "shop/clothes shop/shoes shop/jewelry shop/bag",
    "hardware_store": "shop/doityourself shop/hardware shop/paint shop/garden_centre shop/trade",
    "furniture": "shop/furniture shop/houseware shop/bed shop/kitchen shop/appliance",
    "electronics": "shop/electronics shop/computer shop/mobile_phone",
    "books_and_hobbies": "shop/books shop/toys shop/craft shop/video_games shop/stationery "
    "shop/music",
    "sports": "shop/sports leisure/fitness_centre shop/outdoor shop/bicycle",
    "pet_store": "shop/pet amenity/veterinary",
    "department_store": "shop/department_store shop/variety_store shop/wholesale shop/general",
    "travel": "tourism/hotel tourism/motel shop/travel_agency amenity/car_rental",
    "entertainment": "amenity/cinema leisure/bowling_alley leisure/amusement_arcade",
    "utilities": "shop/telecommunication",
    "insurance_and_finance": "office/insurance amenity/bank",
}

# Everywhere, the Americas, North America, Canada and the US, as the source writes them.
HERE = re.compile(r"(001|019|003|021|(us|ca)([-_.].*)?|conus)", re.IGNORECASE)

# Single everyday words that say nothing, because too many other stores have them in their names.
LEFT_OUT = """
barbers bean best coffee counter express global highs home it live me merchants national needs
next only pizza popular stand standard wash works
"""
# Everyday words and first names that are well-known brands. They stay, but only a country, a
# company word or a number can follow them (Brand.stands_alone). Names with up to three letters or
# digits always stand alone and need no entry.
STAND_ALONE = """
acme adagio admiral alice alley amici amigo amigos atmosphere avenue away barrys beacon bell
bench bentley boarders bosco brick browns buckle budget bumpers camper canopy cardenas carters
casino certified champion chapters chase checkers chloe clarion clark clarks cleo coach coco
colins columbia conrad converse copelands costa courtyard crawford crown curves daniels delta
diesel dish dynamite earls eclipse edition element emma enterprise equinox expert fairmont
fairweather ferguson flyers franz gabes garage gate giant graduate guardian guess gulf hampton
harveys hell hermes hess holiday hudson humana husky icing indigo iris irving islands jacks
jacksons jared jigsaw jockey joey journeys justice kimpton kings laura lawson leons liberty lids
loft loves lucky lush mango marathon marcs marks metro michaels midas mikes milestones
millennium mohawk monki montanas moores mustang nathans nationwide naturalizer neat nectar nobu
nuance onesource opticalia optimum orchestra oriental origins orsay pals paul pavilions perkins
persona petro picture pilot pink pioneer potbelly progressive prudential pueblo puma purple
quickly rainbow rebel refuel regis renaissance reserved rhodes rise rituals rocket rockport
rogers roots roses rosewood ross rumble salamander scores sears shakes shamrock shell sierra
sirens smiths snipes snooze soma sonic spar specialized spectrum sprint staples stewarts
stitches stokes stripes subway sundance sunnyside tangerine target tempo thrifty tribe triumph
twisters unleashed upwest valentine vince vivo watsons webster westin windsor winners yesway
"""


def main() -> None:
    """Read the source and write both files."""
    paths = {path: MerchantType(key) for key, files in TYPES.items() for path in files.split()}
    with ThreadPoolExecutor(8) as several:
        files = several.map(lambda path: read(f"data/brands/{path}.json"), paths)
        content = {path: json.loads(text) for path, text in zip(paths, files, strict=True)}
    own = read_pack_file(FOLDER / OWN_LIST, BrandList)
    left_out = {*LEFT_OUT.split(), *(brand_key(one.name) for one in own.brands)}
    stand_alone = set(STAND_ALONE.split())

    names: dict[str, str] = {}
    types: dict[str, set[MerchantType]] = {}
    for path, merchant_type in paths.items():
        for name in names_in(content[path]["items"]):
            key = brand_key(name)
            if key and key not in left_out:
                # Different spellings of one name are one brand, with the first in the alphabet.
                names[key] = min(name, names.get(key, name))
                types.setdefault(key, set()).add(merchant_type)
    if unknown := stand_alone - set(names):
        print("Not in the source, so remove them from STAND_ALONE:", *sorted(unknown))

    brands = tuple(
        ListedBrand(
            name=names[key], types=tuple(sorted(types[key])), stands_alone=key in stand_alone
        )
        for key in sorted(names)
    )
    source = BrandSource(
        name="Name Suggestion Index",
        address=ADDRESS,
        version=VERSION,
        commit=COMMIT,
        license="BSD-3-Clause",
        license_file=LICENSE_FILE,
        checksum=checksum_of(brands),
    )
    write(OUTSIDE_LIST, as_file(source, brands))
    write(LICENSE_FILE, read("LICENSE.md").decode())
    print(f"{len(brands)} brands written. Look at the changes before you commit them.")


def read(path: str) -> bytes:
    """Return a file of the source. Stops if it is missing."""
    with urllib.request.urlopen(f"{FILES}/{path}", timeout=60) as answer:  # noqa: S310 - always https
        content: bytes = answer.read()
    return content


def names_in(items: Iterable[dict[str, object]]) -> Iterator[str]:
    """Return the names of stores in Canada, the US or everywhere, in Latin letters."""
    for item in items:
        places = item.get("locationSet", {})
        if "displayName" not in item or not is_here(places):
            continue
        shown = str(item["displayName"])
        # Not the tag "brand": with it, every department of a store would be the store itself.
        for name in (shown, str(item.get("tags", {}).get("name", shown))):
            # "Example (Canada)" tells entries of the source apart and is not part of the name.
            yield in_latin_letters(re.sub(r"\s*\([^)]*\)$", "", name))


def is_here(places: dict[str, list[object]]) -> bool:
    """Say whether a brand has stores in Canada or the US."""
    left_out = {str(one).lower() for one in places.get("exclude", [])}
    included = [str(one) for one in places.get("include", ["001"])]
    return any(map(HERE.fullmatch, included)) and not {"us", "ca"} <= left_out


def in_latin_letters(name: str) -> str:
    """Leave out the words with letters that a bank here does not write."""
    words = unicodedata.normalize("NFC", name).split()
    return " ".join(
        word
        for word in words
        if all(unicodedata.name(one, "").startswith("LATIN") for one in word if one.isalpha())
    )


def as_file(source: BrandSource, brands: Iterable[ListedBrand]) -> str:
    """Return the list with one brand on each line, so that changes are easy to read."""
    origin = json.dumps(source.model_dump(), indent=2, ensure_ascii=False).replace("\n", "\n  ")
    lines = ",\n".join(f"    {as_line(one)}" for one in brands)
    return f'{{\n  "schema_version": 1,\n  "source": {origin},\n  "brands": [\n{lines}\n  ]\n}}\n'


def write(name: str, text: str) -> None:
    """Write a file with the same line endings on every system."""
    (FOLDER / name).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
