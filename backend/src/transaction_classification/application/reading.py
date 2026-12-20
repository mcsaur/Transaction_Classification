"""What a reader makes of a bank file, for every file format."""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, Protocol

from transaction_classification.core.values import ValueProblem

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_ROWS = 50_000  # lines below the header, also empty and invalid ones
MAX_COLUMNS = 100
MAX_VALUE_LENGTH = 2_000


class FileProblem(StrEnum):
    """Why a whole file cannot be read. A code never changes its meaning."""

    FILE_TOO_LARGE = "file_too_large"
    TOO_MANY_ROWS = "too_many_rows"
    NOT_UTF8 = "not_utf8"
    NOT_A_TEXT_FILE = "not_a_text_file"
    EMPTY_FILE = "empty_file"
    BROKEN_HEADER = "broken_header"
    UNKNOWN_LAYOUT = "unknown_layout"


class RowProblem(StrEnum):
    """Why a row cannot be read. A code never changes its meaning."""

    BROKEN_QUOTES = "broken_quotes"
    WRONG_NUMBER_OF_COLUMNS = "wrong_number_of_columns"
    VALUE_TOO_LONG = "value_too_long"
    NO_TEXT = "no_text"
    NOT_ONE_AMOUNT = "not_one_amount"
    UNEXPECTED_SIGN = "unexpected_sign"
    UNKNOWN_STATUS = "unknown_status"


class FileRefusedError(Exception):
    """A whole file cannot be read. Contains only the reason, nothing from the file."""

    def __init__(self, problem: FileProblem) -> None:
        """Keep the reason."""
        super().__init__(problem.value)
        self.problem = problem


@dataclass(frozen=True)
class SourceRow:
    """A row as it is in the file. It has one value for every column of the header."""

    line: int
    # Not trimmed. Not shown by repr(), so that an error message cannot contain a bank row.
    values: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class InvalidRow:
    """A row that cannot be read. The user finds it by its line."""

    line: int
    problem: RowProblem | ValueProblem
    # The name in the profile, if one column is the reason.
    column: str | None = None


@dataclass(frozen=True)
class SourceFile:
    """Everything in a file. Header, rows, invalid rows and empty lines add up to all lines."""

    header: tuple[str, ...]
    rows: tuple[SourceRow, ...]
    invalid: tuple[InvalidRow, ...]
    empty_lines: int

    @property
    def lines(self) -> int:
        """Return the number of lines below the header."""
        return len(self.rows) + len(self.invalid) + self.empty_lines


@dataclass(frozen=True)
class ReadOptions:
    """How this file is written. Comes from the profile of the bank."""

    delimiter: Literal[",", ";", "\t", "|"] = ","


class FileReader(Protocol):
    """Reads one file format. Knows no bank."""

    def read(self, content: bytes, options: ReadOptions) -> SourceFile:
        """Read the file. Raise FileRefusedError if that is not possible at all."""
