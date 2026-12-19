"""Sends the page in the colors that the user chose.

The page could load them itself, but it would show other colors for a moment first
(Technology and Standards, section 9.1).
"""

import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from transaction_classification.application.settings import Preferences, Settings


def page_routes(page_folder: Path, settings: Settings) -> APIRouter:
    """Return the addresses of the page itself. Its other files are sent as they are."""
    routes = APIRouter()

    # No "async": reading the files would stop all other requests for that time.
    @routes.get("/")
    @routes.get("/index.html")
    def page() -> HTMLResponse:
        text = (page_folder / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(with_colors(text, settings.preferences()))

    return routes


def with_colors(page: str, preferences: Preferences) -> str:
    """Return the page with the chosen colors on its first element."""
    # Both values are from a fixed list, so they cannot change anything else in the page.
    page = re.sub(r'data-theme="\w+"', f'data-theme="{preferences.theme}"', page, count=1)
    return re.sub(r'data-mode="\w+"', f'data-mode="{preferences.color_mode}"', page, count=1)
