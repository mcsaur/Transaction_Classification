"""Loads the layouts that come with the program."""

import json
from pathlib import Path

from pydantic import BaseModel, ValidationError

from transaction_classification.application.history import HistoryLayout
from transaction_classification.application.profiles import FileLayout, ImportProfile


class ProfileFileError(Exception):
    """A file in packs/ cannot be used. Names the file and the fields, but no values."""


def load_import_profiles(packs_folder: Path) -> tuple[ImportProfile, ...]:
    """Return all shipped profiles, sorted by key. One wrong profile is an error, never left out."""
    return _load_all(packs_folder / "import-profiles", ImportProfile)


def load_history_layouts(packs_folder: Path) -> tuple[HistoryLayout, ...]:
    """Return the layouts for the exports of budget programs, in the same way."""
    return _load_all(packs_folder / "history-layouts", HistoryLayout)


def _load_all[Layout: FileLayout](folder: Path, model: type[Layout]) -> tuple[Layout, ...]:
    layouts = tuple(_load(file, model) for file in sorted(folder.glob("*.json")))
    if not layouts:
        raise ProfileFileError(f"There are no {folder.name} in the packs folder.")
    return layouts


def _load[Layout: FileLayout](file: Path, model: type[Layout]) -> Layout:
    profile = read_pack_file(file, model)
    if profile.key != file.stem:
        raise ProfileFileError(f"{file.name}: the file must be named after its key")
    return profile


def read_pack_file[Model: BaseModel](file: Path, model: type[Model]) -> Model:
    """Return the checked content of a JSON file that comes with the program."""
    try:
        content = file.read_bytes()
    except OSError:
        raise ProfileFileError(f"{file.name}: cannot be read") from None
    try:
        # Pydantic would silently use the last of two fields with the same name.
        json.loads(content, object_pairs_hook=_no_repeated_fields)
        return model.model_validate_json(content)
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, one['loc'])) or 'file'}: {one['msg']}" for one in error.errors()
        ]
        raise ProfileFileError(f"{file.name}: {'; '.join(problems)}") from None
    except ValueError:
        raise ProfileFileError(f"{file.name}: not valid JSON, or a field is repeated") from None


def _no_repeated_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) < len(pairs):
        raise ValueError
    return fields
