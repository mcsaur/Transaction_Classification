"""Reads and changes the preferences of the user."""

import re
from typing import Annotated

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from transaction_classification.application.settings import (
    ColorMode,
    OldRevisionError,
    Preferences,
    Settings,
    Theme,
)


class PreferencesAnswer(BaseModel):
    """The preferences as they are saved now."""

    theme: Theme
    color_mode: ColorMode
    revision: int


class PreferencesChange(BaseModel):
    """What to change. Whatever is left out stays as it is."""

    model_config = ConfigDict(extra="forbid")

    # Without "| None" in the type, the contract does not allow null.
    theme: Theme = Field(default=None)  # type: ignore[assignment]
    color_mode: ColorMode = Field(default=None)  # type: ignore[assignment]


def preferences_routes(settings: Settings) -> APIRouter:
    """Return the addresses for the preferences of one user."""
    routes = APIRouter()

    # No "async": reading the file would stop all other requests for that time.
    @routes.get("/preferences")
    def get_preferences(response: Response) -> PreferencesAnswer:
        return _answer(settings.preferences(), response)

    @routes.patch("/preferences")
    def change_preferences(
        change: PreferencesChange, if_match: Annotated[str, Header()], response: Response
    ) -> PreferencesAnswer:
        saved = settings.change_preferences(
            revision_in(if_match), theme=change.theme, color_mode=change.color_mode
        )
        return _answer(saved, response)

    return routes


def revision_in(if_match: str) -> int:
    """Return the revision from a header such as "3", with the quotation marks."""
    found = re.fullmatch(r'"([1-9][0-9]{0,15})"', if_match)
    if not found:  # no revision that this program gave out
        raise OldRevisionError
    return int(found[1])


def _answer(preferences: Preferences, response: Response) -> PreferencesAnswer:
    response.headers["ETag"] = f'"{preferences.revision}"'
    return PreferencesAnswer(
        theme=preferences.theme,
        color_mode=preferences.color_mode,
        revision=preferences.revision,
    )
