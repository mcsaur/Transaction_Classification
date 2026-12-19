"""Reads CSV files of any bank (Import Profiles, section 3)."""

import csv
import io

from transaction_classification.application.reading import (
    MAX_COLUMNS,
    MAX_FILE_BYTES,
    MAX_ROWS,
    MAX_VALUE_LENGTH,
    FileProblem,
    FileRefusedError,
    InvalidRow,
    ReadOptions,
    RowProblem,
    SourceFile,
    SourceRow,
)


class CsvReader:
    """Reads a CSV file in UTF-8. The first line that is not empty is the header."""

    def read(self, content: bytes, options: ReadOptions) -> SourceFile:
        """Read the file. Raise FileRefusedError if that is not possible at all.

        Every line is one row. A missing quotation mark would otherwise join all rows up to the
        next one, and purchases would disappear without an error.
        """
        header: tuple[str, ...] | None = None
        rows: list[SourceRow] = []
        invalid: list[InvalidRow] = []
        empty_lines = 0
        # Accepts the line ends LF, CRLF and CR.
        for number, line in enumerate(io.StringIO(_decode(content), newline=None), start=1):
            # Empty lines count too. Otherwise a file full of them would take very long.
            if number > MAX_ROWS + 1:
                raise FileRefusedError(FileProblem.TOO_MANY_ROWS)
            values = _split(line.removesuffix("\n"), options.delimiter)
            if isinstance(values, tuple) and not any(value.strip() for value in values):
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


def _decode(content: bytes) -> str:
    if len(content) > MAX_FILE_BYTES:
        raise FileRefusedError(FileProblem.FILE_TOO_LARGE)
    try:
        text = content.decode("utf-8-sig")  # with or without a BOM
    except UnicodeDecodeError:
        text = None
    # Outside of "except", because that error would carry the whole file along.
    if text is None:
        raise FileRefusedError(FileProblem.NOT_UTF8)
    if "\0" in text:  # for example UTF-16, or not a text at all
        raise FileRefusedError(FileProblem.NOT_A_TEXT_FILE)
    return text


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
