"""The open rows as the user reviews them: with state, payee, category and reasons."""

from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum
from functools import cached_property
from itertools import islice

from transaction_classification.application.bank_categories import (
    BankCategoriesInUse,
    BankCategoryMapping,
)
from transaction_classification.application.categories import Category
from transaction_classification.application.payee_defaults import (
    PayeeDefault,
    PayeeDefaultsInUse,
)
from transaction_classification.application.payees import Payee, PayeeKind
from transaction_classification.application.row_payees import PayeesInUse, RowGroup
from transaction_classification.application.rules import RowRules, RulesInUse, SavedRule
from transaction_classification.application.settings import Account
from transaction_classification.application.suggestions import PayeeSuggestion, PayeeSuggestions
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.choices import ChoiceEffect, effect_of_choice
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.payees import PayeeReason, RowPayee
from transaction_classification.core.review import (
    CategoryReason,
    PossibleCategory,
    Purchase,
    RowCategory,
    RowState,
    purchase_paid_back,
    suggest_category,
    suits,
    type_with_category,
)
from transaction_classification.core.rules import RuleEffect
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.transfers import ProposalReason, TransferState
from transaction_classification.core.types import Direction, SuggestedKind, TransactionType


class ReturnReason(StrEnum):
    """Why undoing did not bring back a decision. A code never changes its meaning."""

    PAYEE_DELETED = "payee_deleted"
    CATEGORY_DELETED = "category_deleted"


@dataclass(frozen=True)
class TransferChoice:
    """What the user said about the other side of a row. It lasts as long as the decision."""

    # PAIRED, WRITTEN, ORDINARY, or WAITING for a named account. None: only what is below.
    state: TransferState | None = None
    # The other side of a pair.
    other_row_id: str | None = None
    # The account that the user named.
    other_account_id: str | None = None
    # Rows that are not the other side.
    not_with: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RowTransfer:
    """What is known about the other side of a row, from the user or the program."""

    state: TransferState
    # The rows that are or could be the other side, the nearest day first.
    other_row_ids: tuple[str, ...] = ()
    has_more: bool = False
    reason: ProposalReason | None = None
    may_be_exported: bool = False
    # The account that the user named.
    other_account_id: str | None = None
    # The row cannot be confirmed before the user has said what the other side is.
    must_be_settled: bool = False


@dataclass(frozen=True)
class Decision:
    """What the user decided about a row. It lasts only as long as the row is open."""

    state: RowState
    # Only for a confirmed row, which has all of them. The payee has an ID or only a name. A
    # transfer between own accounts can be without a payee and a category.
    type: TransactionType | None = None
    payee_id: str | None = None
    payee_name: str | None = field(default=None, repr=False)
    category_id: str | None = None
    # Whether the user chose the type. Otherwise it follows from another category again.
    type_is_chosen: bool = False
    # Only for a row that went back to review.
    returned_because: ReturnReason | None = None
    transfer: TransferChoice | None = None


# The category for gifts to others in the starter list. The key stays, also with another name.
GIFTS = "gifts.gifts"

# How many earlier purchases a refund offers (owner, 2026-12-24).
MOST_PURCHASES = 3


@dataclass(frozen=True)
class OpenRow:
    """A transaction of the open files. The number is only for this session and says nothing."""

    id: str
    # The first open file that contains it.
    file_id: str
    account_id: str
    transaction: BankTransaction
    decision: Decision | None


@dataclass(frozen=True)
class RowChoice:
    """What the user chose with "always" for the payee of a row, and what that does to it."""

    default: PayeeDefault
    effect: ChoiceEffect


@dataclass(frozen=True)
class ReviewRow(OpenRow):
    """An open row with what the program found out about it."""

    state: RowState
    payee: RowPayee = field(repr=False)
    category: RowCategory
    # Never confirmed together with others unless the user selected it.
    asks_each_time: bool
    # Never exported, even if the user confirmed it before the date was set.
    is_before_changeover: bool
    # None too if a rule comes before it.
    choice: RowChoice | None
    rule: RowRules | None = None
    # The category if the row turns out to be a refund. Only for money in of an unknown type.
    as_refund: RowCategory | None = None
    # Only for a refund, or what could be one, without a purchase of the same amount.
    earlier_purchases: tuple[ReviewRow, ...] = field(default=(), repr=False)
    # Only if that would be useful but is empty: how many earlier purchases still need a review.
    purchases_in_review: int | None = None
    transfer: RowTransfer | None = None
    # Whether the user can say something about the other side.
    can_be_transfer: bool = False

    @property
    def _filled_in(self) -> TransactionType | None:
        """Return the type of the choice for the payee, if it counts."""
        if self.choice is None or self.choice.effect is ChoiceEffect.ARCHIVED:
            return None
        if self.choice.effect is ChoiceEffect.OTHER_PURCHASE:
            return TransactionType.REFUND
        return self.choice.default.type

    @property
    def _confirmed(self) -> Decision | None:
        return self.decision if self.state is RowState.CONFIRMED else None

    @property
    def type(self) -> TransactionType:
        """Return the type that the user confirmed or chose for the payee, or what was found."""
        found = self.transaction.type_decision.type
        return (self._confirmed and self._confirmed.type) or self._filled_in or found

    @property
    def type_is_chosen(self) -> bool:
        """Say whether the user chose the type of a confirmed row."""
        return self._confirmed is not None and self._confirmed.type_is_chosen

    def type_with(self, kind: CategoryKind) -> TransactionType | None:
        """Return the type of the row with a category of this kind. None: it does not suit.

        A type that the user chose for the row stays. One that was chosen for the payee stays as
        long as the category suits it. Otherwise it follows from what the program found, so
        that another category can give another type again.
        """
        found = self.transaction.type_decision
        if self.type_is_chosen:
            return self.type if suits(self.type, kind, found.direction) else None
        if self._filled_in and suits(self._filled_in, kind, found.direction):
            return self._filled_in
        return type_with_category(found.type, kind, found.direction)

    @property
    def payee_id(self) -> str | None:
        """Return the confirmed payee, otherwise what the program found."""
        return self._confirmed.payee_id if self._confirmed else self.payee.payee_id

    @property
    def payee_name(self) -> str | None:
        """Return the name of a payee that is only for this row."""
        return self._confirmed.payee_name if self._confirmed else None

    @property
    def category_id(self) -> str | None:
        """Return the confirmed category, otherwise the suggested one."""
        return self._confirmed.category_id if self._confirmed else self.category.category_id

    @property
    def has_payee(self) -> bool:
        """Say whether the payee is known, perhaps only by its name."""
        return self.payee_id is not None or self.payee_name is not None

    @property
    def is_unknown_store(self) -> bool:
        """Say whether a store can be suggested as the payee.

        Not for people, payees that are asked about each time, cash and possible transfers.
        """
        found = self.transaction.type_decision
        return (
            self.state in (RowState.NEEDS_REVIEW, RowState.MARKED_UNKNOWN)
            and self.payee.reason is PayeeReason.NO_MATCH
            and found.type is not TransactionType.TRANSFER_CANDIDATE
            and not found.asks_each_time
            and found.suggested_kind is not SuggestedKind.PERSON
        )


@dataclass(frozen=True)
class RowFilter:
    """Which rows to show. None: this does not matter."""

    row_ids: frozenset[str] | None = None
    state: RowState | None = None
    account_id: str | None = None
    # Both days are included.
    first_date: date | None = None
    last_date: date | None = None
    type: TransactionType | None = None
    # Whether the row has a payee, or a suggested category.
    has_payee: bool | None = None
    has_category: bool | None = None
    payee_id: str | None = None
    category_id: str | None = None
    is_before_changeover: bool | None = None
    transfer: TransferState | None = None
    # As the bank writes it. Capitals and extra spaces do not matter.
    bank_category: str | None = field(default=None, repr=False)
    # Part of a text from the bank or of the name of the payee.
    text: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Review:
    """All open rows at one moment, by date."""

    revision: int
    rows: tuple[ReviewRow, ...]
    payees: PayeesInUse = field(repr=False)
    categories: Mapping[str, Category] = field(repr=False)
    # None: nobody asks for them, as in a replay.
    suggestions: PayeeSuggestions | None = field(default=None, repr=False)

    def suggestions_for(self, row: ReviewRow) -> tuple[PayeeSuggestion, ...]:
        """Return the stores that the row may be about. The user chooses."""
        if self.suggestions is None or not row.is_unknown_store:
            return ()
        return self.suggestions.of(row.transaction.cleaned_text)

    @cached_property
    def _by_id(self) -> dict[str, ReviewRow]:
        return {one.id: one for one in self.rows}

    def row(self, row_id: str) -> ReviewRow:
        """Return one of the rows by its ID."""
        return self._by_id[row_id]

    def states(self) -> Counter[RowState]:
        """Count the rows by state."""
        return Counter(one.state for one in self.rows)

    def transfers(self) -> Counter[TransferState]:
        """Count the rows by what is known about their other side. A pair is two rows."""
        return Counter(one.transfer.state for one in self.rows if one.transfer)

    def confirmed_before_changeover(self) -> int:
        """Count the confirmed rows that are not exported because of their date."""
        return sum(
            one.is_before_changeover and one.state is RowState.CONFIRMED for one in self.rows
        )

    def can_be_confirmed(self, row: ReviewRow) -> bool:
        """Say whether the row waits for the user and everything about it is known."""
        if row.state not in (RowState.NEEDS_REVIEW, RowState.MARKED_UNKNOWN):
            return False
        if row.transfer is not None and row.transfer.must_be_settled:
            return False
        if row.transfer is not None and row.transfer.state is TransferState.PAIRED:
            return True  # the other account takes the place of the payee
        category = self.categories.get(row.category_id or "")
        return (
            row.has_payee
            and category is not None
            and suits(row.type, category.kind, row.transaction.type_decision.direction)
        )

    def find(self, wanted: RowFilter) -> list[ReviewRow]:
        """Return the rows that the filter describes, in the same order."""
        text = simple_text(wanted.text or "")
        bank_category = simple_text(wanted.bank_category or "")
        return [
            one
            for one in self.rows
            if (wanted.row_ids is None or one.id in wanted.row_ids)
            and wanted.state in (None, one.state)
            and wanted.account_id in (None, one.account_id)
            and (wanted.first_date is None or wanted.first_date <= one.transaction.date)
            and (wanted.last_date is None or one.transaction.date <= wanted.last_date)
            and wanted.type in (None, one.type)
            and wanted.has_payee in (None, one.has_payee)
            and wanted.has_category in (None, one.category_id is not None)
            and wanted.payee_id in (None, one.payee_id)
            and wanted.category_id in (None, one.category_id)
            and wanted.is_before_changeover in (None, one.is_before_changeover)
            and wanted.transfer in (None, one.transfer and one.transfer.state)
            and bank_category in ("", simple_text(one.transaction.bank_category or ""))
            and (not text or self._contains(one, text))
        ]

    def other_side(self, row: ReviewRow) -> ReviewRow | None:
        """Return the other side of a pair."""
        if row.transfer is None or row.transfer.state is not TransferState.PAIRED:
            return None
        return self._by_id[row.transfer.other_row_ids[0]]

    def pairs_as_one(self, found: Sequence[ReviewRow]) -> list[ReviewRow]:
        """Return each pair once: the side that the money leaves, or the only one that was found."""
        ids = {one.id for one in found}
        return [
            one
            for one in found
            if one.transaction.amount < 0
            or (other := self.other_side(one)) is None
            or other.id not in ids
        ]

    def place_of(self, row_id: str, found: Sequence[ReviewRow]) -> int | None:
        """Return where the row is among those found, or where the next one after it is.

        A decided row can leave the list, and the user continues behind it. None: it is not open.
        """
        order = {one.id: number for number, one in enumerate(self.rows)}
        if row_id not in order:
            return None
        return bisect_left(found, order[row_id], key=lambda one: order[one.id])

    def _contains(self, row: ReviewRow, text: str) -> bool:
        transaction = row.transaction
        texts = (
            transaction.original_text,
            transaction.cleaned_text,
            transaction.bank_payee,
            self.payees.names.get(row.payee_id or ""),
            row.payee_name,
        )
        return any(text in simple_text(one) for one in texts if one)


def review(
    revision: int,
    rows: Iterable[OpenRow],
    payees: Sequence[Payee],
    accounts: Sequence[Account],
    categories: Sequence[Category],
    bank_categories: Sequence[BankCategoryMapping] = (),
    defaults: Sequence[PayeeDefault] = (),
    rules: Sequence[SavedRule] = (),
    payees_of_rules: Mapping[str, Payee] | None = None,
    chosen_payees: Mapping[str, str | None] | None = None,
) -> Review:
    """Find out everything about the rows. The same rows and settings give the same result.

    payees_of_rules are the payees that the rules know, by the ID that they have in payees. Without
    it, these are the same.

    chosen_payees are payees that the user tries for some rows, by the ID of the row. They take the
    place of what the texts find. None is a payee that is not saved.
    """
    chosen_payees = chosen_payees or {}
    in_use = PayeesInUse(payees, accounts)
    category_of = {one.id: one for one in categories}
    # An unknown one was deleted a moment ago.
    usable = {one.id: PossibleCategory(one.id, one.kind, one.is_active) for one in categories}
    possible = {
        payee.id: tuple(usable[one] for one in payee.category_ids if one in usable)
        for payee in payees
    }
    of_bank = BankCategoriesInUse(bank_categories, accounts)
    chosen = PayeeDefaultsInUse(defaults)
    if payees_of_rules is None:
        payees_of_rules = {one.id: one for one in payees}
    ruled = RulesInUse(rules, usable, payees_of_rules)
    asks = {one.id for one in payees if one.ask_each_time}
    people = {one.id for one in payees if one.kind is PayeeKind.PERSON and one.ask_each_time}
    gifts = {one.id for one in categories if one.template_key == GIFTS}

    def suggest(row_type: TransactionType, row: OpenRow, payee_id: str | None) -> RowCategory:
        """Return the category for a row of this type, from the payee or the bank."""
        options = None if payee_id is None else possible[payee_id]
        from_bank = usable.get(of_bank.of(row.account_id, row.transaction) or "")
        direction = row.transaction.type_decision.direction
        if payee_id in people and direction is Direction.MONEY_IN:
            # What the person repays was no gift. The user can still choose that category.
            options = tuple(
                replace(one, is_active=False) if one.id in gifts else one for one in options or ()
            )
            from_bank = None if from_bank and from_bank.id in gifts else from_bank
        return suggest_category(row_type, options, from_bank)

    changeover = {one.id: one.changeover_date for one in accounts}
    # Many rows have the same payee, so each question is answered once.
    payee_of: dict[RowGroup, RowPayee] = {}
    found = []
    for row in rows:
        transaction = row.transaction
        group = RowGroup.of(row.account_id, transaction)
        if group not in payee_of:
            payee_of[group] = in_use.of(group)
        payee = payee_of[group]
        if row.id in chosen_payees:
            tried = chosen_payees[row.id]
            payee = (
                RowPayee(PayeeReason.NO_MATCH)
                if tried is None
                else RowPayee(PayeeReason.TEXT, (tried,))
            )
        start = changeover[row.account_id]
        is_before = start is not None and transaction.date < start
        found_type = transaction.type_decision
        choice = None
        default = chosen.of(payee.payee_id, found_type.direction, row.account_id)
        if default is not None and default.category_id in usable:
            effect = effect_of_choice(
                found_type,
                default.type,
                default.layout_type,
                is_archived=not usable[default.category_id].is_active,
                asks_each_time=payee.payee_id in asks,
            )
            choice = RowChoice(default, effect)
        rule = None
        if not _is_something_else(found_type.type, choice):
            rule = ruled.of(
                row.account_id,
                transaction,
                payee.payee_id,
                asks_each_time=payee.payee_id in asks,
            )
        if rule is not None:
            choice = None
            category = rule.category
        elif choice is not None and choice.effect is not ChoiceEffect.ARCHIVED:
            category = RowCategory(CategoryReason.PAYEE_DEFAULT, (choice.default.category_id,))
        else:
            category = suggest(found_type.type, row, payee.payee_id)
        is_ready = (choice is not None and choice.effect is ChoiceEffect.READY) or (
            rule is not None and rule.effect is RuleEffect.READY
        )
        found.append(
            ReviewRow(
                row.id,
                row.file_id,
                row.account_id,
                transaction,
                row.decision,
                state=_state(row, is_before_changeover=is_before, is_ready=is_ready),
                payee=payee,
                category=category,
                asks_each_time=payee.payee_id in asks,
                is_before_changeover=is_before,
                choice=choice,
                rule=rule,
            )
        )
    found = _with_refunds(found, usable, chosen, people, suggest)
    # Rows of one day stay in the order of the files.
    found.sort(key=lambda one: one.transaction.date)
    return Review(revision, tuple(found), in_use, category_of)


def _is_something_else(found: TransactionType, choice: RowChoice | None) -> bool:
    """Say whether the user chose for the payee that the row is a transfer or a refund.

    The layout can take both for spending or income. A rule knows only what the layout found, and
    must not make spending of a transfer or income of a refund, so it does not apply.
    """
    if choice is None or choice.effect is ChoiceEffect.ARCHIVED:
        return False
    chosen = choice.default.type
    is_special = chosen in (TransactionType.TRANSFER_CANDIDATE, TransactionType.REFUND)
    return is_special and chosen is not found


def _with_refunds(
    rows: Sequence[ReviewRow],
    categories: Mapping[str, PossibleCategory],
    chosen: PayeeDefaultsInUse,
    people: Collection[str],
    suggest: Callable[[TransactionType, OpenRow, str | None], RowCategory],
) -> list[ReviewRow]:
    """Add what refunds pay back, or purchases to choose from.

    It never makes a row ready, and can keep one from being ready.

    For this, all other rows must be known. Only purchases that the user decided, or ordered with
    an "always" choice or an automatic rule, count. What went to people who are asked about each
    time says nothing: they repay something from a store, not what the user sent them, such as a
    gift.
    """

    def can_be_refunded(row_type: TransactionType, category_id: str | None) -> bool:
        category = categories.get(category_id or "")
        return (
            row_type in (TransactionType.EXPENSE, TransactionType.FEE)
            and category is not None
            and category.is_active
            and category.kind is CategoryKind.EXPENSE
        )

    purchases: dict[tuple[str, str, Decimal], list[Purchase]] = {}
    of_payee: dict[str, list[ReviewRow]] = {}
    in_review: dict[str, list[date]] = {}
    for row in rows:
        bought = row.transaction
        if row.payee_id in people:
            continue
        if (
            row.state in (RowState.CONFIRMED, RowState.READY)
            and bought.type_decision.direction is Direction.MONEY_OUT
            and row.payee_id
            and row.category_id
            and can_be_refunded(row.type, row.category_id)
        ):
            place = (row.payee_id, row.account_id, -bought.amount)
            purchases.setdefault(place, []).append(Purchase(row.category_id, bought.date))
            of_payee.setdefault(row.payee_id, []).append(row)
        elif (
            row.state is RowState.NEEDS_REVIEW
            and bought.type_decision.direction is Direction.MONEY_OUT
            and row.payee_id
            and row.type in (TransactionType.EXPENSE, TransactionType.FEE)
        ):
            in_review.setdefault(row.payee_id, []).append(bought.date)
    for bought_there in of_payee.values():
        bought_there.sort(key=lambda one: one.transaction.date, reverse=True)

    def with_earlier(row: ReviewRow) -> ReviewRow:
        """Add purchases of another amount. They can be from another account, such as a card."""
        transaction, payee_id = row.transaction, row.payee_id
        if (
            payee_id is None
            or payee_id in people
            or transaction.type_decision.direction is not Direction.MONEY_IN
            or row.type not in (TransactionType.REFUND, TransactionType.UNKNOWN)
        ):
            return row
        same_amount = purchases.get((payee_id, row.account_id, transaction.amount), ())
        if purchase_paid_back(transaction.date, same_amount):
            return row
        earlier = (
            one for one in of_payee.get(payee_id, ()) if one.transaction.date <= transaction.date
        )
        if found := tuple(islice(earlier, MOST_PURCHASES)):
            return replace(row, earlier_purchases=found)
        waiting = sum(day <= transaction.date for day in in_review.get(payee_id, ()))
        return replace(row, purchases_in_review=waiting)

    def with_refund(row: ReviewRow) -> ReviewRow:
        transaction, payee_id = row.transaction, row.payee.payee_id
        found = transaction.type_decision
        if payee_id is None or found.direction is not Direction.MONEY_IN:
            return row
        place = (payee_id, row.account_id, transaction.amount)
        paid_back = purchase_paid_back(transaction.date, purchases.get(place, ()))
        if row.rule is not None:
            is_refund = found.type is TransactionType.REFUND
            # Without a category of its own, the rule never agrees with the purchase.
            given = row.category.category_id
            if not is_refund or not paid_back or (given and given == paid_back.category_id):
                return row
            # The purchase is stronger than the rule, but the user decides.
            return replace(
                row,
                category=paid_back,
                rule=replace(row.rule, effect=RuleEffect.OTHER_PURCHASE),
                state=RowState.NEEDS_REVIEW if row.state is RowState.READY else row.state,
            )
        if row.choice is not None and row.choice.effect is not ChoiceEffect.ARCHIVED:
            choice = row.choice.default
            is_refund = TransactionType.REFUND in (found.type, choice.type)
            if not is_refund or not paid_back or paid_back.category_id == choice.category_id:
                return row
            # The purchase is stronger than the choice, but the user decides.
            return replace(
                row,
                category=paid_back,
                choice=replace(row.choice, effect=ChoiceEffect.OTHER_PURCHASE),
                state=RowState.NEEDS_REVIEW if row.state is RowState.READY else row.state,
            )
        if found.type is TransactionType.REFUND:
            original = paid_back or of_choice(row, payee_id)
            return replace(row, category=original) if original else row
        if found.type is not TransactionType.UNKNOWN:
            return row
        # The type stays unknown until the user agrees.
        original = (
            paid_back or of_choice(row, payee_id) or suggest(TransactionType.REFUND, row, payee_id)
        )
        return replace(row, as_refund=original) if original.category_id else row

    def of_choice(row: ReviewRow, payee_id: str) -> RowCategory | None:
        """Return the category that the user chose for purchases from the payee."""
        if payee_id in people:
            return None
        choice = chosen.of(payee_id, Direction.MONEY_OUT, row.account_id)
        if choice is None or not can_be_refunded(choice.type, choice.category_id):
            return None
        return RowCategory(
            CategoryReason.PURCHASE_CHOICE, (choice.category_id,), day=choice.created_on
        )

    return [with_earlier(with_refund(row)) for row in rows]


def _state(row: OpenRow, *, is_before_changeover: bool, is_ready: bool) -> RowState:
    """Return what the user decided. Another changeover date, choice or rule changes nothing."""
    if row.decision and row.decision.state is not RowState.NEEDS_REVIEW:
        return row.decision.state
    if is_before_changeover:
        return RowState.BEFORE_CHANGEOVER
    # Undoing could not bring back what the user had decided, so the user has to see the row.
    is_returned = row.decision is not None and row.decision.returned_because is not None
    return RowState.READY if is_ready and not is_returned else RowState.NEEDS_REVIEW
