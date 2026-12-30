"""Describes what a budget program expects of a file (Export Design, section 2).

The program that the file is for is only data here. A new one needs a new profile, not new code.
"""

import re
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from transaction_classification.application.profiles import PackFile, Strict
from transaction_classification.application.reading import Delimiter
from transaction_classification.core.categories import FORBIDDEN_IN_NAMES
from transaction_classification.core.file_texts import without_formula
from transaction_classification.core.values import DateFormat, DecimalCharacter

ONE_LINE = r"^[^\x00-\x1f\x7f]*$"


class FileFormat(StrEnum):
    """The formats that the program can write. A code never changes its meaning."""

    QIF = "qif"
    CSV = "csv"


class Content(StrEnum):
    """What a column of a CSV file can contain. A code never changes its meaning."""

    DATE = "date"
    ACCOUNT = "account"
    PAYEE = "payee"
    # One column with the sign, or one for each direction.
    AMOUNT = "amount"
    MONEY_OUT = "money_out"
    MONEY_IN = "money_in"
    CURRENCY = "currency"
    CATEGORY = "category"
    NUMBER = "number"
    NOTE = "note"


class LinkedTransfers(StrEnum):
    """Which transfers between own accounts the program keeps as one entry."""

    NONE = "none"
    SAME_CURRENCY = "same_currency"


class Duplicates(StrEnum):
    """How the program notices an entry that it has already."""

    BY_NUMBER = "by_number"
    # By date, amount or payee. Two equal purchases can become one.
    BY_CONTENT = "by_content"
    NONE = "none"


class AccountNames(StrEnum):
    """When the program takes two names for the same account. A code never changes its meaning."""

    EXACT = "exact"
    # Capitals do not count, but only for the letters A to Z. So É and é are different.
    ANY_CASE_A_TO_Z = "any_case_a_to_z"


def _no_formula(name: str) -> str:
    # A spreadsheet would calculate it. A shared profile can come from anyone.
    if without_formula(name) != name:
        raise ValueError("the name of a column could run as a formula")
    return name


class TargetColumn(Strict):
    """A column of a CSV file, with its name in the first row."""

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=ONE_LINE),
        AfterValidator(_no_formula),
    ]
    content: Content


class CategoryStyle(Strict):
    """How the two levels of a category are written, for example Food:Groceries."""

    separator: Annotated[str, StringConstraints(min_length=1, max_length=3, pattern=ONE_LINE)]
    # A character that means something else to the program, and what is written instead.
    replace: Annotated[
        dict[
            Annotated[str, StringConstraints(min_length=1, max_length=1)],
            Annotated[str, StringConstraints(max_length=3, pattern=ONE_LINE)],
        ],
        Field(max_length=20, default_factory=dict),
    ]

    @model_validator(mode="after")
    def _keeps_the_levels_apart(self) -> Self:
        written = "".join(self.replace.values())
        if any(character in written for character in FORBIDDEN_IN_NAMES):
            raise ValueError("a replacement contains a colon or a square bracket")
        if any(self.separator in one for one in self.replace.values()):
            raise ValueError("a replacement contains the separator of the levels")
        return self


class TargetOptions(Strict):
    """How the file is written."""

    date_format: DateFormat
    accounts_per_file: Literal["one", "many"]
    # Which amounts leave the account.
    money_out: Literal["negative", "positive"] = "negative"
    decimal_character: DecimalCharacter = "."
    category_style: CategoryStyle | None = None
    # What the note of an entry contains. Left out: nothing.
    note: Literal["original_text"] | None = None
    # Only for QIF: where the currency of an account is, for example D[USD]. Left out: nowhere.
    account_currency: Literal["in_description"] | None = None
    # Only for CSV, in the order of the file.
    delimiter: Delimiter | None = None
    columns: Annotated[tuple[TargetColumn, ...], Field(min_length=1, max_length=20)] | None = None


# Letters and symbols that look like nothing, and marks that only change the sign before them.
_LOOKS_EMPTY = re.compile(
    "[\\u034f\\u115f\\u1160\\u17b4\\u17b5\\u180b-\\u180f\\u2800\\u3164\\ufe00-\\ufe0f\\uffa0"
    "\\U000e0100-\\U000e01ef]"
)


def _only_visible(text: str) -> str:
    # A line break, another space than the normal one or an unseen sign can hide what it says.
    if not text.isprintable() or _LOOKS_EMPTY.search(text):
        raise ValueError("contains a line break or an invisible character")
    return text


# Shown on the page as plain text, so that the program itself names no budget program.
Hint = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
    AfterValidator(_only_visible),
]


class Hints(Strict):
    """Sentences for the user about this budget program."""

    # What it does with an entry that has no category.
    without_category: Hint | None = None
    # What helps with the file after it is saved.
    saved_file: Hint | None = None
    # What to do in the budget program, in this order.
    import_steps: Annotated[tuple[Hint, ...], Field(max_length=10)] = ()
    # What can surprise the user during the import or later.
    import_notes: Annotated[tuple[Hint, ...], Field(max_length=10)] = ()


class Capabilities(Strict):
    """What the program keeps of the file. The page warns about everything that is lost."""

    categories: Annotated[bool, Field(strict=True)]
    linked_transfers: LinkedTransfers
    duplicates: Duplicates
    # Left out: the strict one, which can only warn too often.
    account_names: AccountNames = AccountNames.EXACT


# Without unseen characters, so that two names that look the same are the same.
ProgramName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    AfterValidator(_only_visible),
]


class TargetProfile(PackFile):
    """What one budget program expects of a file, and what it does with it."""

    program: ProgramName
    # Only versions with a recorded import. Empty: not tested yet.
    tested_versions: Annotated[
        tuple[
            Annotated[
                str,
                StringConstraints(
                    strip_whitespace=True, min_length=1, max_length=30, pattern=ONE_LINE
                ),
            ],
            ...,
        ],
        Field(max_length=50),
    ]
    format: FileFormat
    options: TargetOptions
    capabilities: Capabilities
    hints: Hints = Hints()
    # Only for the user's own profiles, and only shown. They never change a file.
    # The name of the profile that this one was copied from. The user may have chosen it.
    copied_from: ProgramName | None = None
    # The import steps may still describe the original, or how the file was before a change.
    steps_to_check: Annotated[bool, Field(strict=True)] = False

    @model_validator(mode="after")
    def _fits_together(self) -> Self:
        options, capabilities = self.options, self.capabilities
        if capabilities.categories is (options.category_style is None):
            raise ValueError("needs a category_style if categories are read, and only then")
        if self.hints.without_category is not None and not capabilities.categories:
            raise ValueError("only a program that reads categories can miss one")
        links = capabilities.linked_transfers is not LinkedTransfers.NONE
        if links and options.accounts_per_file == "one":
            raise ValueError("a file with one account cannot contain linked transfers")
        if self.format is FileFormat.CSV:
            self._check_csv(links=links)
        else:
            self._check_qif()
        return self

    def _check_qif(self) -> None:
        options = self.options
        if options.columns is not None or options.delimiter is not None:
            raise ValueError("only a CSV file has columns and a delimiter")
        if options.money_out != "negative":
            raise ValueError("in a QIF file, money out is negative")
        if options.category_style is not None and options.category_style.separator != ":":
            raise ValueError("in a QIF file, a colon separates the levels of a category")

    def _check_csv(self, *, links: bool) -> None:
        options, capabilities = self.options, self.capabilities
        if options.columns is None or options.delimiter is None:
            raise ValueError("a CSV file needs columns and a delimiter")
        if options.account_currency is not None:
            raise ValueError("only a QIF file has a description of the account")
        if links:
            raise ValueError("a CSV file cannot contain linked transfers")
        contents = [one.content for one in options.columns]
        if len(set(contents)) < len(contents):
            raise ValueError("two columns have the same content")
        if any(without_formula(one.name, options.delimiter) != one.name for one in options.columns):
            raise ValueError("the name of a column could run as a formula")
        names = [one.name.casefold() for one in options.columns]
        if len(set(names)) < len(names):
            raise ValueError("two columns have the same name")
        found = set(contents)
        amounts = found & {Content.AMOUNT, Content.MONEY_OUT, Content.MONEY_IN}
        if amounts not in ({Content.AMOUNT}, {Content.MONEY_OUT, Content.MONEY_IN}):
            raise ValueError("needs either amount, or both money_out and money_in")
        if Content.AMOUNT not in found and options.money_out != "negative":
            raise ValueError("a column for each direction has amounts without a sign")
        # Everything else would be lost without a word, or be an empty column.
        needed = {
            Content.DATE: True,
            Content.PAYEE: True,
            Content.CATEGORY: capabilities.categories,
            Content.NOTE: options.note is not None,
        }
        for content, is_needed in needed.items():
            if (content in found) is not is_needed:
                verb = "needs a" if is_needed else "cannot have a"
                raise ValueError(f"{verb} column with the content {content}")
        if options.accounts_per_file == "many" and Content.ACCOUNT not in found:
            raise ValueError("a file with several accounts needs a column with the account")
        if capabilities.duplicates is Duplicates.BY_NUMBER and Content.NUMBER not in found:
            raise ValueError("a program that compares numbers needs a column with the number")
