"""How good the program would have been in the months of a budget: CE-27 (Export Design, section 6).

It goes through the past day by day. The rows of a day are tested with what could be learned from
the days before, never from the same day or later. Only the rules of the user count as they are
today. Nothing is saved or logged. The result has only counts, and the names of the payees and
rules that caused rows that are ready and wrong.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum
from itertools import groupby

from transaction_classification.application.categories import Category
from transaction_classification.application.history import (
    EntryKind,
    HistoryEntry,
    NameKey,
    name_key,
)
from transaction_classification.application.history_categories import NameAction, NameChoice
from transaction_classification.application.history_matches import AccountMatches, Match
from transaction_classification.application.history_proposals import (
    BankName,
    KnownSettings,
    Proposals,
    as_ticked_at_first,
    bank_name,
    check_approval,
    direction_of,
    propose,
)
from transaction_classification.application.payee_defaults import LearnedPayee, PayeeDefault
from transaction_classification.application.payees import Alias, Payee
from transaction_classification.application.review import (
    Decision,
    OpenRow,
    ReviewRow,
    review,
)
from transaction_classification.application.row_payees import RowGroup
from transaction_classification.application.rules import SavedRule
from transaction_classification.application.settings import Account
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.review import RowState, type_with_category
from transaction_classification.core.types import Direction


class Outcome(StrEnum):
    """What the program would have done with a row. A code never changes its meaning."""

    # The user would not have looked at these.
    READY_RIGHT = "ready_right"
    READY_WRONG = "ready_wrong"
    SUGGESTED_RIGHT = "suggested_right"
    SUGGESTED_WRONG = "suggested_wrong"
    # Without a suggestion, or with several categories to choose from.
    LEFT_TO_USER = "left_to_user"


class NotCompared(StrEnum):
    """Why the budget does not say what is right. A code never changes its meaning."""

    TRANSFER = "transfer"
    SPLIT = "split"
    # Nobody can tell which entry belongs to the row.
    NOT_CLEAR = "not_clear"
    NO_ENTRY = "no_entry"
    NO_CATEGORY = "no_category"
    # What the user decided about the name of the category, or has not decided yet.
    IGNORED_NAME = "ignored_name"
    VAGUE_NAME = "vague_name"
    NAME_NOT_DECIDED = "name_not_decided"
    # The program would never suggest it.
    ARCHIVED = "archived"
    # The payee for cash is found by its kind, and the replay does not know the user's own one.
    CASH = "cash"


@dataclass(frozen=True)
class MonthOfReplay:
    """The compared rows of one month."""

    # Its first day.
    month: date
    outcomes: Mapping[Outcome, int]


@dataclass(frozen=True)
class RowsNotCompared:
    """Rows for which the budget does not say what is right."""

    reason: NotCompared
    rows: int
    # The user would not have looked at these either.
    ready: int


@dataclass(frozen=True)
class WrongPayee:
    """A payee whose "always" choice made rows ready that have another category in the budget."""

    # As the budget writes it.
    name: str = field(repr=False)
    rows: int
    directions: frozenset[Direction | None]


@dataclass(frozen=True)
class WrongRule:
    """An automatic rule that made rows ready that have another category in the budget."""

    id: str
    name: str = field(repr=False)
    rows: int


@dataclass(frozen=True)
class Replay:
    """The result. Every bank row is counted in exactly one place."""

    # In order, only those with compared rows.
    months: tuple[MonthOfReplay, ...]
    not_compared: tuple[RowsNotCompared, ...]
    # Those with the most rows first.
    wrong_payees: tuple[WrongPayee, ...]
    # The same for rules. If several made a row ready together, it counts for each.
    wrong_rules: tuple[WrongRule, ...] = ()


class PlaceNow(StrEnum):
    """Where the user finds a payee of the budget now. A code never changes its meaning."""

    # Proposed with an "always" choice for the same direction.
    ALWAYS = "always"
    # Proposed without one, for example because it has several categories by now.
    PROPOSED = "proposed"
    SAVED = "saved"
    NOWHERE = "nowhere"


@dataclass(frozen=True)
class FoundPayee:
    """A payee that caused wrong rows, and where the user finds it now."""

    # As the proposals name it.
    budget_name: str = field(repr=False)
    # The name that the user gave it, or as the budget writes it.
    name: str = field(repr=False)
    rows: int
    place: PlaceNow


def find_payees(
    wrong: Iterable[WrongPayee], proposals: Proposals, saved: Mapping[str, str]
) -> tuple[FoundPayee, ...]:
    """Say where each payee is now. saved has the names, by the name in the budget as compared."""
    proposed = {simple_text(one.budget_name): one for one in proposals.payees}
    found = []
    for one in wrong:
        key = simple_text(one.name)
        now = proposed.get(key)
        if key in saved:
            found.append(FoundPayee(one.name, saved[key], one.rows, PlaceNow.SAVED))
        elif now is None:
            found.append(FoundPayee(one.name, one.name, one.rows, PlaceNow.NOWHERE))
        else:
            has_choice = any(
                some.category_id and some.direction in one.directions for some in now.choices
            )
            place = PlaceNow.ALWAYS if has_choice else PlaceNow.PROPOSED
            found.append(FoundPayee(now.budget_name, now.name, one.rows, place))
    return tuple(found)


def replay(
    rows: Sequence[OpenRow],
    entries: Sequence[HistoryEntry],
    matches: Iterable[AccountMatches],
    names: Mapping[NameKey, NameChoice],
    accounts: Sequence[Account],
    categories: Sequence[Category],
    rules: Sequence[SavedRule] = (),
    saved: Mapping[str, Payee] | None = None,
) -> Replay:
    """Test each bank row with what the days before it teach.

    The settings of the user are left out on purpose, except for the categories and rules: they can
    come from later rows. The categories and the choices for their names only say what is right.
    Rules count as they are today, so that the user sees what they would have done.

    saved are the payees of the user, by their name in the budget as compared. A rule about a payee
    or its merchant type means those. It applies only once the days before taught the payee.
    """
    past = _Past(rows, entries, matches, names, accounts, categories, rules, saved or {})
    # In order, because the rows are.
    outcomes: dict[date, Counter[Outcome]] = {}
    not_compared: Counter[NotCompared] = Counter()
    ready: Counter[NotCompared] = Counter()
    # By the ID of the payee.
    wrong: dict[str, list[Direction | None]] = {}
    wrong_rules: Counter[str] = Counter()
    for row in past.tested():
        right = past.what_is_right(row)
        if not isinstance(right, NotCompared) and row.payee_id is None and _is_cash(row):
            right = NotCompared.CASH
        if isinstance(right, NotCompared):
            not_compared[right] += 1
            ready[right] += row.state is RowState.READY
        else:
            month = row.transaction.date.replace(day=1)
            outcome = _outcome(row, right)
            outcomes.setdefault(month, Counter())[outcome] += 1
            if outcome is Outcome.READY_WRONG and row.rule is not None:
                wrong_rules.update(one.id for one in row.rule.rules)
            elif outcome is Outcome.READY_WRONG and row.payee_id is not None:
                direction = row.transaction.type_decision.direction
                wrong.setdefault(row.payee_id, []).append(direction)
    return Replay(
        tuple(MonthOfReplay(month, some) for month, some in outcomes.items()),
        tuple(
            RowsNotCompared(reason, not_compared[reason], ready[reason])
            for reason in NotCompared
            if not_compared[reason]
        ),
        tuple(
            sorted(
                (
                    WrongPayee(past.name_of(payee_id), len(some), frozenset(some))
                    for payee_id, some in wrong.items()
                ),
                key=lambda one: (-one.rows, simple_text(one.name)),
            )
        ),
        tuple(
            sorted(
                (
                    WrongRule(one.id, one.name, wrong_rules[one.id])
                    for one in rules
                    if one.id in wrong_rules
                ),
                key=lambda one: (-one.rows, simple_text(one.name)),
            )
        ),
    )


def _is_cash(row: OpenRow) -> bool:
    """Say whether the bank's layout says that the row is about cash."""
    return RowGroup.of(row.account_id, row.transaction).is_cash


def _outcome(row: ReviewRow, right: str) -> Outcome:
    is_right = row.category_id == right
    if row.state is RowState.READY:
        return Outcome.READY_RIGHT if is_right else Outcome.READY_WRONG
    if row.category_id is None:
        return Outcome.LEFT_TO_USER
    return Outcome.SUGGESTED_RIGHT if is_right else Outcome.SUGGESTED_WRONG


class _Past:
    """The days of the past, one after the other."""

    def __init__(
        self,
        rows: Sequence[OpenRow],
        entries: Sequence[HistoryEntry],
        matches: Iterable[AccountMatches],
        names: Mapping[NameKey, NameChoice],
        accounts: Sequence[Account],
        categories: Sequence[Category],
        rules: Sequence[SavedRule] = (),
        saved: Mapping[str, Payee] | None = None,
    ) -> None:
        # What the user decided about the open rows can come from later ones too.
        self._rows = sorted(
            (replace(one, decision=None) for one in rows), key=lambda one: one.transaction.date
        )
        self._entries = sorted(entries, key=lambda one: one.date)
        self._matched: dict[str, Match] = {}
        self._not_clear: set[str] = set()
        for account in matches:
            self._matched |= {one.row.id: one for one in account.matches}
            self._not_clear |= {row.id for some in account.not_clear for row in some.rows}
        self._names = names
        self._categories = categories
        self._in_use = {one.id: one for one in categories if one.is_active}
        # Rows before this date are never ready, and all these can be before it.
        self._accounts = [replace(one, changeover_date=None) for one in accounts]
        self._rules = rules
        self._learned = _Learned(saved or {})
        institutions = {one.id: one.institution for one in accounts}
        self._history = _History(institutions, names, self._learned)

    def tested(self) -> Iterable[ReviewRow]:
        """Return every bank row as the user would have seen it on its day."""
        entries_before = 0
        # Rows of the days before, as the user would have confirmed them: by account and amount.
        confirmed: dict[tuple[str, Decimal], list[OpenRow]] = {}
        for day, group in groupby(self._rows, key=lambda one: one.transaction.date):
            today = list(group)
            while entries_before < len(self._entries) and self._entries[entries_before].date < day:
                self._history.add_entry(self._entries[entries_before])
                entries_before += 1
            self._learn(day)
            # A refund gets the category of an earlier purchase for the same amount.
            purchases = {
                one.id: one
                for row in today
                if row.transaction.amount > 0
                for one in confirmed.get((row.account_id, -row.transaction.amount), ())
            }
            seen = review(
                0,
                [*self._confirmed(purchases.values()), *today],
                list(self._learned.payees.values()),
                self._accounts,
                self._categories,
                defaults=self._learned.defaults,
                rules=self._rules,
                payees_of_rules=self._learned.saved_as,
            )
            yield from (one for one in seen.rows if one.id not in purchases)
            for row in today:
                place = (row.account_id, row.transaction.amount)
                confirmed.setdefault(place, []).append(row)
                self._history.add_row(row, self._matched.get(row.id))

    def name_of(self, payee_id: str) -> str:
        """Return the name of a payee that was learned so far."""
        return self._learned.payees[payee_id].name

    def what_is_right(self, row: OpenRow) -> str | NotCompared:
        """Return the category that the user chose in the budget, or why it is not known."""
        if row.id in self._not_clear:
            return NotCompared.NOT_CLEAR
        if row.id not in self._matched:
            return NotCompared.NO_ENTRY
        entry = self._matched[row.id].entry
        if entry.kind is not EntryKind.ORDINARY:
            is_transfer = entry.kind is EntryKind.TRANSFER
            return NotCompared.TRANSFER if is_transfer else NotCompared.SPLIT
        if entry.category is None:
            return NotCompared.NO_CATEGORY
        choice = self._names.get(name_key(entry.category))
        if choice is None:
            return NotCompared.NAME_NOT_DECIDED
        if choice.action is NameAction.IGNORE:
            return NotCompared.IGNORED_NAME
        if choice.category_id is None:
            return NotCompared.VAGUE_NAME
        return choice.category_id if choice.category_id in self._in_use else NotCompared.ARCHIVED

    def _learn(self, day: date) -> None:
        """Approve what the page would have ticked at first, if the user had learned today."""
        # What was approved stays, so only payees with something new can get something new.
        payees = self._history.take_changed()
        if not payees:
            return
        entries, matches = self._history.about(payees)
        found = propose(
            entries,
            matches,
            self._history.groups,
            self._names,
            KnownSettings(
                self._accounts,
                list(self._learned.payees.values()),
                self._learned.defaults,
                self._categories,
            ),
            self._learned.became,
            self._history.matched,
        )
        wanted = as_ticked_at_first(found)
        approved = check_approval(wanted, found, self._categories)
        for one, learned in zip(wanted, approved, strict=True):
            self._learned.add(simple_text(one.name), learned, day)
        # The others can change without a new row, because more names have a payee now.
        ticked = {one.name for one in wanted}
        self._history.changed |= {
            simple_text(one.budget_name) for one in found.payees if one.budget_name not in ticked
        }

    def _confirmed(self, purchases: Iterable[OpenRow]) -> Iterable[OpenRow]:
        """Return the rows with the payee and category of the budget, if both are known."""
        for row in purchases:
            right = self.what_is_right(row)
            if isinstance(right, NotCompared):
                continue
            payee_id = self._learned.became.get(
                simple_text(self._matched[row.id].entry.payee or "")
            )
            found = row.transaction.type_decision
            row_type = type_with_category(found.type, self._in_use[right].kind, found.direction)
            if payee_id and row_type:
                decision = Decision(RowState.CONFIRMED, row_type, payee_id, category_id=right)
                yield replace(row, decision=decision)


@dataclass
class _Learned:
    """What the user would have saved so far. As in real use, nothing is ever replaced."""

    # The payees of today, by their name in the budget as compared.
    saved: Mapping[str, Payee]
    payees: dict[str, Payee] = field(default_factory=dict)
    defaults: list[PayeeDefault] = field(default_factory=list)
    # The ID of the payee, by its name in the budget as names are compared.
    became: dict[str, str] = field(default_factory=dict)
    # The payee of today, by the ID that it has here.
    saved_as: dict[str, Payee] = field(default_factory=dict)

    # The ID and direction of each choice.
    _chosen: set[tuple[str, Direction]] = field(default_factory=set)

    def is_settled(self, name: str, direction: Direction | None) -> bool:
        """Say whether more entries of this payee in this direction change nothing."""
        payee_id = self.became.get(name)
        if payee_id is None or direction is None:
            return False
        return self.payees[payee_id].ask_each_time or (payee_id, direction) in self._chosen

    def add(self, name: str, new: LearnedPayee, day: date) -> None:
        """Do in memory what Settings.save_learned does in the settings file."""
        if new.new_payee is not None:
            one = new.new_payee
            payee = Payee(
                id=str(len(self.payees)),
                name=one.name,
                kind=one.kind,
                ask_each_time=bool(one.ask_each_time),
                is_active=True,
                aliases=tuple(Alias(**vars(text)) for text in one.aliases),
                category_ids=one.category_ids,
                revision=1,
            )
        else:
            saved = self.payees[new.payee_id]
            payee = replace(
                saved,
                aliases=(*saved.aliases, *(Alias(**vars(text)) for text in new.texts)),
                category_ids=(*saved.category_ids, *new.category_ids),
            )
        self.payees[payee.id] = payee
        self.became[name] = payee.id
        if name in self.saved:
            self.saved_as[payee.id] = self.saved[name]
        self._chosen |= {(payee.id, choice.direction) for choice in new.choices}
        self.defaults += [
            PayeeDefault(
                **{**vars(choice), "payee_id": payee.id},
                id=str(len(self.defaults) + number),
                is_active=True,
                created_on=day,
                payee_revision=1,
            )
            for number, choice in enumerate(new.choices)
        ]


class _History:
    """What the days so far say, sorted by payee, and which payees have something new.

    It keeps the entries, matches and names of the bank for each payee, as names are compared. Each
    day, only payees with something new are proposed again, because what was approved stays. It is
    only there for speed: to propose everything again each day gives the same counts, but would
    take far too long for a budget of several years.
    """

    def __init__(
        self,
        institutions: Mapping[str, str],
        names: Mapping[NameKey, NameChoice],
        learned: _Learned,
    ) -> None:
        self._institutions = institutions
        self._category_names = names
        self._learned = learned
        self._entries: dict[str, list[HistoryEntry]] = {}
        self._matches: dict[BankName, list[Match]] = {}
        self._names: dict[str, set[BankName]] = {}
        # The names of the categories, and the categories, for each payee and direction.
        self._used: dict[tuple[str, Direction | None], tuple[set[str | None], set[str]]] = {}
        # What decides the payees of all rows, also of those without a match.
        self.groups: set[RowGroup] = set()
        # The names of the bank with a match. Cash gets no text.
        self.matched: set[BankName] = set()
        # The payees with something new.
        self.changed: set[str] = set()

    def add_entry(self, entry: HistoryEntry) -> None:
        """Add an entry of the budget, also one without a bank row."""
        if (payee := _payee_of(entry)) is None:
            return
        self._entries.setdefault(payee, []).append(entry)
        direction = direction_of(entry)
        names, ids = self._used.setdefault((payee, direction), (set(), set()))
        # A payee with several categories stays mixed. One more entry of them changes nothing.
        is_mixed = len(ids) > 1 and entry.category in names
        if not is_mixed and not self._learned.is_settled(payee, direction):
            self.changed.add(payee)
        if entry.category not in names:
            names.add(entry.category)
            choice = self._category_names.get(name_key(entry.category or ""))
            if choice is not None and choice.category_id is not None:
                ids.add(choice.category_id)

    def add_row(self, row: OpenRow, match: Match | None) -> None:
        """Add a row of the bank. Its entry is added too, so here only another name is new."""
        group = RowGroup.of(row.account_id, row.transaction)
        self.groups.add(group)
        if match is None or (payee := _payee_of(match.entry)) is None:
            return
        name = bank_name(self._institutions[row.account_id], group.cleaned_text)
        self._matches.setdefault(name, []).append(match)
        names = self._names.setdefault(payee, set())
        if name not in names:
            names.add(name)
            self.changed.add(payee)
        if not group.is_cash:
            self.matched.add(name)

    def take_changed(self) -> set[str]:
        """Return the payees with something new, and start again without any."""
        # Without a name of the bank, nothing can be proposed. The first one is something new.
        changed = {payee for payee in self.changed if payee in self._names}
        self.changed = set()
        return changed

    def about(self, payees: Iterable[str]) -> tuple[list[HistoryEntry], list[Match]]:
        """Return everything that the proposals for these payees need."""
        names = {name for payee in payees for name in self._names.get(payee, ())}
        matches = [one for name in names for one in self._matches[name]]
        # A name can have several payees. Then it gets none.
        others = {payee for one in matches if (payee := _payee_of(one.entry)) is not None}
        entries = [one for payee in others.union(payees) for one in self._entries.get(payee, ())]
        return entries, matches


def _payee_of(entry: HistoryEntry) -> str | None:
    """Return the payee as names are compared. None: the entry teaches nothing."""
    if entry.kind is not EntryKind.ORDINARY or entry.payee is None:
        return None
    return simple_text(entry.payee)
