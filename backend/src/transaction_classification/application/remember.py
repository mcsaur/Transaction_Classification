"""Turns a correction into an "always" choice for the payee (Engine Design, section 8.1)."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from transaction_classification.application.payee_defaults import ChoiceToSave, NewPayeeDefault
from transaction_classification.application.payees import (
    Alias,
    AliasTakenError,
    NewAlias,
    NewPayee,
    Payee,
    PayeeKind,
    PayeeNotFoundError,
)
from transaction_classification.application.review import Decision, ReviewRow
from transaction_classification.application.row_payees import NEW_PAYEE, PayeesInUse, RowGroup
from transaction_classification.application.settings import Account
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.payees import PayeeReason
from transaction_classification.core.types import TransactionType, TypeDecision


class RowsNotAlikeError(Exception):
    """One choice cannot stand for all of these rows, or no money moved."""


class PayeeKindMissingError(Exception):
    """A new payee can only be saved with its kind."""


class PayeeNotRecognizedError(Exception):
    """The program would not find the payee of these rows next time."""

    def __init__(self, row_ids: Sequence[str]) -> None:
        """Keep which rows it is about. Their IDs say nothing about them."""
        super().__init__()
        self.row_ids = tuple(row_ids)


@dataclass(frozen=True)
class Remember:
    """What the user wants to be saved with a correction."""

    # Only for a payee that is not saved yet.
    kind: PayeeKind | None = None
    # A text that identifies the payee, if the program does not recognize the rows without it.
    text: NewAlias | None = field(default=None, repr=False)
    only_this_account: bool = False
    # Only for a payee that is not saved yet. None: as usual for the kind, or as the layout says.
    ask_each_time: bool | None = None
    # Only for a payee that is not saved yet, and only for a kind that can have one.
    merchant_type: MerchantType | None = None


def choice_to_save(
    decided: Sequence[tuple[ReviewRow, Decision]],
    wish: Remember,
    payees: Sequence[Payee],
    accounts: Sequence[Account],
) -> ChoiceToSave:
    """Return what to save for these rows and what the user decided about them. Saves nothing.

    The rows are in the order of the list, because the first ones can count more.

    Raise RowsNotAlikeError, PayeeKindMissingError, PayeeNotFoundError, PayeeNotRecognizedError,
    AliasTakenError or WrongIdentifyingTextError.
    """
    first, decision = decided[0]
    direction = first.transaction.type_decision.direction
    for row, other in decided:
        if (
            row.transaction.type_decision.direction is not direction
            or (wish.only_this_account and row.account_id != first.account_id)
            or (other.payee_id, other.payee_name) != (decision.payee_id, decision.payee_name)
            or (other.type, other.category_id) != (decision.type, decision.category_id)
        ):
            raise RowsNotAlikeError
    if direction is None or decision.type is None or decision.category_id is None:
        raise RowsNotAlikeError
    payee = _payee(decision, wish, payees, [row for row, _ in decided])
    _check_recognized([row for row, _ in decided], payee, wish.text, payees, accounts)
    new = None
    if payee.id == NEW_PAYEE:
        texts = () if wish.text is None else (wish.text,)
        new = NewPayee(
            payee.name,
            payee.kind,
            payee.ask_each_time,
            aliases=texts,
            merchant_type=wish.merchant_type,
        )
    return ChoiceToSave(
        choice=NewPayeeDefault(
            payee_id=payee.id,
            direction=direction,
            account_id=first.account_id if wish.only_this_account else None,
            type=decision.type,
            category_id=decision.category_id,
            layout_type=layout_type(
                [row.transaction.type_decision for row, _ in decided], decision.type
            ),
        ),
        new_payee=new,
        payee_revision=payee.revision,
        text=wish.text if new is None else None,
    )


def _payee(
    decision: Decision, wish: Remember, payees: Sequence[Payee], rows: Sequence[ReviewRow]
) -> Payee:
    if decision.payee_name is None:
        found = next((one for one in payees if one.id == decision.payee_id), None)
        if found is None:
            raise PayeeNotFoundError
        return found
    if wish.kind is None:
        raise PayeeKindMissingError
    asks = wish.ask_each_time
    if asks is None:
        asks = wish.kind.asks_each_time or any(
            row.transaction.type_decision.asks_each_time for row in rows
        )
    return Payee(
        id=NEW_PAYEE,
        name=decision.payee_name,
        kind=wish.kind,
        ask_each_time=asks,
        is_active=True,
        aliases=(),
        category_ids=(),
        revision=0,
    )


def _check_recognized(
    rows: Sequence[ReviewRow],
    payee: Payee,
    text: NewAlias | None,
    payees: Sequence[Payee],
    accounts: Sequence[Account],
) -> None:
    """Try it with the text. Otherwise the choice would be saved and never do anything."""
    added = () if text is None else (Alias(text.match, text.text, text.institution),)
    with_text = Payee(
        id=payee.id,
        name=payee.name,
        kind=payee.kind,
        ask_each_time=payee.ask_each_time,
        is_active=payee.is_active,
        aliases=(*payee.aliases, *added),
        category_ids=payee.category_ids,
        revision=payee.revision,
    )
    then = PayeesInUse([*(one for one in payees if one.id != payee.id), with_text], accounts)
    found = {row.id: then.of(RowGroup.of(row.account_id, row.transaction)) for row in rows}
    if any(one.reason is PayeeReason.SEVERAL_TEXTS for one in found.values()):
        raise AliasTakenError
    missing = [row_id for row_id, one in found.items() if one.payee_id != payee.id]
    if missing:
        raise PayeeNotRecognizedError(missing)


def layout_type(found: Sequence[TypeDecision], chosen: TransactionType) -> TransactionType:
    """Return what the layout said about the rows, for the check of later ones.

    An assumed type says nothing, and the chosen one needs no exception. If several are left, the
    first one in the list counts, and later rows like the others stay in review.
    """
    said = (one.type for one in found if not one.is_assumed and one.type is not chosen)
    return next(said, found[0].type)
