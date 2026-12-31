"""Puts the parts together that answer the browser."""

import mimetypes
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, Response
from fastapi.staticfiles import StaticFiles

from transaction_classification.api.access import START_PATH, Access, AccessMiddleware
from transaction_classification.api.accounts import accounts_routes
from transaction_classification.api.bank_categories import bank_categories_routes
from transaction_classification.api.categories import categories_routes
from transaction_classification.api.errors import (
    API_PATH,
    PROBLEM_ANSWERS,
    UnexpectedErrors,
    answer_errors,
)
from transaction_classification.api.export import export_routes
from transaction_classification.api.history import history_routes
from transaction_classification.api.layouts import layouts_routes
from transaction_classification.api.page import page_routes
from transaction_classification.api.payee_defaults import payee_defaults_routes
from transaction_classification.api.payees import payees_routes
from transaction_classification.api.preferences import preferences_routes
from transaction_classification.api.review import review_routes
from transaction_classification.api.revisions import revision_in
from transaction_classification.api.rules import rules_routes
from transaction_classification.api.session import session_routes
from transaction_classification.api.targets import targets_routes
from transaction_classification.application.categories import StarterCategory
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.own_targets import Targets
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings
from transaction_classification.application.targets import TargetProfile


def create_app(
    page_folder: Path,
    access: Access,
    settings: Settings,
    session: Session,
    stop_program: Callable[[], None],
    starter: Sequence[StarterCategory] = (),
    targets: Sequence[TargetProfile] = (),
) -> FastAPI:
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

    app.mount(
        API_PATH, create_api(settings, session.layouts, session, stop_program, starter, targets)
    )
    app.include_router(page_routes(page_folder, settings))
    app.mount("/", StaticFiles(directory=page_folder, html=True))
    return app


def create_api(
    settings: Settings,
    layouts: Layouts,
    session: Session,
    stop_program: Callable[[], None],
    starter: Sequence[StarterCategory] = (),
    targets: Sequence[TargetProfile] = (),
) -> FastAPI:
    """Return what the page's code talks to. It is separate, because its errors are different."""
    api = FastAPI(
        title="Transaction Classification",
        version="1",  # of the contract, not of the program
        license_info={"name": "Apache License 2.0", "identifier": "Apache-2.0"},
        servers=[{"url": API_PATH}],
        responses=PROBLEM_ANSWERS,
        generate_unique_id_function=lambda route: route.name,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
    )
    answer_errors(api)
    all_targets = Targets(settings, targets)
    api.include_router(accounts_routes(settings))
    api.include_router(categories_routes(settings, session, starter))
    api.include_router(bank_categories_routes(settings, session))
    api.include_router(layouts_routes(layouts))
    api.include_router(payees_routes(settings, session))
    api.include_router(payee_defaults_routes(settings, session))
    api.include_router(rules_routes(settings))
    api.include_router(preferences_routes(settings, all_targets))
    api.include_router(session_routes(session))
    api.include_router(history_routes(session))
    api.include_router(review_routes(session))
    api.include_router(targets_routes(all_targets, session))
    api.include_router(export_routes(session, all_targets))

    @api.post("/quit", status_code=204)
    def quit_program(if_match: Annotated[str | None, Header()] = None) -> None:
        """Stop. With open files, If-Match says which state of the session may be discarded."""
        session.check_stop(None if if_match is None else revision_in(if_match))
        stop_program()

    return api
