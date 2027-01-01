"""Opens and closes the export of a budget program. Nothing from it is ever written or logged."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date
from typing import Annotated, Self

from fastapi import APIRouter, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, model_validator

from transaction_classification.api.accounts import Name
from transaction_classification.api.payee_defaults import RowChangesAnswer
from transaction_classification.api.payees import MAX_ALIASES, CategoryIds
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.api.session import (
    CSV_BODY,
    AccountAnswerTotals,
    FileDraft,
    FileName,
    FirstLookAnswer,
    LayoutChoice,
    SessionAnswer,
    first_look_answer,
    read_body,
    session_answer,
    totals_answer,
)
from transaction_classification.application.history import (
    EntryKind,
    History,
    HistoryEntry,
    HistoryProblem,
)
from transaction_classification.application.history_categories import (
    CannotAdd,
    NameAction,
    WantedChoice,
)
from transaction_classification.application.history_mapping import HistoryDraft, HistoryPreview
from transaction_classification.application.history_matches import AccountMatches
from transaction_classification.application.history_proposals import (
    NOTHING_LEFT_OUT,
    LeftOut,
    NoChoice,
    NoText,
    Proposal,
    WantedLeftOut,
    WantedPayee,
    is_ticked_at_first,
)
from transaction_classification.application.mapping import ROWS_SHOWN
from transaction_classification.application.payees import NewAlias, PayeeKind
from transaction_classification.application.reading import MAX_VALUE_LENGTH, RowProblem
from transaction_classification.application.replay import NotCompared, Outcome, PlaceNow
from transaction_classification.application.review import OpenRow
from transaction_classification.application.session import (
    CategoryNamesState,
    HistoryState,
    ProposalsState,
    Session,
)
from transaction_classification.core.categories import CategoryKind
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.payees import TextMatch
from transaction_classification.core.types import Direction, TransactionType
from transaction_classification.core.values import ValueProblem

# Of each list for one account. The counts are always complete.
MOST_SHOWN = 100
# Category names. A budget has some dozens of them.
MOST_NAMES = 1000
MOST_PAYEES = 1000


class HistoryAccountAnswer(BaseModel):
    """An account that the export names."""

    name: str
    # None if no account here has this name, or several do with other capitals.
    account_id: str | None
    rows: int


class InvalidHistoryRowAnswer(BaseModel):
    """A row that cannot be used, with the reason. Its content is not repeated."""

    line: int
    problem: RowProblem | ValueProblem | HistoryProblem
    column: str | None


class BankRowInHistory(BaseModel):
    """A bank row without a clear match. Money out is negative."""

    date: date
    amount: str
    original_text: str


class EntryInHistory(BaseModel):
    """An entry of the budget without a clear match."""

    line: int
    date: date
    amount: str
    kind: EntryKind
    payee: str | None
    category: str | None


class NotClearAnswer(BaseModel):
    """Equal rows and entries of one day. Nobody can tell which belongs to which."""

    rows: list[BankRowInHistory]
    entries: list[EntryInHistory]


class AccountMatchesAnswer(BaseModel):
    """What matches for one account.

    For the bank rows, matched, rows_not_matched, rows_not_clear and rows_outside add up to all
    open rows of the account. The same goes for the entries.
    """

    account_id: str
    matched: int
    rows_not_matched: int
    entries_not_matched: int
    rows_not_clear: int
    entries_not_clear: int
    # From days that the other side does not cover, so that nothing could match.
    rows_outside: int
    entries_outside: int
    # The first ones, the oldest first.
    rows: list[BankRowInHistory]
    entries: list[EntryInHistory]
    not_clear: list[NotClearAnswer]


class HistoryAnswer(BaseModel):
    """What the program read in the export.

    Entries are counted once for each account, so a transfer counts twice. An entry with several
    categories has several rows. Without a layout, nothing is read yet, and all counts are zero.
    """

    revision: int
    name: str
    # None until the export has a layout.
    layout_key: str | None
    layout_name: str | None
    # Without a layout: the layouts that fit, if several do. Otherwise none fits yet.
    layout_choices: list[LayoutChoice]
    entries: int
    # Parts of the entries. The program learns nothing from them.
    transfers: int
    splits: int
    first_date: date | None
    last_date: date | None
    invalid: list[InvalidHistoryRowAnswer]
    accounts: list[HistoryAccountAnswer]
    # For each account with open bank rows or entries.
    matches: list[AccountMatchesAnswer]
    # Bank files that are not compared, because they have no account or layout yet.
    files_not_counted: int
    # Different category names, and for how many the user has made a choice. Closing the export
    # forgets these choices.
    category_names: int
    category_names_decided: int


class HistoryChange(BaseModel):
    """The layout for an export that has none yet. It must fit the file."""

    model_config = ConfigDict(extra="forbid")

    layout_key: Annotated[str, Field(min_length=1, max_length=60)]


class TriedEntryAnswer(EntryInHistory):
    """An entry as a draft reads it."""

    account_id: str
    currency_code: str


class HistoryPreviewReading(BaseModel):
    """What the draft makes of the entries. Only for a usable layout."""

    # Of accounts that are known here. The rows of all others are only counted.
    entries: int
    # Parts of the entries. A wrong setting for transfers shows here.
    transfers: int
    splits: int
    first_entries: list[TriedEntryAnswer]
    invalid: list[InvalidHistoryRowAnswer]
    accounts: list[HistoryAccountAnswer]
    # Money in and out of all entries, for each account that is known here.
    totals: list[AccountAnswerTotals]


class HistoryPreviewAnswer(FirstLookAnswer):
    """What a draft makes of the export. Nothing was saved or changed."""

    reading: HistoryPreviewReading | None


class NameChoiceAnswer(BaseModel):
    """What a category name becomes. It is never "add", because a new category is saved at once."""

    action: NameAction
    # Only for "use".
    category_id: str | None


class CategoryNameAnswer(BaseModel):
    """A category name of the budget with everything that helps to decide about it."""

    name: str
    rows: int
    # null: not decided yet.
    choice: NameChoiceAnswer | None
    # Only a suggestion. Nothing happens until it is sent as a choice.
    suggested: NameChoiceAnswer | None
    # Why it cannot be added as it is. null: it can.
    cannot_add: CannotAdd | None
    # The kind that a new one probably has. If it is fixed, the category above it has it already.
    # null: the rows do not say it, so the user has to choose.
    kind: CategoryKind | None
    kind_is_fixed: bool
    # The name of the category above it, if that would be added too.
    also_adds: str | None


class CategoryNamesAnswer(BaseModel):
    """The category names of the budget, the most frequent first."""

    revision: int
    names: list[CategoryNameAnswer]
    names_not_shown: int


class NameToChoose(BaseModel):
    """A choice for one name: "use" needs category_id, and "add" needs kind."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=MAX_VALUE_LENGTH)]
    action: NameAction
    category_id: str | None = None
    kind: CategoryKind | None = None


class NamesToChoose(BaseModel):
    """All choices that there should be. A name that is left out has none any more."""

    model_config = ConfigDict(extra="forbid")

    choices: Annotated[list[NameToChoose], Field(max_length=MOST_NAMES)]


class TextToLearn(BaseModel):
    """An identifying text. The approval sends it back as it is here."""

    model_config = ConfigDict(extra="forbid")

    match: TextMatch
    text: Annotated[str, Field(max_length=MAX_VALUE_LENGTH)]
    # null: for all banks, because the account has no bank name.
    institution: Annotated[str, Field(max_length=MAX_VALUE_LENGTH)] | None


class ProposedTextAnswer(BaseModel):
    """A text that would identify the payee, and the names of the bank that it is for."""

    text: TextToLearn
    names: list[str]
    rows: int
    # Only for a start: the first other names without a payee that it would fit too.
    also_fits: list[str]
    also_fits_not_shown: int
    # The user left it out before, for one of its names.
    is_left_out: bool


class ProposedChoiceAnswer(BaseModel):
    """What the budget says about money in one direction."""

    direction: Direction
    # Entries of the budget, also those that no bank file covers.
    entries: int
    # null, except if a choice is proposed.
    type: TransactionType | None
    category_id: str | None
    # Why no choice is proposed. null: it is. With "decide", the user can choose a category.
    reason: NoChoice | None
    # The kinds of categories that can be approved. Empty if no choice can be made here.
    suitable_kinds: list[CategoryKind]
    is_left_out: bool


class CategoryOfPayeeAnswer(BaseModel):
    """A category that the budget has for a payee, but that is not enough for "always"."""

    category_id: str
    # Entries of the budget, also those that no bank file covers.
    entries: int
    is_left_out: bool


class RenamedAnswer(BaseModel):
    """A payee that got another name here. The user should rename it in the budget too."""

    budget_name: str
    name: str


class ProposalAnswer(BaseModel):
    """What could be saved for one payee of the budget."""

    # As the budget writes it. An approval names the payee by it.
    budget_name: str
    # The name of the saved payee. For a new one, as the budget writes it.
    name: str
    # null: a new payee.
    payee_id: str | None
    kind: PayeeKind
    ask_each_time: bool
    # Matched bank rows.
    rows: int
    texts: list[ProposedTextAnswer]
    choices: list[ProposedChoiceAnswer]
    # Possible categories to add, the most used first. They make no row ready.
    categories: list[CategoryOfPayeeAnswer]
    # Whether saved texts find the payee already. If not, it needs one of these texts.
    is_recognized: bool
    # The user left out the payee itself before, so it is not selected again.
    is_left_out: bool
    # Whether the page selects the payee before the user changes anything.
    is_ticked_at_first: bool


class NameNotUsedAnswer(BaseModel):
    """A name of the bank for which nothing is proposed."""

    name: str
    # Empty: the account has no bank name.
    institution: str
    rows: int
    reason: NoText
    # What the budget calls it.
    payees: list[str]


class ProposalsAnswer(BaseModel):
    """What could be learned from the budget, the payees with the most rows first."""

    revision: int
    payees: list[ProposalAnswer]
    payees_not_shown: int
    names_not_used: list[NameNotUsedAnswer]
    names_not_used_not_shown: int
    # Matched rows about cash. Their payee is found by its kind.
    cash_rows: int
    # There are such rows, but no payee of that kind. The user has to add it.
    cash_payee_missing: bool
    # Category names without a choice so far. Their entries teach no category yet.
    category_names_not_decided: int
    files_not_counted: int
    renamed: list[RenamedAnswer]


class MonthAnswer(BaseModel):
    """What the program would have done with the rows of a month. They are in one place each."""

    month: Annotated[str, Field(pattern=r"^\d{4}-\d{2}$")]
    # The user would not have looked at these.
    ready_right: int
    ready_wrong: int
    suggested_right: int
    suggested_wrong: int
    # Without a suggestion, or with several categories to choose from.
    left_to_user: int


class NotComparedAnswer(BaseModel):
    """Rows for which the budget does not say what is right."""

    reason: NotCompared
    rows: int
    # The user would not have looked at these either.
    ready: int


class WrongPayeeAnswer(BaseModel):
    """A payee whose "always" choice made rows ready that have another category in the budget."""

    # It says which proposal is meant.
    budget_name: str
    name: str
    rows: int
    # Where the user finds it now.
    place: PlaceNow


class WrongRuleAnswer(BaseModel):
    """An automatic rule that made rows ready that have another category in the budget."""

    id: str
    name: str
    rows: int


class ReplayAnswer(BaseModel):
    """How good the program would have been. Every bank row is counted once."""

    revision: int
    # In order, only those with compared rows.
    months: list[MonthAnswer]
    not_compared: list[NotComparedAnswer]
    files_not_counted: int
    # Those with the most rows first. For the page only: names do not belong in logs or documents.
    wrong_payees: list[WrongPayeeAnswer]
    wrong_payees_not_shown: int
    # If several rules made a row ready together, it counts for each.
    wrong_rules: list[WrongRuleAnswer]


class ChoiceToApprove(BaseModel):
    """A category for all later rows of the payee in one direction. The type follows from it."""

    model_config = ConfigDict(extra="forbid")

    direction: Direction
    category_id: str


class PayeeToApprove(BaseModel):
    """What to save for one payee. A new one needs a kind and a text."""

    model_config = ConfigDict(extra="forbid")

    # In the budget.
    name: Name
    # Only for a new one. null: as in the budget.
    new_name: Name | None = None
    kind: PayeeKind | None = None
    # null: as usual for the kind, or as the bank's layout says.
    ask_each_time: Annotated[bool, Field(strict=True)] | None = None
    texts: Annotated[list[TextToLearn], Field(max_length=MAX_ALIASES)] = []
    choices: Annotated[list[ChoiceToApprove], Field(max_length=2)] = []
    # The possible categories to add, of those that were proposed.
    category_ids: CategoryIds = []


class LeftOutToRemember(BaseModel):
    """What the user left out for one payee. It is kept only in memory."""

    model_config = ConfigDict(extra="forbid")

    # In the budget.
    name: Name
    # The payee itself.
    is_left_out: Annotated[bool, Field(strict=True)] = False
    texts: Annotated[list[TextToLearn], Field(max_length=MAX_ALIASES)] = []
    # Of "always" choices.
    directions: Annotated[list[Direction], Field(max_length=2)] = []
    category_ids: CategoryIds = []


class Approval(BaseModel):
    """The payees that the user approves. All others stay proposals."""

    model_config = ConfigDict(extra="forbid")

    # Can be empty if there is something to remember.
    payees: Annotated[list[PayeeToApprove], Field(max_length=MOST_PAYEES)]
    # Replaces what was remembered for these payees. For all others, it stays.
    left_out: Annotated[list[LeftOutToRemember], Field(max_length=MOST_PAYEES)] = []

    @model_validator(mode="after")
    def _has_something(self) -> Self:
        if not self.payees and not self.left_out:
            raise ValueError
        return self


class LearnedAnswer(RowChangesAnswer):
    """What was saved, and what that did to the open rows."""

    revision: int
    new_payees: int
    texts: int
    choices: int
    possible_categories: int


def history_routes(session: Session) -> APIRouter:
    """Return the addresses for the open export."""
    routes = APIRouter()

    @routes.post("/session/history", status_code=201, openapi_extra=CSV_BODY)
    async def open_history(
        request: Request, x_file_name: FileName, response: Response
    ) -> HistoryAnswer:
        content = await read_body(request)
        return _answer(
            await run_in_threadpool(session.open_history, x_file_name, content), response
        )

    @routes.get("/session/history")
    def get_history(response: Response) -> HistoryAnswer:
        return _answer(session.history(), response)

    @routes.patch("/session/history")
    def choose_history_layout(
        change: HistoryChange, if_match: Annotated[str, Header()], response: Response
    ) -> HistoryAnswer:
        state = session.choose_history_layout(change.layout_key, revision_in(if_match))
        return _answer(state, response)

    @routes.post("/session/history/preview")
    def preview_history_layout(draft: FileDraft) -> HistoryPreviewAnswer:
        """Try a layout on an export that has none. Saves and changes nothing."""
        tried = HistoryDraft(draft.read_options, draft.decimal_character, draft.columns)
        return _preview(session.preview_history(tried))

    @routes.delete("/session/history")
    def close_history(if_match: Annotated[str, Header()], response: Response) -> SessionAnswer:
        return session_answer(session.close_history(revision_in(if_match)), response)

    @routes.get("/session/history/category-map")
    def get_category_names(response: Response) -> CategoryNamesAnswer:
        return _names(session.category_names(), response)

    @routes.put("/session/history/category-map")
    def choose_category_names(
        wanted: NamesToChoose, if_match: Annotated[str, Header()], response: Response
    ) -> CategoryNamesAnswer:
        """Remember these choices instead of all others, and save the new categories."""
        choices = [WantedChoice(**dict(one)) for one in wanted.choices]
        return _names(session.choose_category_names(choices, revision_in(if_match)), response)

    @routes.get("/session/history/proposals")
    def get_proposals(response: Response) -> ProposalsAnswer:
        """Return what the program could learn. Saves nothing."""
        return _proposals(session.proposals(), response)

    @routes.get("/session/history/replay")
    def get_replay(response: Response) -> ReplayAnswer:
        """Return how good the program would have been in the past. Saves nothing."""
        state = session.replay()
        response.headers["ETag"] = revision_out(state.revision)
        return ReplayAnswer(
            revision=state.revision,
            months=[
                MonthAnswer(
                    month=f"{one.month:%Y-%m}",
                    **{outcome.value: one.outcomes.get(outcome, 0) for outcome in Outcome},
                )
                for one in state.content.months
            ],
            not_compared=[
                NotComparedAnswer(reason=one.reason, rows=one.rows, ready=one.ready)
                for one in state.content.not_compared
            ],
            files_not_counted=state.files_not_counted,
            wrong_payees=[WrongPayeeAnswer(**vars(one)) for one in state.wrong_payees[:MOST_SHOWN]],
            wrong_payees_not_shown=max(0, len(state.wrong_payees) - MOST_SHOWN),
            wrong_rules=[WrongRuleAnswer(**vars(one)) for one in state.content.wrong_rules],
        )

    @routes.post("/session/history/approval")
    def approve(
        approval: Approval, if_match: Annotated[str, Header()], response: Response
    ) -> LearnedAnswer:
        """Save the approved payees, texts and choices, or nothing."""
        wanted = [
            WantedPayee(
                one.name,
                one.kind,
                one.ask_each_time,
                tuple(NewAlias(**dict(text)) for text in one.texts),
                tuple((choice.direction, choice.category_id) for choice in one.choices),
                tuple(one.category_ids),
                one.new_name,
            )
            for one in approval.payees
        ]
        left_out = _left_out(approval.left_out)
        done = session.approve(wanted, revision_in(if_match), left_out)
        response.headers["ETag"] = revision_out(done.revision)
        return LearnedAnswer(
            **asdict(done.rows),
            revision=done.revision,
            new_payees=done.new_payees,
            texts=done.texts,
            choices=done.choices,
            possible_categories=done.possible_categories,
        )

    return routes


def _left_out(sent: Iterable[LeftOutToRemember]) -> list[WantedLeftOut]:
    return [
        WantedLeftOut(
            one.name,
            one.is_left_out,
            tuple(NewAlias(**dict(text)) for text in one.texts),
            tuple(one.directions),
            tuple(one.category_ids),
        )
        for one in sent
    ]


def _answer(state: HistoryState, response: Response) -> HistoryAnswer:
    response.headers["ETag"] = revision_out(state.revision)
    file, content = state.file, state.content
    kinds = Counter(one.kind for one in content.entries)
    dates = [one.date for one in content.entries]
    return HistoryAnswer(
        revision=state.revision,
        name=file.name,
        layout_key=file.layout and file.layout.key,
        layout_name=file.layout and file.layout.name,
        layout_choices=[LayoutChoice(key=one.key, name=one.name) for one in file.choices],
        entries=len(content.entries),
        transfers=kinds[EntryKind.TRANSFER],
        splits=kinds[EntryKind.SPLIT],
        first_date=min(dates, default=None),
        last_date=max(dates, default=None),
        invalid=_invalid(content),
        accounts=_accounts(content),
        matches=[_matches(one) for one in state.matches],
        files_not_counted=state.files_not_counted,
        category_names=len(content.categories),
        category_names_decided=state.names_decided,
    )


def _invalid(content: History) -> list[InvalidHistoryRowAnswer]:
    return [
        InvalidHistoryRowAnswer(line=one.line, problem=one.problem, column=one.column)
        for one in content.invalid
    ]


def _accounts(content: History) -> list[HistoryAccountAnswer]:
    return [
        HistoryAccountAnswer(name=one.name, account_id=one.account_id, rows=one.rows)
        for one in content.accounts
    ]


def _preview(found: HistoryPreview) -> HistoryPreviewAnswer:
    reading = None
    if found.content is not None:
        entries = found.content.entries
        kinds = Counter(one.kind for one in entries)
        first = entries[:ROWS_SHOWN]
        reading = HistoryPreviewReading(
            entries=len(entries),
            transfers=kinds[EntryKind.TRANSFER],
            splits=kinds[EntryKind.SPLIT],
            first_entries=[
                TriedEntryAnswer(
                    **vars(shown),
                    account_id=one.account_id,
                    currency_code=found.totals[one.account_id].currency_code,
                )
                for one, shown in zip(first, _entries(first), strict=True)
            ],
            invalid=_invalid(found.content),
            accounts=_accounts(found.content),
            totals=[
                AccountAnswerTotals(account_id=account_id, totals=totals_answer(totals))
                for account_id, totals in found.totals.items()
            ],
        )
    return HistoryPreviewAnswer(**vars(first_look_answer(found)), reading=reading)


def _names(state: CategoryNamesState, response: Response) -> CategoryNamesAnswer:
    response.headers["ETag"] = revision_out(state.revision)
    return CategoryNamesAnswer(
        revision=state.revision,
        names=[
            CategoryNameAnswer.model_validate(one, from_attributes=True)
            for one in state.names[:MOST_NAMES]
        ],
        names_not_shown=max(0, len(state.names) - MOST_NAMES),
    )


def _proposals(state: ProposalsState, response: Response) -> ProposalsAnswer:
    response.headers["ETag"] = revision_out(state.revision)
    found = state.content
    return ProposalsAnswer(
        revision=state.revision,
        payees=[
            _proposal(one, state.left_out.get(simple_text(one.budget_name), NOTHING_LEFT_OUT))
            for one in found.payees[:MOST_PAYEES]
        ],
        payees_not_shown=max(0, len(found.payees) - MOST_PAYEES),
        names_not_used=[
            NameNotUsedAnswer.model_validate(one, from_attributes=True)
            for one in found.names_not_used[:MOST_SHOWN]
        ],
        names_not_used_not_shown=max(0, len(found.names_not_used) - MOST_SHOWN),
        cash_rows=found.cash_rows,
        cash_payee_missing=found.cash_payee_missing,
        category_names_not_decided=state.names_not_decided,
        files_not_counted=state.files_not_counted,
        renamed=[RenamedAnswer(budget_name=old, name=new) for old, new in state.renamed],
    )


def _proposal(one: Proposal, left_out: LeftOut) -> ProposalAnswer:
    return ProposalAnswer(
        budget_name=one.budget_name,
        name=one.name,
        payee_id=one.payee.id if one.payee else None,
        kind=one.kind,
        ask_each_time=one.ask_each_time,
        rows=one.rows,
        texts=[
            ProposedTextAnswer(
                text=TextToLearn.model_validate(text.text, from_attributes=True),
                names=list(text.names),
                rows=text.rows,
                also_fits=list(text.also_fits[:MOST_SHOWN]),
                also_fits_not_shown=max(0, len(text.also_fits) - MOST_SHOWN),
                is_left_out=left_out.has(text),
            )
            for text in one.texts
        ],
        choices=[
            ProposedChoiceAnswer(
                direction=choice.direction,
                entries=choice.entries,
                type=choice.type,
                category_id=choice.category_id,
                reason=choice.reason,
                suitable_kinds=list(choice.suitable_kinds),
                is_left_out=choice.direction in left_out.directions,
            )
            for choice in one.choices
        ],
        categories=[
            CategoryOfPayeeAnswer(
                category_id=some.category_id,
                entries=some.entries,
                is_left_out=some.category_id in left_out.category_ids,
            )
            for some in one.categories
        ],
        is_recognized=one.is_recognized,
        is_left_out=left_out.is_left_out,
        is_ticked_at_first=is_ticked_at_first(one, left_out),
    )


def _matches(found: AccountMatches) -> AccountMatchesAnswer:
    return AccountMatchesAnswer(
        account_id=found.account_id,
        matched=len(found.matches),
        rows_not_matched=len(found.rows),
        entries_not_matched=len(found.entries),
        rows_not_clear=sum(len(one.rows) for one in found.not_clear),
        entries_not_clear=sum(len(one.entries) for one in found.not_clear),
        rows_outside=found.rows_outside,
        entries_outside=found.entries_outside,
        rows=_rows(found.rows[:MOST_SHOWN]),
        entries=_entries(found.entries[:MOST_SHOWN]),
        not_clear=[
            NotClearAnswer(
                rows=_rows(one.rows[:MOST_SHOWN]), entries=_entries(one.entries[:MOST_SHOWN])
            )
            for one in found.not_clear[:MOST_SHOWN]
        ],
    )


def _rows(rows: Iterable[OpenRow]) -> list[BankRowInHistory]:
    return [
        BankRowInHistory(
            date=one.transaction.date,
            amount=str(one.transaction.amount),
            original_text=one.transaction.original_text,
        )
        for one in rows
    ]


def _entries(entries: Iterable[HistoryEntry]) -> list[EntryInHistory]:
    return [
        EntryInHistory(
            line=one.line,
            date=one.date,
            amount=str(one.amount),
            kind=one.kind,
            payee=one.payee,
            category=one.category,
        )
        for one in entries
    ]
