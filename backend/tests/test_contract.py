"""The contract in the repository is the one that the code has: API-01."""

from pathlib import Path

from transaction_classification.api.contract import contract

FILE = Path(__file__).parents[2] / "contracts" / "openapi.json"


def test_the_contract_matches_the_code() -> None:
    """If this fails after a wanted change: uv run scripts/check.py --fix"""
    assert FILE.read_text(encoding="utf-8") == contract()
