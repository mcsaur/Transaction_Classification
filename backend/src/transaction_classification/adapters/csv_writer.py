"""Writes CSV files for any budget program (Export Design, section 7.2)."""

import csv
import io
from collections.abc import Iterable
from decimal import Decimal

from transaction_classification.application.export_file import FileEntry
from transaction_classification.application.targets import Content, TargetOptions
from transaction_classification.core.file_texts import without_formula
from transaction_classification.core.values import write_amount, write_date


class CsvWriter:
    """Writes one line for each entry, in the columns of the profile."""

    def write(self, entries: Iterable[FileEntry], options: TargetOptions) -> bytes:
        """Return the file in UTF-8. No text in it can run as a formula in a spreadsheet."""
        if options.columns is None or options.delimiter is None:  # the profile was checked
            raise AssertionError
        file = io.StringIO()
        writer = csv.writer(file, delimiter=options.delimiter)
        writer.writerow(one.name for one in options.columns)
        for entry in entries:
            if entry.to_account is not None:
                raise ValueError("a CSV file cannot contain a linked transfer")
            cells = _cells(entry, options)
            writer.writerow(cells[one.content] for one in options.columns)
        return file.getvalue().encode("utf-8")

    def as_written(self, text: str) -> str:
        """Return the text as every text column has it."""
        return without_formula(text)

    def can_link_to(self, account: str) -> bool:
        """Say no: a CSV file has no linked transfers."""
        return False


def _cells(entry: FileEntry, options: TargetOptions) -> dict[Content, str]:
    def amount(value: Decimal) -> str:
        return write_amount(value, options.decimal_character)

    is_out = entry.amount < 0
    return {
        Content.DATE: write_date(entry.date, options.date_format),
        # Amounts are written here, not by the bank. An apostrophe would make them texts.
        Content.AMOUNT: amount(-entry.amount if options.money_out == "positive" else entry.amount),
        Content.MONEY_OUT: amount(-entry.amount) if is_out else "",
        Content.MONEY_IN: "" if is_out else amount(entry.amount),
        Content.ACCOUNT: without_formula(entry.account),
        Content.PAYEE: without_formula(entry.payee),
        Content.CURRENCY: without_formula(entry.currency_code),
        Content.CATEGORY: without_formula(entry.category or ""),
        Content.NUMBER: without_formula(entry.number),
        Content.NOTE: without_formula(entry.note or ""),
    }
