"""Shows what a file for a budget program looks like, with invented entries (Export Design, 2.3).

The entries go through the same steps as a real export, so the preview cannot promise anything else.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from transaction_classification.application.categories import Category
from transaction_classification.application.export_file import Entry, FileWriter, write_file
from transaction_classification.application.mapping import LayoutProblem, problems_of
from transaction_classification.application.settings import Account
from transaction_classification.application.targets import (
    FileFormat,
    LinkedTransfers,
    TargetProfile,
)
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.numbers import row_number, transfer_number

# They decide nothing in the file, and a new profile gets its name last.
_NOT_CHOSEN_YET = {"key": "preview", "program": "Preview"}

_CHECKING = Account("example-checking", "Example Checking", "Example Bank", "USD", id="checking")
_SAVINGS = Account("example-savings", "Example Savings", "Example Bank", "USD", id="savings")
_ACCOUNTS = (_CHECKING, _SAVINGS)


def _category(one_id: str, name: str, kind: CategoryKind, parent_id: str | None = None) -> Category:
    return Category(one_id, name, "", kind, parent_id, None, is_active=True, revision=1)


_CATEGORIES = (
    _category("food", "Food", CategoryKind.EXPENSE),
    # With a character that some programs need replaced.
    _category("coffee", "Coffee/Tea", CategoryKind.EXPENSE, "food"),
    _category("home", "Home", CategoryKind.EXPENSE),
    _category("furniture", "Furniture", CategoryKind.EXPENSE, "home"),
    _category("transfer", "Transfer", CategoryKind.TRANSFER),
    _category("own", "Own Accounts", CategoryKind.TRANSFER, "transfer"),
)

# Two days that show which part of a date is the month.
_FIRST = date(2026, 10, 2)
_LAST = date(2026, 10, 31)
_MOVED = Decimal("200.00")
# A payee with its category.
_FURNITURE = ("Example Furniture", "furniture")


@dataclass(frozen=True)
class TargetPreview:
    """What a draft makes of the invented entries, or why it is not usable yet."""

    problems: tuple[LayoutProblem, ...] = ()
    # The whole file.
    text: str | None = field(default=None, repr=False)


def preview_target(
    draft: Mapping[str, object], writers: Mapping[FileFormat, FileWriter]
) -> TargetPreview:
    """Write a file with invented entries as the draft says. Nothing is saved.

    The key and the name can be missing, because the file does not contain them.
    """
    try:
        target = TargetProfile.model_validate({**_NOT_CHOSEN_YET, **draft})
    except ValidationError as error:
        return TargetPreview(problems=problems_of(error))
    content = write_file(_entries(target), _ACCOUNTS, _CATEGORIES, target, writers)
    return TargetPreview(text=content.decode("utf-8"))


def _entries(target: TargetProfile) -> list[Entry]:
    entries = [
        # An accent, and a text that a spreadsheet could run as a formula.
        _row(_CHECKING, _FIRST, "-4.50", ("Example Café", "coffee"), "=EXAMPLE CAFÉ 12"),
        _row(_CHECKING, _FIRST, "-1234.50", _FURNITURE, "EXAMPLE FURNITURE"),
        # A refund goes back to its category.
        _row(_CHECKING, _LAST, "34.50", _FURNITURE, "EXAMPLE REFUND"),
    ]
    if target.capabilities.linked_transfers is LinkedTransfers.NONE:
        entries += [
            _row(_CHECKING, _LAST, f"-{_MOVED}", (_SAVINGS.name, "own"), "EXAMPLE TRANSFER OUT"),
            _row(_SAVINGS, _LAST, f"{_MOVED}", (_CHECKING.name, "own"), "EXAMPLE TRANSFER IN"),
        ]
    else:
        entries.append(
            Entry(
                row_ids=(),
                account_id=_CHECKING.id,
                date=_LAST,
                amount=-_MOVED,
                currency_code=_CHECKING.currency_code,
                number=transfer_number(
                    _CHECKING.reference_key, _SAVINGS.reference_key, _LAST, _MOVED, 1
                ),
                payee=_SAVINGS.name,
                category_id="own",
                original_text="EXAMPLE TRANSFER OUT",
                to_account_id=_SAVINGS.id,
                payee_is_account=True,
            )
        )
    if target.options.accounts_per_file == "one":
        return [one for one in entries if one.account_id == _CHECKING.id]
    return entries


def _row(
    account: Account, day: date, amount: str, shop: tuple[str, str], original_text: str
) -> Entry:
    payee, category_id = shop
    return Entry(
        row_ids=(),
        account_id=account.id,
        date=day,
        amount=Decimal(amount),
        currency_code=account.currency_code,
        number=row_number(account.reference_key, (day.isoformat(), amount, original_text, 1)),
        payee=payee,
        category_id=category_id,
        original_text=original_text,
    )
