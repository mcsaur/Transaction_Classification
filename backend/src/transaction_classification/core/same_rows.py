"""Recognizes the same bank row in two downloads (Export Design, section 3)."""

import unicodedata
from collections import Counter
from collections.abc import Iterable

from transaction_classification.core.transactions import BankTransaction

# Date, amount, text and counter. Only comparable within one account.
type RowKey = tuple[str, str, str, int]


def text_for_comparison(original: str) -> str:
    """Return the text in Unicode NFC, trimmed and with single spaces, otherwise unchanged."""
    return " ".join(unicodedata.normalize("NFC", original).split())


def row_keys(transactions: Iterable[BankTransaction]) -> tuple[RowKey, ...]:
    """Return a key for each transaction of one file, in the same order.

    Equal rows are counted: two coffees on one day are two purchases, 1 and 2. A second download
    with both has the same two keys, and one that ended after the first coffee has only the first.
    """
    counted = Counter[tuple[str, str, str]]()
    keys: list[RowKey] = []
    for one in transactions:
        content = (one.date.isoformat(), str(one.amount), text_for_comparison(one.original_text))
        counted[content] += 1
        keys.append((*content, counted[content]))
    return tuple(keys)
