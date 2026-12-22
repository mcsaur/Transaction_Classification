"""Computes the transaction numbers (Export Design, section 3).

Budget programs skip the numbers that they have already. So the recipe is frozen: with any other
number for the same row, they would add it again.
"""

import hashlib
import json
from base64 import b32encode
from collections import Counter
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from transaction_classification.core.same_rows import RowKey

_BYTES = 10  # 80 bits, which are exactly 16 characters in Base32


def row_number(reference_key: str, key: RowKey) -> str:
    """Return the number of one bank row of the account with this reference key."""
    day, amount, text, counter = key
    return _number("TC1", reference_key, day, amount, text, counter)


def transfer_number(
    from_reference_key: str,
    to_reference_key: str,
    money_out_date: date,
    amount: Decimal,
    counter: int,
) -> str:
    """Return the number of one transfer between two own accounts, the same from both sides.

    The amount can be the one of either side. The counter tells equal transfers apart.
    """
    return _number(
        "TC1-transfer",
        from_reference_key,
        to_reference_key,
        money_out_date.isoformat(),
        str(abs(amount)),
        counter,
    )


def shared_numbers(numbers: Iterable[str]) -> frozenset[str]:
    """Return the numbers that occur more than once.

    With each row given once, these belong to different rows, and a budget program would skip all
    but one of them. So nothing may be exported then.
    """
    return frozenset(number for number, times in Counter(numbers).items() if times > 1)


def _number(*values: str | int) -> str:
    # Accents stay as they are, in UTF-8. Escaped as \u00c9, they would give another number.
    text = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    short = hashlib.sha256(text.encode("utf-8")).digest()[:_BYTES]
    return f"TC1-{b32encode(short).decode('ascii')}"
