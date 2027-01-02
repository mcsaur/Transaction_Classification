"""Finds known brands in the cleaned text of a bank row (Engine Design, section 8.3).

The result only suggests a merchant type. It never chooses anything.
"""

import re
import unicodedata
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace

from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.merchants import MerchantType

BRANDS_SHOWN = 5
# A bank can cut a name short, but fewer letters fit too many names.
SHORTEST_CUT_NAME = 5
# The same for the last word of a text that says what a part of a store sells.
SHORTEST_CUT_WORD = 4
# The same for a country or a company word after a name, with its spaces: "of c" for "of canada".
SHORTEST_CUT_COUNTRY = 3
# Shorter names are too often a part of other names or an abbreviation.
LONGEST_SHORT_NAME = 3

# Comes after every other character.
_LAST_LETTER = "\U0010ffff"
_APOSTROPHES = str.maketrans("", "", "'\u2018\u2019`")
_NOT_IN_WORDS = re.compile(r"[\W_]+")
_BETWEEN_GROUPS = re.compile(r"[\s#@*]+")
# At least five letters and digits without a space, one of them a digit.
_CODE = re.compile(r"(?=[a-z]*[0-9])[a-z0-9]{5,}", re.IGNORECASE)


@dataclass(frozen=True)
class Brand:
    """A known name and what its stores can be."""

    name: str
    types: tuple[MerchantType, ...]
    # The name is an everyday word. Other stores have it in their names too, so nothing can
    # follow it but up to two country or company words, and one group with a digit, such as the
    # number of a store.
    stands_alone: bool = False


def brand_key(name: str) -> str:
    """Return the words of a name as they are compared.

    Case, accents, apostrophes, signs and "the" at the start do not count.
    """
    plain = unicodedata.normalize("NFKD", simple_text(name).translate(_APOSTROPHES))
    letters = "".join(one for one in plain if not unicodedata.combining(one))
    words = _NOT_IN_WORDS.sub(" ", letters).split()
    return " ".join(words[1:] if words[:1] == ["the"] and len(words) > 1 else words)


@dataclass(frozen=True)
class BrandWords:
    """Words that say more about a brand. They come from a file, like the brands."""

    # What the rest of a text can say about the type: "example club gas" is a gas station.
    of_types: Mapping[MerchantType, tuple[str, ...]] = field(default_factory=dict)
    # Countries and words for companies, which can follow a name that stands alone.
    after_names: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Text:
    """A text in the ways in which a bank may have written a brand."""

    key: str
    # Without one group with a digit at its end, if it has one.
    without_number: str

    @classmethod
    def of(cls, text: str) -> _Text:
        groups = [one for one in _BETWEEN_GROUPS.split(text) if brand_key(one)]
        has_number = len(groups) > 1 and any(one.isdigit() for one in groups[-1])
        key = brand_key(text)
        return cls(key, brand_key(" ".join(groups[:-1])) if has_number else key)


class BrandFinder:
    """Searches a list of brands. Their keys must be different."""

    def __init__(self, brands: Iterable[Brand], words: BrandWords) -> None:
        """Prepare the search."""
        self._words = words
        self._by_key = {brand_key(one.name): one for one in brands}
        self._keys = sorted(self._by_key)
        self._after_names = tuple(brand_key(one) for one in words.after_names)
        self._of_types = {
            kind: tuple(brand_key(one) for one in several)
            for kind, several in words.of_types.items()
        }

    def for_names(self, names: Iterable[str]) -> BrandFinder:
        """Return the same search for other names, such as those of saved payees.

        Their keys must be different. A name that is a brand here stands alone if the brand does.
        """
        brands = [Brand(one, (), self._stands_alone(brand_key(one))) for one in names]
        return BrandFinder(brands, BrandWords(after_names=self._words.after_names))

    def find(self, cleaned_text: str) -> tuple[Brand, ...]:
        """Return the brands that the text may mean, the best first, each with its types.

        If there is none, what stands after a star is searched, because services for payments
        write "service *store". A code after a star is no name.
        """
        _, _, after_star = cleaned_text.partition("*")
        found = self._find(cleaned_text)
        return found if found or _CODE.fullmatch(after_star.strip()) else self._find(after_star)

    def _find(self, cleaned_text: str) -> tuple[Brand, ...]:
        """Search one text: the same name, names that are cut short, then names at the start."""
        text = _Text.of(cleaned_text)
        if text.key in self._by_key:
            # The number belongs to the name, as in "Example 21".
            text = replace(text, without_number=text.key)
        same = [text.without_number] if text.without_number in self._by_key else []
        # "Example Canada" is not "Example" with a country, if it is a brand of its own.
        with_country = [] if same else self._before_country(text)
        keys = [*same, *self._cut_short(text), *with_country, *self._at_start(text)]
        return tuple(self._with_types(key, text.key) for key in dict.fromkeys(keys))[:BRANDS_SHOWN]

    def _cut_short(self, text: _Text) -> Iterator[str]:
        """Return the names that start with the whole text, the shortest first."""
        for start in (text.key, text.without_number):
            if len(start) < SHORTEST_CUT_NAME:
                continue
            first, end = (bisect_left(self._keys, one) for one in (start, start + _LAST_LETTER))
            yield from sorted(self._keys[first:end], key=len)

    def _before_country(self, text: _Text) -> Iterator[str]:
        """Return the names that stand alone and have country or company words after them."""
        words = text.without_number.split()
        is_at_end = text.without_number == text.key
        for count in range(len(words) - 1, 0, -1):
            key = " ".join(words[:count])
            if self._stands_alone(key) and self._can_follow(words[count:], is_at_end=is_at_end):
                yield key

    def _can_follow(self, rest: list[str], *, is_at_end: bool) -> bool:
        """Say whether this is one word from the list, or two. "Of canada" is one word there."""
        for count in range(len(rest)):
            first, last = " ".join(rest[:count]), " ".join(rest[count:])
            # Only at the end of the text can the bank have cut a word short.
            is_cut = is_at_end and len(last) >= SHORTEST_CUT_COUNTRY
            if (not first or first in self._after_names) and any(
                one == last or (is_cut and one.startswith(last)) for one in self._after_names
            ):
                return True
        return False

    def _at_start(self, text: _Text) -> Iterator[str]:
        """Return the names that the text starts with, as whole words, the longest first."""
        words = text.key.split()
        for count in range(len(words) - 1, 0, -1):
            key = " ".join(words[:count])
            if key in self._by_key and not self._stands_alone(key):
                yield key

    def _stands_alone(self, key: str) -> bool:
        """Say whether this is such a brand. Names with up to three letters always are."""
        brand = self._by_key.get(key)
        return brand is not None and (
            brand.stands_alone or len(key.replace(" ", "")) <= LONGEST_SHORT_NAME
        )

    def _with_types(self, key: str, text: str) -> Brand:
        """Return the brand with the types first that the rest of the text names.

        They come first also if the list does not have them for this brand.
        """
        brand = self._by_key[key]
        if not text.startswith(f"{key} "):
            return brand
        rest = text[len(key) :].split()
        named = {one for one, words in self._of_types.items() if _names_type(rest, words)}
        types = (
            *(one for one in brand.types if one in named),
            *(one for one in self._of_types if one in named),
            *brand.types,
        )
        return replace(brand, types=tuple(dict.fromkeys(types)))


def _names_type(rest: list[str], words: tuple[str, ...]) -> bool:
    last = rest[-1]  # the bank may have cut it short
    return any(one in words for one in rest) or (
        len(last) >= SHORTEST_CUT_WORD and any(one.startswith(last) for one in words)
    )
