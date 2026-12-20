"""The open bank files. They exist only in memory and only until the program ends (FR-039)."""

import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal

from transaction_classification.application.bank_rows import BankFile, to_transactions
from transaction_classification.application.layouts import Layouts
from transaction_classification.application.profiles import ImportProfile, matching_profiles
from transaction_classification.application.reading import (
    MAX_ROWS,
    FileProblem,
    FileReader,
    FileRefusedError,
    SourceFile,
)
from transaction_classification.application.settings import Currency, OldRevisionError, Settings
from transaction_classification.core.same_rows import RowKey, row_keys
from transaction_classification.core.transactions import BankTransaction


class FileNotOpenError(Exception):
    """This file is not open, or not any more."""


class AccountCannotBeUsedError(Exception):
    """The account does not exist, is switched off, or has no bank files."""


class FilesAreOpenError(Exception):
    """Stopping would discard open files, and the user has not agreed to that."""


@dataclass(frozen=True)
class OpenFile:
    """A bank file in memory. repr() shows nothing that comes from the file."""

    id: str
    name: str = field(repr=False)
    profile: ImportProfile = field(repr=False)
    source: SourceFile = field(repr=False)
    # Only with an account: its currency is needed to read the amounts.
    account_id: str | None = None
    currency: Currency | None = None
    content: BankFile | None = field(default=None, repr=False)
    keys: tuple[RowKey, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class Totals:
    """What some transactions of one account add up to."""

    currency_code: str
    transactions: int
    money_in: Decimal = field(repr=False)
    # Negative, like every amount that leaves the account.
    money_out: Decimal = field(repr=False)


@dataclass(frozen=True)
class FileState:
    """An open file and what it adds to the session."""

    file: OpenFile
    # Of the whole file. None without an account.
    totals: Totals | None
    # How many of them an earlier open file of the same account contains already.
    already_open: int
    # Other accounts for which the same content is open. One of them is probably wrong (FIN-08).
    also_open_for: tuple[str, ...]


@dataclass(frozen=True)
class SessionState:
    """Everything that is open at one moment."""

    revision: int
    files: tuple[FileState, ...]
    # By account, with each transaction once.
    accounts: dict[str, Totals]


class Session:
    """The working session of one running program. Several requests can use it at once."""

    def __init__(self, settings: Settings, reader: FileReader, layouts: Layouts) -> None:
        """Start without files."""
        self._settings = settings
        self._reader = reader
        self.layouts = layouts
        self._files: dict[str, OpenFile] = {}
        # Grows with every change and never starts again, also not after finish().
        self._revision = 1
        self._lock = threading.RLock()

    def state(self) -> SessionState:
        """Return what is open."""
        with self._lock:
            files = []
            once: dict[tuple[str, Currency], dict[RowKey, BankTransaction]] = {}
            for file in self._files.values():
                totals, already_open = None, 0
                if file.account_id and file.currency and file.content:
                    rows = file.content.transactions
                    known = once.setdefault((file.account_id, file.currency), {})
                    before = len(known)
                    for key, row in zip(file.keys, rows, strict=True):
                        known.setdefault(key, row)
                    already_open = len(rows) - (len(known) - before)
                    totals = _add_up(rows, file.currency)
                files.append(FileState(file, totals, already_open, self._other_accounts(file)))
            accounts = {
                account_id: _add_up(tuple(rows.values()), currency)
                for (account_id, currency), rows in once.items()
            }
            return SessionState(self._revision, tuple(files), accounts)

    def open(self, name: str, content: bytes) -> SessionState:
        """Open a file as the last one. Raise FileRefusedError if it cannot be used."""
        profile = self._recognize(content)
        source = self._reader.read(content, profile.read_options)
        with self._lock:
            if source.lines + sum(file.source.lines for file in self._files.values()) > MAX_ROWS:
                raise FileRefusedError(FileProblem.TOO_MANY_ROWS)
            file = OpenFile(str(uuid.uuid4()), name, profile, source)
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
        with self._lock:
            file = self.file(file_id)
            self._check(revision)
            currency = self._currency_to_use(account_id)
            content = to_transactions(file.source, file.profile, currency)
            self._files[file_id] = replace(
                file,
                account_id=account_id,
                currency=currency,
                content=content,
                keys=row_keys(content.transactions),
            )
            return self._changed()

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
            return self._changed()

    def check_stop(self, agreed_revision: int | None) -> None:
        """Say whether the program may stop now, which discards everything.

        With open files, the user must have agreed to discard exactly this state. Raise
        FilesAreOpenError without an agreement and OldRevisionError for another state.
        """
        with self._lock:
            if not self._files:
                return
            if agreed_revision is None:
                raise FilesAreOpenError
            self._check(agreed_revision)

    def _recognize(self, content: bytes) -> ImportProfile:
        """Return the only profile that fits. Reads the header in every way that a profile names."""
        found: list[ImportProfile] = []
        problems: list[FileProblem] = []
        # Read anew, so that a layout saved a moment ago is used.
        profiles = self.layouts.to_recognize()
        ways = dict.fromkeys(profile.read_options for profile in profiles)
        for way in ways:
            try:
                header = self._reader.read_header(content, way)
            except FileRefusedError as error:
                problems.append(error.problem)
                continue
            written_so = tuple(one for one in profiles if one.read_options == way)
            found += matching_profiles(header, written_so)
        if len(found) == 1:
            return found[0]
        if ways and len(problems) == len(ways):  # no way to read it at all
            raise FileRefusedError(problems[0])
        raise FileRefusedError(FileProblem.UNKNOWN_LAYOUT)  # M2-03 will ask the user

    def _other_accounts(self, file: OpenFile) -> tuple[str, ...]:
        if file.account_id is None or file.source.lines == 0:
            return ()
        others = {
            other.account_id: None  # a dict keeps the order
            for other in self._files.values()
            if other.account_id not in (None, file.account_id) and other.source == file.source
        }
        return tuple(account_id for account_id in others if account_id)

    def _check(self, revision: int) -> None:
        if revision != self._revision:
            raise OldRevisionError

    def _changed(self) -> SessionState:
        self._revision += 1
        return self.state()

    def _currency_to_use(self, account_id: str) -> Currency:
        for account in self._settings.accounts():
            usable = account.is_active and account.is_imported and account.currency_code in Currency
            if account.id == account_id and usable:
                return Currency(account.currency_code)
        raise AccountCannotBeUsedError


def _add_up(transactions: Sequence[BankTransaction], currency: Currency) -> Totals:
    amounts = [one.amount for one in transactions]
    zero = Decimal(0).scaleb(-currency.decimals)  # so that "nothing" is written as 0.00
    return Totals(
        currency.value,
        len(amounts),
        sum((amount for amount in amounts if amount > 0), zero),
        sum((amount for amount in amounts if amount < 0), zero),
    )
