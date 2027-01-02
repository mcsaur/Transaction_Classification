"""The addresses for reviewing the open rows (API Specification, section 3)."""

from datetime import date
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from transaction_classification.api.accounts import Name
from transaction_classification.api.payees import AliasToAdd, YesOrNo, new_alias
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.api.session import (
    TransactionAnswer,
    payee_answer,
    transaction_answer,
)
from transaction_classification.application.decisions import (
    Action,
    Correction,
    RowNotFoundError,
)
from transaction_classification.application.payee_defaults import SavedChoice
from transaction_classification.application.payees import PayeeKind
from transaction_classification.application.reading import MAX_ROWS
from transaction_classification.application.remember import Remember
from transaction_classification.application.review import (
    ReturnReason,
    Review,
    ReviewRow,
    RowFilter,
    RowTransfer,
)
from transaction_classification.application.session import Session
from transaction_classification.application.transfers import SaidOtherSide, TransferAction
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.choices import ChoiceEffect
from transaction_classification.core.merchants import MerchantType
from transaction_classification.core.review import (
    CategoryReason,
    RowCategory,
    RowState,
    fitting_type,
    suitable_types,
)
from transaction_classification.core.rules import RuleEffect
from transaction_classification.core.transfers import ProposalReason, TransferState
from transaction_classification.core.types import TransactionType

MOST_ROWS = 200

Id = Annotated[str, Field(min_length=1, max_length=100)]
SearchText = Annotated[str, Field(min_length=1, max_length=200)]


class RowsToFind(BaseModel):
    """Which rows to send. Everything that is left out does not matter."""

    model_config = ConfigDict(extra="forbid")

    # Exactly these rows, as far as they are still open.
    row_ids: Annotated[frozenset[Id], Field(min_length=1, max_length=MOST_ROWS)] | None = None
    state: RowState | None = None
    account_id: Id | None = None
    # Both days are included.
    first_date: date | None = None
    last_date: date | None = None
    type: TransactionType | None = None
    has_payee: bool | None = None
    # Whether the row has a suggested category.
    has_category: bool | None = None
    payee_id: Id | None = None
    category_id: Id | None = None
    # Whether the row is older than the changeover date of its account.
    is_before_changeover: bool | None = None
    transfer: TransferState | None = None
    bank_category: SearchText | None = None
    # Part of a text from the bank or of the name of the payee.
    text: SearchText | None = None
    # How many of the rows found are left out at the start.
    offset: Annotated[int, Field(ge=0)] = 0
    # Start with this row instead, or with the next one that the filter finds after it.
    from_row_id: Id | None = None
    limit: Annotated[int, Field(ge=1, le=MOST_ROWS)] = 100
    # Send both sides of a paired transfer as one entry.
    pairs_as_one: YesOrNo = False


class CategoryCandidate(BaseModel):
    """A category that suits a row."""

    id: str
    name: str
    parent_name: str | None


class RowCategoryAnswer(BaseModel):
    """The category that a row could have and why. A single candidate is the suggestion."""

    reason: CategoryReason
    candidates: list[CategoryCandidate]
    # The user matched the category of the bank to this one, but it is archived: no suggestion.
    archived_match: CategoryCandidate | None
    # For the reasons same_purchase and purchase_choice: the day of the purchase or of the choice.
    day: date | None


class RowChoiceAnswer(BaseModel):
    """What the user chose with "always" for the payee of a row, and what that does to it."""

    id: str
    type: TransactionType
    category: CategoryCandidate
    # Whether the choice is only for the account of the row.
    is_for_account: bool
    created_on: date
    effect: ChoiceEffect


class RuleOfRow(BaseModel):
    """One of the rules that win for a row."""

    id: str
    name: str
    category: CategoryCandidate


class RowRulesAnswer(BaseModel):
    """The rules that win for a row, and what they do to it."""

    # Several of the same rank can agree or disagree. By name.
    rules: list[RuleOfRow]
    effect: RuleEffect


class DecidedPayee(BaseModel):
    """The payee of a confirmed row. Without an ID, the name is only for this row."""

    id: str | None
    name: str


class DecisionAnswer(BaseModel):
    """What the user confirmed. It is shown instead of what the program found."""

    type: TransactionType
    # null: only for a transfer between own accounts, which needs none.
    payee: DecidedPayee | None
    category: CategoryCandidate | None


class OtherSide(BaseModel):
    """A row that is or could be the other side of a transfer. It has the same amount."""

    row_id: str
    account_id: str
    date: date
    original_text: str


class RowTransferAnswer(BaseModel):
    """What is known about the other side of a row that could be a transfer."""

    state: TransferState
    # The nearest day first. A pair has exactly one.
    others: list[OtherSide]
    # There are more than are named.
    has_more: bool
    # Why it is only proposed.
    reason: ProposalReason | None
    # Only for a waiting row: the other side was probably in the files of the last time.
    may_be_exported: bool
    # The account that the user named.
    other_account_id: str | None
    # The row cannot be confirmed before the user has said what its other side is.
    must_be_settled: bool


class EarlierPurchase(BaseModel):
    """A purchase that a refund could pay back."""

    row_id: str
    account_id: str
    date: date
    amount: str
    currency_code: str
    category: CategoryCandidate


class PayeeSuggestionAnswer(BaseModel):
    """A store that a row may be about. The user chooses, and nothing is saved by it."""

    # null: a known brand that is not a payee yet.
    payee_id: str | None
    name: str
    # Of a brand, the best first. A saved payee has only its own, or none.
    merchant_types: list[MerchantType]


class RowAnswer(TransactionAnswer):
    """An open row with everything that the program found out about it."""

    # Only for this session.
    id: str
    # The first open file that contains the row.
    file_id: str
    account_id: str
    bank_payee: str | None
    # The same without the city, as a name for a new payee. null for people.
    suggested_payee: str | None
    # Up to five, saved payees first. Only for a store without a payee that needs a review.
    suggestions: list[PayeeSuggestionAnswer]
    bank_category: str | None
    state: RowState
    category: RowCategoryAnswer
    # The suggestion if the row is a refund, for money in of an unknown type. The user has to agree.
    as_refund: RowCategoryAnswer | None
    # Only for a refund, or what could be one, without a purchase of the same amount. The newest
    # first. The user chooses.
    earlier_purchases: list[EarlierPurchase]
    # How many earlier purchases from the payee still need a review, if none can be chosen yet.
    # null: the question does not come up.
    purchases_in_review: int | None
    # The type and category are filled in, unless the effect says that the choice does nothing.
    # "type" is still what the bank's layout gave the row. null too if a rule comes first.
    choice: RowChoiceAnswer | None
    # null: no rule applies to the row.
    rule: RowRulesAnswer | None
    # Never confirmed together with others unless the user selected it.
    asks_each_time: bool
    # Older than the changeover date of its account, so it is never exported.
    is_before_changeover: bool
    # Only for a confirmed row.
    decision: DecisionAnswer | None
    # Whether payee, type and category are known, so that the user only has to agree.
    can_be_confirmed: bool
    # The type that the row gets with a category of each kind. null: such a category is refused.
    type_with_category: dict[CategoryKind, TransactionType | None]
    # The types that the user can choose for the row with a category of each kind.
    suitable_types: dict[CategoryKind, list[TransactionType]]
    # The type to offer if a category of this kind does not suit. null: there is no single one.
    fitting_type: dict[CategoryKind, TransactionType | None]
    # null: the row is no transfer between own accounts, or nothing is known about one.
    transfer: RowTransferAnswer | None
    # Whether the user can say something about the other side.
    can_be_transfer: bool
    # Why undoing did not bring back the decision that the row had.
    returned_because: ReturnReason | None


class PayeeToTry(BaseModel):
    """A payee that the user thinks of choosing for rows. Null: one that is not saved."""

    model_config = ConfigDict(extra="forbid")

    row_ids: Annotated[frozenset[Id], Field(min_length=1, max_length=MOST_ROWS)]
    payee_id: Id | None


class RowWithPayee(BaseModel):
    """What a row would show with the payee. The fields are those of a row."""

    row_id: str
    category: RowCategoryAnswer
    as_refund: RowCategoryAnswer | None
    choice: RowChoiceAnswer | None
    rule: RowRulesAnswer | None
    type_with_category: dict[CategoryKind, TransactionType | None]


class StateCount(BaseModel):
    """How many open rows are in a state."""

    state: RowState
    rows: int


class TransferCount(BaseModel):
    """How many open rows have such a transfer. A pair is two rows."""

    state: TransferState
    rows: int


class RowsAnswer(BaseModel):
    """A part of the rows that were found, by date."""

    # The state that the rows show. A decision is based on it.
    revision: int
    rows: list[RowAnswer]
    # The other sides of the pairs among them, if they are not among them too.
    other_sides: list[RowAnswer]
    # How many rows the filter found. With pairs_as_one, each pair counts once.
    found: int
    # The same, but both sides of a pair count if the filter found both.
    rows_found: int
    # How many of them come before the first one that is sent.
    offset: int
    # All open rows, whatever the filter says.
    states: list[StateCount]
    transfers: list[TransferCount]
    # How many of the confirmed rows are not exported, because the changeover date was set later.
    confirmed_before_changeover: int
    # How many steps can be taken back.
    undo_steps: int
    # false: the list of known brands is damaged, so only saved payees are suggested.
    has_brands: bool


class PayeeChoice(BaseModel):
    """A saved payee, or a name that is only for these rows and is not saved."""

    model_config = ConfigDict(extra="forbid")

    id: Id | None = None
    name: Name | None = None

    @model_validator(mode="after")
    def _one_of_them(self) -> Self:
        if (self.id is None) is (self.name is None):
            message = "needs an ID or a name"
            raise ValueError(message)
        return self


class ChoiceToRemember(BaseModel):
    """Save the correction as an "always" choice for the payee, in the same step."""

    model_config = ConfigDict(extra="forbid")

    # Needed for a payee that is not saved yet, and ignored for others.
    kind: PayeeKind | None = None
    # Needed if the program does not recognize the payee of the rows without it.
    text: AliasToAdd | None = None
    # Otherwise the choice is for all accounts.
    only_this_account: YesOrNo = False
    # For a payee that is not saved yet. Otherwise its kind or the layout of the bank decides.
    ask_each_time: YesOrNo | None = None
    # For a payee that is not saved yet, and ignored for others. A person, an own account and cash
    # have none, so it is not saved for them.
    merchant_type: MerchantType | None = None


class OtherSideToSay(BaseModel):
    """Where the other side of the rows is, if they stay possible transfers."""

    model_config = ConfigDict(extra="forbid")

    action: Literal[TransferAction.WRITE, TransferAction.ORDINARY]
    # Only for "write".
    other_account_id: Id | None = None

    @model_validator(mode="after")
    def _account_only_if_needed(self) -> Self:
        if (self.action is TransferAction.WRITE) is (self.other_account_id is None):
            message = "writing needs the other account, everything else has none"
            raise ValueError(message)
        return self


class RowsToDecide(BaseModel):
    """What the user decided about one or more rows. Whatever is left out stays as shown."""

    model_config = ConfigDict(extra="forbid")

    row_ids: Annotated[list[Id], Field(min_length=1, max_length=MAX_ROWS)]
    action: Action
    # Only for "correct".
    payee: PayeeChoice | None = None
    type: TransactionType | None = None
    category_id: Id | None = None
    remember: ChoiceToRemember | None = None
    # Only if all rows wait for this answer (`must_be_settled`).
    other_side: OtherSideToSay | None = None

    @model_validator(mode="after")
    def _values_only_to_correct(self) -> Self:
        has_values = any((self.payee, self.type, self.category_id, self.remember, self.other_side))
        if has_values is not (self.action is Action.CORRECT):
            message = "only a correction has values, and it needs at least one"
            raise ValueError(message)
        return self


class TransfersToSettle(BaseModel):
    """What the user says about the other side of rows."""

    model_config = ConfigDict(extra="forbid")

    # "pair" and "separate" need the two sides.
    row_ids: Annotated[list[Id], Field(min_length=1, max_length=MOST_ROWS)]
    action: TransferAction
    # Only for "wait" and "write".
    other_account_id: Id | None = None

    @model_validator(mode="after")
    def _account_only_if_needed(self) -> Self:
        needs_account = self.action in (TransferAction.WAIT, TransferAction.WRITE)
        if needs_account is (self.other_account_id is None):
            message = "waiting and writing need the other account, everything else has none"
            raise ValueError(message)
        return self


class ChangedRows(BaseModel):
    """How many rows changed."""

    revision: int
    rows: int
    undo_steps: int
    # Refunds that were ready, but what they pay back has another category than the choice now.
    refunds_back: int


class DecidedRows(ChangedRows):
    """What a decision did."""

    # Other rows that are ready now because of a new "always" choice.
    became_ready: int


class ReplacedChoice(BaseModel):
    """The choice that a newer one replaced. It can come back exactly as it was."""

    type: TransactionType
    category: CategoryCandidate
    is_active: bool


class UndoneChoice(BaseModel):
    """The "always" choice that was saved with an undone step. It is still saved."""

    payee: DecidedPayee
    type: TransactionType
    category: CategoryCandidate
    is_for_account: bool
    replaced: ReplacedChoice | None
    # These stay in any case.
    is_new_payee: bool
    has_new_text: bool


class UndoneRows(ChangedRows):
    """What undoing did."""

    # Rows that went back to review, because their payee or category was deleted.
    returned: int
    # The user can take it back too, as the next step.
    choice: UndoneChoice | None


class ChoiceTakenBack(BaseModel):
    """The revision after an "always" choice was taken back."""

    revision: int


def review_routes(session: Session) -> APIRouter:
    """Return the addresses for the review."""
    routes = APIRouter()

    # The filter is in the body: it can contain a name, and addresses can be kept in a history.
    @routes.post("/session/rows")
    def find_rows(wanted: RowsToFind, response: Response) -> RowsAnswer:
        """Return the open rows that the filter describes. Changes nothing."""
        review = session.review()
        found = review.find(
            RowFilter(
                **wanted.model_dump(exclude={"offset", "from_row_id", "limit", "pairs_as_one"})
            )
        )
        rows_found = len(found)
        if wanted.pairs_as_one:
            found = review.pairs_as_one(found)
        offset = _offset(review, wanted, found)
        shown = found[offset : offset + wanted.limit]
        ids = {one.id for one in shown}
        others = [one for one in map(review.other_side, shown) if one and one.id not in ids]
        states, transfers = review.states(), review.transfers()
        response.headers["ETag"] = revision_out(review.revision)
        return RowsAnswer(
            revision=review.revision,
            rows=[_row(review, one) for one in shown],
            other_sides=[_row(review, one) for one in others],
            found=len(found),
            rows_found=rows_found,
            offset=offset,
            states=[StateCount(state=one, rows=states[one]) for one in RowState if one in states],
            transfers=[
                TransferCount(state=one, rows=transfers[one])
                for one in TransferState
                if one in transfers
            ],
            confirmed_before_changeover=review.confirmed_before_changeover(),
            undo_steps=session.undo_steps,
            has_brands=review.suggestions is not None and review.suggestions.has_brands,
        )

    @routes.post("/session/try-payee")
    def try_payee(wanted: PayeeToTry) -> list[RowWithPayee]:
        """Return what rows would show with this payee, by date. Changes nothing."""
        review = session.try_payee(wanted.row_ids, wanted.payee_id)
        return [
            RowWithPayee(
                row_id=one.id,
                category=_row_category(review, one.category),
                as_refund=one.as_refund and _row_category(review, one.as_refund),
                choice=_choice(review, one),
                rule=_rules(review, one),
                type_with_category={kind: one.type_with(kind) for kind in CategoryKind},
            )
            for one in review.rows
        ]

    @routes.post("/session/decisions")
    def decide_rows(
        wanted: RowsToDecide, if_match: Annotated[str, Header()], response: Response
    ) -> DecidedRows:
        """Decide about all of these rows as one step, or about none."""
        payee = wanted.payee or PayeeChoice.model_construct()
        side = wanted.other_side
        correction = Correction(payee.id, payee.name, wanted.type, wanted.category_id)
        done = session.decide(
            wanted.row_ids,
            wanted.action,
            correction,
            revision_in(if_match),
            _remember(wanted.remember),
            None if side is None else SaidOtherSide(side.action, side.other_account_id),
        )
        response.headers["ETag"] = revision_out(done.revision)
        return DecidedRows(
            revision=done.revision,
            rows=done.rows,
            undo_steps=done.undo_steps,
            became_ready=done.became_ready,
            refunds_back=done.refunds_back,
        )

    @routes.post("/session/transfers")
    def settle_transfers(
        wanted: TransfersToSettle, if_match: Annotated[str, Header()], response: Response
    ) -> ChangedRows:
        """Say what the other side of all of these rows is, as one step, or of none."""
        done = session.settle_transfers(
            wanted.row_ids, wanted.action, wanted.other_account_id, revision_in(if_match)
        )
        response.headers["ETag"] = revision_out(done.revision)
        return ChangedRows(
            revision=done.revision,
            rows=done.rows,
            undo_steps=done.undo_steps,
            refunds_back=done.refunds_back,
        )

    @routes.post("/session/undo")
    def undo_decision(if_match: Annotated[str, Header()], response: Response) -> UndoneRows:
        """Take back the latest step."""
        done = session.undo(revision_in(if_match))
        response.headers["ETag"] = revision_out(done.revision)
        return UndoneRows(
            revision=done.revision,
            rows=done.rows,
            undo_steps=done.undo_steps,
            returned=done.returned,
            refunds_back=done.refunds_back,
            choice=done.undone_choice and _undone_choice(session.review(), done.undone_choice),
        )

    @routes.post("/session/undo-choice")
    def undo_choice(if_match: Annotated[str, Header()], response: Response) -> ChoiceTakenBack:
        """Take back the "always" choice of the step that was just undone."""
        revision = session.undo_choice(revision_in(if_match))
        response.headers["ETag"] = revision_out(revision)
        return ChoiceTakenBack(revision=revision)

    return routes


def _remember(wish: ChoiceToRemember | None) -> Remember | None:
    if wish is None:
        return None
    text = None if wish.text is None else new_alias(wish.text)
    return Remember(wish.kind, text, wish.only_this_account, wish.ask_each_time, wish.merchant_type)


def _undone_choice(review: Review, saved: SavedChoice) -> UndoneChoice:
    choice, replaced = saved.choice, saved.replaced
    return UndoneChoice(
        payee=DecidedPayee(id=choice.payee_id, name=review.payees.names[choice.payee_id]),
        type=choice.type,
        category=_category(review, choice.category_id),
        is_for_account=choice.account_id is not None,
        replaced=replaced
        and ReplacedChoice(
            type=replaced.type,
            category=_category(review, replaced.category_id),
            is_active=replaced.is_active,
        ),
        is_new_payee=saved.is_new_payee,
        has_new_text=saved.has_new_text,
    )


def _offset(review: Review, wanted: RowsToFind, found: list[ReviewRow]) -> int:
    if wanted.from_row_id is None:
        return wanted.offset
    row_id = wanted.from_row_id
    if wanted.pairs_as_one:
        # A side that is not sent itself is shown with its other side.
        ids = {one.id for one in found}
        row = next((one for one in review.rows if one.id == row_id), None)
        other = row and review.other_side(row)
        if other and row_id not in ids and other.id in ids:
            row_id = other.id
    place = review.place_of(row_id, found)
    if place is None:
        raise RowNotFoundError
    return place


def _row(review: Review, row: ReviewRow) -> RowAnswer:
    transaction = row.transaction
    direction = transaction.type_decision.direction
    return RowAnswer(
        **dict(transaction_answer(transaction, payee_answer(review.payees, row.payee))),
        id=row.id,
        file_id=row.file_id,
        account_id=row.account_id,
        bank_payee=transaction.bank_payee,
        suggested_payee=transaction.suggested_payee,
        suggestions=[
            PayeeSuggestionAnswer(
                payee_id=one.payee_id, name=one.name, merchant_types=list(one.merchant_types)
            )
            for one in review.suggestions_for(row)
        ],
        bank_category=transaction.bank_category,
        state=row.state,
        category=_row_category(review, row.category),
        as_refund=row.as_refund and _row_category(review, row.as_refund),
        earlier_purchases=[_purchase(review, one) for one in row.earlier_purchases],
        purchases_in_review=row.purchases_in_review,
        choice=_choice(review, row),
        rule=_rules(review, row),
        asks_each_time=row.asks_each_time,
        is_before_changeover=row.is_before_changeover,
        decision=_decision(review, row) if row.state is RowState.CONFIRMED else None,
        can_be_confirmed=review.can_be_confirmed(row),
        type_with_category={kind: row.type_with(kind) for kind in CategoryKind},
        suitable_types=suitable_types(direction),
        fitting_type={kind: fitting_type(kind, direction) for kind in CategoryKind},
        transfer=row.transfer and _transfer(review, row.transfer),
        can_be_transfer=row.can_be_transfer,
        returned_because=row.decision and row.decision.returned_because,
    )


def _transfer(review: Review, found: RowTransfer) -> RowTransferAnswer:
    return RowTransferAnswer(
        state=found.state,
        others=[
            OtherSide(
                row_id=one.id,
                account_id=one.account_id,
                date=one.transaction.date,
                original_text=one.transaction.original_text,
            )
            for one in map(review.row, found.other_row_ids)
        ],
        has_more=found.has_more,
        reason=found.reason,
        may_be_exported=found.may_be_exported,
        other_account_id=found.other_account_id,
        must_be_settled=found.must_be_settled,
    )


def _purchase(review: Review, row: ReviewRow) -> EarlierPurchase:
    transaction = row.transaction
    return EarlierPurchase(
        row_id=row.id,
        account_id=row.account_id,
        date=transaction.date,
        amount=str(transaction.amount),
        currency_code=transaction.currency_code,
        category=_category(review, row.category_id or ""),
    )


def _row_category(review: Review, found: RowCategory) -> RowCategoryAnswer:
    archived = found.archived_match
    return RowCategoryAnswer(
        reason=found.reason,
        candidates=[_category(review, one) for one in found.candidates],
        archived_match=_category(review, archived) if archived else None,
        day=found.day,
    )


def _choice(review: Review, row: ReviewRow) -> RowChoiceAnswer | None:
    if row.choice is None:
        return None
    default = row.choice.default
    return RowChoiceAnswer(
        id=default.id,
        type=default.type,
        category=_category(review, default.category_id),
        is_for_account=default.account_id is not None,
        created_on=default.created_on,
        effect=row.choice.effect,
    )


def _rules(review: Review, row: ReviewRow) -> RowRulesAnswer | None:
    if row.rule is None:
        return None
    return RowRulesAnswer(
        rules=[
            RuleOfRow(id=one.id, name=one.name, category=_category(review, one.category_id))
            for one in row.rule.rules
        ],
        effect=row.rule.effect,
    )


def _decision(review: Review, row: ReviewRow) -> DecisionAnswer:
    # A saved payee is shown with its name of today.
    name = row.payee_name or (row.payee_id and review.payees.names[row.payee_id])
    return DecisionAnswer(
        type=row.type,
        payee=DecidedPayee(id=row.payee_id, name=name) if name else None,
        category=_category(review, row.category_id) if row.category_id else None,
    )


def _category(review: Review, category_id: str) -> CategoryCandidate:
    category = review.categories[category_id]
    parent = review.categories.get(category.parent_id or "")
    return CategoryCandidate(id=category.id, name=category.name, parent_name=parent and parent.name)
