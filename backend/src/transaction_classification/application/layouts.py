"""The layouts that the program knows: the shipped ones and those of the user."""

import threading
from dataclasses import dataclass, field

from pydantic import ValidationError

from transaction_classification.application.history import HistoryLayout
from transaction_classification.application.profiles import FileLayout, ImportProfile, comparable
from transaction_classification.application.settings import (
    LayoutKeyTakenError,
    LayoutKind,
    LayoutNameTakenError,
    LayoutNotFoundError,
    SavedLayout,
    Settings,
)


class BuiltInLayoutError(Exception):
    """A layout that comes with the program cannot be changed, only copied."""


class KeyChangedError(Exception):
    """The key of a layout never changes. Nothing was saved."""


@dataclass(frozen=True)
class Layout[Definition: FileLayout]:
    """A layout as the page lists it."""

    key: str
    name: str
    version: int
    is_builtin: bool
    is_active: bool
    # None for a shipped layout, which cannot be changed.
    revision: int | None
    # None if a saved layout breaks a rule of this version of the program. It is not used.
    profile: Definition | None = field(repr=False)


class LayoutsOfKind[Definition: FileLayout]:
    """Reads and saves layouts of one kind for one user. The shipped ones come first."""

    def __init__(
        self,
        settings: Settings,
        kind: LayoutKind,
        model: type[Definition],
        shipped: tuple[Definition, ...],
        shipped_of_all_kinds: tuple[FileLayout, ...],
        lock: threading.Lock,
    ) -> None:
        """Know the shipped layouts. Those of the user are read anew every time.

        All kinds share the lock, because a key or a name is used only once.
        """
        self._settings = settings
        self._kind = kind
        self._model = model
        self._shipped = shipped
        self._shipped_of_all_kinds = shipped_of_all_kinds
        # Names are compared here, without case. Two saves at once must not both pass.
        self._lock = lock

    def all(self) -> list[Layout[Definition]]:
        """Return every layout of this kind, the shipped ones first."""
        shipped = [
            Layout(
                one.key, one.name, 1, is_builtin=True, is_active=True, revision=None, profile=one
            )
            for one in sorted(self._shipped, key=lambda one: comparable(one.name))
        ]
        saved = [one for one in self._settings.layouts() if one.kind is self._kind]
        return shipped + [self._layout(one) for one in saved]

    def to_recognize(self) -> tuple[Definition, ...]:
        """Return the layouts that a new file is compared with."""
        return tuple(one.profile for one in self.all() if one.is_active and one.profile)

    def add(self, profile: Definition) -> Layout[Definition]:
        """Save a new layout. Raise LayoutKeyTakenError or LayoutNameTakenError."""
        with self._lock:
            if profile.key in self._names():
                raise LayoutKeyTakenError
            self._check_name(profile)
            return self._layout(
                self._settings.add_layout(profile.key, profile.name, _saved(profile), self._kind)
            )

    def change(
        self,
        key: str,
        revision: int,
        *,
        profile: Definition | None = None,
        is_active: bool | None = None,
    ) -> Layout[Definition]:
        """Save a new version, or switch the layout on or off.

        Raise BuiltInLayoutError, KeyChangedError, LayoutNotFoundError, LayoutNameTakenError, or
        OldRevisionError if revision is not the current one.
        """
        with self._lock:
            if key in {one.key for one in self._shipped}:
                raise BuiltInLayoutError
            if key not in {one.key for one in self.all()}:
                raise LayoutNotFoundError
            new_version = None
            if profile:
                if profile.key != key:
                    raise KeyChangedError
                self._check_name(profile)
                new_version = (profile.name, _saved(profile))
            saved = self._settings.change_layout(
                key, revision, new_version=new_version, is_active=is_active
            )
            return self._layout(saved)

    def _names(self) -> dict[str, str]:
        """Return the names of all layouts of every kind, by key."""
        names = {one.key: one.name for one in self._shipped_of_all_kinds}
        return names | {one.key: one.name for one in self._settings.layouts()}

    def _check_name(self, profile: Definition) -> None:
        """Refuse a name that another layout has, also with other capitals."""
        others = [name for key, name in self._names().items() if key != profile.key]
        if comparable(profile.name) in {comparable(name) for name in others}:
            raise LayoutNameTakenError

    def _layout(self, saved: SavedLayout) -> Layout[Definition]:
        try:
            profile: Definition | None = self._model.model_validate_json(saved.definition)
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


class Layouts(LayoutsOfKind[ImportProfile]):
    """The bank layouts. Those for the exports of budget programs are in `for_history`.

    No bank file is read with one of them, and no export with a bank layout.
    """

    def __init__(
        self,
        settings: Settings,
        shipped: tuple[ImportProfile, ...],
        shipped_for_history: tuple[HistoryLayout, ...] = (),
    ) -> None:
        """Know the shipped layouts of both kinds."""
        both = (*shipped, *shipped_for_history)
        lock = threading.Lock()
        super().__init__(settings, LayoutKind.BANK, ImportProfile, shipped, both, lock)
        self.for_history = LayoutsOfKind(
            settings, LayoutKind.HISTORY, HistoryLayout, shipped_for_history, both, lock
        )


def _saved(profile: FileLayout) -> str:
    return profile.model_dump_json(by_alias=True, exclude_none=True)
