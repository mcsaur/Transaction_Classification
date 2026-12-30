"""The target profiles that the program knows: the shipped ones and those of the user."""

import threading
from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import ValidationError

from transaction_classification.application.settings import (
    SavedTarget,
    Settings,
    TargetKeyTakenError,
    TargetNameTakenBySwitchedOffError,
    TargetNameTakenError,
    TargetNotFoundError,
)
from transaction_classification.application.targets import TargetProfile
from transaction_classification.core.cleanup import simple_text


class BuiltInTargetError(Exception):
    """A target profile that comes with the program cannot be changed, only copied."""


class FixedInTargetError(Exception):
    """The key and the format of a target profile never change. Nothing was saved."""


class NotTestedError(Exception):
    """Only a shipped profile can name tested versions, because its import was recorded."""


@dataclass(frozen=True)
class Target:
    """A target profile as the page lists it."""

    key: str
    program: str
    format: str
    version: int
    is_builtin: bool
    is_active: bool
    # None for a shipped profile, which cannot be changed.
    revision: int | None
    # None if a saved profile breaks a rule of this version of the program. It is not used.
    profile: TargetProfile | None = field(repr=False)


@dataclass(frozen=True)
class TargetInUse:
    """The profile that a file is written with, as it is saved now."""

    profile: TargetProfile = field(repr=False)
    # Another one means that the file could be different. None for a shipped profile.
    revision: int | None


class Targets:
    """Reads and saves target profiles for one user. The shipped ones come first."""

    def __init__(self, settings: Settings, shipped: Sequence[TargetProfile]) -> None:
        """Know the shipped profiles. Those of the user are read anew every time."""
        self._settings = settings
        self._shipped = tuple(shipped)
        # Names are compared with the shipped ones here. Two saves at once must not both pass.
        self._lock = threading.Lock()

    def all(self) -> list[Target]:
        """Return every profile, the shipped ones first."""
        shipped = [
            Target(
                one.key,
                one.program,
                one.format,
                1,
                is_builtin=True,
                is_active=True,
                revision=None,
                profile=one,
            )
            for one in self._shipped
        ]
        return shipped + [_target(one) for one in self._settings.targets()]

    def to_use(self, key: str) -> TargetInUse:
        """Return the profile that a file is written with, together with its revision.

        Raise TargetNotFoundError, also if it is switched off or breaks a newer rule.
        """
        for one in self.all():
            if one.key == key and one.is_active and one.profile:
                return TargetInUse(one.profile, one.revision)
        raise TargetNotFoundError

    def add(self, profile: TargetProfile) -> Target:
        """Save a new profile.

        Raise NotTestedError, TargetKeyTakenError, TargetNameTakenError or
        TargetNameTakenBySwitchedOffError.
        """
        _check_not_tested(profile)
        with self._lock:
            if profile.key in {one.key for one in self.all()}:
                raise TargetKeyTakenError
            self._check_name(profile)
            return _target(
                self._settings.add_target(
                    profile.key, profile.program, profile.format, _saved(profile)
                )
            )

    def change(
        self,
        key: str,
        revision: int,
        *,
        profile: TargetProfile | None = None,
        is_active: bool | None = None,
    ) -> Target:
        """Save a new version, or switch the profile on or off.

        Raise BuiltInTargetError, FixedInTargetError, NotTestedError, TargetNotFoundError,
        TargetNameTakenError, TargetNameTakenBySwitchedOffError, or OldRevisionError if revision
        is not the current one.
        """
        with self._lock:
            if key in {one.key for one in self._shipped}:
                raise BuiltInTargetError
            new_version = None
            if profile:
                formats = {one.key: one.format for one in self._settings.targets()}
                if key not in formats:
                    raise TargetNotFoundError
                if (profile.key, profile.format) != (key, formats[key]):
                    raise FixedInTargetError
                _check_not_tested(profile)
                self._check_name(profile)
                new_version = (profile.program, _saved(profile))
            return _target(
                self._settings.change_target(
                    key, revision, new_version=new_version, is_active=is_active
                )
            )

    def _check_name(self, profile: TargetProfile) -> None:
        """Refuse a name that another profile of this format has, and say if that one is off."""
        for one in self.all():
            if (
                one.key != profile.key
                and one.format == profile.format
                and simple_text(one.program) == simple_text(profile.program)
            ):
                raise TargetNameTakenError if one.is_active else TargetNameTakenBySwitchedOffError


def _check_not_tested(profile: TargetProfile) -> None:
    if profile.tested_versions:
        raise NotTestedError


def _target(saved: SavedTarget) -> Target:
    profile: TargetProfile | None
    try:
        profile = TargetProfile.model_validate_json(saved.definition)
    except ValidationError:
        profile = None  # saved before a rule was added; the page shows it as not usable
    if profile and (
        (profile.key, profile.format) != (saved.key, saved.format) or profile.tested_versions
    ):
        profile = None
    return Target(
        saved.key,
        saved.program,
        saved.format,
        saved.version,
        is_builtin=False,
        is_active=saved.is_active,
        revision=saved.revision,
        profile=profile,
    )


def _saved(profile: TargetProfile) -> str:
    return profile.model_dump_json(exclude_none=True)
