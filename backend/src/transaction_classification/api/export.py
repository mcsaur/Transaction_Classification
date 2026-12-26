"""The addresses for exporting the open rows (API Specification, section 3.2)."""

from collections.abc import Sequence
from datetime import date
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from transaction_classification.api.payees import YesOrNo
from transaction_classification.api.review import MOST_ROWS, Id
from transaction_classification.api.revisions import revision_in, revision_out
from transaction_classification.api.session import TotalsAnswer
from transaction_classification.application.bank_rows import Totals
from transaction_classification.application.export import (
    ExportCheck,
    ExportChoice,
    Loss,
    StopReason,
    UndecidedReason,
)
from transaction_classification.application.export_file import Entry
from transaction_classification.application.export_names import NameKind
from transaction_classification.application.session import Session
from transaction_classification.application.targets import (
    Capabilities,
    FileFormat,
    Hints,
    TargetNotFoundError,
    TargetProfile,
)


class TargetAnswer(BaseModel):
    """A budget program that files can be written for."""

    key: str
    program: str
    format: FileFormat
    # Versions with a recorded import. Empty: not tested yet.
    tested_versions: list[str]
    accounts_per_file: Literal["one", "many"]
    capabilities: Capabilities
    hints: Hints


class ExportToCheck(BaseModel):
    """What to export. Both days are included."""

    model_config = ConfigDict(extra="forbid")

    target_profile: Annotated[str, Field(min_length=1, max_length=60)]
    # Left out: all accounts with open rows.
    account_ids: Annotated[frozenset[Id], Field(min_length=1, max_length=1000)] | None = None
    from_date: date | None = None
    to_date: date | None = None
    # Export without the undecided rows. They are never written.
    leave_out_undecided: YesOrNo = False

    @model_validator(mode="after")
    def _dates_in_order(self) -> Self:
        if self.from_date and self.to_date and self.from_date > self.to_date:
            message = "the first day is after the last one"
            raise ValueError(message)
        return self


class ExportTotals(TotalsAnswer):
    """The same with the balance of both directions."""

    total: str


class AccountExportAnswer(BaseModel):
    """What happens to the rows of one account."""

    account_id: str
    # Otherwise only a linked transfer with a chosen account changes it.
    is_chosen: bool
    # What changes in the budget. A linked transfer counts in both of its accounts.
    written: ExportTotals
    # By this, the balance in the budget differs from the bank until the rows are exported.
    undecided: ExportTotals
    left_out: ExportTotals
    before_changeover: ExportTotals


class SomeRows(BaseModel):
    """How many rows it is about, and the first of them."""

    rows: int
    row_ids: list[str]


class UndecidedRows(SomeRows):
    """Rows that are never written until the user decides about them."""

    reason: UndecidedReason


class WaitingTransfers(SomeRows):
    """All rows that wait for the other side of a transfer, whatever accounts and days."""

    totals: list[ExportTotals]


class EntryAnswer(BaseModel):
    """An entry that would be written."""

    # Two for a linked transfer with both sides open.
    row_ids: list[str]
    account_id: str
    date: date
    amount: str
    currency_code: str
    payee: str


class UnreadRows(BaseModel):
    """Rows of a file that are not exported: pending at the bank, or not readable."""

    file_id: str
    pending: int
    invalid: int


class ChangedNameAnswer(BaseModel):
    """A name that is written differently. The budget program could add it as a new one."""

    kind: NameKind
    name: str
    written: str
    # For a category: how many others in the file are below it. They change with it.
    below: int


class SameCategoryAnswer(BaseModel):
    """Different categories that would become one in the budget program."""

    written: str
    names: list[str]


class MissingAccountAnswer(BaseModel):
    """An account in the file that is not in the open export of the budget program."""

    written: str
    # The name there, if only case or spaces are different.
    similar: str | None


class MissingAccountsAnswer(BaseModel):
    """The accounts that are not in the open export. Empty: every account is there."""

    # The layout of that export, to say what was compared.
    layout_name: str
    accounts: list[MissingAccountAnswer]


class ExportAnswer(BaseModel):
    """What the export would write, and what stops it."""

    # The state that was checked. The export needs it.
    revision: int
    # Empty: the file can be written.
    stopped_by: list[StopReason]
    entries: int
    # How many of them are linked transfers.
    linked_transfers: int
    accounts: list[AccountExportAnswer]
    undecided: list[UndecidedRows]
    # Entries that are different but have the same number. One of each group must be left out.
    same_numbers: list[list[EntryAnswer]]
    files_not_ready: list[str]
    unread_rows: list[UnreadRows]
    waiting_transfers: WaitingTransfers
    # Open rows of other accounts or days.
    not_chosen: int
    losses: list[Loss]
    without_category: SomeRows
    # Entries that a program which compares the content could take for one.
    entries_alike: int
    # Each name once: accounts, then payees, then the categories to rename.
    changed_names: list[ChangedNameAnswer]
    # Entries whose note is not exactly the text of the bank.
    changed_notes: int
    same_categories: list[SameCategoryAnswer]
    # Accounts that the budget program would take for one, as groups of IDs.
    same_accounts: list[list[str]]
    # Accounts that get a linked transfer, although the file cannot name them.
    accounts_not_writable: list[str]
    # Does not stop the export: an account without entries can be missing there. None: nothing
    # to compare, because no such export is open or the file names no accounts.
    accounts_not_in_budget: MissingAccountsAnswer | None


# For the contract. The file is not JSON, so FastAPI cannot describe it.
_FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "The file. The program keeps no copy",
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        "headers": {
            "Content-Disposition": {
                "description": "The name of the file",
                "schema": {"type": "string"},
            },
            "X-TC-Transactions": {
                "description": "How many entries are in the file",
                "schema": {"type": "integer"},
            },
            "X-TC-Transfers": {
                "description": "How many of them are linked transfers",
                "schema": {"type": "integer"},
            },
        },
    }
}


def export_routes(session: Session, targets: Sequence[TargetProfile]) -> APIRouter:
    """Return the addresses for the export."""
    routes = APIRouter()
    by_key = {one.key: one for one in targets}

    def choice(wanted: ExportToCheck) -> ExportChoice:
        if (target := by_key.get(wanted.target_profile)) is None:
            raise TargetNotFoundError
        return ExportChoice(
            target,
            wanted.account_ids,
            wanted.from_date,
            wanted.to_date,
            wanted.leave_out_undecided,
        )

    @routes.get("/target-profiles")
    def list_target_profiles() -> list[TargetAnswer]:
        """Return the budget programs that files can be written for."""
        return [
            TargetAnswer(
                key=one.key,
                program=one.program,
                format=one.format,
                tested_versions=list(one.tested_versions),
                accounts_per_file=one.options.accounts_per_file,
                capabilities=one.capabilities,
                hints=one.hints,
            )
            for one in targets
        ]

    @routes.post("/session/export-preview")
    def preview_export(wanted: ExportToCheck, response: Response) -> ExportAnswer:
        """Say what would be written, and what stops it. Changes and writes nothing."""
        found = session.check_export(choice(wanted))
        response.headers["ETag"] = revision_out(found.revision)
        return _answer(found)

    @routes.post("/session/export", response_class=Response, responses=_FILE)
    def export(wanted: ExportToCheck, if_match: Annotated[str, Header()]) -> Response:
        """Return the file, exactly as the preview with this revision described it."""
        file = session.export(choice(wanted), revision_in(if_match))
        return Response(
            file.content,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{file.name}"',
                "X-TC-Transactions": str(file.entries),
                "X-TC-Transfers": str(file.linked_transfers),
            },
        )

    return routes


def _answer(found: ExportCheck) -> ExportAnswer:
    return ExportAnswer(
        revision=found.revision,
        stopped_by=list(found.stopped_by),
        entries=len(found.entries),
        linked_transfers=sum(one.to_account_id is not None for one in found.entries),
        accounts=[
            AccountExportAnswer(
                account_id=one.account_id,
                is_chosen=one.is_chosen,
                written=_totals(one.written),
                undecided=_totals(one.undecided),
                left_out=_totals(one.left_out),
                before_changeover=_totals(one.before_changeover),
            )
            for one in found.accounts
        ],
        undecided=[
            UndecidedRows(reason=reason, **_some(ids).model_dump())
            for reason, ids in found.undecided.items()
        ],
        same_numbers=[[_entry(one) for one in group] for group in found.same_numbers],
        files_not_ready=list(found.files_not_ready),
        unread_rows=[
            UnreadRows(file_id=one.id, pending=one.pending, invalid=one.invalid)
            for one in found.files_with_unread_rows
        ],
        waiting_transfers=WaitingTransfers(
            totals=[_totals(one) for one in found.waiting],
            **_some(found.waiting_ids).model_dump(),
        ),
        not_chosen=found.not_chosen,
        losses=list(found.losses),
        without_category=_some(found.without_category),
        entries_alike=found.entries_alike,
        changed_names=[
            ChangedNameAnswer(kind=one.kind, name=one.name, written=one.written, below=one.below)
            for one in found.names.changed
        ],
        changed_notes=found.names.changed_notes,
        same_categories=[
            SameCategoryAnswer(written=one.written, names=list(one.names))
            for one in found.names.same_categories
        ],
        same_accounts=[list(ids) for ids in found.names.same_accounts],
        accounts_not_writable=list(found.names.accounts_not_writable),
        accounts_not_in_budget=(
            None
            if (missing := found.names.accounts_not_in_budget) is None
            else MissingAccountsAnswer(
                layout_name=missing.layout_name,
                accounts=[
                    MissingAccountAnswer(written=one.written, similar=one.similar)
                    for one in missing.accounts
                ],
            )
        ),
    )


def _some(row_ids: Sequence[str]) -> SomeRows:
    # As many as the page can ask for at once.
    return SomeRows(rows=len(row_ids), row_ids=list(row_ids[:MOST_ROWS]))


def _entry(entry: Entry) -> EntryAnswer:
    return EntryAnswer(
        row_ids=list(entry.row_ids),
        account_id=entry.account_id,
        date=entry.date,
        amount=str(entry.amount),
        currency_code=entry.currency_code,
        payee=entry.payee,
    )


def _totals(found: Totals) -> ExportTotals:
    return ExportTotals(
        currency_code=found.currency_code,
        transactions=found.transactions,
        money_in=str(found.money_in),
        money_out=str(found.money_out),
        total=str(found.money_in + found.money_out),
    )
