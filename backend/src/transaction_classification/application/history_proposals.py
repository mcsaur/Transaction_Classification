"""What the program could learn from a budget: payees, texts and "always" choices.

The rules are in Export Design, section 6. Nothing here is saved before the user approves it.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from enum import StrEnum

from transaction_classification.application.categories import Category, UnknownCategoryError
from transaction_classification.application.decisions import CategoryDoesNotSuitError
from transaction_classification.application.history import (
    EntryKind,
    HistoryEntry,
    NameKey,
    name_key,
)
from transaction_classification.application.history_categories import NameAction, NameChoice
from transaction_classification.application.history_matches import Match
from transaction_classification.application.payee_defaults import (
    LearnedPayee,
    NewPayeeDefault,
    PayeeDefault,
)
from transaction_classification.application.payees import NewAlias, NewPayee, Payee, PayeeKind
from transaction_classification.application.remember import layout_type
from transaction_classification.application.row_payees import NEW_PAYEE, PayeesInUse, RowGroup
from transaction_classification.application.settings import Account
from transaction_classification.core.categories import LONGEST_NAME, CategoryKind
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.payees import (
    IdentifyingText,
    PayeeReason,
    TextMatch,
    shared_start,
)
from transaction_classification.core.review import fitting_type, type_with_category
from transaction_classification.core.types import Direction, TransactionType, TypeDecision

# How many entries with the same category it takes before the program proposes "always".
ENOUGH_ENTRIES = 2

# The bank as it is compared, empty if the account has none, and the cleaned text.
type BankName = tuple[str, str]


class NoChoice(StrEnum):
    """Why no "always" choice is proposed. A code never changes its meaning."""

    # The user said so about a vague name of a category, and can choose one here.
    DECIDE = "decide"
    # The user is asked about this payee each time.
    ASKS_EACH_TIME = "asks_each_time"
    # There is one for this payee and direction. It stays.
    EXISTS = "exists"
    # Only the budget has money in this direction, so the type is not known.
    NO_BANK_ROW = "no_bank_row"
    # The user has not decided yet what a category name of its entries becomes.
    NAME_NOT_DECIDED = "name_not_decided"
    NO_CATEGORY = "no_category"
    SEVERAL_CATEGORIES = "several_categories"
    TOO_FEW = "too_few"
    ARCHIVED = "archived"
    DOES_NOT_SUIT = "does_not_suit"


class NoText(StrEnum):
    """Why nothing is proposed for a name of the bank. A code never changes its meaning."""

    # The budget has several payees for it.
    SEVERAL_PAYEES = "several_payees"
    # The user's own texts give it another payee, or several.
    OTHER_PAYEE = "other_payee"
    # The payee, or the one that has this text, is switched off.
    SWITCHED_OFF = "switched_off"
    # Nothing is left of it after the cleanup.
    EMPTY = "empty"
    # The name in the budget is too long, or has characters that cannot be shown.
    WRONG_NAME = "wrong_name"


class WrongProposalError(Exception):
    """What the user sent is not a part of the proposals, or something is missing."""


class NewNamesTakenError(Exception):
    """Other payees have these new names already. Joining two payees is not possible yet."""

    def __init__(self, places: Sequence[int]) -> None:
        """Take the places of the payees in what the user sent. Names do not belong in errors."""
        super().__init__()
        self.places = tuple(places)


@dataclass(frozen=True)
class ProposedText:
    """A text that would identify the payee."""

    text: NewAlias
    # The names that it is for, and how many matched bank rows have them.
    names: tuple[str, ...] = field(repr=False)
    rows: int
    # Only for a start: other names in the open files that it fits too, without a payee so far.
    also_fits: tuple[str, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class ProposedChoice:
    """What the budget says about money in one direction."""

    direction: Direction
    # Entries of the budget, also those that no bank file covers.
    entries: int
    # Both only if a choice is proposed.
    type: TransactionType | None = None
    category_id: str | None = None
    # None: it is proposed.
    reason: NoChoice | None = None
    # The kinds of categories that the user can choose instead. Empty if none can be chosen.
    suitable_kinds: tuple[CategoryKind, ...] = ()


@dataclass(frozen=True)
class CategoryOfPayee:
    """A category that the budget has for a payee, but that is not enough for "always"."""

    category_id: str
    # Entries of the budget, also those that no bank file covers.
    entries: int


@dataclass(frozen=True)
class Proposal:
    """What could be saved for one payee of the budget."""

    # As the budget writes it. It says which proposal is meant.
    budget_name: str = field(repr=False)
    # The name of the saved payee, or as the budget writes it.
    name: str = field(repr=False)
    # None: a new one.
    payee: Payee | None = field(repr=False)
    kind: PayeeKind
    ask_each_time: bool
    # Matched bank rows.
    rows: int
    texts: tuple[ProposedText, ...]
    choices: tuple[ProposedChoice, ...]
    # Possible categories that the payee does not have yet, the most used first. They are only
    # suggested for its rows and make none of them ready.
    categories: tuple[CategoryOfPayee, ...]
    # Whether the user's texts find the payee for some rows already.
    is_recognized: bool
    # What the layouts say about its rows, the oldest first.
    found: Mapping[Direction, tuple[TypeDecision, ...]] = field(repr=False)


@dataclass(frozen=True)
class NameNotUsed:
    """A name of the bank for which nothing is proposed."""

    name: str = field(repr=False)
    # Empty: the account has no bank name.
    institution: str = field(repr=False)
    rows: int
    reason: NoText
    # What the budget calls it.
    payees: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class Proposals:
    """Everything that could be learned, the payees with the most rows first."""

    payees: tuple[Proposal, ...]
    names_not_used: tuple[NameNotUsed, ...]
    # Matched rows about cash. Their payee is found by its kind, so they need no text.
    cash_rows: int
    # There are such rows, but no payee for them.
    cash_payee_missing: bool
    # Names that a new payee cannot get, as they are compared: those of all saved payees and of
    # all others in the budget, also without a proposal.
    taken_names: frozenset[str] = field(repr=False)


@dataclass(frozen=True)
class WantedPayee:
    """What the user approves for one payee."""

    # In the budget.
    name: str = field(repr=False)
    # Only for a new one, and there it has to be given.
    kind: PayeeKind | None = None
    # Only for a new one. None: as usual for the kind, or as the layout says.
    ask_each_time: bool | None = None
    texts: tuple[NewAlias, ...] = ()
    # A category for each direction.
    choices: tuple[tuple[Direction, str], ...] = ()
    # Possible categories to add.
    category_ids: tuple[str, ...] = ()
    # Only for a new one. None: as in the budget.
    new_name: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class WantedLeftOut:
    """What the user left out for one payee."""

    # In the budget.
    name: str = field(repr=False)
    # The payee itself.
    is_left_out: bool = False
    texts: tuple[NewAlias, ...] = ()
    # Of "always" choices.
    directions: tuple[Direction, ...] = ()
    category_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class LeftOut:
    """What the user left out for one payee, so that it is not suggested again."""

    is_left_out: bool
    # The names of the bank, because their text can become another one with more bank files.
    names: frozenset[BankName] = field(repr=False)
    directions: frozenset[Direction]
    category_ids: frozenset[str]

    def has(self, text: ProposedText) -> bool:
        """Say whether the user left out this text for one of its names."""
        return not self.names.isdisjoint(_places(text))


NOTHING_LEFT_OUT = LeftOut(
    is_left_out=False, names=frozenset(), directions=frozenset(), category_ids=frozenset()
)


@dataclass(frozen=True)
class KnownSettings:
    """The settings of the user that decide what is new."""

    accounts: Sequence[Account]
    payees: Sequence[Payee]
    defaults: Sequence[PayeeDefault]
    categories: Sequence[Category]


def propose(
    entries: Iterable[HistoryEntry],
    matches: Iterable[Match],
    open_groups: Collection[RowGroup],
    names: Mapping[NameKey, NameChoice],
    known: KnownSettings,
    became: Mapping[str, str],
    matched_too: Set[BankName] = frozenset(),
) -> Proposals:
    """Return what the budget says about the names of the banks, as far as it is new.

    became has the ID of the payee for names of the budget that were saved already, because the
    user can give a payee another name. matched_too has more names of the bank with a match, for
    which nothing is wanted now.
    """
    learning = _Learning(entries, matches, open_groups, names, known, became, matched_too)
    return learning.proposals()


def bank_name(institution: str, cleaned_text: str) -> BankName:
    """Return the name of a row as it belongs to one payee."""
    return simple_text(institution), cleaned_text


def is_ticked_at_first(one: Proposal, left_out: LeftOut = NOTHING_LEFT_OUT) -> bool:
    """Say whether the payee is selected before the user changes anything.

    This is the only place that decides it, for the page and for the replay. A payee whose start
    would also fit other names is not selected, nor is one without anything to save.
    """
    if left_out.is_left_out or any(some.also_fits for some in one.texts):
        return False
    if any(not left_out.has(some) for some in one.texts):
        return True
    choices = {some.direction for some in one.choices if some.category_id} - left_out.directions
    categories = {some.category_id for some in one.categories} - left_out.category_ids
    return one.is_recognized and bool(choices or categories)


def as_ticked_at_first(proposals: Proposals) -> list[WantedPayee]:
    """Return what is approved if the user changes nothing."""
    return [
        WantedPayee(
            one.budget_name,
            kind=one.kind if one.payee is None else None,
            ask_each_time=one.ask_each_time if one.payee is None else None,
            texts=tuple(some.text for some in one.texts),
            choices=tuple(
                (some.direction, some.category_id) for some in one.choices if some.category_id
            ),
            category_ids=tuple(some.category_id for some in one.categories),
        )
        for one in proposals.payees
        if is_ticked_at_first(one)
    ]


def check_approval(
    wanted: Sequence[WantedPayee], proposals: Proposals, categories: Sequence[Category]
) -> list[LearnedPayee]:
    """Return what to save. Nothing that was not proposed can get in.

    Raise WrongProposalError, NewNamesTakenError, UnknownCategoryError or CategoryDoesNotSuitError.
    """
    by_name = {simple_text(one.budget_name): one for one in proposals.payees}
    keys = [simple_text(one.name) for one in wanted]
    if len(set(keys)) < len(keys) or not set(keys) <= set(by_name):
        raise WrongProposalError
    _check_new_names(wanted, proposals.taken_names)
    kinds = {one.id: one.kind for one in categories}
    return [_approved(one, by_name[key], kinds) for key, one in zip(keys, wanted, strict=True)]


def _check_new_names(wanted: Sequence[WantedPayee], taken: frozenset[str]) -> None:
    """Raise NewNamesTakenError for all of them together, so that the user sees each one."""
    new = {
        place: simple_text(one.new_name)
        for place, one in enumerate(wanted)
        if one.new_name is not None and simple_text(one.new_name) != simple_text(one.name)
    }
    used = Counter(new.values())
    if wrong := [place for place, name in new.items() if name in taken or used[name] > 1]:
        raise NewNamesTakenError(wrong)


def check_left_out(
    left_out: Sequence[WantedLeftOut], proposals: Proposals, before: Mapping[str, LeftOut]
) -> dict[str, LeftOut]:
    """Return everything to remember, by the name in the budget as names are compared.

    What is not proposed now stays as it was before, for example because a bank file is closed.
    Raise WrongProposalError for something that is not proposed.
    """
    by_name = {simple_text(one.budget_name): one for one in proposals.payees}
    found: dict[str, LeftOut] = {}
    for one in left_out:
        key = simple_text(one.name)
        proposal = by_name.get(key)
        if proposal is None or key in found:
            raise WrongProposalError
        texts = {text.text: text for text in proposal.texts}
        directions = {choice.direction for choice in proposal.choices}
        categories = {some.category_id for some in proposal.categories}
        if not (
            set(one.texts) <= set(texts)
            and set(one.directions) <= directions
            and set(one.category_ids) <= categories
        ):
            raise WrongProposalError
        old = before.get(key, NOTHING_LEFT_OUT)
        shown = {place for text in proposal.texts for place in _places(text)}
        names = {place for text in one.texts for place in _places(texts[text])}
        found[key] = LeftOut(
            is_left_out=one.is_left_out,
            names=(old.names - shown) | names,
            directions=(old.directions - directions) | set(one.directions),
            category_ids=(old.category_ids - categories) | set(one.category_ids),
        )
    return {**before, **found}


def _places(text: ProposedText) -> Iterable[BankName]:
    bank = simple_text(text.text.institution or "")
    return ((bank, name) for name in text.names)


def _approved(
    wanted: WantedPayee, proposal: Proposal, kinds: Mapping[str, CategoryKind]
) -> LearnedPayee:
    texts = wanted.texts
    is_new = proposal.payee is None
    if len(set(texts)) < len(texts) or not set(texts) <= {one.text for one in proposal.texts}:
        raise WrongProposalError
    # A payee that no text finds would never be used.
    if (
        (is_new or wanted.choices or wanted.category_ids)
        and not texts
        and not proposal.is_recognized
    ):
        raise WrongProposalError
    only_new = (wanted.ask_each_time, wanted.new_name)
    if is_new != (wanted.kind is not None) or (not is_new and only_new != (None, None)):
        raise WrongProposalError
    asks = proposal.ask_each_time
    if wanted.kind is not None:
        asks = wanted.kind.asks_each_time or _layout_asks(proposal.found)
    if wanted.ask_each_time is not None:
        asks = wanted.ask_each_time
    directions = [direction for direction, _ in wanted.choices]
    possible = {one.direction for one in proposal.choices if one.reason in (None, NoChoice.DECIDE)}
    is_wrong = len(set(directions)) < len(directions) or not set(directions) <= possible
    if is_wrong or (asks and directions):
        raise WrongProposalError
    chosen = wanted.category_ids
    proposed = {one.category_id for one in proposal.categories}
    if len(set(chosen)) < len(chosen) or not set(chosen) <= proposed:
        raise WrongProposalError
    if chosen and _has_no_categories(wanted.kind or proposal.kind, asks=asks):
        raise WrongProposalError
    payee_id = NEW_PAYEE if proposal.payee is None else proposal.payee.id
    choices = []
    for direction, category_id in wanted.choices:
        if category_id not in kinds:
            raise UnknownCategoryError
        found = proposal.found[direction]
        row_type = _type_of(found, kinds[category_id], direction)
        if row_type is None:
            raise CategoryDoesNotSuitError
        choices.append(_choice(payee_id, direction, row_type, category_id, found, kinds))
    if proposal.payee is None and wanted.kind is not None:
        name = wanted.new_name or proposal.name
        new = NewPayee(name, wanted.kind, asks, aliases=texts, category_ids=chosen)
        return LearnedPayee(new, payee_id, 0, choices=tuple(choices))
    revision = proposal.payee.revision if proposal.payee else 0
    return LearnedPayee(None, payee_id, revision, texts, tuple(choices), chosen)


def _choice(
    payee_id: str,
    direction: Direction,
    row_type: TransactionType,
    category_id: str,
    found: Sequence[TypeDecision],
    kinds: Mapping[str, CategoryKind],
) -> NewPayeeDefault:
    # Rows that would have another type are no exception that the user has seen, so later ones
    # like them stay in review.
    alike = [one for one in found if _type_with(one, kinds[category_id], direction) is row_type]
    return NewPayeeDefault(
        payee_id=payee_id,
        direction=direction,
        account_id=None,
        type=row_type,
        category_id=category_id,
        layout_type=layout_type(alike, row_type),
    )


def _type_of(
    found: Sequence[TypeDecision], kind: CategoryKind, direction: Direction
) -> TransactionType | None:
    """Return the type that most of these rows have with a category of this kind."""
    types = Counter(one for row in found if (one := _type_with(row, kind, direction)))
    return max(types, key=lambda one: types[one], default=None)


def _type_with(
    found: TypeDecision, kind: CategoryKind, direction: Direction
) -> TransactionType | None:
    row_type = type_with_category(found.type, kind, direction)
    if row_type is None and found.is_assumed:
        # The user has already said in the budget what the program only assumed. So money that
        # came in with a category for spending is a refund.
        row_type = fitting_type(kind, direction)
    return None if row_type is TransactionType.UNKNOWN else row_type


def _has_no_categories(kind: PayeeKind, *, asks: bool) -> bool:
    """Say whether the user is asked what each payment was for, or it is a person."""
    return asks or kind is PayeeKind.PERSON


def _layout_asks(found: Mapping[Direction, Sequence[TypeDecision]]) -> bool:
    return any(one.asks_each_time for rows in found.values() for one in rows)


def direction_of(entry: HistoryEntry) -> Direction | None:
    """Return where the money of an entry goes. None: there is none."""
    if entry.amount == 0:
        return None
    return Direction.MONEY_OUT if entry.amount < 0 else Direction.MONEY_IN


class _Learning:
    """Puts together what belongs to one payee."""

    def __init__(
        self,
        entries: Iterable[HistoryEntry],
        matches: Iterable[Match],
        open_groups: Collection[RowGroup],
        names: Mapping[NameKey, NameChoice],
        known: KnownSettings,
        became: Mapping[str, str],
        matched_too: Set[BankName],
    ) -> None:
        self._names = names
        self._known = known
        self._institutions = {one.id: one.institution for one in known.accounts}
        self._in_use = PayeesInUse(known.payees, known.accounts)
        self._saved = {simple_text(one.name): one for one in known.payees}
        self._taken_names = frozenset(self._saved)
        # The payee that a name became counts, whatever its name is now. It may be deleted.
        by_id = {one.id: one for one in known.payees}
        self._saved |= {name: by_id[key] for name, key in became.items() if key in by_id}
        self._categories = {one.id: one for one in known.categories}
        self._texts_switched_off = {
            (one.institution, one.match, one.text)
            for payee in known.payees
            if not payee.is_active
            for one in payee.aliases
        }
        # By payee, as names are compared. Transfers and split entries teach nothing.
        self._entries: dict[str, list[HistoryEntry]] = {}
        # In their first spelling.
        self._spelling: dict[str, str] = {}
        for entry in entries:
            if entry.kind is EntryKind.ORDINARY and entry.payee is not None:
                key = simple_text(entry.payee)
                self._entries.setdefault(key, []).append(entry)
                self._spelling.setdefault(key, " ".join(entry.payee.split()))
        self._open = open_groups
        self._matched_too = matched_too
        self._cash_rows = 0
        self._matches: dict[BankName, list[Match]] = {}
        for one in sorted(matches, key=lambda one: one.row.transaction.date):
            if one.entry.kind is not EntryKind.ORDINARY or one.entry.payee is None:
                continue
            group = RowGroup.of(one.row.account_id, one.row.transaction)
            reason = self._in_use.of(group).reason
            if group.is_cash and reason is not PayeeReason.TEXT:
                self._cash_rows += 1
                continue
            self._matches.setdefault(self._bank_name(group), []).append(one)

    def proposals(self) -> Proposals:
        """Return everything that is new."""
        not_used: list[NameNotUsed] = []
        # By payee: its names, and whether its texts find them already.
        names_of: dict[str, dict[BankName, bool]] = {}
        for place, rows in self._matches.items():
            payees = tuple(dict.fromkeys(simple_text(one.entry.payee or "") for one in rows))
            reason, is_found = self._check_name(place, rows, payees)
            if reason is not None:
                spelled = tuple(self._spelling[one] for one in payees)
                institution = self._institutions[rows[0].row.account_id]
                not_used.append(NameNotUsed(place[1], institution, len(rows), reason, spelled))
                continue
            names_of.setdefault(payees[0], {})[place] = is_found
        found = [self._proposal(payee, names) for payee, names in names_of.items()]
        useful = [
            one
            for one in found
            if one.texts
            or one.categories
            or any(some.reason in (None, NoChoice.DECIDE) for some in one.choices)
        ]
        return Proposals(
            tuple(sorted(useful, key=lambda one: (-one.rows, simple_text(one.name)))),
            tuple(sorted(not_used, key=lambda one: (-one.rows, one.name, one.institution))),
            self._cash_rows,
            cash_payee_missing=self._cash_rows > 0
            and not any(one.is_active and one.kind is PayeeKind.CASH for one in self._known.payees),
            taken_names=self._taken_names | self._entries.keys(),
        )

    def _bank_name(self, group: RowGroup) -> BankName:
        return bank_name(self._institutions[group.account_id], group.cleaned_text)

    def _check_name(
        self, place: BankName, rows: Sequence[Match], payees: Sequence[str]
    ) -> tuple[NoText | None, bool]:
        """Return why the name is not used, and whether its payee is found already."""
        if len(payees) > 1:
            return NoText.SEVERAL_PAYEES, False
        name = self._spelling[payees[0]]
        if not payees[0] or len(name) > LONGEST_NAME or not name.isprintable():
            return NoText.WRONG_NAME, False
        saved = self._saved.get(payees[0])
        first = rows[0].row
        now = self._in_use.of(RowGroup.of(first.account_id, first.transaction))
        if now.candidates:
            is_found = saved is not None and now.payee_id == saved.id
            return (None if is_found else NoText.OTHER_PAYEE), is_found
        bank, text = place
        if not text:
            return NoText.EMPTY, False
        is_off = (bank or None, TextMatch.EXACT, text) in self._texts_switched_off
        if is_off or (saved is not None and not saved.is_active):
            return NoText.SWITCHED_OFF, False
        return None, False

    def _proposal(self, payee: str, names: Mapping[BankName, bool]) -> Proposal:
        rows = [one for place in names for one in self._matches[place]]
        rows.sort(key=lambda one: one.row.transaction.date)
        found: dict[Direction, tuple[TypeDecision, ...]] = {
            direction: tuple(
                one.row.transaction.type_decision
                for one in rows
                if one.row.transaction.type_decision.direction is direction
            )
            for direction in Direction
        }
        saved = self._saved.get(payee)
        if saved is None:
            says = next(
                (k for some in found.values() for one in some if (k := one.suggested_kind)), None
            )
            kind = PayeeKind.MERCHANT if says is None else PayeeKind(says.value)
            asks = kind.asks_each_time or _layout_asks(found)
        else:
            kind, asks = saved.kind, saved.ask_each_time
        choices = tuple(self._choices(payee, saved, found, asks=asks))
        return Proposal(
            budget_name=self._spelling[payee],
            name=self._spelling[payee] if saved is None else saved.name,
            payee=saved,
            kind=kind,
            ask_each_time=asks,
            rows=len(rows),
            # The names of people often start alike, and one text must not mean several of them.
            texts=tuple(self._texts(names, can_share=not asks)),
            choices=choices,
            categories=()
            if _has_no_categories(kind, asks=asks)
            else self._possible_categories(payee, saved, choices),
            is_recognized=any(names.values()),
            found=found,
        )

    def _texts(self, names: Mapping[BankName, bool], *, can_share: bool) -> Iterable[ProposedText]:
        by_bank: dict[str, list[str]] = {}
        for (bank, name), is_found in names.items():
            if not is_found:
                by_bank.setdefault(bank, []).append(name)
        for bank, new in sorted(by_bank.items()):
            place = self._institutions[self._matches[bank, new[0]][0].row.account_id].strip()
            institution = place or None
            rows = {name: len(self._matches[bank, name]) for name in new}
            # Without a bank name, a start would be for all banks, which write names differently.
            start = shared_start(new) if can_share and bank and len(new) > 1 else None
            also_fits = None if start is None else self._also_fits(start, bank, names)
            if start is not None and also_fits is not None:
                text = NewAlias(TextMatch.PREFIX, start, institution)
                yield ProposedText(text, tuple(sorted(new)), sum(rows.values()), also_fits)
                continue
            for name in sorted(new):
                yield ProposedText(
                    NewAlias(TextMatch.EXACT, name, institution), (name,), rows[name]
                )

    def _also_fits(
        self, start: str, bank: str, own: Mapping[BankName, bool]
    ) -> tuple[str, ...] | None:
        """Return the other names that start like this. None: one of them has another payee."""
        if (bank, TextMatch.PREFIX, start) in self._texts_switched_off:
            return None
        text = IdentifyingText(NEW_PAYEE, TextMatch.PREFIX, start, bank)
        others = set()
        for group in self._open:
            place = self._bank_name(group)
            if place in own or not text.fits(group.cleaned_text, place[0]):
                continue
            if (
                place in self._matches
                or place in self._matched_too
                or self._in_use.of(group).candidates
            ):
                return None
            others.add(group.cleaned_text)
        return tuple(sorted(others))

    def _choices(
        self,
        payee: str,
        saved: Payee | None,
        found: Mapping[Direction, Sequence[TypeDecision]],
        *,
        asks: bool,
    ) -> Iterable[ProposedChoice]:
        existing = self._chosen_directions(saved)
        for direction in Direction:
            entries = [one for one in self._entries[payee] if direction_of(one) is direction]
            if not entries:
                continue
            if asks:
                reason = NoChoice.ASKS_EACH_TIME
            elif direction in existing:
                reason = NoChoice.EXISTS
            elif not found[direction]:
                reason = NoChoice.NO_BANK_ROW
            else:
                yield self._choice(direction, entries, found[direction])
                continue
            yield ProposedChoice(direction, len(entries), reason=reason)

    def _chosen_directions(self, saved: Payee | None) -> set[Direction]:
        """Return for which directions the user chose "always" for all accounts."""
        return {
            one.direction
            for one in self._known.defaults
            if saved is not None and one.payee_id == saved.id and one.account_id is None
        }

    def _possible_categories(
        self, payee: str, saved: Payee | None, choices: Iterable[ProposedChoice]
    ) -> tuple[CategoryOfPayee, ...]:
        """Return the categories of each direction that has several, or one but too few entries."""
        too_few = {one.direction for one in choices if one.reason is NoChoice.TOO_FEW}
        counted: Counter[str] = Counter()
        existing = self._chosen_directions(saved)
        for direction in Direction:
            used = Counter(
                name.category_id
                for entry in self._entries[payee]
                if direction_of(entry) is direction
                and entry.category is not None
                and (name := self._names.get(name_key(entry.category)))
                and name.category_id is not None
            )
            if direction in too_few or (len(used) > 1 and direction not in existing):
                counted.update(used)
        already = () if saved is None else saved.category_ids
        possible = [
            CategoryOfPayee(one.id, counted[one.id])
            for one in self._known.categories
            if counted[one.id] and one.is_active and one.id not in already
        ]
        return tuple(sorted(possible, key=lambda one: -one.entries))

    def _choice(
        self, direction: Direction, entries: Sequence[HistoryEntry], found: Sequence[TypeDecision]
    ) -> ProposedChoice:
        used: Counter[str] = Counter()
        is_vague = False
        suitable = tuple(kind for kind in CategoryKind if _type_of(found, kind, direction))

        def no(reason: NoChoice) -> ProposedChoice:
            return ProposedChoice(direction, len(entries), reason=reason)

        for entry in entries:
            if entry.category is None:
                continue
            name = self._names.get(name_key(entry.category))
            if name is None:
                return no(NoChoice.NAME_NOT_DECIDED)
            is_vague = is_vague or name.action is NameAction.PER_PAYEE
            if name.category_id is not None:
                used[name.category_id] += 1
        if len(used) > 1:
            return no(NoChoice.SEVERAL_CATEGORIES)
        if is_vague:
            return ProposedChoice(
                direction, len(entries), reason=NoChoice.DECIDE, suitable_kinds=suitable
            )
        if not used:
            return no(NoChoice.NO_CATEGORY)
        ((category_id, count),) = used.items()
        if count < ENOUGH_ENTRIES:
            return no(NoChoice.TOO_FEW)
        category = self._categories.get(category_id)
        if category is None or not category.is_active:
            return no(NoChoice.ARCHIVED)
        row_type = _type_of(found, category.kind, direction)
        if row_type is None:
            return no(NoChoice.DOES_NOT_SUIT)
        return ProposedChoice(
            direction, len(entries), row_type, category_id, suitable_kinds=suitable
        )
