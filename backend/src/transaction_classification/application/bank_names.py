"""What happens to the identifying texts of a bank when an account gets another bank name."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from transaction_classification.application.payees import Alias, Payee
from transaction_classification.core.cleanup import simple_text

if TYPE_CHECKING:
    from transaction_classification.application.settings import Account


@dataclass(frozen=True)
class LeftText:
    """A text that stays at the old bank, because another payee has it at the new one."""

    payee_name: str = field(repr=False)
    alias: Alias
    owner_name: str = field(repr=False)
    owner_is_active: bool


@dataclass(frozen=True)
class BankRename:
    """The texts of the old bank, sorted by what happens to them if they are taken along."""

    # The simplified name of the new bank. Empty: the account has no bank any more.
    new_bank: str = field(repr=False)
    # Another account still uses the old name, so the texts are copied instead of moved.
    is_copied: bool = False
    # Texts by the id of their payee. New at the new bank, or there already in the same payee.
    taken: tuple[tuple[str, Alias], ...] = ()
    doubles: tuple[tuple[str, Alias], ...] = ()
    left: tuple[LeftText, ...] = ()
    # Texts that this account loses because it has no bank any more. They never change.
    unused: int = 0


def plan_rename(
    account: Account, institution: str, accounts: Sequence[Account], payees: Sequence[Payee]
) -> BankRename:
    """Say what happens to the texts if the account gets this bank name. Changes nothing.

    Payees and accounts that are switched off count too, so that nothing is missing when they are
    switched on again.
    """
    old, new = simple_text(account.institution), simple_text(institution)
    if not old or new == old:
        return BankRename(new)
    texts = [(payee, one) for payee in payees for one in payee.aliases if one.institution == old]
    if not new:
        return BankRename(new, unused=len(texts))
    owners = {
        (one.match, one.text): payee
        for payee in payees
        for one in payee.aliases
        if one.institution == new
    }
    taken: list[tuple[str, Alias]] = []
    doubles: list[tuple[str, Alias]] = []
    left: list[LeftText] = []
    for payee, one in texts:
        owner = owners.get((one.match, one.text))
        if owner is None:
            taken.append((payee.id, one))
        elif owner.id == payee.id:
            doubles.append((payee.id, one))
        else:
            left.append(LeftText(payee.name, one, owner.name, owner.is_active))
    is_copied = any(
        other.id != account.id and simple_text(other.institution) == old for other in accounts
    )
    return BankRename(new, is_copied, tuple(taken), tuple(doubles), tuple(left))
