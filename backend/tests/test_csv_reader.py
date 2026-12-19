"""The CSV reader: FIN-05, and the limits of Security section 5. All rows are invented."""

import csv
import io

import pytest
from hypothesis import given
from hypothesis import strategies as st

from transaction_classification.adapters.csv_reader import CsvReader
from transaction_classification.application.reading import (
    MAX_COLUMNS,
    MAX_FILE_BYTES,
    MAX_ROWS,
    MAX_VALUE_LENGTH,
    FileProblem,
    FileReader,
    FileRefusedError,
    InvalidRow,
    ReadOptions,
    RowProblem,
    SourceFile,
    SourceRow,
)

BOM = b"\xef\xbb\xbf"


def read(content: bytes | str, options: ReadOptions | None = None) -> SourceFile:
    reader: FileReader = CsvReader()
    data = content.encode() if isinstance(content, str) else content
    return reader.read(data, options or ReadOptions())


def test_every_line_is_accounted_for() -> None:
    file = read(
        "\n"
        "Date, Details, Out, In \n"
        "1, EXAMPLE SHOP,41.23,\n"
        '2,"EXAMPLE, ""BEST"" CAFE",5.00,\n'
        '3,"BROKEN,6.00,\n'
        "4,NEXT ROW,7.00,\n"
        "\n"
        ",,,\n"
        "5,TOO FEW,8.00\n"
        "6,TOO,MANY,9.00,\n"
        '7,"TEXT" AFTER,10.00,\n'
        '8,A 5" PIPE,11.00,'
    )

    assert file.header == ("Date", "Details", "Out", "In")
    assert file.rows == (
        SourceRow(3, ("1", " EXAMPLE SHOP", "41.23", "")),
        SourceRow(4, ("2", 'EXAMPLE, "BEST" CAFE', "5.00", "")),
        SourceRow(6, ("4", "NEXT ROW", "7.00", "")),
        SourceRow(12, ("8", 'A 5" PIPE', "11.00", "")),
    )
    assert file.invalid == (
        InvalidRow(5, RowProblem.BROKEN_QUOTES),
        InvalidRow(9, RowProblem.WRONG_NUMBER_OF_COLUMNS),
        InvalidRow(10, RowProblem.WRONG_NUMBER_OF_COLUMNS),
        InvalidRow(11, RowProblem.BROKEN_QUOTES),
    )
    assert file.empty_lines == 3


@pytest.mark.parametrize("start", [b"", BOM])
@pytest.mark.parametrize("line_end", [b"\n", b"\r\n", b"\r"])
@pytest.mark.parametrize("last_line_ends", [True, False])
def test_bom_and_line_ends_change_nothing(
    start: bytes, line_end: bytes, *, last_line_ends: bool
) -> None:
    lines = [b"Date,Details", b'1,"CAF\xc3\x89"', b"2,SHOP"]
    content = start + line_end.join(lines) + (line_end if last_line_ends else b"")

    assert read(content) == SourceFile(
        ("Date", "Details"), (SourceRow(2, ("1", "CAFÉ")), SourceRow(3, ("2", "SHOP"))), (), 0
    )


def test_unusual_characters_do_not_end_a_line() -> None:
    text = "A\u2028B\u0085C\x0bD\x0cE"

    assert read(f"Date,Details\n1,{text}\n").rows == (SourceRow(2, ("1", text)),)


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_the_delimiter_comes_from_the_options(delimiter: str) -> None:
    options = ReadOptions(delimiter=delimiter)  # type: ignore[arg-type]

    file = read(f"Date{delimiter}Details\n1{delimiter}A\n", options)

    assert file.rows == (SourceRow(2, ("1", "A")),)


def test_a_file_without_rows_is_not_an_error() -> None:
    assert read("Date,Details\n") == SourceFile(("Date", "Details"), (), (), 0)


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"", FileProblem.EMPTY_FILE),
        (BOM + b"\r\n , \r\n", FileProblem.EMPTY_FILE),
        (b"Date,Details\n1,CAF\xc9\n", FileProblem.NOT_UTF8),
        ("Date,Details\n".encode("utf-16"), FileProblem.NOT_UTF8),
        ("Date,Details\n".encode("utf-16-le"), FileProblem.NOT_A_TEXT_FILE),
        (b'"Date,Details\n1,A\n', FileProblem.BROKEN_HEADER),
        (b"A," * MAX_COLUMNS + b"A\n", FileProblem.BROKEN_HEADER),
        (b"A" * (MAX_VALUE_LENGTH + 1) + b",B\n", FileProblem.BROKEN_HEADER),
    ],
)
def test_a_file_that_cannot_be_read_is_refused(content: bytes, problem: FileProblem) -> None:
    with pytest.raises(FileRefusedError) as error:
        read(content)

    assert error.value.problem is problem


def test_errors_contain_nothing_from_the_file() -> None:
    with pytest.raises(FileRefusedError) as error:
        read(b"Date,Details\n1,PRIVATE CAF\xc9\n")

    assert str(error.value) == "not_utf8"
    # Python's own error has the whole file in it, so it must not be attached either.
    assert error.value.__context__ is None
    assert "PRIVATE" not in repr(read("Date,Details\n1,PRIVATE\n"))


@pytest.mark.parametrize("too_long", [MAX_VALUE_LENGTH + 1, 200_000])
def test_a_value_that_is_too_long_makes_only_its_row_invalid(too_long: int) -> None:
    file = read(f"Date,Details\n1,{'A' * MAX_VALUE_LENGTH}\n2,{'A' * too_long}\n3,A\n")

    assert [row.line for row in file.rows] == [2, 4]
    assert file.invalid == (InvalidRow(3, RowProblem.VALUE_TOO_LONG),)


@pytest.mark.parametrize("line", ["1,A\n", "1\n", "\n"])
def test_the_limit_of_rows_counts_every_line(line: str) -> None:
    full = "Date,Details\n" + line * MAX_ROWS

    file = read(full)
    assert len(file.rows) + len(file.invalid) + file.empty_lines == MAX_ROWS
    with pytest.raises(FileRefusedError) as error:
        read(full + line)
    assert error.value.problem is FileProblem.TOO_MANY_ROWS


def test_the_limit_of_the_size_is_exact() -> None:
    start = b"Date,Details\n1,"
    full = start + b"A" * (MAX_FILE_BYTES - len(start))

    assert read(full).invalid == (InvalidRow(2, RowProblem.VALUE_TOO_LONG),)
    with pytest.raises(FileRefusedError) as error:
        read(full + b"A")
    assert error.value.problem is FileProblem.FILE_TOO_LARGE


VALUES = st.text(st.characters(codec="utf-8", exclude_characters="\0\r\n"), max_size=20)


@given(st.lists(st.tuples(st.integers(0, 9).map(str), VALUES, VALUES), max_size=20))
def test_written_rows_are_read_back_unchanged(rows: list[tuple[str, str, str]]) -> None:
    text = io.StringIO()
    csv.writer(text).writerows([("Date", "Details", "Amount"), *rows])

    file = read(text.getvalue())

    assert [row.values for row in file.rows] == rows
    assert (file.invalid, file.empty_lines) == ((), 0)


@given(st.lists(st.text(alphabet='A1,"; ', max_size=12), max_size=20))
def test_no_line_is_lost_whatever_it_contains(lines: list[str]) -> None:
    file = read("\n".join(["Date,Details", *lines]) + "\n")

    assert len(file.rows) + len(file.invalid) + file.empty_lines == len(lines)
    numbers = [row.line for row in file.rows] + [row.line for row in file.invalid]
    assert len(set(numbers)) == len(numbers)
