"""What the user decides about open rows, and how to take it back."""

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

from transaction_classification.application.categories import (
    ArchivedCategoryError,
    UnknownCategoryError,
)
from transaction_classification.application.payee_defaults import SavedChoice
from transaction_classification.application.payees import PayeeNameTakenError, PayeeNotFoundError
from transaction_classification.application.review import (
    Decision,
    ReturnReason,
    Review,
    ReviewRow,
)
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.review import RowState, suits
from transaction_classification.core.same_rows import RowKey
from transaction_classification.core.transfers import TransferState
from transaction_classification.core.types import TransactionType

UNDO_STEPS = 100

# Where a row is: its account and content. So a decision stays if another open file has the row.
type Place = tuple[str, RowKey]


class RowNotFoundError(Exception):
    """This row is not open, or not any more."""


class RowNotCompleteError(Exception):
    """A row can be confirmed only with a payee, a known type and a category."""


class RowCannotBeDecidedError(Exception):
    """This is not possible in the state of the row, for example before the changeover date."""


class CategoryDoesNotSuitError(Exception):
    """A row of this type cannot have a category of this kind."""


class NothingToUndoError(Exception):
    """No decision of this session is left to take back."""


class ConfirmedRowsUseItError(Exception):
    """A confirmed row has this payee or category, so it cannot be deleted."""


class Action(StrEnum):
    """What the user does with rows. A code never changes its meaning."""

    CONFIRM = "confirm"
    CORRECT = "correct"
    MARK_UNKNOWN = "unknown"
    LEAVE_OUT = "leave_out"
    PUT_BACK = "put_back"


@dataclass(frozen=True)
class Correction:
    """What the user chose for rows. None: it stays as it is shown."""

    # A saved payee, or a name that is only for these rows and never saved.
    payee_id: str | None = None
    payee_name: str | None = field(default=None, repr=False)
    type: TransactionType | None = None
    category_id: str | None = None


def decide(review: Review, row: ReviewRow, action: Action, correction: Correction) -> Decision:
    """Return the decision about one row. Changes nothing.

    Raise RowCannotBeDecidedError, RowNotCompleteError, CategoryDoesNotSuitError,
    PayeeNotFoundError, PayeeNameTakenError, UnknownCategoryError or ArchivedCategoryError.
    """
    check_action(row, action)
    match action:
        case Action.PUT_BACK:
            return Decision(RowState.NEEDS_REVIEW)
        case Action.LEAVE_OUT:
            return Decision(RowState.LEFT_OUT)
        case Action.MARK_UNKNOWN:
            return Decision(RowState.MARKED_UNKNOWN)
        case Action.CONFIRM | Action.CORRECT:
            return confirmed(review, row, correction)


def check_action(row: ReviewRow, action: Action) -> None:
    """Raise RowCannotBeDecidedError if this is not possible in the state of the row."""
    is_left_out = row.state is RowState.LEFT_OUT
    if row.state is RowState.BEFORE_CHANGEOVER or is_left_out is not (action is Action.PUT_BACK):
        raise RowCannotBeDecidedError


def confirmed(
    review: Review, row: ReviewRow, correction: Correction, *, needs_payee: bool = True
) -> Decision:
    """Return the row as confirmed with the correction. Raise the same errors as decide()."""
    payee_id, payee_name = _payee(review, row, correction)
    category_id = correction.category_id or row.category_id
    if category_id is None or (needs_payee and (payee_id or payee_name) is None):
        raise RowNotCompleteError
    category = review.categories.get(category_id)
    if category is None:
        raise UnknownCategoryError
    # A row that has it already can keep it.
    if not category.is_active and category_id != row.category_id:
        raise ArchivedCategoryError
    row_type = correction.type or row.type_with(category.kind)
    if row_type is TransactionType.UNKNOWN:
        raise RowNotCompleteError
    direction = row.transaction.type_decision.direction
    if row_type is None or not suits(row_type, category.kind, direction):
        raise CategoryDoesNotSuitError
    return Decision(
        RowState.CONFIRMED,
        row_type,
        payee_id,
        payee_name,
        category_id,
        type_is_chosen=correction.type is not None or row.type_is_chosen,
    )


def _payee(review: Review, row: ReviewRow, correction: Correction) -> tuple[str | None, str | None]:
    """Return the ID of a saved payee, or a name that is only for this row."""
    names = review.payees.names
    if correction.payee_id is not None:
        if correction.payee_id not in names:
            raise PayeeNotFoundError
        return correction.payee_id, None
    if correction.payee_name is not None:
        # Otherwise the same payee would be there twice, once without its settings.
        simple = simple_text(correction.payee_name)
        if any(simple_text(one) == simple for one in names.values()):
            raise PayeeNameTakenError
        return None, correction.payee_name
    return row.payee_id, row.payee_name


@dataclass(frozen=True)
class Step:
    """What the user did at once."""

    # What the rows had before.
    before: Mapping[Place, Decision | None]
    # The "always" choice that was saved with it, if there was one.
    choice: SavedChoice | None = None


class Decisions:
    """The decisions of the open session, and what they replaced. Only in memory."""

    def __init__(self) -> None:
        """Start without decisions."""
        self._now: dict[Place, Decision] = {}
        # The latest one is the last one.
        self._steps: deque[Step] = deque(maxlen=UNDO_STEPS)
        # Saved with the step that was just taken back. The user can take it back too.
        self.undone_choice: SavedChoice | None = None

    @property
    def steps(self) -> int:
        """Return how many steps can be taken back."""
        return len(self._steps)

    def of(self, place: Place) -> Decision | None:
        """Return the decision about a row."""
        return self._now.get(place)

    def is_decided(self, place: Place) -> bool:
        """Say whether the user would lose something if the row were closed."""
        decision = self._now.get(place)
        return decision is not None and (
            decision.state is not RowState.NEEDS_REVIEW or decision.transfer is not None
        )

    def add(self, new: Mapping[Place, Decision], choice: SavedChoice | None = None) -> int:
        """Keep decisions as one step. Return how many rows changed.

        With a choice, it is a step even if no row changed, so that the choice can be taken back.
        """
        changed = {place: one for place, one in new.items() if self._now.get(place) != one}
        concerned = new if choice else changed
        if concerned:
            self._steps.append(Step({place: self._now.get(place) for place in concerned}, choice))
            self._now |= changed
        self.undone_choice = None
        return len(changed)

    def undo(self) -> tuple[Place, ...]:
        """Take back the latest step. Return its rows. Raise NothingToUndoError."""
        if not self._steps:
            raise NothingToUndoError
        step = self._steps.pop()
        self.undone_choice = step.choice
        for place, decision in step.before.items():
            if decision is None:
                self._now.pop(place, None)
            else:
                self._now[place] = decision
        return tuple(step.before)

    def end_broken_pairs(self, open_rows: Mapping[Place, str]) -> tuple[Place, ...]:
        """Send a side of a pair back to review if the other one is no longer its other side.

        Return these rows. It happens if undoing could not bring back the decision about one side.
        """
        places = {row_id: place for place, row_id in open_rows.items()}
        broken = {}
        for place, one in self._now.items():
            other_id = one.transfer and one.transfer.other_row_id
            if not other_id:
                continue
            other = self._now.get(places[other_id])
            if not (other and other.transfer and other.transfer.other_row_id == open_rows[place]):
                reason = other.returned_because if other else None
                broken[place] = Decision(RowState.NEEDS_REVIEW, returned_because=reason)
        self._now |= broken
        return tuple(broken)

    def keep_only(self, open_rows: Mapping[Place, str]) -> None:
        """Forget the decisions about rows that are not open any more, also for undoing.

        The other side of a pair goes back to review: alone, it is not the same transfer.
        """
        row_ids = set(open_rows.values())

        def still(one: Decision | None) -> Decision | None:
            other_id = one and one.transfer and one.transfer.other_row_id
            if one is None or other_id is None or other_id in row_ids:
                return one
            return None if one.state is RowState.CONFIRMED else replace(one, transfer=None)

        self._now = {
            place: kept
            for place, one in self._now.items()
            if place in open_rows and (kept := still(one))
        }
        steps = (
            Step({p: still(one) for p, one in step.before.items() if p in open_rows}, step.choice)
            for step in self._steps
        )
        self._steps = deque((step for step in steps if step.before), maxlen=UNDO_STEPS)
        self.undone_choice = None

    def merge(self, category_id: str, into_id: str) -> None:
        """Use the category that stays, also for undoing."""
        self._replace(
            lambda one: replace(one, category_id=into_id) if one.category_id == category_id else one
        )
        self._replace_choices(
            lambda one: (
                replace(one, replaced=replace(one.replaced, category_id=into_id))
                if one.replaced and one.replaced.category_id == category_id
                else one
            )
        )

    def uses(self, *, payee_id: str | None = None, category_id: str | None = None) -> bool:
        """Say whether a confirmed row has this payee or this category."""
        return any(
            (payee_id is not None and one.payee_id == payee_id)
            or (category_id is not None and one.category_id == category_id)
            for one in self._now.values()
        )

    def forget_payee(self, payee_id: str) -> None:
        """Undoing no longer brings back this payee. The row goes back to review instead."""
        reason = ReturnReason.PAYEE_DELETED
        self._replace(lambda one: _returned(one, reason) if one.payee_id == payee_id else one)
        self._replace_choices(lambda one: None if one.choice.payee_id == payee_id else one)

    def forget_category(self, category_id: str) -> None:
        """Undoing no longer brings back this category. The row goes back to review instead."""
        reason = ReturnReason.CATEGORY_DELETED
        self._replace(lambda one: _returned(one, reason) if one.category_id == category_id else one)
        # The choice can still be removed, but the former one cannot come back.
        self._replace_choices(
            lambda one: (
                replace(one, replaced=None)
                if one.replaced and one.replaced.category_id == category_id
                else one
            )
        )

    def _replace(self, new: Callable[[Decision], Decision]) -> None:
        self._now = {place: new(one) for place, one in self._now.items()}
        self._steps = deque(
            (
                Step({place: one and new(one) for place, one in step.before.items()}, step.choice)
                for step in self._steps
            ),
            maxlen=UNDO_STEPS,
        )

    def _replace_choices(self, new: Callable[[SavedChoice], SavedChoice | None]) -> None:
        self._steps = deque(
            (Step(step.before, step.choice and new(step.choice)) for step in self._steps),
            maxlen=UNDO_STEPS,
        )
        self.undone_choice = self.undone_choice and new(self.undone_choice)


def _returned(decision: Decision, reason: ReturnReason) -> Decision:
    # A pair comes back as two rows, and the program finds it again.
    is_ordinary = decision.transfer and decision.transfer.state is TransferState.ORDINARY
    transfer = decision.transfer if is_ordinary else None
    return Decision(RowState.NEEDS_REVIEW, returned_because=reason, transfer=transfer)
