"""Loads the known brands that come with the program (Engine Design, section 8.3)."""

from pathlib import Path

from transaction_classification.adapters.profile_files import ProfileFileError, read_pack_file
from transaction_classification.application.brand_list import BrandList, BrandWordList
from transaction_classification.core.brands import Brand, BrandFinder, brand_key

OWN_LIST = "online.json"
OUTSIDE_LIST = "name-suggestion-index.json"
WORDS = "words.json"


def load_brand_finder(packs_folder: Path) -> BrandFinder:
    """Return the search with all files of the program."""
    words = read_pack_file(packs_folder / "brands" / WORDS, BrandWordList).as_words()
    return BrandFinder(load_brands(packs_folder), words)


def load_brands(packs_folder: Path) -> tuple[Brand, ...]:
    """Return the brands of both files. None of them may be in both."""
    folder = packs_folder / "brands"
    own = read_pack_file(folder / OWN_LIST, BrandList).as_brands()
    outside = read_pack_file(folder / OUTSIDE_LIST, BrandList).as_brands()
    if {brand_key(one.name) for one in own} & {brand_key(one.name) for one in outside}:
        raise ProfileFileError(f"{OUTSIDE_LIST}: a brand is also in {OWN_LIST}")
    return own + outside
