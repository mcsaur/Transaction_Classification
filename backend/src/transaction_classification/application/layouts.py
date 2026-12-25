"""The bank layouts that the program knows: the shipped ones and those of the user."""

import threading
from dataclasses import dataclass, field

from pydantic import ValidationError

from transaction_classification.application.history import HistoryLayout
from transaction_classification.application.profiles import ImportProfile, comparable
from transaction_classification.application.settings import (
    LayoutKeyTakenError,
    LayoutNameTakenError,
    SavedLayout,
    Settings,
)


class BuiltInLayoutError(Exception):
    """A layout that comes with the program cannot be changed, only copied."""


class KeyChangedError(Exception):
    """The key of a layout never changes. Nothing was saved."""


@dataclass(frozen=True)
class Layout:
    """A layout as the page lists it."""

    key: str
    name: str
    version: int
    is_builtin: bool
    is_active: bool
    # None for a shipped layout, which cannot be changed.
    revision: int | None
    # None if a saved layout breaks a rule of this version of the program. It is not used.
    profile: ImportProfile | None = field(repr=False)


class Layouts:
    """Reads and saves layouts for one user. The shipped ones come first."""

    def __init__(
        self,
        settings: Settings,
        shipped: tuple[ImportProfile, ...],
        for_history: tuple[HistoryLayout, ...] = (),
    ) -> None:
        """Know the shipped layouts. Those of the user are read anew every time.

        for_history are those for the exports of budget programs. No bank file is read with them.
        """
        self.for_history = for_history
        self._settings = settings
        self._shipped = shipped
        # Names are compared here, without case. Two saves at once must not both pass.
        self._lock = threading.Lock()

    def all(self) -> list[Layout]:
        """Return every layout, the shipped ones first."""
        shipped = [
            Layout(
                one.key, one.name, 1, is_builtin=True, is_active=True, revision=None, profile=one
            )
            for one in sorted(self._shipped, key=lambda one: comparable(one.name))
        ]
        return shipped + [_layout(one) for one in self._settings.layouts()]

    def to_recognize(self) -> tuple[ImportProfile, ...]:
        """Return the layouts that a new file is compared with."""
        return tuple(one.profile for one in self.all() if one.is_active and one.profile)

    def add(self, profile: ImportProfile) -> Layout:
        """Save a new layout. Raise LayoutKeyTakenError or LayoutNameTakenError."""
        with self._lock:
            if profile.key in {one.key for one in self.all()}:
                raise LayoutKeyTakenError
            self._check_name(profile)
            return _layout(self._settings.add_layout(profile.key, profile.name, _saved(profile)))

    def change(
        self,
        key: str,
        revision: int,
        *,
        profile: ImportProfile | None = None,
        is_active: bool | None = None,
    ) -> Layout:
        """Save a new version, or switch the layout on or off.

        Raise BuiltInLayoutError, KeyChangedError, LayoutNotFoundError, LayoutNameTakenError, or
        OldRevisionError if revision is not the current one.
        """
        with self._lock:
            if key in {one.key for one in self._shipped}:
                raise BuiltInLayoutError
            new_version = None
            if profile:
                if profile.key != key:
                    raise KeyChangedError
                self._check_name(profile)
                new_version = (profile.name, _saved(profile))
            saved = self._settings.change_layout(
                key, revision, new_version=new_version, is_active=is_active
            )
            return _layout(saved)

    def _check_name(self, profile: ImportProfile) -> None:
        """Refuse a name that another layout has, also with other capitals."""
        others = [one for one in self.all() if one.key != profile.key]
        if comparable(profile.name) in {comparable(one.name) for one in others}:
            raise LayoutNameTakenError


def _saved(profile: ImportProfile) -> str:
    return profile.model_dump_json(by_alias=True, exclude_none=True)


def _layout(saved: SavedLayout) -> Layout:
    try:
        profile = ImportProfile.model_validate_json(saved.definition)
    except ValidationError:
        profile = None  # saved before a rule was added; the page shows it as not usable
    if profile and profile.key != saved.key:
        profile = None
    return Layout(
        saved.key,
        saved.name,
        saved.version,
        is_builtin=False,
        is_active=saved.is_active,
        revision=saved.revision,
        profile=profile,
    )
