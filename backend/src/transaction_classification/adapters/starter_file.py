"""Loads the starter categories that come with the program (Taxonomy Design, section 6)."""

from pathlib import Path

from transaction_classification.adapters.profile_files import read_pack_file
from transaction_classification.application.categories import StarterCategory
from transaction_classification.application.starter_list import StarterList


def load_starter_categories(packs_folder: Path) -> tuple[StarterCategory, ...]:
    """Return the main categories of the list, each with those below it."""
    file = packs_folder / "starter-categories" / "personal.json"
    return read_pack_file(file, StarterList).as_categories()
