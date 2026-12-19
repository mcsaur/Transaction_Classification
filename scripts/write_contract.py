"""Writes contracts/openapi.json from the code. scripts/check.py --fix runs this."""

from pathlib import Path

from transaction_classification.api.contract import contract

FILE = Path(__file__).parents[1] / "contracts" / "openapi.json"

if __name__ == "__main__":
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(contract(), encoding="utf-8", newline="\n")
