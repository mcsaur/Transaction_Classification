"""The payees that the program remembers for a user, and the texts that identify them."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TypedDict

from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import TextMatch


class PayeeKind(StrEnum):
    """What a payee is. A bank or an employer is OTHER. A code never changes its meaning."""

    MERCHANT = "merchant"
    PERSON = "person"
    # A service such as an online wallet. Its rows do not name the store.
    PAYMENT_SERVICE = "payment_service"
    OWN_ACCOUNT = "own_account"
    # Rows about cash find their payee by this kind, not by its name.
    CASH = "cash"
    OTHER = "other"

    @property
    def asks_each_time(self) -> bool:
        """Say whether a new payee of this kind is asked about each time."""
        return self in (PayeeKind.PERSON, PayeeKind.PAYMENT_SERVICE)

    @property
    def can_have_merchant_type(self) -> bool:
        """Say whether a payee of this kind sells something. An insurance company is OTHER."""
        return self in (PayeeKind.MERCHANT, PayeeKind.PAYMENT_SERVICE, PayeeKind.OTHER)


# repr() of all these shows no names, because they can name people.


@dataclass(frozen=True)
class NewAlias:
    """An identifying text as the user enters it. It is saved simplified."""

    match: TextMatch
    text: str = field(repr=False)
    # Only for accounts at this bank. None: for all. An empty name is refused.
    institution: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Alias(NewAlias):
    """A saved identifying text."""

    id: str = ""


@dataclass(frozen=True)
class NewPayee:
    """A payee as the user enters it."""

    name: str = field(repr=False)
    kind: PayeeKind
    # None: as usual for the kind.
    ask_each_time: bool | None = None
    aliases: tuple[NewAlias, ...] = ()
    category_ids: tuple[str, ...] = ()
    # Not saved for a kind that cannot have one.
    merchant_type: MerchantType | None = None


@dataclass(frozen=True)
class Payee:
    """A saved payee."""

    id: str
    name: str = field(repr=False)
    kind: PayeeKind
    ask_each_time: bool
    # The texts of a payee that is switched off match no rows.
    is_active: bool
    aliases: tuple[Alias, ...]
    # The possible categories, in the order of the category list. They are only suggested.
    category_ids: tuple[str, ...]
    # Grows with every change, also of its texts and possible categories.
    revision: int
    # What sort of store it is, for rules. Optional.
    merchant_type: MerchantType | None = None


class PayeeChange(TypedDict, total=False):
    """What to change in a payee. Its texts are added and removed one by one."""

    name: str
    # A kind that cannot have a merchant type removes it.
    kind: PayeeKind
    merchant_type: MerchantType | None
    ask_each_time: bool
    is_active: bool
    # Replaces all possible categories.
    category_ids: tuple[str, ...]


class AliasChange(TypedDict, total=False):
    """What to change in an identifying text."""

    match: TextMatch
    text: str
    institution: str | None


class PayeeNotFoundError(Exception):
    """The user has no such payee, or it has no such text."""


class PayeeNameTakenError(Exception):
    """Another payee has this name already, perhaps written with other capitals."""


class AliasTakenError(Exception):
    """A payee has this text for this bank already. Nothing was saved."""


class AliasTakenBySwitchedOffError(AliasTakenError):
    """The payee with this text is switched off, so the user may not expect it."""
