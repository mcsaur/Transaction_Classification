"""The payees of the open rows, and what a new identifying text would change."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from transaction_classification.application.payees import NewAlias, Payee, PayeeKind
from transaction_classification.application.settings import Account
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.payees import (
    IdentifyingText,
    PayeeFinder,
    PayeeReason,
    RowPayee,
    TextMatch,
    continues,
    payee_of_row,
    possible_starts,
)
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import SuggestedKind, TransactionType

NAMES_WITHOUT_PAYEE_SHOWN = 200
MATCHED_NAMES_SHOWN = 50
# Stands for a payee that is not saved yet. Saved ones have a UUID.
NEW_PAYEE = "new"
_BY_TEXT = (PayeeReason.TEXT, PayeeReason.SEVERAL_TEXTS)


@dataclass(frozen=True)
class RowGroup:
    """What decides the payee of a row. Rows with the same values have the same payee."""

    account_id: str
    cleaned_text: str = field(repr=False)
    # As the layout of the bank says.
    is_cash: bool

    @classmethod
    def of(cls, account_id: str, row: BankTransaction) -> RowGroup:
        """Return the group of a transaction."""
        return cls(account_id, row.cleaned_text, row.type_decision.is_cash)


@dataclass(frozen=True)
class NameCount:
    """A cleaned text and how many open rows have it."""

    name: str = field(repr=False)
    rows: int


@dataclass(frozen=True)
class NameThatFits(NameCount):
    """A name that a tried text fits, with the other payees that have it now."""

    payees: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class NameWithoutPayee(NameCount):
    """A name that the user could add, with what helps to do it."""

    # Of the accounts with these rows, in the spelling of one of them. None: without a bank name.
    institutions: tuple[str | None, ...] = field(repr=False)
    # The name that the bank itself gives most often, without the city. None for people.
    suggested_payee: str | None = field(repr=False)
    # Rows that need no payee if they are paired as a transfer between own accounts.
    possible_transfers: int
    # Whether the layout suggests, for any of these rows, to ask about the payee each time.
    asks_each_time: bool
    # The kind that the layout suggests for any of these rows.
    suggested_kind: SuggestedKind | None


@dataclass(frozen=True)
class NamesWithoutPayee:
    """The cleaned texts that no text of the user fits."""

    names: tuple[NameWithoutPayee, ...]
    names_not_shown: int
    # All open rows by why they have a payee or not. So cash and conflicts are not left out.
    reasons: Mapping[PayeeReason, int]
    # Files without an account or a layout: the bank or the rows are not known yet.
    files_not_counted: int


@dataclass(frozen=True)
class TakenRows:
    """How many rows a payee would lose."""

    payee_id: str
    name: str = field(repr=False)
    rows: int


@dataclass(frozen=True)
class SharedStart:
    """A start that a whole name shares with other names, so probably with the same store."""

    text: str = field(repr=False)
    # Other names of open rows without a payee that start with it.
    other_names: int


@dataclass(frozen=True)
class TextTrial:
    """What an identifying text would do to the open rows."""

    # Rows that fit the text, and those of them that it would decide. A text for this bank or a
    # longer one can decide the others.
    fits: int
    decides: int
    # Of those that fit: rows that stay cash, because the bank says so. Only for a text that the
    # name contains; the others come before cash.
    stays_cash: int
    # Of those that fit: rows for which a text of another payee would fit equally well.
    goes_to_review: int
    # The names of all rows that fit.
    names: tuple[NameThatFits, ...]
    names_not_shown: int
    # Rows that would leave another payee, most first.
    takes_from: tuple[TakenRows, ...]
    # Of the rows that the user corrects, which are not counted above: how many would not get the
    # payee. Then a choice for them is refused.
    chosen_not_recognized: int
    # Only for a whole name. The user can use the start instead.
    shared_start: SharedStart | None
    files_not_counted: int


class PayeesInUse:
    """What decides the payee of a row at one moment. Payees that are switched off do not count."""

    def __init__(self, payees: Sequence[Payee], accounts: Sequence[Account]) -> None:
        """Sort the texts, so that thousands of rows are quick."""
        self.names = {one.id: one.name for one in payees}
        self._banks = _banks(accounts)
        self._cash = _cash(payees)
        self._finder = PayeeFinder(_texts(payees))

    def of(self, group: RowGroup) -> RowPayee:
        """Return the payee of the rows in this group."""
        return payee_of_row(
            group.cleaned_text,
            self._banks[group.account_id],
            is_cash=group.is_cash,
            finder=self._finder,
            cash_payees=self._cash,
        )


def names_without_payee(
    rows: Sequence[tuple[RowGroup, BankTransaction]],
    payees: PayeesInUse,
    accounts: Sequence[Account],
    files_not_counted: int,
) -> NamesWithoutPayee:
    """Return the names that the user could add as payees."""
    names: Counter[str] = Counter()
    reasons: Counter[PayeeReason] = Counter()
    for group, count in Counter(group for group, _ in rows).items():
        reason = payees.of(group).reason
        reasons[reason] += count
        # A cash row names a machine or a place. It needs a payee of the kind cash instead.
        if reason is PayeeReason.NO_MATCH:
            names[group.cleaned_text] += count
    shown, not_shown = _most_frequent(names, NAMES_WITHOUT_PAYEE_SHOWN)
    # A name can be cash in one bank and not in another. Only the others count.
    rows_of: dict[str, list[tuple[str, BankTransaction]]] = {one.name: [] for one in shown}
    for group, row in rows:
        if group.cleaned_text in rows_of and payees.of(group).reason is PayeeReason.NO_MATCH:
            rows_of[group.cleaned_text].append((group.account_id, row))
    banks = _banks(accounts)
    described = tuple(_describe(one, rows_of[one.name], banks) for one in shown)
    return NamesWithoutPayee(described, not_shown, reasons, files_not_counted)


def _describe(
    one: NameCount, rows: Sequence[tuple[str, BankTransaction]], banks: Mapping[str, str]
) -> NameWithoutPayee:
    spelling: dict[str, str | None] = {}
    for bank in sorted({banks[account_id] for account_id, _ in rows}):
        spelling.setdefault(simple_text(bank), bank if simple_text(bank) else None)
    own_names = Counter(row.suggested_payee for _, row in rows if row.suggested_payee)
    return NameWithoutPayee(
        name=one.name,
        rows=one.rows,
        institutions=tuple(spelling[simple] for simple in sorted(spelling)),
        suggested_payee=min(own_names, key=lambda name: (-own_names[name], name), default=None),
        possible_transfers=sum(
            row.type_decision.type is TransactionType.TRANSFER_CANDIDATE for _, row in rows
        ),
        asks_each_time=any(row.type_decision.asks_each_time for _, row in rows),
        suggested_kind=next(
            (kind for _, row in rows if (kind := row.type_decision.suggested_kind)), None
        ),
    )


def try_text(
    groups: Mapping[RowGroup, int],
    payees: Sequence[Payee],
    accounts: Sequence[Account],
    new: NewAlias,
    payee_id: str | None,
    alias_id: str | None,
    files_not_counted: int,
    chosen: Mapping[RowGroup, int],
) -> TextTrial:
    """Compare the payees of all rows without and with this text.

    chosen are the rows that the user corrects. They are part of groups, but count separately.
    """
    owner = payee_id or NEW_PAYEE
    text = IdentifyingText(owner, new.match, new.text, new.institution)
    now = PayeesInUse(payees, accounts)
    banks, cash = _banks(accounts), _cash(payees)
    finder = PayeeFinder((*_texts(payees, without=alias_id), text))
    names: Counter[str] = Counter()
    takes_from: Counter[str] = Counter()
    payees_of: dict[str, set[str]] = {}
    decides = stays_cash = goes_to_review = 0
    chosen_not_recognized = 0
    for group, all_rows in groups.items():
        bank = banks[group.account_id]
        then = payee_of_row(
            group.cleaned_text, bank, is_cash=group.is_cash, finder=finder, cash_payees=cash
        )
        if then.payee_id != owner:
            chosen_not_recognized += chosen.get(group, 0)
        rows = all_rows - chosen.get(group, 0)
        if rows == 0 or not text.fits(group.cleaned_text, bank):
            continue
        names[group.cleaned_text] += rows
        if then.payee_id == owner and then.text == text:
            decides += rows
        elif then.reason is PayeeReason.SEVERAL_TEXTS and owner in then.candidates:
            goes_to_review += rows
        elif group.is_cash and then.reason not in _BY_TEXT:
            stays_cash += rows
        before = now.of(group)
        payees_of.setdefault(group.cleaned_text, set()).update(
            now.names[one] for one in before.candidates if one != owner
        )
        if before.payee_id is not None and before.payee_id not in (owner, then.payee_id):
            takes_from[before.payee_id] += rows
    shown, not_shown = _most_frequent(names, MATCHED_NAMES_SHOWN)
    taken = [TakenRows(one, now.names[one], rows) for one, rows in takes_from.items()]
    taken.sort(key=lambda one: (-one.rows, one.name))
    left = {
        (group.cleaned_text, banks[group.account_id])
        for group in groups
        # As in the list of names without a payee: cash needs a payee of its kind instead.
        if not group.is_cash
    }
    return TextTrial(
        fits=names.total(),
        decides=decides,
        stays_cash=stays_cash,
        goes_to_review=goes_to_review,
        names=tuple(
            NameThatFits(one.name, one.rows, tuple(sorted(payees_of[one.name]))) for one in shown
        ),
        names_not_shown=not_shown,
        takes_from=tuple(taken),
        chosen_not_recognized=chosen_not_recognized,
        shared_start=_shared_start(text, left, finder),
        files_not_counted=files_not_counted,
    )


def _shared_start(
    text: IdentifyingText, others: Iterable[tuple[str, str]], finder: PayeeFinder
) -> SharedStart | None:
    """Return the longest start that other names without a payee continue.

    The finder knows the text already, so the name itself has a payee.
    """
    starts = possible_starts(text.text) if text.match is TextMatch.EXACT else ()
    if not starts:
        return None
    # Every longer start is part of this one, so most names are left out quickly.
    widest = IdentifyingText(text.payee_id, TextMatch.PREFIX, starts[-1], text.bank)
    names = {
        name
        for name, bank in others
        if widest.fits(name, bank) and not finder.find(name, bank).texts
    }
    for start in starts:
        if any(continues(name, start) for name in names):
            return SharedStart(start, sum(name.startswith(start) for name in names))
    return None


def _most_frequent(names: Counter[str], limit: int) -> tuple[tuple[NameCount, ...], int]:
    """Return the names with the most rows, then by name, and how many are not among them."""
    ordered = sorted(names.items(), key=lambda one: (-one[1], one[0]))
    return tuple(NameCount(*one) for one in ordered[:limit]), max(0, len(ordered) - limit)


def _texts(payees: Sequence[Payee], without: str | None = None) -> list[IdentifyingText]:
    return [
        IdentifyingText(payee.id, alias.match, alias.text, alias.institution)
        for payee in payees
        if payee.is_active
        for alias in payee.aliases
        if alias.id != without
    ]


def _cash(payees: Sequence[Payee]) -> list[str]:
    return [one.id for one in payees if one.is_active and one.kind is PayeeKind.CASH]


def _banks(accounts: Sequence[Account]) -> dict[str, str]:
    return {one.id: one.institution for one in accounts}
