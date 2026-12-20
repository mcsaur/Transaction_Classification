"""Reads CSV files of any bank (Import Profiles, section 3)."""

import csv
import io
import re
from collections.abc import Iterable
from itertools import islice

from transaction_classification.application.reading import (
    MAX_COLUMNS,
    MAX_FILE_BYTES,
    MAX_ROWS,
    MAX_VALUE_LENGTH,
    Encoding,
    FileProblem,
    FileRefusedError,
    InvalidRow,
    ReadOptions,
    RowProblem,
    SourceFile,
    SourceRow,
)

# The line ends that Python accepts with newline=None, as read() uses it.
_LINE_END = re.compile(r"\r\n|\r|\n")
_BOM = "\xef\xbb\xbf"  # of UTF-8, read as Latin-1


class CsvReader:
    """Reads a CSV file. The first line that is not empty is the header."""

    def count_lines(self, content: bytes) -> int:
        """Return how many lines a file has. Raise FileRefusedError if it can never be read."""
        if len(content) > MAX_FILE_BYTES:
            raise FileRefusedError(FileProblem.FILE_TOO_LARGE)
        if b"\0" in content:  # for example UTF-16, or not a text at all
            raise FileRefusedError(FileProblem.NOT_A_TEXT_FILE)
        # Latin-1 reads every byte. Only line ends and blanks are looked at, never the text.
        text = content.decode("latin-1").removeprefix(_BOM)
        if not text.strip(" \t\r\n,;|"):
            raise FileRefusedError(FileProblem.EMPTY_FILE)
        lines = len(_LINE_END.findall(text)) + (not text.endswith(("\n", "\r")))
        if lines > MAX_ROWS + 1:
            raise FileRefusedError(FileProblem.TOO_MANY_ROWS)
        return lines

    def read_header(self, content: bytes, options: ReadOptions) -> tuple[str, ...]:
        """Return the names of the columns. Raise FileRefusedError if there are none."""
        for _, line in _lines(content, options):
            values = _split(line, options.delimiter)
            if not _is_empty(values):
                return _header(values)
        raise FileRefusedError(FileProblem.EMPTY_FILE)

    def read(self, content: bytes, options: ReadOptions) -> SourceFile:
        """Read the file. Raise FileRefusedError if that is not possible at all.

        Every line is one row. A missing quotation mark would otherwise join all rows up to the
        next one, and purchases would disappear without an error.
        """
        header: tuple[str, ...] | None = None
        rows: list[SourceRow] = []
        invalid: list[InvalidRow] = []
        empty_lines = 0
        for number, line in _lines(content, options):
            values = _split(line, options.delimiter)
            if _is_empty(values):
                empty_lines += 1  # also ",,,", which spreadsheets leave behind
            elif header is None:
                header = _header(values)
            elif isinstance(values, RowProblem):
                invalid.append(InvalidRow(number, values))
            elif len(values) != len(header):
                invalid.append(InvalidRow(number, RowProblem.WRONG_NUMBER_OF_COLUMNS))
            else:
                rows.append(SourceRow(number, values))
        if header is None:
            raise FileRefusedError(FileProblem.EMPTY_FILE)
        return SourceFile(header, tuple(rows), tuple(invalid), empty_lines)


def _lines(content: bytes, options: ReadOptions) -> Iterable[tuple[int, str]]:
    """Return the lines from the header on, with their number in the file."""
    # Accepts the line ends LF, CRLF and CR.
    text = io.StringIO(_decode(content, options.encoding), newline=None)
    first, most = options.lines_before_header, MAX_ROWS + 1
    lines = [line.removesuffix("\n") for line in islice(text, first, first + most + 1)]
    # Empty lines count too. Otherwise a file full of them would take very long.
    if len(lines) > most:
        raise FileRefusedError(FileProblem.TOO_MANY_ROWS)
    return enumerate(lines, start=first + 1)


def _decode(content: bytes, encoding: Encoding) -> str:
    """Return the text. A wrong encoding would change names and with them transaction numbers."""
    if len(content) > MAX_FILE_BYTES:
        raise FileRefusedError(FileProblem.FILE_TOO_LARGE)
    text = _decoded(content, "utf-8-sig")  # with or without a BOM
    if encoding == "utf-8":
        if text is None:
            raise FileRefusedError(FileProblem.NOT_UTF8)
    else:
        # Windows-1252 reads almost everything. But accents that are valid UTF-8 are UTF-8.
        is_utf8 = text is not None and not content.isascii()
        text = None if is_utf8 else _decoded(content, encoding)
        if text is None:
            raise FileRefusedError(FileProblem.WRONG_ENCODING)
    if "\0" in text:  # for example UTF-16, or not a text at all
        raise FileRefusedError(FileProblem.NOT_A_TEXT_FILE)
    return text


def _decoded(content: bytes, encoding: str) -> str | None:
    try:
        return content.decode(encoding)
    except UnicodeDecodeError:
        return None  # the error itself would carry the whole file along


def _is_empty(values: tuple[str, ...] | RowProblem) -> bool:
    return isinstance(values, tuple) and not any(value.strip() for value in values)


def _split(line: str, delimiter: str) -> tuple[str, ...] | RowProblem:
    """Return the values of one line, or why that is not possible."""
    try:
        values = tuple(next(csv.reader([line], delimiter=delimiter, strict=True), ()))
    except csv.Error:
        # Python's reader has a limit of its own, far above ours.
        too_long = len(line) > csv.field_size_limit()
        return RowProblem.VALUE_TOO_LONG if too_long else RowProblem.BROKEN_QUOTES
    if any(len(value) > MAX_VALUE_LENGTH for value in values):
        return RowProblem.VALUE_TOO_LONG
    return values


def _header(values: tuple[str, ...] | RowProblem) -> tuple[str, ...]:
    if isinstance(values, RowProblem) or len(values) > MAX_COLUMNS:
        raise FileRefusedError(FileProblem.BROKEN_HEADER)
    return tuple(value.strip() for value in values)
