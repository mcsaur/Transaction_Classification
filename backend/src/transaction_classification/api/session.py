"""Opens, shows and closes bank files. Nothing from them is ever written or logged."""

from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any, Self
from urllib.parse import unquote

from fastapi import APIRouter, Header, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from transaction_classification.api.payees import AliasToAdd, new_alias
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.application.bank_rows import Totals
from transaction_classification.application.mapping import ROWS_SHOWN, Draft, FirstLook, Preview
from transaction_classification.application.reading import (
    MAX_FILE_BYTES,
    MAX_ROWS,
    Delimiter,
    Encoding,
    FileProblem,
    FileRefusedError,
    ReadOptions,
    RowProblem,
)
from transaction_classification.application.row_payees import PayeesInUse, RowGroup
from transaction_classification.application.session import FileState, Session, SessionState
from transaction_classification.core.payees import PayeeReason, RowPayee, TextMatch
from transaction_classification.core.transactions import BankTransaction
from transaction_classification.core.types import (
    Direction,
    PatternField,
    PatternTest,
    SuggestedKind,
    TransactionType,
    TypeSource,
)
from transaction_classification.core.values import DateFormat, DecimalCharacter, ValueProblem

MAX_NAME_LENGTH = 255
FIRST_TRANSACTIONS = 10

# The bytes are read from the request itself. A form upload would write them to a temporary file.
CSV_BODY: dict[str, object] = {
    "requestBody": {
        "required": True,
        "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
    }
}


def _file_name(encoded: str) -> str:
    try:
        name = unquote(encoded, errors="strict")
    except UnicodeDecodeError:
        name = ""
    if not 0 < len(name) <= MAX_NAME_LENGTH or not name.isprintable():
        raise PydanticCustomError("not_a_file_name", "This is not a usable file name.")
    return name


FileName = Annotated[str, Header(), AfterValidator(_file_name)]


class TotalsAnswer(BaseModel):
    """What some transactions add up to. Amounts are exact texts; money out is negative."""

    currency_code: str
    transactions: int
    money_in: str
    money_out: str


class FileReading(BaseModel):
    """What the program made of a file. Every row is in one of the three counts."""

    totals: TotalsAnswer
    # Part of the transactions that an earlier open file of this account has already.
    already_open: int
    # The rows of this file that stop the export. A row in two files counts for both.
    undecided: int
    skipped: int
    invalid: int
    first_date: date | None
    last_date: date | None


class LayoutChoice(BaseModel):
    """A layout that fits a file."""

    key: str
    name: str


class FileAnswer(BaseModel):
    """An open file. It has no reading until it has a layout and an account."""

    id: str
    name: str
    # None until the file has a layout.
    profile_key: str | None
    profile_name: str | None
    # Without a layout: the layouts that fit, if several do. Otherwise none fits yet.
    layout_choices: list[LayoutChoice]
    account_id: str | None
    # Other accounts for which the same content is open. One of them is probably wrong.
    also_open_for: list[str]
    # How many decisions are lost if this file is closed or gets another account.
    own_decisions: int
    reading: FileReading | None


class AccountAnswerTotals(BaseModel):
    """All open files of one account together, with each transaction once."""

    account_id: str
    totals: TotalsAnswer


class AccountRowsAnswer(BaseModel):
    """How many rows of an account it is about."""

    account_id: str
    rows: int


class RowCountsAnswer(BaseModel):
    """How far the user is with all open rows, each counted once. A transfer is two rows."""

    # Rows that stop the export: they need review, are marked as unknown, or wait for the other
    # side of a transfer.
    undecided: int
    # Rows that would be exported. Rows that are left out, or from before the changeover date of
    # their account, are in neither count.
    decided: int
    # Rows that two or more files of an account contain, whatever their state.
    in_several_files: int
    # Those of the decided rows that were never in a saved file, for any budget program. Only
    # accounts with such rows.
    not_saved: list[AccountRowsAnswer]
    # Those that are in a saved file, but were changed since.
    changed_after_saving: list[AccountRowsAnswer]
    # Rows in a saved file that were left out or marked as unknown since. A new file for their
    # account and day ends this.
    left_out_after_saving: list[AccountRowsAnswer]
    unknown_after_saving: list[AccountRowsAnswer]


class SessionAnswer(BaseModel):
    """Everything that is open. Every change answers with the new state."""

    revision: int
    files: list[FileAnswer]
    accounts: list[AccountAnswerTotals]
    rows: RowCountsAnswer
    # The file name of the open export of a budget program. null: none is open.
    history_name: str | None


class TypePatternAnswer(BaseModel):
    """The pattern of the layout that decided the type. It contains no text of the row."""

    field: PatternField
    op: PatternTest
    value: str
    direction: Direction | None
    # Whether the layout suggests to ask about a new payee of such a row each time.
    ask_each_time: bool
    # The kind that the layout suggests for a new payee. It never decides a payee.
    suggested_kind: SuggestedKind | None


class TypeReasonAnswer(BaseModel):
    """Why a row has its type. The page writes it as a sentence."""

    source: TypeSource
    # Which way the money moved; none for a zero amount.
    direction: Direction | None
    # Only when a pattern decided.
    pattern: TypePatternAnswer | None


class PayeeCandidate(BaseModel):
    """A payee that fits a row."""

    id: str
    name: str


class PayeeTextAnswer(BaseModel):
    """The text of the user that decided. Without a bank, it is for all banks."""

    match: TextMatch
    text: str
    institution: str | None


class RowPayeeAnswer(BaseModel):
    """The payee of a row and why. The page writes the reason as a sentence."""

    reason: PayeeReason
    # One: the payee. Several: the user chooses. None: there is no payee yet.
    candidates: list[PayeeCandidate]
    # Only when a text decided or several payees share it.
    text: PayeeTextAnswer | None


class TransactionAnswer(BaseModel):
    """A row as the bank wrote it, with its type."""

    line: int
    date: date
    amount: str
    currency_code: str
    original_text: str
    # What payees are recognized by.
    cleaned_text: str
    type: TransactionType
    type_reason: TypeReasonAnswer
    # None while a layout is only tried.
    payee: RowPayeeAnswer | None


class InvalidRowAnswer(BaseModel):
    """A row that cannot be used, and why."""

    line: int
    problem: RowProblem | ValueProblem
    column: str | None


class FileRows(BaseModel):
    """The rows of a file that help to check it."""

    first_transactions: list[TransactionAnswer]
    # Lines that are still pending at the bank.
    skipped: list[int]
    invalid: list[InvalidRowAnswer]


class FileChange(BaseModel):
    """What to change in an open file. Whatever is left out stays as it is."""

    model_config = ConfigDict(extra="forbid")

    # Only for a file without a layout. The layout must fit the file.
    profile_key: Annotated[str | None, Field(min_length=1, max_length=60)] = None
    account_id: Annotated[str | None, Field(min_length=1, max_length=100)] = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.profile_key is None and self.account_id is None:
            raise ValueError("nothing to change")
        return self


class FileDraft(BaseModel):
    """What the layouts of all files have in common, as far as the user has described it."""

    model_config = ConfigDict(extra="forbid")

    encoding: Encoding = "utf-8"
    delimiter: Delimiter = ","
    decimal_character: DecimalCharacter = "."
    lines_before_header: Annotated[int, Field(ge=0, le=50)] = 0
    # As in a layout (Import Profiles, section 7). They are checked in the answer, not here.
    columns: dict[str, Any] | None = None

    @property
    def read_options(self) -> ReadOptions:
        """Return what the reader needs to know."""
        return ReadOptions(self.delimiter, self.encoding, self.lines_before_header)


class LayoutDraft(FileDraft):
    """A layout as far as the user has described it."""

    type_patterns: list[dict[str, Any]] = []
    type_fallback: dict[str, Any] | None = None


class SourceRowAnswer(BaseModel):
    """A row as it is in the file, one value for each column of the header."""

    line: int
    values: list[str]


class LayoutProblemAnswer(BaseModel):
    """Why the draft is not a usable layout yet."""

    field: str
    code: str
    message: str


class TypeCount(BaseModel):
    """How many transactions have a type."""

    type: TransactionType
    transactions: int


class PatternUseAnswer(BaseModel):
    """What a type pattern of the draft does in the file."""

    # Transactions that fit, whichever pattern decides them.
    fits: int
    # Those that it decides, because no earlier pattern fits.
    decides: int


class PreviewReading(BaseModel):
    """What the draft makes of the rows. Only for a usable layout and a file with an account."""

    totals: TotalsAnswer
    skipped: int
    invalid: int
    first_transactions: list[TransactionAnswer]
    invalid_rows: list[InvalidRowAnswer]
    # Only the types that occur.
    types: list[TypeCount]
    # One for each pattern of the draft, in its order.
    patterns: list[PatternUseAnswer]


class FirstLookAnswer(BaseModel):
    """What a file looks like when it is read as a draft says."""

    # Why the file cannot be read like this at all. Then everything else is empty.
    problem: FileProblem | None
    header: list[str]
    first_rows: list[SourceRowAnswer]
    rows: int
    unreadable: int
    empty_lines: int
    # Column names by role.
    suggested: dict[str, str]
    # The date formats in which every date is valid. With several, the user chooses.
    date_formats: list[DateFormat]
    no_header: bool
    # The different values of the columns that have fixed words, at most 50, by role.
    values: dict[str, list[str]]
    layout_problems: list[LayoutProblemAnswer]


class PreviewAnswer(FirstLookAnswer):
    """What a draft makes of a file. Nothing was saved or changed."""

    reading: PreviewReading | None


class NameAnswer(BaseModel):
    """A cleaned text and how many open rows have it, each transaction once."""

    name: str
    rows: int


class NameThatFitsAnswer(NameAnswer):
    """A name that a tried text fits."""

    # The names of the other payees that have these rows now. Several: the user decides.
    payees: list[str]


class NameWithoutPayeeAnswer(NameAnswer):
    """A name that the user could add as a payee, or to one."""

    # The banks of the accounts with these rows. null: an account without a bank name.
    institutions: list[str | None]
    # The name that the bank itself gives most often, without the city, for a new payee. null for
    # people.
    suggested_payee: str | None
    # Rows that need no payee if they are paired as a transfer between own accounts.
    possible_transfers: int
    # Whether the bank's layout suggests to ask about this payee each time.
    ask_each_time: bool
    # The kind that the bank's layout suggests for a new payee.
    suggested_kind: SuggestedKind | None


class ReasonCount(BaseModel):
    """How many open rows have a payee, or none, for this reason."""

    reason: PayeeReason
    rows: int


class NamesAnswer(BaseModel):
    """The names in the open files that no payee has, the most frequent first."""

    names: list[NameWithoutPayeeAnswer]
    names_not_shown: int
    # Of all open rows. Only the reasons that occur.
    reasons: list[ReasonCount]
    # Open files whose rows are not counted, because they have no account or no layout yet.
    files_not_counted: int


class TextToTry(AliasToAdd):
    """An identifying text that is not saved."""

    # None: for a new payee.
    payee_id: Annotated[str | None, Field(min_length=1, max_length=100)] = None
    # The text of this payee that it would replace.
    alias_id: Annotated[str | None, Field(min_length=1, max_length=100)] = None
    # The rows that the user corrects. The answer counts only the others.
    row_ids: Annotated[
        frozenset[Annotated[str, Field(min_length=1, max_length=100)]], Field(max_length=MAX_ROWS)
    ] = frozenset()


class TakenRows(BaseModel):
    """Rows that would leave another payee."""

    payee_id: str
    payee_name: str
    rows: int


class SharedStartAnswer(BaseModel):
    """A start that the tried name shares with other names, for example without a branch number."""

    text: str
    # Other names in the open files that no payee has and that start with it.
    other_names: int


class TrialAnswer(BaseModel):
    """What a text would do to the open rows. Nothing was saved or changed."""

    fits: int
    # Of those that fit. Another text decides the others, because it is for this bank or longer.
    decides: int
    # Of those that fit: rows that stay cash, because only the text "contains" fits them.
    stays_cash: int
    # Of those that fit: rows for which a text of another payee would fit equally well.
    goes_to_review: int
    # The names of all rows that fit, the most frequent first.
    names: list[NameThatFitsAnswer]
    names_not_shown: int
    takes_from: list[TakenRows]
    # How many of row_ids would not get the payee. Then a choice for them is refused.
    chosen_not_recognized: int
    # Only for a whole name, and only if other names share its start.
    shared_start: SharedStartAnswer | None
    files_not_counted: int


def session_routes(session: Session) -> APIRouter:
    """Return the addresses for the open files."""
    routes = APIRouter()

    @routes.get("/session")
    def get_session(response: Response) -> SessionAnswer:
        return session_answer(session.state(), response)

    @routes.delete("/session")
    def finish_session(if_match: Annotated[str, Header()], response: Response) -> SessionAnswer:
        return session_answer(session.finish(revision_in(if_match)), response)

    @routes.post("/session/files", status_code=201, openapi_extra=CSV_BODY)
    async def open_file(
        request: Request, x_file_name: FileName, response: Response
    ) -> SessionAnswer:
        content = await read_body(request)
        # In another thread, so that other requests are answered in the meantime.
        return session_answer(await run_in_threadpool(session.open, x_file_name, content), response)

    @routes.get("/session/files/{file_id}")
    def get_file_rows(file_id: str) -> FileRows:
        file = session.file(file_id)
        content = file.content
        if content is None or file.account_id is None:
            return FileRows(first_transactions=[], skipped=[], invalid=[])
        payees = session.payees_in_use()
        return FileRows(
            first_transactions=[
                transaction_answer(
                    one, payee_answer(payees, payees.of(RowGroup.of(file.account_id, one)))
                )
                for one in content.transactions[:FIRST_TRANSACTIONS]
            ],
            skipped=list(content.skipped),
            invalid=[
                InvalidRowAnswer(line=one.line, problem=one.problem, column=one.column)
                for one in content.invalid
            ],
        )

    @routes.patch("/session/files/{file_id}")
    def change_file(
        file_id: str, change: FileChange, if_match: Annotated[str, Header()], response: Response
    ) -> SessionAnswer:
        state = session.change(
            file_id,
            revision_in(if_match),
            profile_key=change.profile_key,
            account_id=change.account_id,
        )
        return session_answer(state, response)

    @routes.post("/session/files/{file_id}/preview")
    def preview_layout(file_id: str, draft: LayoutDraft) -> PreviewAnswer:
        tried = Draft(
            draft.read_options,
            draft.decimal_character,
            draft.columns,
            draft.type_patterns,
            draft.type_fallback,
        )
        return _preview(session.preview(file_id, tried))

    @routes.delete("/session/files/{file_id}")
    def close_file(
        file_id: str, if_match: Annotated[str, Header()], response: Response
    ) -> SessionAnswer:
        return session_answer(session.close(file_id, revision_in(if_match)), response)

    @routes.get("/session/names-without-payee")
    def get_names_without_payee() -> NamesAnswer:
        found = session.names_without_payee()
        return NamesAnswer(
            names=[
                NameWithoutPayeeAnswer(
                    name=one.name,
                    rows=one.rows,
                    institutions=list(one.institutions),
                    suggested_payee=one.suggested_payee,
                    possible_transfers=one.possible_transfers,
                    ask_each_time=one.asks_each_time,
                    suggested_kind=one.suggested_kind,
                )
                for one in found.names
            ],
            names_not_shown=found.names_not_shown,
            reasons=[
                ReasonCount(reason=one, rows=found.reasons[one])
                for one in PayeeReason
                if one in found.reasons
            ],
            files_not_counted=found.files_not_counted,
        )

    # The text is in the body, because an address can be kept in the history of the browser.
    @routes.post("/session/try-text")
    def try_text(text: TextToTry) -> TrialAnswer:
        """Say what a text would do to the open rows. Saves and changes nothing."""
        trial = session.try_text(new_alias(text), text.payee_id, text.alias_id, text.row_ids)
        return TrialAnswer(
            fits=trial.fits,
            decides=trial.decides,
            stays_cash=trial.stays_cash,
            goes_to_review=trial.goes_to_review,
            names=[
                NameThatFitsAnswer(name=one.name, rows=one.rows, payees=list(one.payees))
                for one in trial.names
            ],
            names_not_shown=trial.names_not_shown,
            takes_from=[
                TakenRows(payee_id=one.payee_id, payee_name=one.name, rows=one.rows)
                for one in trial.takes_from
            ],
            chosen_not_recognized=trial.chosen_not_recognized,
            shared_start=trial.shared_start
            and SharedStartAnswer(
                text=trial.shared_start.text, other_names=trial.shared_start.other_names
            ),
            files_not_counted=trial.files_not_counted,
        )

    return routes


async def read_body(request: Request) -> bytes:
    """Return the file. Never keeps more than the limit, whatever is sent."""
    content = bytearray()
    too_large = False
    async for part in request.stream():
        too_large = too_large or len(content) + len(part) > MAX_FILE_BYTES
        if too_large:
            # Keeps nothing, but receives the rest. Browsers do not show an answer that comes
            # before they have sent everything.
            content.clear()
        else:
            content += part
    if too_large:
        raise FileRefusedError(FileProblem.FILE_TOO_LARGE)
    return bytes(content)


def _by_account(rows: Mapping[str, int]) -> list[AccountRowsAnswer]:
    return [AccountRowsAnswer(account_id=one, rows=count) for one, count in rows.items()]


def session_answer(state: SessionState, response: Response) -> SessionAnswer:
    """Return everything that is open, with its revision."""
    response.headers["ETag"] = revision_out(state.revision)
    return SessionAnswer(
        revision=state.revision,
        files=[_file(one) for one in state.files],
        accounts=[
            AccountAnswerTotals(account_id=account_id, totals=totals_answer(totals))
            for account_id, totals in state.accounts.items()
        ],
        rows=RowCountsAnswer(
            undecided=state.rows.undecided,
            decided=state.rows.decided,
            in_several_files=state.rows_in_several_files,
            not_saved=_by_account(state.rows.not_saved),
            changed_after_saving=_by_account(state.rows.changed),
            left_out_after_saving=_by_account(state.rows.left_out),
            unknown_after_saving=_by_account(state.rows.marked_unknown),
        ),
        history_name=state.history_name,
    )


def _file(state: FileState) -> FileAnswer:
    file, content = state.file, state.file.content
    reading = None
    if content is not None and state.totals is not None:
        dates = [one.date for one in content.transactions]
        reading = FileReading(
            totals=totals_answer(state.totals),
            already_open=state.already_open,
            undecided=state.undecided,
            skipped=len(content.skipped),
            invalid=len(content.invalid),
            first_date=min(dates, default=None),
            last_date=max(dates, default=None),
        )
    return FileAnswer(
        id=file.id,
        name=file.name,
        profile_key=file.profile and file.profile.key,
        profile_name=file.profile and file.profile.name,
        layout_choices=[LayoutChoice(key=one.key, name=one.name) for one in file.choices],
        account_id=file.account_id,
        also_open_for=list(state.also_open_for),
        own_decisions=state.own_decisions,
        reading=reading,
    )


def _preview(found: Preview) -> PreviewAnswer:
    reading = None
    if found.content is not None and found.totals is not None:
        content = found.content
        reading = PreviewReading(
            totals=totals_answer(found.totals),
            skipped=len(content.skipped),
            invalid=len(content.invalid),
            first_transactions=[
                transaction_answer(one) for one in content.transactions[:ROWS_SHOWN]
            ],
            invalid_rows=[
                InvalidRowAnswer(line=one.line, problem=one.problem, column=one.column)
                for one in content.invalid
            ],
            types=[TypeCount(type=one, transactions=times) for one, times in found.types.items()],
            patterns=[
                PatternUseAnswer(fits=one.fits, decides=one.decides) for one in found.pattern_uses
            ],
        )
    return PreviewAnswer(**vars(first_look_answer(found)), reading=reading)


def first_look_answer(found: FirstLook) -> FirstLookAnswer:
    """Return what can be said about a file before its layout is complete."""
    return FirstLookAnswer(
        problem=found.problem,
        header=list(found.header),
        first_rows=[
            SourceRowAnswer(line=row.line, values=list(row.values)) for row in found.first_rows
        ],
        rows=found.rows,
        unreadable=found.unreadable,
        empty_lines=found.empty_lines,
        suggested=found.suggested,
        date_formats=list(found.date_formats),
        no_header=found.no_header,
        values={role: list(values) for role, values in found.values.items()},
        layout_problems=[
            LayoutProblemAnswer(field=one.field, code=one.code, message=one.message)
            for one in found.layout_problems
        ],
    )


def payee_answer(payees: PayeesInUse, found: RowPayee) -> RowPayeeAnswer:
    """Return the payee of a row with the names of the candidates."""
    return RowPayeeAnswer(
        reason=found.reason,
        candidates=[PayeeCandidate(id=one, name=payees.names[one]) for one in found.candidates],
        text=found.text
        and PayeeTextAnswer(
            match=found.text.match, text=found.text.text, institution=found.text.bank
        ),
    )


def transaction_answer(
    one: BankTransaction, payee: RowPayeeAnswer | None = None
) -> TransactionAnswer:
    """Return a transaction as the page shows it."""
    decision = one.type_decision
    pattern = decision.pattern
    return TransactionAnswer(
        line=one.line,
        date=one.date,
        amount=str(one.amount),
        currency_code=one.currency_code,
        original_text=one.original_text,
        cleaned_text=one.cleaned_text,
        type=decision.type,
        type_reason=TypeReasonAnswer(
            source=decision.source,
            direction=decision.direction,
            pattern=pattern
            and TypePatternAnswer(
                field=pattern.field,
                op=pattern.test,
                value=pattern.value,
                direction=pattern.direction,
                ask_each_time=pattern.asks_each_time,
                suggested_kind=pattern.suggested_kind,
            ),
        ),
        payee=payee,
    )


def totals_answer(totals: Totals) -> TotalsAnswer:
    """Return the sums as exact texts."""
    return TotalsAnswer(
        currency_code=totals.currency_code,
        transactions=totals.transactions,
        money_in=str(totals.money_in),
        money_out=str(totals.money_out),
    )
