"""Puts the parts together that answer the browser."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


def create_app(page_folder: Path) -> FastAPI:
    """Return the web application that serves the built page from this folder."""
    # Other programs can change the type of .js in the Windows registry. Browsers then refuse it.
    mimetypes.add_type("text/javascript", ".js")

    # The built-in pages of FastAPI load files from the internet, so they are switched off.
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.mount("/", StaticFiles(directory=page_folder, html=True))
    return app
