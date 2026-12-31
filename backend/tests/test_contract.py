"""The contract in the repository is the one that the code has: API-01."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from transaction_classification.api.contract import contract

FILE = Path(__file__).parents[2] / "contracts" / "openapi.json"
# What the contract uses of JSON Schema. A new word is fine if it is part of the standard.
KEYWORDS = {
    *("$ref", "additionalProperties", "anyOf", "const", "default", "description", "enum"),
    # "discriminator" is a word of OpenAPI, for the field that tells the forms apart.
    *("discriminator", "oneOf"),
    *("format", "items", "maxItems", "maxLength", "maxProperties", "maximum"),
    *("minItems", "minLength", "minProperties", "minimum"),
    *("pattern", "properties", "propertyNames", "required", "title", "type", "uniqueItems"),
}


def schemas(value: Any) -> Iterator[dict[str, Any]]:  # noqa: ANN401
    """Return this schema and all inside it."""
    yield value
    inside = [*value.get("anyOf", ()), *value.get("oneOf", ())]
    inside += value.get("properties", {}).values()
    inside += [
        value[one] for one in ("items", "additionalProperties", "propertyNames") if one in value
    ]
    for one in inside:
        if isinstance(one, dict):
            yield from schemas(one)


def test_the_contract_matches_the_code() -> None:
    """If this fails after a wanted change: uv run scripts/check.py --fix"""
    assert FILE.read_text(encoding="utf-8") == contract()


def test_schemas_use_only_words_of_the_standard() -> None:
    """Pydantic writes limits that JSON Schema does not know, such as "ge" for a date."""
    described = json.loads(contract())["components"]["schemas"]

    unknown = {
        (name, word)
        for name, whole in described.items()
        for one in schemas(whole)
        for word in one.keys() - KEYWORDS
    }

    assert unknown == set()


def test_every_address_says_that_it_can_refuse() -> None:
    addresses = json.loads(contract())["paths"]

    answers = [
        one["responses"].keys() for address in addresses.values() for one in address.values()
    ]

    assert answers
    assert all({"4XX", "default"} <= one for one in answers)
