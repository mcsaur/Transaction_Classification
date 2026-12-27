"""Writes QIF files for any budget program (Export Design, sections 7.1 and 7.2)."""

from collections.abc import Iterable, Iterator

from transaction_classification.application.export_file import FileEntry
from transaction_classification.application.targets import TargetOptions
from transaction_classification.core.file_texts import in_one_line
from transaction_classification.core.values import write_amount, write_date

_END = "^"


class QifWriter:
    """Writes a section for each account. A linked transfer is one entry, where the money leaves."""

    def write(self, entries: Iterable[FileEntry], options: TargetOptions) -> bytes:
        """Return the file in UTF-8. No text in it can end a line or an entry."""
        sections: dict[tuple[str, str], list[FileEntry]] = {}
        for entry in entries:
            sections.setdefault((entry.account, entry.currency_code), []).append(entry)
        lines: list[str] = []
        for (account, currency_code), found in sections.items():
            lines += ["!Account", f"N{account}", "TBank"]
            if options.account_currency == "in_description":
                lines.append(f"D[{currency_code}]")
            lines += [_END, "!Type:Bank"]
            for entry in found:
                lines += [*_fields(entry, options), _END]
        return "".join(f"{in_one_line(line)}\r\n" for line in lines).encode("utf-8")

    def as_written(self, text: str, options: TargetOptions) -> str:
        """Return the text as it is in a line."""
        return in_one_line(text)

    def can_link_to(self, account: str) -> bool:
        """Say no if the name has the character that means a transfer."""
        return not _has_bracket(account)


def _fields(entry: FileEntry, options: TargetOptions) -> Iterator[str]:
    yield f"D{write_date(entry.date, options.date_format)}"
    yield f"T{write_amount(entry.amount, options.decimal_character)}"
    yield f"P{entry.payee}"
    yield f"N{entry.number}"
    if entry.to_account is not None:
        yield f"L[{_without_brackets(entry.to_account)}]"
    elif entry.category is not None:
        yield f"L{_without_brackets(entry.category)}"
    if entry.note is not None:
        yield f"M{entry.note}"


def _has_bracket(name: str) -> bool:
    return "[" in name or "]" in name


def _without_brackets(name: str) -> str:
    # The program would book the money to another account, or create one. So better no file at all.
    if _has_bracket(name):
        raise ValueError("a name with a square bracket cannot be written in a QIF file")
    return name
