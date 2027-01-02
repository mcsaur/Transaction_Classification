"""Checks the files with known brands and with words about them (ADR-013)."""

import hashlib
import json
from collections.abc import Sequence
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from transaction_classification.core.brands import Brand, BrandWords, brand_key
from transaction_classification.core.merchants import MerchantType


def _usable(name: str) -> str:
    if name != " ".join(name.split()) or not name.isprintable() or not brand_key(name):
        raise ValueError("a name has letters or digits, single spaces and no control characters")
    return name


Text = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class BrandSource(BaseModel):
    """Where a list comes from, if others made it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Text
    address: Text
    version: Text
    # The exact state of the source, which a version name alone does not guarantee.
    commit: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
    license: Text
    # The file with the text of the license, in the same folder.
    license_file: Text
    # Of the brands in this file, so that nobody changes them by hand without noticing.
    checksum: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class ListedBrand(BaseModel):
    """One line of the list."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Annotated[str, StringConstraints(min_length=1, max_length=100), AfterValidator(_usable)]
    types: Annotated[tuple[MerchantType, ...], Field(min_length=1)]
    # An everyday word: see Brand.
    stands_alone: bool = False

    @model_validator(mode="after")
    def _check_types(self) -> Self:
        if len(set(self.types)) < len(self.types):
            raise ValueError("a merchant type is there twice")
        return self


class BrandList(BaseModel):
    """The file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # The version of this description. It grows when an existing field changes its meaning.
    schema_version: Literal[1]
    # None: our own list.
    source: BrandSource | None = None
    brands: Annotated[tuple[ListedBrand, ...], Field(min_length=1, max_length=20_000)]

    @model_validator(mode="after")
    def _check_brands(self) -> Self:
        keys = [brand_key(one.name) for one in self.brands]
        if len(set(keys)) < len(keys):
            raise ValueError("a brand is there twice")
        if self.source and self.source.checksum != checksum_of(self.brands):
            raise ValueError("the brands do not fit the checksum; make the file with its script")
        return self

    def as_brands(self) -> tuple[Brand, ...]:
        """Return the list as the search uses it."""
        return tuple(Brand(one.name, one.types, one.stands_alone) for one in self.brands)


def _letters_only(words: str) -> str:
    if words != words.strip() or not all(one.isalpha() for one in words.split(" ")):
        raise ValueError("a word has only letters")
    return words


def _not_twice(words: tuple[str, ...]) -> tuple[str, ...]:
    if len({brand_key(one) for one in words}) < len(words):
        raise ValueError("a word is there twice; capital letters and accents do not count")
    return words


TypeWord = Annotated[str, StringConstraints(pattern=r"^\S{3,30}$"), AfterValidator(_letters_only)]
# Also several words, such as "of canada".
CompanyWords = Annotated[
    str, StringConstraints(min_length=2, max_length=30), AfterValidator(_letters_only)
]


class BrandWordList(BaseModel):
    """The file with the words that the search uses. Case and accents do not count."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1]
    words_of_types: dict[
        MerchantType,
        Annotated[
            tuple[TypeWord, ...], Field(min_length=1, max_length=50), AfterValidator(_not_twice)
        ],
    ]
    after_everyday_names: Annotated[
        tuple[CompanyWords, ...], Field(max_length=50), AfterValidator(_not_twice)
    ]

    def as_words(self) -> BrandWords:
        """Return the words as the search uses them."""
        return BrandWords(self.words_of_types, self.after_everyday_names)


def as_line(brand: ListedBrand) -> str:
    """Return a brand as it is written in a file, on one line."""
    return json.dumps(brand.model_dump(mode="json", exclude_defaults=True), ensure_ascii=False)


def checksum_of(brands: Sequence[ListedBrand]) -> str:
    """Return the SHA-256 of the lines. Spaces and line endings of the file do not count."""
    return hashlib.sha256("\n".join(map(as_line, brands)).encode()).hexdigest()
