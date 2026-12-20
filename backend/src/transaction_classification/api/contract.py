"""Describes the API as OpenAPI. The page's types are generated from it (API-01)."""

import json
from typing import cast

from transaction_classification.api.app import create_api
from transaction_classification.api.errors import Problem
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.session import Session
from transaction_classification.application.settings import Settings


def contract() -> str:
    """Return the text of contracts/openapi.json."""
    # Nothing is called here, so no settings and no session are needed.
    api = create_api(
        cast("Settings", None), cast("Layouts", None), cast("Session", None), lambda: None
    )
    description = api.openapi()
    # FastAPI adds only what an address uses itself, not what all of them can answer.
    problem = Problem.model_json_schema(ref_template="#/components/schemas/{model}")
    used = problem.pop("$defs")
    description["components"]["schemas"] |= used | {"Problem": problem}
    return json.dumps(description, indent=2, ensure_ascii=False) + "\n"
