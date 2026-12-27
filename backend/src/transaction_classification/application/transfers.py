"""Transfers between own accounts in the review: what was found, and what the user says about it.

The rules are in core/transfers.py. Rows are named by their IDs, which last while they are open.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from enum import StrEnum

from transaction_classification.application.decisions import (
    Action,
    Correction,
    RowCannotBeDecidedError,
    check_action,
    confirmed,
    decide,
)
from transaction_classification.application.payees import Payee, PayeeKind
from transaction_classification.application.review import (
    Decision,
    Review,
    ReviewRow,
    RowTransfer,
    TransferChoice,
)
from transaction_classification.application.settings import Account
from transaction_classification.core.choices import ChoiceEffect
from transaction_classification.core.review import CategoryReason, RowCategory, RowState
from transaction_classification.core.transfers import (
    OWN_ACCOUNTS,
    ChangeoverAnswer,
    FoundTransfer,
    ProposalReason,
    Role,
    SettledTransfer,
    Side,
    TransferState,
    across_changeover,
    belong_together,
    find_transfers,
    role_of,
    transfer_numbers,
)
from transaction_classification.core.types import TransactionType


class TransferNotSettledError(Exception):
    """The row looks like a transfer, and the user has not said what its other side is."""


class NotATransferError(Exception):
    """These cannot be the two sides of one transfer, or the other side is open already."""


@dataclass(frozen=True)
class NumberedTransfer:
    """A transfer that is written once, with its number. repr() shows only which rows it has."""

    # The rows of the open files that it stands for: both, or the only one that is open.
    row_ids: tuple[str, ...]
    from_account_id: str
    to_account_id: str
    number: str = field(repr=False)


class TransferAction(StrEnum):
    """What the user says about the other side. A code never changes its meaning."""

    # These two rows are one transfer, or they are not.
    PAIR = "pair"
    SEPARATE = "separate"
    # The other side is in this account: wait for its file, or write the transfer without it.
    WAIT = "wait"
    WRITE = "write"
    # The other account is not in this program.
    ORDINARY = "ordinary"
    # Forget all this and search again.
    SEARCH = "search"


@dataclass(frozen=True)
class SaidOtherSide:
    """What the user says about it together with a correction: only WRITE or ORDINARY."""

    action: TransferAction
    # Only for WRITE.
    other_account_id: str | None = None


class Transfers:
    """Finds and decides transfers with the settings of one moment."""

    def __init__(self, accounts: Sequence[Account], payees: Sequence[Payee]) -> None:
        """Keep what the rows are compared with."""
        self._accounts = {one.id: one for one in accounts}
        self._cash = {one.id for one in payees if one.kind is PayeeKind.CASH}
        self._people = {one.id for one in payees if one.kind is PayeeKind.PERSON}

    # --- What the program finds

    def add_to(self, review: Review) -> Review:
        """Add what is known about the other side of each row, and what follows for its state."""
        rows: dict[str, ReviewRow] = {}
        sides: dict[str, Side] = {}
        first_days: dict[str, date] = {}
        for row in review.rows:
            first_days.setdefault(row.account_id, row.transaction.date)  # sorted by date
            chosen, role = _chosen(row), self._role(review, row)
            rows[row.id] = replace(
                row, transfer=_said(chosen), can_be_transfer=role is not Role.NONE
            )
            if role is not Role.NONE and chosen.state not in (
                TransferState.PAIRED,
                TransferState.ORDINARY,
            ):
                is_certain = role is Role.TRANSFER or chosen.state is TransferState.WAITING
                sides[row.id] = _side(row, is_certain=is_certain)
        for row_id, found in find_transfers(sides.values(), first_days).items():
            row = rows[row_id]
            if self._is_over(row, [rows[one] for one in found.other_row_ids], found):
                continue
            transfer = _transfer(_chosen(row), found, is_certain=sides[row_id].is_certain)
            is_open = found.state is not TransferState.PAIRED
            state = RowState.NEEDS_REVIEW if is_open and row.state is RowState.READY else row.state
            rows[row_id] = replace(row, transfer=transfer, state=state)
        own = _own_accounts(review)
        for row in tuple(rows.values()):
            other = _other_side(row, rows)
            if other is not None and row.transaction.amount < 0:
                rows |= {one.id: one for one in self._as_pair(row, other, own)}
        return replace(review, rows=tuple(rows.values()))

    def _role(self, review: Review, row: ReviewRow, decided: Decision | None = None) -> Role:
        """Return how a row takes part, or how it would with this decision."""
        if decided is not None:
            row = replace(row, state=decided.state, decision=decided)
        found = row.transaction.type_decision
        is_confirmed = row.state is RowState.CONFIRMED
        # An older choice for something else must not hide a transfer.
        ignores_choice = not is_confirmed and _is_for_another_type(row)
        category = review.categories.get(row.category_id or "")
        return role_of(
            found.type if ignores_choice else row.type,
            row.state,
            category.template_key if category else None,
            found,
            is_chosen=is_confirmed or (_is_filled_in(row) and not ignores_choice),
            payee_is_cash=row.payee_id in self._cash,
            asks_each_time=row.asks_each_time or row.payee_id in self._people,
        )

    @staticmethod
    def _is_over(row: ReviewRow, others: Sequence[ReviewRow], found: FoundTransfer) -> bool:
        """Say whether a row without a certain other side is only from before the changeover."""
        is_paired = found.state is TransferState.PAIRED
        return not is_paired and all(one.is_before_changeover for one in (row, *others))

    def _across(self, money_out: ReviewRow, money_in: ReviewRow) -> ChangeoverAnswer:
        dates = [self._accounts[one.account_id].changeover_date for one in (money_out, money_in)]
        return across_changeover(money_out.transaction.date, dates)

    def _as_pair(
        self, money_out: ReviewRow, money_in: ReviewRow, own_accounts: str | None
    ) -> tuple[ReviewRow, ReviewRow]:
        """Return both sides as one transfer: with one state, and exported together or not."""
        answer = self._across(money_out, money_in)
        is_before = answer is ChangeoverAnswer.BEFORE
        both = (money_out, money_in)
        if _chosen(money_out).state is TransferState.PAIRED:  # the user decided
            first, second = (replace(one, is_before_changeover=is_before) for one in both)
            return first, second
        if answer is ChangeoverAnswer.ASK:
            state = RowState.NEEDS_REVIEW
        elif is_before:
            state = RowState.BEFORE_CHANGEOVER
        else:
            state = RowState.READY if all(map(_would_be_ready, both)) else RowState.NEEDS_REVIEW
        first, second = (
            _with_category(replace(one, state=state, is_before_changeover=is_before), own_accounts)
            for one in both
        )
        if answer is ChangeoverAnswer.ASK:
            return _ask_about_changeover(first), _ask_about_changeover(second)
        return first, second

    def numbered(self, review: Review) -> tuple[NumberedTransfer, ...]:
        """Return each transfer that is settled and not before the changeover, once.

        The number uses the day on which the money left. If only money in is open, that day is not
        known, so the number uses the day of that row, and can be another one later.
        """
        found: list[tuple[tuple[str, ...], str, str, ReviewRow]] = []
        rows = {one.id: one for one in review.rows}
        for row in review.rows:
            is_settled = row.state in (RowState.CONFIRMED, RowState.READY)
            if row.transfer is None or not is_settled or row.is_before_changeover:
                continue
            money_out = row.transaction.amount < 0
            other = _other_side(row, rows)
            if other is not None and money_out:  # the other side is the same transfer
                found.append(((row.id, other.id), row.account_id, other.account_id, row))
            elif row.transfer.state is TransferState.WRITTEN and row.transfer.other_account_id:
                accounts = (row.account_id, row.transfer.other_account_id)
                from_id, to_id = accounts if money_out else accounts[::-1]
                found.append(((row.id,), from_id, to_id, row))
        numbers = transfer_numbers(
            SettledTransfer(
                self._accounts[from_id].reference_key,
                self._accounts[to_id].reference_key,
                row.transaction.date,
                row.transaction.amount,
            )
            for _, from_id, to_id, row in found
        )
        return tuple(
            NumberedTransfer(row_ids, from_id, to_id, number)
            for (row_ids, from_id, to_id, _), number in zip(found, numbers, strict=True)
        )

    # --- What the user decides

    def decide_rows(
        self,
        review: Review,
        rows: Sequence[ReviewRow],
        action: Action,
        correction: Correction,
        other_side: SaidOtherSide | None = None,
    ) -> dict[str, Decision]:
        """Return the decisions about the rows. Both sides of a pair are decided together.

        With other_side, all of them must wait for this answer. Raise TransferNotSettledError or the
        errors of decisions.decide(), and with other_side also those of settle().
        """
        said: Mapping[str, Decision] = {}
        if other_side is not None:
            if not all(one.transfer and one.transfer.must_be_settled for one in rows):
                raise RowCannotBeDecidedError
            said = self.settle(review, rows, other_side.action, other_side.other_account_id)
        of_id = {one.id: one for one in review.rows}
        selected = {one.id for one in rows}
        new: dict[str, Decision] = {}
        for row in rows:
            other = _other_side(row, of_id)
            if other is None:
                new[row.id] = self._decide_alone(review, row, action, correction, said.get(row.id))
                continue
            check_action(row, action)
            decisions = {one.id: _of_pair(review, one, action) for one in (row, other)}
            if action is Action.CORRECT:
                corrected = confirmed(review, row, correction, needs_payee=False)
                if self._role(review, row, corrected) is Role.NONE:
                    # No transfer any more, so it needs a payee like every other row.
                    new[row.id] = confirmed(review, row, correction)
                    continue
                decisions[row.id] = replace(corrected, transfer=_link(row, other.id))
            new[row.id] = decisions[row.id]
            if other.id not in selected:
                new[other.id] = decisions[other.id]
        return _without_broken_pairs(new, of_id)

    def _decide_alone(
        self,
        review: Review,
        row: ReviewRow,
        action: Action,
        correction: Correction,
        said: Decision | None,
    ) -> Decision:
        chosen = (said and said.transfer) or _chosen(row)
        if action is Action.CORRECT and chosen.state is TransferState.WRITTEN:
            corrected = confirmed(review, row, correction, needs_payee=False)
            if self._role(review, row, corrected) is not Role.NONE:
                return replace(corrected, transfer=chosen)
        decision = decide(review, row, action, correction)
        if said is not None:
            if self._role(review, row, decision) is Role.NONE:
                raise RowCannotBeDecidedError  # the answer is only for a transfer
            return replace(decision, transfer=chosen)
        is_confirmed = decision.state is RowState.CONFIRMED
        if (
            is_confirmed
            and row.transfer is not None
            and row.transfer.must_be_settled
            and self._role(review, row, decision) is not Role.NONE
        ):
            raise TransferNotSettledError
        if chosen.state is TransferState.WRITTEN or (
            is_confirmed and chosen.state is TransferState.WAITING
        ):
            return decision
        return replace(decision, transfer=row.decision.transfer if row.decision else None)

    def settle(
        self,
        review: Review,
        rows: Sequence[ReviewRow],
        action: TransferAction,
        other_account_id: str | None,
    ) -> dict[str, Decision]:
        """Return the decisions about the other side of the rows.

        Raise RowCannotBeDecidedError or NotATransferError.
        """
        if not all(one.can_be_transfer for one in rows):
            raise RowCannotBeDecidedError
        match action:
            case TransferAction.PAIR | TransferAction.SEPARATE:
                new = self._two_rows(review, rows, action)
            case TransferAction.WAIT | TransferAction.WRITE:
                account = self._accounts.get(other_account_id or "")
                new = {one.id: self._with_account(review, one, action, account) for one in rows}
            case TransferAction.ORDINARY:
                ordinary = TransferChoice(TransferState.ORDINARY)
                new = {one.id: replace(_plain(one), transfer=ordinary) for one in rows}
            case TransferAction.SEARCH:
                new = {one.id: replace(_plain(one), transfer=None) for one in rows}
        return _without_broken_pairs(new, {one.id: one for one in review.rows})

    def _two_rows(
        self, review: Review, rows: Sequence[ReviewRow], action: TransferAction
    ) -> dict[str, Decision]:
        if len(rows) != 2 or not belong_together(*(_side(one, is_certain=True) for one in rows)):
            raise NotATransferError
        one, other = sorted(rows, key=lambda row: row.transaction.amount)  # money out first
        if action is TransferAction.SEPARATE:
            return {one.id: _not_with(one, other.id), other.id: _not_with(other, one.id)}
        if self._across(one, other) is ChangeoverAnswer.BEFORE:
            raise RowCannotBeDecidedError
        return {
            one.id: _as_side(review, one, _link(one, other.id)),
            other.id: _as_side(review, other, _link(other, one.id)),
        }

    def _with_account(
        self, review: Review, row: ReviewRow, action: TransferAction, account: Account | None
    ) -> Decision:
        if row.is_before_changeover:
            raise RowCannotBeDecidedError
        own = self._accounts[row.account_id]
        if (
            account is None
            or account.id == own.id
            or not account.is_active
            or account.currency_code != own.currency_code
            # Without bank files, the other side never comes.
            or (action is TransferAction.WAIT and not account.is_imported)
        ):
            raise NotATransferError
        # Otherwise the same transfer could be written once from each side.
        transfer = row.transfer or RowTransfer(TransferState.WAITING)
        if transfer.has_more or account.id in {
            review.row(one).account_id for one in transfer.other_row_ids
        }:
            raise NotATransferError
        is_waiting = action is TransferAction.WAIT
        chosen = replace(
            _chosen(row),
            state=TransferState.WAITING if is_waiting else TransferState.WRITTEN,
            other_row_id=None,
            other_account_id=account.id,
        )
        if is_waiting:
            return Decision(RowState.NEEDS_REVIEW, transfer=chosen)
        return _as_side(review, row, chosen)


def _chosen(row: ReviewRow) -> TransferChoice:
    return (row.decision and row.decision.transfer) or TransferChoice()


def _said(chosen: TransferChoice) -> RowTransfer | None:
    """Return what the user said, if nothing has to be searched for it."""
    if chosen.state in (None, TransferState.WAITING):
        return None
    others = (chosen.other_row_id,) if chosen.other_row_id else ()
    return RowTransfer(chosen.state, others, other_account_id=chosen.other_account_id)


def _transfer(chosen: TransferChoice, found: FoundTransfer, *, is_certain: bool) -> RowTransfer:
    is_written = chosen.state is TransferState.WRITTEN
    return RowTransfer(
        # What was written without its other side stays so, but the other side can be offered.
        TransferState.WRITTEN if is_written else found.state,
        found.other_row_ids,
        found.has_more,
        found.reason,
        found.may_be_exported,
        chosen.other_account_id,
        must_be_settled=is_certain and found.state is not TransferState.PAIRED,
    )


def _side(row: ReviewRow, *, is_certain: bool) -> Side:
    chosen = _chosen(row)
    return Side(
        row.id,
        row.account_id,
        row.transaction,
        is_certain,
        chosen.other_account_id,
        chosen.not_with,
    )


def _other_side(row: ReviewRow, rows: Mapping[str, ReviewRow]) -> ReviewRow | None:
    if row.transfer is None or row.transfer.state is not TransferState.PAIRED:
        return None
    return rows[row.transfer.other_row_ids[0]]


def _is_filled_in(row: ReviewRow) -> bool:
    """Say whether an "always" choice or a default fills in the row."""
    return row.choice is not None and row.choice.effect is not ChoiceEffect.ARCHIVED


def _is_for_another_type(row: ReviewRow) -> bool:
    return row.choice is not None and row.choice.effect is ChoiceEffect.OTHER_TYPE


def _would_be_ready(row: ReviewRow) -> bool:
    is_returned = row.decision is not None and row.decision.returned_because is not None
    is_ready = row.choice is not None and row.choice.effect is ChoiceEffect.READY
    return is_ready and not is_returned


def _own_accounts(review: Review) -> str | None:
    """Return the category for transfers between own accounts. The user can have renamed it."""
    return next(
        (
            one.id
            for one in review.categories.values()
            if one.template_key == OWN_ACCOUNTS and one.is_active
        ),
        None,
    )


def _with_category(row: ReviewRow, own_accounts: str | None) -> ReviewRow:
    """Fill in the category for transfers, unless the user chose one for the payee."""
    if _is_for_another_type(row):
        row = replace(row, choice=None)  # it is a transfer, so the choice is not for this row
    elif _is_filled_in(row):
        return row
    candidates = (own_accounts,) if own_accounts else ()
    return replace(row, category=RowCategory(CategoryReason.OWN_TRANSFER, candidates))


def _ask_about_changeover(row: ReviewRow) -> ReviewRow:
    transfer = row.transfer and replace(
        row.transfer,
        state=TransferState.PROPOSED,
        reason=ProposalReason.CHANGEOVER,
        must_be_settled=True,
    )
    return replace(row, transfer=transfer)


def _link(row: ReviewRow, other_id: str) -> TransferChoice:
    not_with = _chosen(row).not_with - {other_id}
    return TransferChoice(TransferState.PAIRED, other_id, not_with=not_with)


def _as_side(review: Review, row: ReviewRow, chosen: TransferChoice) -> Decision:
    """Return a confirmed row that is a side of a transfer. It needs no payee."""
    if row.state is not RowState.CONFIRMED:
        row = _with_category(row, _own_accounts(review))
    return Decision(
        RowState.CONFIRMED,
        TransactionType.TRANSFER_CANDIDATE,
        row.payee_id,
        row.payee_name,
        row.category_id,
        type_is_chosen=row.type_is_chosen,
        transfer=chosen,
    )


def _of_pair(review: Review, row: ReviewRow, action: Action) -> Decision:
    """Return the decision about one side of a pair. The other one gets the same."""
    transfer = row.transfer
    link = _link(row, transfer.other_row_ids[0] if transfer else "")
    match action:
        case Action.PUT_BACK:
            return Decision(RowState.NEEDS_REVIEW)
        # They stay together, so that they are put back together.
        case Action.LEAVE_OUT:
            return Decision(RowState.LEFT_OUT, transfer=link)
        case Action.MARK_UNKNOWN:
            return Decision(RowState.MARKED_UNKNOWN, transfer=link)
        case Action.CONFIRM | Action.CORRECT:
            return _as_side(review, row, link)


def _plain(row: ReviewRow) -> Decision:
    """Return the decision about the row without the one about its other side."""
    was_side = _chosen(row).state in (TransferState.PAIRED, TransferState.WRITTEN)
    if row.decision is None or was_side:
        return Decision(RowState.NEEDS_REVIEW)
    return row.decision


def _not_with(row: ReviewRow, other_id: str) -> Decision:
    chosen = _chosen(row)
    not_with = chosen.not_with | {other_id}
    if chosen.state is TransferState.PAIRED:
        return Decision(RowState.NEEDS_REVIEW, transfer=TransferChoice(not_with=not_with))
    decision = row.decision or Decision(RowState.NEEDS_REVIEW)
    return replace(decision, transfer=replace(chosen, not_with=not_with))


def _without_broken_pairs(
    new: Mapping[str, Decision], rows: Mapping[str, ReviewRow]
) -> dict[str, Decision]:
    """Also send the former other side back to review if its pair is no longer one."""
    left = {
        other_id: Decision(RowState.NEEDS_REVIEW)
        for row_id in new
        if (other_id := _chosen(rows[row_id]).other_row_id) and other_id not in new
    }
    return {**left, **new}
