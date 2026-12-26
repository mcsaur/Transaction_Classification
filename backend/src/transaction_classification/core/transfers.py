"""Finds the two sides of transfers between own accounts (Export Design, section 4).

The same transfer is in the files of two banks, but must be in the budget once. Nothing here
decides for the user: a pair is filled in, and only an "always" choice makes a row ready.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from itertools import islice

from transaction_classification.core.numbers import transfer_number
from transaction_classification.core.review import RowState
from transaction_classification.core.same_rows import text_for_comparison
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import (
    SuggestedKind,
    TransactionType,
    TypeDecision,
)

# How far apart the two sides can be.
MOST_DAYS = 3
# How many possible other sides a row names, the nearest first.
MOST_CANDIDATES = 5

# Keys of the starter list. They stay, also if the user renames the category.
OWN_ACCOUNTS = "transfer.own_accounts"
_NOT_BETWEEN_ACCOUNTS = frozenset({"transfer.friends", "transfer.cash"})


class Role(StrEnum):
    """How a row takes part in the search. A code never changes its meaning."""

    # Something else, such as a purchase, cash, or money for a friend.
    NONE = "none"
    # Could be a transfer. It is only offered another side, and never waits for one.
    OFFER = "offer"
    # Looks like a transfer. It is paired, or waits for its other side.
    TRANSFER = "transfer"


def role_of(
    row_type: TransactionType,
    state: RowState,
    category_key: str | None,
    from_layout: TypeDecision,
    *,
    is_chosen: bool,
    payee_is_cash: bool,
    asks_each_time: bool,
) -> Role:
    """Return how a row takes part.

    category_key is the key of its category in the starter list. is_chosen says whether the user
    chose it, for this row or with "always". A suggested one does not count. from_layout is what
    the layout of the bank says, also about cash and people. The rest is about the payee.
    """
    if row_type is not TransactionType.TRANSFER_CANDIDATE:
        return Role.NONE
    # Withdrawals, deposits and rebates of fees have no other side, so they must never wait.
    if payee_is_cash or from_layout.is_cash:
        return Role.NONE
    if state in (RowState.LEFT_OUT, RowState.MARKED_UNKNOWN):
        return Role.NONE
    if is_chosen and category_key in _NOT_BETWEEN_ACCOUNTS:
        return Role.NONE
    may_be_person = (
        asks_each_time
        or from_layout.asks_each_time
        or from_layout.suggested_kind is SuggestedKind.PERSON
    )
    # Nothing automatic changes a confirmed row.
    if state is RowState.CONFIRMED or may_be_person:
        return Role.OFFER
    return Role.TRANSFER


@dataclass(frozen=True)
class Side:
    """A row that can be one side of a transfer."""

    row_id: str
    account_id: str
    transaction: BankTransaction
    # Role.TRANSFER, not only Role.OFFER.
    is_certain: bool
    # The user said which account has the other side.
    other_account_id: str | None = None
    # The user said that these rows do not belong to it.
    not_with: frozenset[str] = frozenset()

    @property
    def is_money_out(self) -> bool:
        """Say whether the money leaves this account."""
        return self.transaction.amount < 0


class TransferState(StrEnum):
    """What is known about the other side. A code never changes its meaning."""

    PAIRED = "paired"
    # The user decides, because of one of the reasons below.
    PROPOSED = "proposed"
    # No open file has the other side.
    WAITING = "waiting"
    # The user decided, so nothing is searched any more:
    WRITTEN = "written"  # with only this side
    ORDINARY = "ordinary"  # not a transfer between accounts of this program


class ProposalReason(StrEnum):
    """Why a pair is only proposed. A code never changes its meaning."""

    SEVERAL_WAYS = "several_ways"
    OTHER_DAY = "other_day"
    # A person, a payee that is asked about each time, or a row that the user confirmed.
    ASK = "ask"
    # After the changeover date of one account, but before that of the other.
    CHANGEOVER = "changeover"


@dataclass(frozen=True)
class FoundTransfer:
    """What was found for one row."""

    state: TransferState
    # The rows that can be the other side, the nearest day first. A paired row has exactly one.
    other_row_ids: tuple[str, ...] = ()
    # There are more of them than are named.
    has_more: bool = False
    reason: ProposalReason | None = None
    # Only for a waiting row: the other side was probably exported with the files before these.
    may_be_exported: bool = False


def belong_together(one: Side, other: Side) -> bool:
    """Say whether two rows can be the sides of one transfer."""
    row, other_row = one.transaction, other.transaction
    return (
        one.account_id != other.account_id
        and row.amount == -other_row.amount != 0
        and row.currency_code == other_row.currency_code
        and abs((row.date - other_row.date).days) <= MOST_DAYS
    )


def _is_allowed(one: Side, other: Side) -> bool:
    """Say whether nothing that the user said speaks against it."""
    return (
        one.other_account_id in (None, other.account_id)
        and other.other_account_id in (None, one.account_id)
        and other.row_id not in one.not_with
        and one.row_id not in other.not_with
    )


def find_transfers(
    sides: Iterable[Side], first_days: Mapping[str, date]
) -> dict[str, FoundTransfer]:
    """Return what was found for each row, by its ID. A row that is not named is no transfer.

    first_days has the day of the first open row of each account, whatever its type.
    """
    usable = [one for one in sides if one.transaction.amount]
    found: dict[str, FoundTransfer] = {}
    for money_out, money_in in _pairs(usable):
        for one, other in ((money_out, money_in), (money_in, money_out)):
            found[one.row_id] = FoundTransfer(TransferState.PAIRED, (other.row_id,))
    left = [one for one in usable if one.row_id not in found]
    search = _Search(left)
    candidates = {one.row_id: search.other_sides(one) for one in left}
    for one in left:
        others = candidates[one.row_id]
        if others:
            found[one.row_id] = FoundTransfer(
                TransferState.PROPOSED,
                tuple(other.row_id for other in others[:MOST_CANDIDATES]),
                has_more=len(others) > MOST_CANDIDATES,
                reason=_reason(one, others, candidates),
            )
        elif one.is_certain:
            found[one.row_id] = FoundTransfer(
                TransferState.WAITING, may_be_exported=_may_be_exported(one, first_days)
            )
    return found


def _pairs(sides: Sequence[Side]) -> Iterator[tuple[Side, Side]]:
    """Pair what fits in only one way: money out first, then money in."""
    groups: defaultdict[tuple[str, Decimal, date], list[Side]] = defaultdict(list)
    for one in sides:
        if one.is_certain:
            row = one.transaction
            groups[row.currency_code, abs(row.amount), row.date].append(one)
    for group in groups.values():
        accounts = {one.account_id for one in group}
        if len(accounts) != 2:
            continue
        # What the user said can leave fewer ways, so the user also says which one it is.
        ids = {one.row_id for one in group}
        if any(
            one.other_account_id not in (None, *accounts) or one.not_with & ids for one in group
        ):
            continue
        for account_id in accounts:
            money_out = [one for one in group if one.is_money_out and one.account_id == account_id]
            money_in = [
                one for one in group if not one.is_money_out and one.account_id != account_id
            ]
            # If one is left over, it must not matter which one.
            if len(money_out) == len(money_in) or _are_equal(max(money_out, money_in, key=len)):
                yield from zip(money_out, money_in, strict=False)


def _are_equal(sides: Sequence[Side]) -> bool:
    return len({text_for_comparison(one.transaction.original_text) for one in sides}) == 1


class _Search:
    """Finds the possible other sides of a row, without comparing it with every other row."""

    def __init__(self, sides: Iterable[Side]) -> None:
        self._places: defaultdict[tuple[str, Decimal, date], dict[str, list[Side]]] = defaultdict(
            dict
        )
        for one in sides:
            row = one.transaction
            accounts = self._places[row.currency_code, row.amount, row.date]
            accounts.setdefault(one.account_id, []).append(one)

    def other_sides(self, side: Side) -> tuple[Side, ...]:
        """Return the nearest ones first, and at most one more than are named."""
        row = side.transaction
        found: list[Side] = []
        for days in sorted(range(-MOST_DAYS, MOST_DAYS + 1), key=abs):
            try:
                day = row.date + timedelta(days=days)
            except OverflowError:  # after the year 9999
                continue
            place = (row.currency_code, -row.amount, day)
            for account_id, others in self._places.get(place, {}).items():
                if account_id != side.account_id:
                    allowed = (one for one in others if _is_allowed(side, one))
                    found += islice(allowed, MOST_CANDIDATES + 1 - len(found))
        return tuple(found)


def _reason(
    side: Side, others: Sequence[Side], candidates: Mapping[str, Sequence[Side]]
) -> ProposalReason:
    if len(others) > 1 or len(candidates[others[0].row_id]) > 1:
        return ProposalReason.SEVERAL_WAYS
    if side.transaction.date != others[0].transaction.date:
        return ProposalReason.OTHER_DAY
    return ProposalReason.ASK


def _may_be_exported(side: Side, first_days: Mapping[str, date]) -> bool:
    """Say whether the money left the other account before these files begin.

    Only for money in: a transfer is written with the side that the money leaves, and that one
    was then in the files before.
    """
    if side.is_money_out:
        return False
    return (side.transaction.date - first_days[side.account_id]).days < MOST_DAYS


class ChangeoverAnswer(StrEnum):
    """Whether a transfer is exported. A code never changes its meaning."""

    EXPORTED = "exported"
    BEFORE = "before"
    # It is after the date of one account, but before that of the other. Only the user knows
    # whether the budget has it already.
    ASK = "ask"


def across_changeover(money_out_day: date, changeovers: Iterable[date | None]) -> ChangeoverAnswer:
    """Compare the day on which the money left with the changeover dates of the accounts.

    Give only the dates of accounts with bank files. None: the account has no such date.
    """
    is_before = {one is not None and money_out_day < one for one in changeovers}
    if is_before == {True, False}:
        return ChangeoverAnswer.ASK
    return ChangeoverAnswer.BEFORE if True in is_before else ChangeoverAnswer.EXPORTED


@dataclass(frozen=True)
class SettledTransfer:
    """A transfer that is written once. The accounts are named by their reference keys."""

    from_reference_key: str
    to_reference_key: str
    # The day on which the money left. If only the other side is open, its day.
    day: date
    amount: Decimal = field(repr=False)


def transfer_numbers(transfers: Iterable[SettledTransfer]) -> tuple[str, ...]:
    """Return the number of each transfer, in the same order. Equal transfers are counted."""
    counted = Counter[tuple[str, str, date, Decimal]]()
    numbers = []
    for one in transfers:
        content = (one.from_reference_key, one.to_reference_key, one.day, abs(one.amount))
        counted[content] += 1
        numbers.append(transfer_number(*content, counted[content]))
    return tuple(numbers)
