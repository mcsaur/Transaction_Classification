"""Puts the parts together that answer the browser."""

import mimetypes
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.staticfiles import StaticFiles

from transaction_classification.api.access import START_PATH, Access, AccessMiddleware
from transaction_classification.api.errors import API_PATH, UnexpectedErrors, answer_errors


def create_app(page_folder: Path, access: Access, stop_program: Callable[[], None]) -> FastAPI:
    """Return the web application that serves the built page to whoever has access.

    stop_program must return at once and let the answer to the page go out first.
    """
    # Other programs can change the type of .js in the Windows registry. Browsers then refuse it.
    mimetypes.add_type("text/javascript", ".js")

    # The built-in pages of FastAPI load files from the internet, so they are switched off.
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.add_middleware(UnexpectedErrors)
    app.add_middleware(AccessMiddleware, access=access)  # added last, so it comes first

    @app.get(START_PATH)
    async def start(key: str = "") -> Response:
        return access.exchange(key)

    @app.post(START_PATH)
    async def new_start_key() -> dict[str, str]:
        return {"start_key": access.new_start_key()}

    app.mount(API_PATH, create_api(stop_program))
    app.mount("/", StaticFiles(directory=page_folder, html=True))
    return app


def create_api(stop_program: Callable[[], None]) -> FastAPI:
    """Return what the page's code talks to. It is separate, because its errors are different."""
    api = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)
    answer_errors(api)

    @api.post("/quit", status_code=204)
    async def quit_program() -> None:
        stop_program()

    return api
