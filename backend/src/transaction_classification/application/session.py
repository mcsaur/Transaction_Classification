"""The open bank files. They exist only in memory and only until the program ends (FR-039)."""

import threading
import uuid
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from transaction_classification.application.bank_categories import (
    OpenBankCategories,
    count_bank_categories,
)
from transaction_classification.application.bank_rows import (
    BankFile,
    Totals,
    add_up,
    to_transactions,
)
from transaction_classification.application.categories import Merged
from transaction_classification.application.decisions import (
    Action,
    ConfirmedRowsUseItError,
    Correction,
    Decisions,
    NothingToUndoError,
    Place,
    RowNotCompleteError,
    RowNotFoundError,
)
from transaction_classification.application.export import (
    ExportCheck,
    ExportChoice,
    ExportStoppedError,
    FileInExport,
    RowCounts,
    check_export,
    count_rows,
)
from transaction_classification.application.export_file import (
    ExportedFile,
    FileWriter,
    file_name,
    write_file,
)
from transaction_classification.application.export_names import BudgetExport
from transaction_classification.application.history import (
    History,
    HistoryAlreadyOpenError,
    HistoryLayout,
    HistoryWithoutLayoutError,
    NameKey,
    account_names,
    name_key,
    read_history,
)
from transaction_classification.application.history_categories import (
    NameAction,
    NameChoice,
    NameInBudget,
    WantedChoice,
    check_choices,
    names_in_budget,
)
from transaction_classification.application.history_mapping import (
    HistoryDraft,
    HistoryPreview,
    preview_history,
)
from transaction_classification.application.history_matches import AccountMatches, match_history
from transaction_classification.application.history_proposals import (
    KnownSettings,
    LeftOut,
    Proposals,
    WantedLeftOut,
    WantedPayee,
    check_approval,
    check_left_out,
    propose,
)
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.mapping import Draft, Preview, preview
from transaction_classification.application.payee_defaults import (
    PayeeDefault,
    PayeeDefaultChange,
    PayeeDefaultNotFoundError,
    RowChanges,
    SavedChoice,
)
from transaction_classification.application.payees import NewAlias, PayeeNotFoundError
from transaction_classification.application.profiles import (
    FileLayout,
    ImportProfile,
    matching_profiles,
)
from transaction_classification.application.reading import (
    MAX_ROWS,
    FileProblem,
    FileReader,
    FileRefusedError,
    SourceFile,
)
from transaction_classification.application.remember import Remember, choice_to_save
from transaction_classification.application.replay import FoundPayee, Replay, find_payees, replay
from transaction_classification.application.review import OpenRow, Review, ReviewRow, review
from transaction_classification.application.row_payees import (
    NamesWithoutPayee,
    PayeesInUse,
    RowGroup,
    TextTrial,
    names_without_payee,
    try_text,
)
from transaction_classification.application.saved_rows import RowsNow, SavedRows
from transaction_classification.application.settings import Currency, OldRevisionError, Settings
from transaction_classification.application.suggestions import PayeeSuggestions
from transaction_classification.application.targets import FileFormat, LinkedTransfers
from transaction_classification.application.transfers import (
    NumberedTransfer,
    SaidOtherSide,
    TransferAction,
    Transfers,
)
from transaction_classification.core.brands import BrandFinder
from transaction_classification.core.choices import ChoiceEffect
from transaction_classification.core.cleanup import simple_text
from transaction_classification.core.numbers import row_number
from transaction_classification.core.review import RowState
from transaction_classification.core.rules import RuleEffect
from transaction_classification.core.same_rows import RowKey, row_keys
from transaction_classification.core.transactions import BankTransaction


class FileNotOpenError(Exception):
    """This file is not open, or not any more."""


class AccountCannotBeUsedError(Exception):
    """The account does not exist, is switched off, or has no bank files."""


class FilesAreOpenError(Exception):
    """Stopping would discard open files, and the user has not agreed to that."""


class LayoutAlreadyChosenError(Exception):
    """The file has a layout. To read it with another one, it is opened again."""


class LayoutDoesNotFitError(Exception):
    """The header of the file is not the one of this layout, or the layout is switched off."""


@dataclass(frozen=True)
class OpenFile:
    """A bank file in memory. repr() shows nothing that comes from the file.

    Without a layout, the file is kept as it is, so that it can be read in another way. Once it
    has a layout, only what it contains is kept.
    """

    id: str
    name: str = field(repr=False)
    profile: ImportProfile | None = field(repr=False)
    source: SourceFile | None = field(repr=False)
    # How many rows count towards the limit of the session. Without a layout, every line.
    lines: int = 0
    content_as_sent: bytes | None = field(default=None, repr=False)
    # Without a layout: the layouts that fit, if several do. The user chooses one.
    choices: tuple[ImportProfile, ...] = field(default=(), repr=False)
    # Only with an account: its currency is needed to read the amounts.
    account_id: str | None = None
    currency: Currency | None = None
    content: BankFile | None = field(default=None, repr=False)
    keys: tuple[RowKey, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class FileState:
    """An open file and what it adds to the session."""

    file: OpenFile
    # Of the whole file. None without an account.
    totals: Totals | None
    # How many of them an earlier open file of the same account contains already.
    already_open: int
    # How many rows of the whole file stop an export.
    undecided: int
    # Other accounts for which the same content is open. One of them is probably wrong (FIN-08).
    also_open_for: tuple[str, ...]
    # Of rows that no other open file contains. Closing the file or another account loses them.
    own_decisions: int


@dataclass(frozen=True)
class SessionState:
    """Everything that is open at one moment."""

    revision: int
    files: tuple[FileState, ...]
    # By account, with each transaction once.
    accounts: dict[str, Totals]
    rows: RowCounts
    # Rows that two or more files of an account contain.
    rows_in_several_files: int
    # The name of the open export of a budget program, if there is one.
    history_name: str | None = field(repr=False)


@dataclass(frozen=True)
class Done:
    """What a decision or undoing did."""

    revision: int
    rows: int
    undo_steps: int
    # Rows that went back to review, because their payee or category was deleted.
    returned: int = 0
    # Other rows that a new "always" choice made ready.
    became_ready: int = 0
    # Refunds that were ready, but what they pay back has another category than the choice now.
    refunds_back: int = 0
    # After undoing: the choice that was saved with the step and is still there.
    undone_choice: SavedChoice | None = None


@dataclass(frozen=True)
class NumberedRow:
    """A transaction with its number. repr() shows only where it is, never what it contains."""

    # What the page calls the row.
    row_id: str
    file_id: str
    account_id: str
    transaction: BankTransaction
    number: str = field(repr=False)


@dataclass(frozen=True)
class OpenHistory:
    """An export of a budget program in memory. repr() shows nothing that comes from the file.

    Without a layout, the file is kept as it is, as for a bank file.
    """

    name: str = field(repr=False)
    layout: HistoryLayout | None = field(repr=False)
    source: SourceFile | None = field(repr=False)
    # How many rows count towards the limit of the session. Without a layout, every line.
    lines: int
    content_as_sent: bytes | None = field(default=None, repr=False)
    # Without a layout: the layouts that fit, if several do. The user chooses one.
    choices: tuple[HistoryLayout, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class HistoryState:
    """The open export and what it contains for the accounts and bank files of this moment.

    It contains nothing until the export has a layout.
    """

    revision: int
    file: OpenHistory
    content: History
    matches: tuple[AccountMatches, ...]
    # Bank files that are not compared, because they have no account or layout yet.
    files_not_counted: int
    # Category names for which the user has made a choice. Closing the export forgets them.
    names_decided: int


@dataclass(frozen=True)
class CategoryNamesState:
    """The category names of the open export, with the choices so far."""

    revision: int
    names: tuple[NameInBudget, ...]


@dataclass(frozen=True)
class ProposalsState:
    """What could be learned from the open export now."""

    revision: int
    content: Proposals
    # Category names without a choice so far. Their entries teach no category yet.
    names_not_decided: int
    # Bank files that are not compared, because they have no account or layout yet.
    files_not_counted: int
    # What the user left out, by the name in the budget as names are compared.
    left_out: Mapping[str, LeftOut]
    # Payees that got another name here: the one in the budget, and the one now.
    renamed: tuple[tuple[str, str], ...] = field(repr=False)


@dataclass(frozen=True)
class ReplayState:
    """How good the program would have been, and for which state of the session."""

    revision: int
    content: Replay
    # Bank files that are not compared, because they have no account or layout yet.
    files_not_counted: int
    # The payees that caused rows that are ready and wrong, and where they are now.
    wrong_payees: tuple[FoundPayee, ...]


@dataclass(frozen=True)
class Learned:
    """What was saved from a budget, and what that did to the open rows."""

    revision: int
    new_payees: int
    texts: int
    choices: int
    possible_categories: int
    rows: RowChanges


class Session:
    """The working session of one running program. Several requests can use it at once."""

    def __init__(
        self,
        settings: Settings,
        reader: FileReader,
        layouts: Layouts,
        writers: Mapping[FileFormat, FileWriter],
        brands: BrandFinder | None = None,
    ) -> None:
        """Start without files. Without brands, only saved payees are suggested."""
        self._brands = brands
        self._settings = settings
        self._reader = reader
        self.writers = writers
        self.layouts = layouts
        self._files: dict[str, OpenFile] = {}
        self._history: OpenHistory | None = None
        # What the user decided about its category names.
        self._name_choices: dict[NameKey, NameChoice] = {}
        # What the user approved of the export so far. The keys are names of the budget as names
        # are compared: the payee that each one became, those that got another name with their
        # spelling in the budget, and what was left out.
        self._became: dict[str, str] = {}
        self._renamed: dict[str, str] = {}
        self._left_out: dict[str, LeftOut] = {}
        # Grows with every change and never starts again, also not after finish().
        # The changes of the settings are added, see _current().
        self._revision = 1
        # What the page calls each open row. Kept as long as an open file contains the row.
        self._row_ids: dict[Place, str] = {}
        self._decisions = Decisions()
        self._saved = SavedRows()
        # By ID, until the program stops. The page can bring them back.
        self._deleted_choices: dict[str, PayeeDefault] = {}
        # Until something changes, because the page asks for one part after another.
        self._review: Review | None = None
        self._lock = threading.RLock()

    def state(self) -> SessionState:
        """Return what is open."""
        with self._lock:
            # Before the settings are read, as in review().
            revision, counts = self._current(), RowCounts(undecided_ids=frozenset(), decided=0)
            if self._row_ids:  # otherwise nothing is kept in memory, also after finish()
                found = self.review()
                now = RowsNow(found, self.numbered_transfers())
                revision, counts = found.revision, count_rows(found, now, self._saved)
            files = []
            own = self._own_decisions()
            once: dict[tuple[str, Currency], dict[RowKey, BankTransaction]] = {}
            in_several: set[Place] = set()
            for file in self._files.values():
                totals, already_open, undecided = None, 0, 0
                if file.account_id and file.currency and file.content:
                    rows = file.content.transactions
                    known = once.setdefault((file.account_id, file.currency), {})
                    before = len(known)
                    for key, row in zip(file.keys, rows, strict=True):
                        place = (file.account_id, key)
                        if key in known:
                            in_several.add(place)
                        known.setdefault(key, row)
                        undecided += self._row_ids[place] in counts.undecided_ids
                    already_open = len(rows) - (len(known) - before)
                    totals = add_up(rows, file.currency)
                files.append(
                    FileState(
                        file,
                        totals,
                        already_open,
                        undecided,
                        self._other_accounts(file),
                        own[file.id],
                    )
                )
            accounts = {
                account_id: add_up(tuple(rows.values()), currency)
                for (account_id, currency), rows in once.items()
            }
            history_name = self._history.name if self._history else None
            return SessionState(
                revision, tuple(files), accounts, counts, len(in_several), history_name
            )

    def numbered_rows(self) -> tuple[NumberedRow, ...]:
        """Return each transaction once, with its number, in the order of the files.

        Files without an account have no transactions yet.
        """
        with self._lock:
            reference_keys = {one.id: one.reference_key for one in self._settings.accounts()}
            # By account and content, not by number: two different rows with the same number must
            # both stay, so that the export notices them.
            return tuple(
                NumberedRow(
                    self._row_ids[account_id, key],
                    file_id,
                    account_id,
                    row,
                    row_number(reference_keys[account_id], key),
                )
                for (account_id, key), (file_id, row) in self._rows_once().items()
            )

    def review(self) -> Review:
        """Return every open row once, with what the program found out about it now.

        Files without an account have no rows yet.
        """
        with self._lock:
            # Before the settings are read. If they change in between, the next revision is newer
            # than this answer, and a decision based on it is refused.
            revision = self._current()
            if self._review is None or self._review.revision != revision:
                self._review = self._new_review(revision, {})
            return self._review

    def try_payee(self, row_ids: Collection[str], payee_id: str | None) -> Review:
        """Return these rows as they would be if they had this payee. Changes nothing.

        Everything else is as in the review, so the category and the reason are the same as for a
        row that the payee recognizes. None is a payee that is not saved. Rows that are not open any
        more are left out. Raise PayeeNotFoundError.
        """
        with self._lock:
            if payee_id is not None and all(one.id != payee_id for one in self._settings.payees()):
                raise PayeeNotFoundError
            tried = self._new_review(self._current(), dict.fromkeys(row_ids, payee_id))
            return replace(tried, rows=tuple(one for one in tried.rows if one.id in row_ids))

    def _new_review(self, revision: int, chosen_payees: Mapping[str, str | None]) -> Review:
        payees, accounts = self._settings.payees(), self._settings.accounts()
        found = review(
            revision,
            self._open_rows(),
            payees,
            accounts,
            self._settings.categories(),
            self._settings.bank_categories().mappings,
            self._settings.payee_defaults(),
            self._settings.rules(),
            chosen_payees=chosen_payees,
        )
        return replace(
            Transfers(accounts, payees).add_to(found),
            suggestions=PayeeSuggestions(payees, self._brands),
        )

    def numbered_transfers(self) -> tuple[NumberedTransfer, ...]:
        """Return each settled transfer once, with its number."""
        with self._lock:
            return self._transfers().numbered(self.review())

    def check_export(self, wanted: ExportChoice) -> ExportCheck:
        """Return what an export would write now, and what stops it. Writes nothing.

        Raise AccountNotFoundError.
        """
        with self._lock:
            files = [
                FileInExport(
                    one.id,
                    one.account_id,
                    is_ready=one.content is not None,
                    pending=len(one.content.skipped) if one.content else 0,
                    invalid=len(one.content.invalid) if one.content else 0,
                )
                for one in self._files.values()
            ]
            return check_export(
                self.review(),
                {one.row_id: one.number for one in self.numbered_rows()},
                self.numbered_transfers(),
                self._settings.accounts(),
                files,
                wanted,
                self.writers[wanted.target.format],
                self._budget_export(),
            )

    def _budget_export(self) -> BudgetExport | None:
        """Return the names in the open export of the budget program, if it can be read."""
        file = self._history
        if file is None or file.layout is None or file.source is None:
            return None
        return BudgetExport(file.layout.name, account_names(file.source, file.layout))

    def export(self, wanted: ExportChoice, revision: int) -> ExportedFile:
        """Check again and return the file. Only which rows it has is kept, as they are now.

        Raise OldRevisionError, AccountNotFoundError or ExportStoppedError.
        """
        with self._lock:
            self._check(revision)
            # As it is for this file, also if a setting changes in the meantime.
            review = self.review()
            check = self.check_export(wanted)
            if check.stopped_by:
                raise ExportStoppedError(check.stopping_rows())
            accounts = self._settings.accounts()
            now = RowsNow(review, self.numbered_transfers())
            content = write_file(
                check.entries,
                accounts,
                review.categories.values(),
                wanted.target,
                self.writers,
            )
            # The settings have no lock. Another request could have changed a name in between.
            self._check(revision)
            keys = {one.id: one.reference_key for one in accounts}
            chosen = [one.account_id for one in check.accounts if one.is_chosen]
            days = [one.date for one in check.entries]
            links = wanted.target.capabilities.linked_transfers is LinkedTransfers.SAME_CURRENCY
            self._saved.add(now, check.entries, check.chosen_ids, links=links)
            return ExportedFile(
                file_name(
                    wanted.target,
                    keys[chosen[0]] if len(chosen) == 1 else None,
                    wanted.first_date or min(days),
                    wanted.last_date or max(days),
                ),
                content,
                len(check.entries),
                sum(one.to_account_id is not None for one in check.entries),
            )

    @property
    def undo_steps(self) -> int:
        """Return how many steps can be taken back."""
        with self._lock:
            return self._decisions.steps

    def decide(
        self,
        row_ids: Sequence[str],
        action: Action,
        correction: Correction,
        revision: int,
        remember: Remember | None = None,
        other_side: SaidOtherSide | None = None,
    ) -> Done:
        """Decide about rows as one step: all of them or none. Both sides of a pair go together.

        With remember, also save it as an "always" choice for the payee. If that is not possible,
        nothing is decided. Raise RowNotFoundError, OldRevisionError, or the errors of
        Transfers.decide_rows(), choice_to_save() and Settings.remember().
        """
        with self._lock:
            review, chosen = self._rows_to_decide(row_ids, revision)
            rows: dict[str, ReviewRow] = {one.id: one for one in review.rows}
            places = {row_id: place for place, row_id in self._row_ids.items()}
            decided = self._transfers().decide_rows(review, chosen, action, correction, other_side)
            wanted = None
            if remember is not None:
                if any((one := decided[i]).payee_id is one.payee_name is None for i in row_ids):
                    raise RowNotCompleteError
                wanted = choice_to_save(
                    # In the order of the list, not in the one in which the user selected them.
                    [(row, decided[row.id]) for row in review.rows if row.id in set(row_ids)],
                    remember,
                    self._settings.payees(),
                    self._settings.accounts(),
                )
            self._check(revision)  # the settings can have changed since then
            saved = None if wanted is None else self._settings.remember(wanted)
            if saved:
                payee_id = saved.choice.payee_id
                for row_id in row_ids:  # not for the other side of a pair
                    decided[row_id] = replace(decided[row_id], payee_id=payee_id, payee_name=None)
            new = {places[row_id]: one for row_id, one in decided.items()}
            changed = self._decisions.add(new, saved)
            if changed:
                self._decided()
            became_ready = 0
            if saved:
                became_ready = sum(
                    one.state is RowState.READY and rows[one.id].state is not RowState.READY
                    for one in self.review().rows
                )
            return Done(
                self._current(),
                changed,
                self._decisions.steps,
                became_ready=became_ready,
                refunds_back=self._refunds_back(review),
            )

    def settle_transfers(
        self,
        row_ids: Sequence[str],
        action: TransferAction,
        other_account_id: str | None,
        revision: int,
    ) -> Done:
        """Keep what the user says about the other side of rows, as one step.

        Raise RowNotFoundError, OldRevisionError, or the errors of Transfers.settle().
        """
        with self._lock:
            review, chosen = self._rows_to_decide(row_ids, revision)
            places = {row_id: place for place, row_id in self._row_ids.items()}
            decided = self._transfers().settle(review, chosen, action, other_account_id)
            self._check(revision)  # the settings can have changed since then
            changed = self._decisions.add({places[one]: new for one, new in decided.items()})
            if changed:
                self._decided()
            return Done(self._current(), changed, self._decisions.steps)

    def _rows_to_decide(
        self, row_ids: Sequence[str], revision: int
    ) -> tuple[Review, list[ReviewRow]]:
        self._check(revision)
        review = self.review()
        rows: dict[str, ReviewRow] = {one.id: one for one in review.rows}
        if not rows.keys() >= set(row_ids):
            raise RowNotFoundError
        return review, [rows[one] for one in dict.fromkeys(row_ids)]

    def _transfers(self) -> Transfers:
        return Transfers(self._settings.accounts(), self._settings.payees())

    def _refunds_back(self, before: Review) -> int:
        """Count the refunds that were ready and are not any more, because of a purchase."""
        ready = {one.id for one in before.rows if one.state is RowState.READY}
        return sum(
            one.id in ready
            and one.state is RowState.NEEDS_REVIEW
            and (
                (one.choice is not None and one.choice.effect is ChoiceEffect.OTHER_PURCHASE)
                or (one.rule is not None and one.rule.effect is RuleEffect.OTHER_PURCHASE)
            )
            for one in self.review().rows
        )

    def undo(self, revision: int) -> Done:
        """Take back the latest step. Raise NothingToUndoError or OldRevisionError."""
        with self._lock:
            self._check(revision)
            before = self.review()
            places = self._decisions.undo()
            broken = self._decisions.end_broken_pairs(self._row_ids)
            places = tuple(dict.fromkeys((*places, *broken)))
            self._decided()
            decisions = [self._decisions.of(place) for place in places]
            returned = sum(bool(one and one.returned_because) for one in decisions)
            choice = self._decisions.undone_choice
            # The user can have removed or replaced it since then.
            still = {one.id: one for one in self._settings.payee_defaults()}
            if choice is not None:
                now = still.get(choice.choice.id)
                choice = None if now is None else replace(choice, choice=now)
                self._decisions.undone_choice = choice
            return Done(
                self._current(),
                len(places),
                self._decisions.steps,
                returned,
                refunds_back=self._refunds_back(before),
                undone_choice=choice,
            )

    def undo_choice(self, revision: int) -> int:
        """Take back the "always" choice of the step that was just undone. Return the revision.

        The one that it replaced comes back. A new payee and its text stay. Raise
        NothingToUndoError or OldRevisionError.
        """
        with self._lock:
            self._check(revision)
            saved = self._decisions.undone_choice
            if saved is None:
                raise NothingToUndoError
            self._settings.take_back(saved.choice.id, saved.replaced)
            self._decisions.undone_choice = None
            return self._current()

    # Decisions name payees and categories, so these changes of the settings go through the session.

    def merge_category(self, category_id: str, revision: int, into_id: str) -> Merged:
        """Merge a category, also in the decisions. As Settings.merge_category."""
        with self._lock:
            changed = self._settings.merge_category(category_id, revision, into_id)
            self._decisions.merge(category_id, into_id)
            self._name_choices = {
                key: replace(one, category_id=into_id) if one.category_id == category_id else one
                for key, one in self._name_choices.items()
            }
            self._left_out = {
                key: replace(one, category_ids=one.category_ids - {category_id} | {into_id})
                if category_id in one.category_ids
                else one
                for key, one in self._left_out.items()
            }
            self._deleted_choices = {
                one.id: replace(one, category_id=into_id) if one.category_id == category_id else one
                for one in self._deleted_choices.values()
            }
            self._review = None
            return changed

    def delete_category(self, category_id: str, revision: int) -> None:
        """Delete a category that no confirmed row has. As Settings.delete_category.

        Raise ConfirmedRowsUseItError.
        """
        with self._lock:
            if self._decisions.uses(category_id=category_id):
                raise ConfirmedRowsUseItError
            self._settings.delete_category(category_id, revision)
            self._decisions.forget_category(category_id)
            self._name_choices = {
                key: one
                for key, one in self._name_choices.items()
                if one.category_id != category_id
            }
            self._review = None

    def delete_payee(self, payee_id: str, revision: int) -> None:
        """Delete a payee that no confirmed row has. As Settings.delete_payee.

        Raise ConfirmedRowsUseItError.
        """
        with self._lock:
            if self._decisions.uses(payee_id=payee_id):
                raise ConfirmedRowsUseItError
            self._settings.delete_payee(payee_id, revision)
            self._decisions.forget_payee(payee_id)
            self._deleted_choices = {
                one.id: one for one in self._deleted_choices.values() if one.payee_id != payee_id
            }
            self._review = None

    # The session remembers deleted "always" choices, and knows what they did to the rows.

    def change_choice(
        self, choice_id: str, payee_revision: int, change: PayeeDefaultChange
    ) -> tuple[PayeeDefault, RowChanges]:
        """Change an "always" choice. As Settings.change_payee_default."""
        return self._count_rows(
            lambda: self._settings.change_payee_default(choice_id, payee_revision, change)
        )

    def delete_choice(self, choice_id: str, payee_revision: int) -> RowChanges:
        """Delete an "always" choice. Raise PayeeDefaultNotFoundError or OldRevisionError."""

        def delete() -> None:
            choices = {one.id: one for one in self._settings.payee_defaults()}
            self._settings.delete_payee_default(choice_id, payee_revision)
            self._deleted_choices[choice_id] = choices[choice_id]

        return self._count_rows(delete)[1]

    def bring_back_choice(self, choice_id: str) -> tuple[PayeeDefault, RowChanges]:
        """Save a deleted choice again exactly as it was.

        Raise PayeeDefaultNotFoundError, or the errors of Settings.bring_back_payee_default().
        """

        def bring_back() -> PayeeDefault:
            if (deleted := self._deleted_choices.get(choice_id)) is None:
                raise PayeeDefaultNotFoundError
            saved = self._settings.bring_back_payee_default(deleted)
            del self._deleted_choices[choice_id]
            return saved

        return self._count_rows(bring_back)

    def _count_rows[Result](self, act: Callable[[], Result]) -> tuple[Result, RowChanges]:
        """Do something with an "always" choice. Also return what it did to the open rows.

        Both can happen at once: a choice for one account is stronger than one for all.
        """
        with self._lock:
            before = {one.id for one in self.review().rows if one.state is RowState.READY}
            result = act()
            rows = self.review().rows
            now = {one.id for one in rows if one.state is RowState.READY}
            effects = {one.choice.effect for one in rows if one.choice and one.id in before - now}
            return result, RowChanges(len(before - now), len(now - before), tuple(sorted(effects)))

    def payees_in_use(self) -> PayeesInUse:
        """Return what decides the payee of a row now.

        Read anew each time, so that a changed payee counts at once.
        """
        return PayeesInUse(self._settings.payees(), self._settings.accounts())

    def names_without_payee(self) -> NamesWithoutPayee:
        """Return the cleaned texts of open rows that no payee has, the most frequent first."""
        rows, files_not_counted = self._rows()
        accounts = self._settings.accounts()
        payees = PayeesInUse(self._settings.payees(), accounts)
        return names_without_payee(rows, payees, accounts, files_not_counted)

    def bank_categories(self) -> OpenBankCategories:
        """Return the categories that the banks sent in the open files, and how often."""
        with self._lock:
            rows = [(place[0], row) for place, (_, row) in self._rows_once().items()]
            not_counted = sum(file.content is None for file in self._files.values())
        return count_bank_categories(rows, self._settings.accounts(), not_counted)

    def try_text(
        self,
        new: NewAlias,
        payee_id: str | None = None,
        alias_id: str | None = None,
        chosen_ids: Collection[str] = (),
    ) -> TextTrial:
        """Say what an identifying text would do to the open rows. Saves and changes nothing.

        Without a payee, it is for a new one. alias_id is the text of this payee that it would
        replace. chosen_ids are the rows that the user corrects; those that are not open any more
        do not count. Raise PayeeNotFoundError or WrongIdentifyingTextError.
        """
        payees = self._settings.payees()
        if payee_id is not None or alias_id is not None:
            payee = next((one for one in payees if one.id == payee_id), None)
            if payee is None:
                raise PayeeNotFoundError
            if alias_id is not None and all(one.id != alias_id for one in payee.aliases):
                raise PayeeNotFoundError
        groups: Counter[RowGroup] = Counter()
        chosen: Counter[RowGroup] = Counter()
        with self._lock:
            for place, (_, row) in self._rows_once().items():
                group = RowGroup.of(place[0], row)
                groups[group] += 1
                if self._row_ids[place] in chosen_ids:
                    chosen[group] += 1
            not_counted = sum(file.content is None for file in self._files.values())
        accounts = self._settings.accounts()
        return try_text(groups, payees, accounts, new, payee_id, alias_id, not_counted, chosen)

    def _forget_history(self) -> None:
        self._history = None
        self._name_choices = {}
        self._became = {}
        self._renamed = {}
        self._left_out = {}

    def _open_rows(self) -> list[OpenRow]:
        return [
            OpenRow(self._row_ids[place], file_id, place[0], row, self._decisions.of(place))
            for place, (file_id, row) in self._rows_once().items()
        ]

    def _rows(self) -> tuple[list[tuple[RowGroup, BankTransaction]], int]:
        """Return the open rows with what decides their payee, each transaction once.

        Also return how many files are not counted, because they have no account or layout yet.
        """
        with self._lock:
            rows = [
                (RowGroup.of(account_id, row), row)
                for (account_id, _), (_, row) in self._rows_once().items()
            ]
            return rows, sum(file.content is None for file in self._files.values())

    def _rows_once(self) -> dict[Place, tuple[str, BankTransaction]]:
        """Return the file and the transaction by account and content, in the order of the files."""
        once: dict[Place, tuple[str, BankTransaction]] = {}
        for file in self._files.values():
            if file.account_id is None or file.content is None:
                continue
            for key, row in zip(file.keys, file.content.transactions, strict=True):
                once.setdefault((file.account_id, key), (file.id, row))
        return once

    def open(self, name: str, content: bytes) -> SessionState:
        """Open a file as the last one, with a layout if exactly one fits.

        Raise FileRefusedError if it can never be used.
        """
        fitting = self._recognize(content)
        file_id = str(uuid.uuid4())
        if len(fitting) == 1:
            source = self._reader.read(content, fitting[0].read_options)
            file = OpenFile(file_id, name, fitting[0], source, source.lines)
        else:
            # Every line but the first counts, because it is not known which is the header.
            lines = self._reader.count_lines(content) - 1
            file = OpenFile(file_id, name, None, None, lines, content, fitting)
        with self._lock:
            self._check_limit(file.lines)
            self._files[file.id] = file
            return self._changed()

    def file(self, file_id: str) -> OpenFile:
        """Return an open file. Raise FileNotOpenError."""
        with self._lock:
            if file_id not in self._files:
                raise FileNotOpenError
            return self._files[file_id]

    def set_account(self, file_id: str, account_id: str, revision: int) -> SessionState:
        """Read the rows of a file for this account.

        Raise FileNotOpenError, AccountCannotBeUsedError, or OldRevisionError if revision is not
        the current one.
        """
        return self.change(file_id, revision, account_id=account_id)

    def change(
        self,
        file_id: str,
        revision: int,
        *,
        profile_key: str | None = None,
        account_id: str | None = None,
    ) -> SessionState:
        """Give the file a layout, an account or both, and read its rows. All or nothing.

        Raise FileNotOpenError, LayoutAlreadyChosenError, LayoutDoesNotFitError,
        AccountCannotBeUsedError, FileRefusedError, or OldRevisionError if revision is not the
        current one.
        """
        with self._lock:
            file = self.file(file_id)
            self._check(revision)
            if profile_key is not None:
                # No limit to check: a file has fewer lines below its header than it had in all.
                file = self._with_layout(file, profile_key)
            if account_id is not None:
                file = replace(
                    file, account_id=account_id, currency=self._currency_to_use(account_id)
                )
            if file.profile and file.source and file.currency:
                content = to_transactions(file.source, file.profile, file.currency)
                file = replace(file, content=content, keys=row_keys(content.transactions))
            self._files[file_id] = file
            return self._changed()

    def preview(self, file_id: str, draft: Draft) -> Preview:
        """Read a file without a layout as the draft says. Changes nothing.

        Raise FileNotOpenError or LayoutAlreadyChosenError.
        """
        with self._lock:
            file = self.file(file_id)
        if file.content_as_sent is None:
            raise LayoutAlreadyChosenError
        return preview(self._reader, file.content_as_sent, draft, file.currency)

    def close(self, file_id: str, revision: int) -> SessionState:
        """Forget one file. Rows that it shares with another file stay open there.

        Raise FileNotOpenError, or OldRevisionError if revision is not the current one.
        """
        with self._lock:
            self.file(file_id)
            self._check(revision)
            del self._files[file_id]
            return self._changed()

    def finish(self, revision: int) -> SessionState:
        """Forget everything. Raise OldRevisionError if revision is not the current one."""
        with self._lock:
            self._check(revision)
            self._files.clear()
            self._forget_history()
            return self._changed()

    def open_history(self, name: str, content: bytes) -> HistoryState:
        """Open the export of a budget program next to the bank files.

        It gets a layout if exactly one fits. Raise HistoryAlreadyOpenError, or FileRefusedError
        if it can never be used.
        """
        fitting = self._fitting(content, self.layouts.for_history.to_recognize())
        if len(fitting) == 1:
            source = self._reader.read(content, fitting[0].read_options)
            file = OpenHistory(name, fitting[0], source, source.lines)
        else:
            lines = self._reader.count_lines(content) - 1  # as for a bank file
            file = OpenHistory(name, None, None, lines, content, fitting)
        with self._lock:
            if self._history is not None:
                raise HistoryAlreadyOpenError
            self._check_limit(file.lines)
            self._history = file
            # The bank rows stay as they are. But whoever agreed to discard everything before
            # did not know about this file.
            self._revision += 1
            return self.history()

    def history(self) -> HistoryState:
        """Return the open export, read for the accounts and bank files as they are now.

        Raise FileNotOpenError.
        """
        with self._lock:
            if self._history is None:
                raise FileNotOpenError
            file, revision = self._history, self._current()
            rows = self._open_rows()
            not_counted = sum(one.content is None for one in self._files.values())
            decided = len(self._name_choices)
        if file.layout is None or file.source is None:
            return HistoryState(revision, file, History((), (), (), ()), (), not_counted, decided)
        content = read_history(file.source, file.layout, self._settings.accounts())
        matches = match_history(rows, content.entries)
        return HistoryState(revision, file, content, matches, not_counted, decided)

    def _known_history(self) -> tuple[HistoryState, HistoryLayout]:
        """Return the export with its layout. Raise HistoryWithoutLayoutError if it has none."""
        state = self.history()
        if state.file.layout is None:
            raise HistoryWithoutLayoutError
        return state, state.file.layout

    def choose_history_layout(self, key: str, revision: int) -> HistoryState:
        """Read the open export with this layout.

        Raise FileNotOpenError, OldRevisionError, LayoutAlreadyChosenError, LayoutDoesNotFitError,
        or FileRefusedError.
        """
        with self._lock:
            if self._history is None:
                raise FileNotOpenError
            self._check(revision)
            layouts = self.layouts.for_history.to_recognize()
            layout, source = self._read_with(self._history.content_as_sent, layouts, key)
            self._history = OpenHistory(self._history.name, layout, source, source.lines)
            self._revision += 1
            return self.history()

    def preview_history(self, draft: HistoryDraft) -> HistoryPreview:
        """Read an export without a layout as the draft says. Changes nothing.

        Raise FileNotOpenError or LayoutAlreadyChosenError.
        """
        with self._lock:
            file = self._history
        if file is None:
            raise FileNotOpenError
        if file.content_as_sent is None:
            raise LayoutAlreadyChosenError
        accounts = self._settings.accounts()
        return preview_history(self._reader, file.content_as_sent, draft, accounts)

    def close_history(self, revision: int) -> SessionState:
        """Forget the export. The bank files stay open.

        Raise FileNotOpenError, or OldRevisionError if revision is not the current one.
        """
        with self._lock:
            if self._history is None:
                raise FileNotOpenError
            self._check(revision)
            self._forget_history()
            return self._changed()

    def category_names(self) -> CategoryNamesState:
        """Return the category names of the export and what the user decided about them.

        Raise FileNotOpenError or HistoryWithoutLayoutError.
        """
        with self._lock:
            state, layout = self._known_history()
            names = names_in_budget(
                state.content.categories,
                [match for account in state.matches for match in account.matches],
                self._settings.categories(),
                self._name_choices,
                layout.columns.category.placeholders,
            )
            return CategoryNamesState(state.revision, names)

    def choose_category_names(
        self, wanted: Sequence[WantedChoice], revision: int
    ) -> CategoryNamesState:
        """Remember these choices instead of all others, and add the new categories.

        All or nothing. A name that is left out has no choice any more. Raise FileNotOpenError,
        HistoryWithoutLayoutError, OldRevisionError, WrongCategoryNameError, NameCannotBeAddedError,
        or the errors of Settings.add_category_paths.
        """
        with self._lock:
            before = self.category_names()
            self._check(revision)
            new = check_choices(wanted, before.names)
            used = {one.category_id for one in wanted if one.category_id is not None}
            added = self._settings.add_category_paths(list(new.values()), used)
            choices = {
                name_key(one.name): NameChoice(one.action, one.category_id) for one in wanted
            }
            for key, category in zip(new, added, strict=True):
                choices[key] = NameChoice(NameAction.USE, category.id)
            self._name_choices = choices
            self._revision += 1
            return self.category_names()

    def proposals(self) -> ProposalsState:
        """Return the payees, texts and "always" choices that the export suggests.

        Saves nothing. Raise FileNotOpenError or HistoryWithoutLayoutError.
        """
        with self._lock:
            state, _ = self._known_history()
            payees = self._settings.payees()
            names = {one.id: one.name for one in payees}
            renamed = (
                (old, names[self._became[key]])
                for key, old in self._renamed.items()
                if self._became[key] in names
            )
            return ProposalsState(
                state.revision,
                propose(
                    state.content.entries,
                    [match for account in state.matches for match in account.matches],
                    {group for group, _ in self._rows()[0]},
                    self._name_choices,
                    KnownSettings(
                        self._settings.accounts(),
                        payees,
                        self._settings.payee_defaults(),
                        self._settings.categories(),
                    ),
                    self._became,
                ),
                sum(one.key not in self._name_choices for one in state.content.categories),
                state.files_not_counted,
                dict(self._left_out),
                tuple(one for one in renamed if one[0] != one[1]),
            )

    def replay(self) -> ReplayState:
        """Return how good the program would have been with the past rows of the export.

        Changes nothing, not even in memory. Raise FileNotOpenError or HistoryWithoutLayoutError.
        """
        with self._lock:
            state, _ = self._known_history()
            rows, names = self._open_rows(), self._name_choices
            accounts, categories = self._settings.accounts(), self._settings.categories()
            proposals = self.proposals().content
            by_id = {one.id: one for one in self._settings.payees()}
            saved = {simple_text(one.name): one for one in by_id.values()}
            saved |= {key: by_id[one] for key, one in self._became.items() if one in by_id}
            rules = self._settings.rules()
        content = replay(
            rows, state.content.entries, state.matches, names, accounts, categories, rules, saved
        )
        return ReplayState(
            state.revision,
            content,
            state.files_not_counted,
            find_payees(
                content.wrong_payees, proposals, {key: one.name for key, one in saved.items()}
            ),
        )

    def approve(
        self,
        wanted: Sequence[WantedPayee],
        revision: int,
        left_out: Sequence[WantedLeftOut] = (),
    ) -> Learned:
        """Save what the user approves of the proposals: all or nothing.

        Remember in memory which payee each name became, and what was left out. left_out replaces
        what was remembered for the payees in it. Raise FileNotOpenError,
        HistoryWithoutLayoutError, OldRevisionError, the errors of check_approval() and
        check_left_out(), or those of Settings.save_learned.
        """
        with self._lock:
            now = self.proposals().content
            self._check(revision)
            learned = check_approval(wanted, now, self._settings.categories())
            remembered = check_left_out(left_out, now, self._left_out)
            saved: list[str] = []
            rows = RowChanges(0, 0, ())
            if learned:
                saved, rows = self._count_rows(lambda: self._settings.save_learned(learned))
            for one, payee_id in zip(wanted, saved, strict=True):
                key = simple_text(one.name)
                self._became[key] = payee_id
                if one.new_name is not None:
                    self._renamed[key] = one.name
            if left_out:
                self._left_out = remembered
                self._revision += 1
            return Learned(
                self._current(),
                new_payees=sum(one.new_payee is not None for one in learned),
                texts=sum(len(one.texts) for one in wanted),
                choices=sum(len(one.choices) for one in learned),
                possible_categories=sum(len(one.category_ids) for one in wanted),
                rows=rows,
            )

    def check_stop(self, agreed_revision: int | None) -> None:
        """Say whether the program may stop now, which discards everything.

        With open files, the user must have agreed to discard exactly this state. Raise
        FilesAreOpenError without an agreement and OldRevisionError for another state.
        """
        with self._lock:
            if not self._files and self._history is None:
                return
            if agreed_revision is None:
                raise FilesAreOpenError
            self._check(agreed_revision)

    def _recognize(self, content: bytes) -> tuple[ImportProfile, ...]:
        # Read anew, so that a layout saved a moment ago is used.
        return self._fitting(content, self.layouts.to_recognize())

    def _fitting[Layout: FileLayout](
        self, content: bytes, profiles: tuple[Layout, ...]
    ) -> tuple[Layout, ...]:
        """Return the layouts that fit. Reads the header in every way that a layout names."""
        found: list[Layout] = []
        ways = dict.fromkeys(profile.read_options for profile in profiles)
        for way in ways:
            try:
                header = self._reader.read_header(content, way)
            except FileRefusedError:
                continue  # perhaps a layout that is not saved yet can read it
            written_so = tuple(one for one in profiles if one.read_options == way)
            found += matching_profiles(header, written_so)
        return tuple(found)

    def _with_layout(self, file: OpenFile, key: str) -> OpenFile:
        """Read the file with this layout. Raise FileRefusedError if that is not possible."""
        layouts = self.layouts.to_recognize()
        profile, source = self._read_with(file.content_as_sent, layouts, key)
        return replace(
            file,
            profile=profile,
            source=source,
            lines=source.lines,
            content_as_sent=None,
            choices=(),
        )

    def _read_with[Layout: FileLayout](
        self, content: bytes | None, layouts: tuple[Layout, ...], key: str
    ) -> tuple[Layout, SourceFile]:
        """Read a file that has no layout yet with this one."""
        if content is None:
            raise LayoutAlreadyChosenError
        layout = next((one for one in layouts if one.key == key), None)
        if layout is None:
            raise LayoutDoesNotFitError
        try:
            header = self._reader.read_header(content, layout.read_options)
        except FileRefusedError:
            raise LayoutDoesNotFitError from None
        if not layout.matches(header):
            raise LayoutDoesNotFitError
        return layout, self._reader.read(content, layout.read_options)

    def _check_limit(self, lines: int) -> None:
        others = sum(one.lines for one in self._files.values())
        if self._history is not None:
            others += self._history.lines
        if lines + others > MAX_ROWS:
            raise FileRefusedError(FileProblem.TOO_MANY_ROWS)

    def _other_accounts(self, file: OpenFile) -> tuple[str, ...]:
        if file.account_id is None or file.source is None or file.source.lines == 0:
            return ()
        others = {
            other.account_id: None  # a dict keeps the order
            for other in self._files.values()
            if other.account_id not in (None, file.account_id) and other.source == file.source
        }
        return tuple(account_id for account_id in others if account_id)

    def _check(self, revision: int) -> None:
        if revision != self._current():
            raise OldRevisionError

    def _decided(self) -> None:
        self._revision += 1
        self._review = None

    def _own_decisions(self) -> Counter[str]:
        """Count for each file the decided rows that only this file contains.

        The other side of a pair counts too, because its decision is lost with this one.
        """
        files_with: dict[Place, set[str]] = {}
        for file in self._files.values():
            for key in file.keys if file.account_id else ():
                if self._decisions.is_decided(place := (file.account_id or "", key)):
                    files_with.setdefault(place, set()).add(file.id)
        lost: dict[str, set[Place]] = {}
        places = {row_id: place for place, row_id in self._row_ids.items()}
        for place, files in files_with.items():
            if len(files) == 1:
                rows = lost.setdefault(next(iter(files)), set())
                rows.add(place)
                if (decision := self._decisions.of(place)) and decision.transfer:
                    other_id = decision.transfer.other_row_id
                    rows.update(places[one] for one in (other_id,) if one)
        return Counter({file_id: len(rows) for file_id, rows in lost.items()})

    def _current(self) -> int:
        """Return the revision. It also grows with changes of the settings that concern rows."""
        return self._revision + self._settings.row_changes()

    def _changed(self) -> SessionState:
        self._revision += 1
        self._review = None
        # Forgets the rows that are not open any more.
        rows = self._rows_once()
        self._row_ids = {place: self._row_ids.get(place) or str(uuid.uuid4()) for place in rows}
        self._decisions.keep_only(self._row_ids)
        self._saved.keep_only(set(self._row_ids.values()))
        return self.state()

    def _currency_to_use(self, account_id: str) -> Currency:
        for account in self._settings.accounts():
            usable = account.is_active and account.is_imported and account.currency_code in Currency
            if account.id == account_id and usable:
                return Currency(account.currency_code)
        raise AccountCannotBeUsedError
