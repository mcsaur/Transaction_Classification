"""Reads and changes the preferences of the user."""

from typing import Annotated

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.own_targets import Targets
from transaction_classification.application.settings import (
    ColorMode,
    Preferences,
    Settings,
    Theme,
)


class PreferencesAnswer(BaseModel):
    """The preferences as they are saved now."""

    theme: Theme
    color_mode: ColorMode
    # The key of the target profile that an export starts with. It can be switched off by now.
    preferred_target: str | None
    revision: int


class PreferencesChange(BaseModel):
    """What to change. Whatever is left out stays as it is."""

    model_config = ConfigDict(extra="forbid")

    # Without "| None" in the type, the contract does not allow null.
    theme: Theme = Field(default=None)  # type: ignore[assignment]
    color_mode: ColorMode = Field(default=None)  # type: ignore[assignment]
    # Null means none from now on.
    preferred_target: str | None = None


def preferences_routes(settings: Settings, targets: Targets) -> APIRouter:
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
        preferred = None
        if "preferred_target" in change.model_fields_set:
            preferred = change.preferred_target or ""
        if preferred:
            targets.to_use(preferred)  # raises an error if no file can be written with it
        saved = settings.change_preferences(
            revision_in(if_match),
            theme=change.theme,
            color_mode=change.color_mode,
            preferred_target=preferred,
        )
        return _answer(saved, response)

    return routes


def _answer(preferences: Preferences, response: Response) -> PreferencesAnswer:
    response.headers["ETag"] = revision_out(preferences.revision)
    return PreferencesAnswer(
        theme=preferences.theme,
        color_mode=preferences.color_mode,
        preferred_target=preferences.preferred_target,
        revision=preferences.revision,
    )
