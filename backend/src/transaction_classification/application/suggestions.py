"""Suggests a name and merchant types for a store without a payee (Engine Design, section 8.4)."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from transaction_classification.application.payees import Payee
from transaction_classification.core.brands import (
    BRANDS_SHOWN,
    BrandFinder,
    BrandWords,
    brand_key,
)
from transaction_classification.core.merchants import MerchantType


@dataclass(frozen=True)
class PayeeSuggestion:
    """A saved payee or a known brand that a store may be."""

    # None: a brand that is not a payee yet.
    payee_id: str | None
    name: str = field(repr=False)
    # Of a brand, the best first. A saved payee has only its own, or none.
    merchant_types: tuple[MerchantType, ...]


class PayeeSuggestions:
    """The saved payees at one moment and the known brands. It never chooses anything."""

    def __init__(self, payees: Sequence[Payee], brands: BrandFinder | None) -> None:
        """Prepare the search. Without the list of brands, only payees are suggested."""
        self.has_brands = brands is not None
        self._brands = brands or BrandFinder((), BrandWords())
        # No brand is offered under a name that the user has already, whatever payee that is.
        self._taken = {brand_key(one.name) for one in payees}
        # Two names can differ only in signs or accents.
        self._by_key: dict[str, list[Payee]] = {}
        for one in payees:
            # A store can have the name of a person in its own, so people are left out.
            if one.is_active and one.kind.can_have_merchant_type and (key := brand_key(one.name)):
                self._by_key.setdefault(key, []).append(one)
        self._saved = self._brands.for_names(several[0].name for several in self._by_key.values())

    def of(self, cleaned_text: str) -> tuple[PayeeSuggestion, ...]:
        """Return what the text may mean, the saved payees first."""
        saved = [
            PayeeSuggestion(one.id, one.name, (one.merchant_type,) if one.merchant_type else ())
            for found in self._saved.find(cleaned_text)
            for one in self._by_key[brand_key(found.name)]
        ]
        brands = [
            PayeeSuggestion(None, one.name, one.types)
            for one in self._brands.find(cleaned_text)
            if brand_key(one.name) not in self._taken
        ]
        return tuple((saved + brands)[:BRANDS_SHOWN])
