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

    def as_written(self, text: str, options: TargetOptions) -> str:
        """Return the text as every text column has it."""
        return without_formula(text, options.delimiter or ",")

    def can_link_to(self, account: str) -> bool:
        """Say no: a CSV file has no linked transfers."""
        return False


def _cells(entry: FileEntry, options: TargetOptions) -> dict[Content, str]:
    def amount(value: Decimal) -> str:
        return write_amount(value, options.decimal_character)

    def text(value: str) -> str:
        return without_formula(value, options.delimiter or ",")

    is_out = entry.amount < 0
    return {
        Content.DATE: write_date(entry.date, options.date_format),
        # Amounts are written here, not by the bank. An apostrophe would make them texts.
        Content.AMOUNT: amount(-entry.amount if options.money_out == "positive" else entry.amount),
        Content.MONEY_OUT: amount(-entry.amount) if is_out else "",
        Content.MONEY_IN: "" if is_out else amount(entry.amount),
        Content.ACCOUNT: text(entry.account),
        Content.PAYEE: text(entry.payee),
        Content.CURRENCY: text(entry.currency_code),
        Content.CATEGORY: text(entry.category or ""),
        Content.NUMBER: text(entry.number),
        Content.NOTE: text(entry.note or ""),
    }
