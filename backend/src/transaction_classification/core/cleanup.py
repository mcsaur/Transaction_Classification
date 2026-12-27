"""Makes the text that payees are recognized by (Engine Design, section 4).

It works on a copy. The original text stays as it is, and the transaction number uses only that.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Reference(StrEnum):
    """A part of a text that can change every time and says nothing about the payee."""

    # The amount in another currency and its rate: "9.00 USD@1.40000000".
    FOREIGN_AMOUNT = "foreign_amount"
    # The number of a store at the end: "@ - 4133".
    STORE_NUMBER = "store_number"
    # A number of which only the end can be read: "***********0000".
    MASKED_NUMBER = "masked_number"
    # The code after a star at the end: "*2K4AB1CD3".
    ORDER_NUMBER = "order_number"
    # The code after the word BILL at the end: "BILL 2K4AB1CD3".
    BILL_CODE = "bill_code"


# At least five letters and digits without a space, one of them a digit. So a name after a star,
# such as "*EXAMPLE", "*STUDIO 54" or "*7-ELEVEN", stays. Everything is lower case here.
_CODE = r"(?=[a-z]*[0-9])[a-z0-9]{5,}"
_REFERENCES = {
    Reference.FOREIGN_AMOUNT: re.compile(r"(?<!\S)[0-9]+(?:\.[0-9]+)? ?[a-z]{3} ?@ ?[0-9.]+(?!\S)"),
    Reference.STORE_NUMBER: re.compile(r"@ ?- ?[0-9]+$"),
    Reference.MASKED_NUMBER: re.compile(r"\*{4,}[a-z0-9]*"),
    Reference.ORDER_NUMBER: re.compile(rf"\* ?{_CODE}$"),
    Reference.BILL_CODE: re.compile(rf"(?<=\bbill) ?[*#]? ?\b{_CODE}$"),
}


@dataclass(frozen=True)
class FixedPositions:
    """Rows in which each part has its own place. Only the first part names the payee.

    A row is one of these if everything given here is true. At least one thing must be given.
    """

    name_length: int
    # How long the whole text is, with its spaces.
    length: int | None = None
    # How many capital letters are at its end, for example 2 for a region.
    capitals_at_end: int | None = None
    # A text at a fixed place, counted from 1.
    marker: str | None = None
    marker_position: int = 1
    # Where the place of the store is, counted from 1.
    city_position: int | None = None
    city_length: int = 0

    def fits(self, original: str) -> bool:
        """Say whether the text is written like this."""
        if self.length is not None and len(original) != self.length:
            return False
        if self.capitals_at_end is not None:
            end = original[-self.capitals_at_end :]
            if not (end.isascii() and end.isalpha() and end.isupper()):
                return False
        return self.marker is None or original.startswith(self.marker, self.marker_position - 1)


@dataclass(frozen=True)
class EndWords:
    """Words that are removed at the end, but only from texts with one of these beginnings."""

    words: str
    after: tuple[str, ...]


@dataclass(frozen=True)
class TextCleanup:
    """What a bank adds to the names of payees."""

    fixed_positions: tuple[FixedPositions, ...] = ()
    remove_at_start: tuple[str, ...] = ()
    remove_at_end: tuple[EndWords, ...] = ()
    references: frozenset[Reference] = frozenset()


def clean_text(original: str, cleanup: TextCleanup) -> str:
    """Return the text to recognize the payee by. If nothing else is left, the whole text."""
    # First, because joining the spaces would move everything.
    layout = _layout_of(original, cleanup)
    text = simple_text(original[: layout.name_length] if layout else original)
    # The end first: it depends on the beginning, which is removed after it.
    start = _longest_start(text, cleanup.remove_at_start)
    for end in cleanup.remove_at_end:
        if _longest_start(text, end.after):
            text = _without_end(text, simple_text(end.words))
    text = text[len(start) :].strip()
    for kind in Reference:  # always in the same order
        if kind in cleanup.references:
            text = simple_text(_REFERENCES[kind].sub("", text))
    return text or simple_text(original)


def without_city(name: str, original: str, cleanup: TextCleanup) -> str:
    """Return the bank's own name for a payee without the city at its end.

    Only the city that stands at its place in the original text is removed, and only whole words,
    also with the region after it. It stays if it belongs to the name of the store, or if no letter
    or digit would be left.
    """
    name = " ".join(name.split())
    layout = _layout_of(original, cleanup)
    if layout is None or layout.city_position is None:
        return name
    start = layout.city_position - 1
    city = simple_text(original[start : start + layout.city_length])
    store = simple_text(original[: layout.name_length])
    if not city or f" {store}".endswith(f" {city}"):
        return name
    region = simple_text(original[-layout.capitals_at_end :]) if layout.capitals_at_end else ""
    words = name.split()
    for place in (city, f"{city} {region}".rstrip()):
        count = len(place.split())
        if simple_text(" ".join(words[-count:])) == place:
            left = " ".join(words[:-count]).rstrip(" ,-")
            return left if any(one.isalnum() for one in left) else name
    return name


def _layout_of(original: str, cleanup: TextCleanup) -> FixedPositions | None:
    return next((one for one in cleanup.fixed_positions if one.fits(original)), None)


def simple_text(text: str) -> str:
    """Return the text in Unicode NFKC, in lower case and with single spaces."""
    # Lower case can take a letter apart, so its form is made again.
    lower = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", text).lower())
    return " ".join(lower.split())


def _longest_start(text: str, beginnings: Iterable[str]) -> str:
    """Return the longest of these beginnings that the text has, or nothing."""
    simple = (simple_text(one) for one in beginnings)
    return max((one for one in simple if starts_with_words(text, one)), key=len, default="")


def starts_with_words(text: str, words: str) -> bool:
    """Say whether the text starts with these whole words, so not INTERESTING for INTEREST."""
    after = text[len(words) :]
    return text.startswith(words) and not (words[-1:].isalnum() and after[:1].isalnum())


def _without_end(text: str, words: str) -> str:
    return text.removesuffix(words).rstrip() if f" {text}".endswith(f" {words}") else text
