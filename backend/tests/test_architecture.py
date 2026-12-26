"""Checks the rules about which part may use which (Technology and Standards, section 3)."""

import ast
import sys
from pathlib import Path

import pytest

PACKAGE = "transaction_classification"
SOURCE = Path(__file__).parents[1] / "src" / PACKAGE

# What each part may import from this program, besides itself.
ALLOWED_PARTS = {
    "core": set[str](),
    "application": {"core"},
    "adapters": {"core", "application"},
    "api": {"core", "application"},
}

# Names of banks and budget programs belong in packs/, never in these parts.
PRODUCT_NAMES = (
    *("simplii", "usaa"),
    *("mmex", "money manager", "homebank", "gnucash", "actual budget", "firefly", "kmymoney"),
    *("ynab", "quicken"),
)
NEUTRAL_PARTS = ("core", "application", "adapters")


def imported_modules(code: str, module_package: str) -> set[str]:
    """Return the full names of all modules that the code imports."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = module_package.split(".")[: -(node.level - 1) or None]
                prefix = ".".join([*base, node.module] if node.module else base)
            else:
                prefix = node.module or ""
            found |= {f"{prefix}.{alias.name}" for alias in node.names}
    return found


def forbidden_imports(part: str, modules: set[str]) -> set[str]:
    """Return the modules that a part of the program must not import."""
    bad: set[str] = set()
    for module in modules:
        top, _, rest = module.partition(".")
        if top == PACKAGE:
            other = rest.split(".")[0]
            if other in ALLOWED_PARTS and other != part and other not in ALLOWED_PARTS[part]:
                bad.add(module)
        elif part == "core" and top not in sys.stdlib_module_names:
            bad.add(module)
    return bad


@pytest.mark.parametrize("part", ALLOWED_PARTS)
def test_parts_import_only_what_they_may(part: str) -> None:
    files = list((SOURCE / part).rglob("*.py"))
    assert files, f"{part} has no files; was it renamed?"
    for file in files:
        package = ".".join([PACKAGE, *file.parent.relative_to(SOURCE).parts])
        modules = imported_modules(file.read_text(encoding="utf-8"), package)
        assert not forbidden_imports(part, modules), file


@pytest.mark.parametrize("part", NEUTRAL_PARTS)
def test_no_bank_or_budget_program_is_named(part: str) -> None:
    for file in (SOURCE / part).rglob("*.py"):
        text = file.read_text(encoding="utf-8").lower()
        assert [name for name in PRODUCT_NAMES if name in text] == [], file


@pytest.mark.parametrize(
    ("part", "code", "expected"),
    [
        ("core", "import decimal", set[str]()),
        ("core", "from pydantic import BaseModel", {"pydantic.BaseModel"}),
        ("core", "from ..api import routes", {f"{PACKAGE}.api.routes"}),
        ("core", f"from {PACKAGE} import application", {f"{PACKAGE}.application"}),
        ("application", f"from {PACKAGE}.core import money", set[str]()),
        ("application", f"import {PACKAGE}.adapters.csv", {f"{PACKAGE}.adapters.csv"}),
    ],
)
def test_the_import_check_notices_mistakes(part: str, code: str, expected: set[str]) -> None:
    assert forbidden_imports(part, imported_modules(code, f"{PACKAGE}.{part}")) == expected
