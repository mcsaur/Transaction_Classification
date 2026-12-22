"""Recognizes the payee of a transaction by identifying texts (Engine Design, section 5.1)."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from transaction_classification.core.cleanup import simple_text

# A shorter start would match too many names. As a whole name, a shorter text is fine.
SHORTEST_PREFIX = 5


class TextProblem(StrEnum):
    """Why a text cannot identify a payee."""

    EMPTY = "empty"
    TOO_SHORT = "too_short"


class WrongIdentifyingTextError(ValueError):
    """The text cannot be used. The message never contains it, because it can name a person."""

    def __init__(self, problem: TextProblem) -> None:
        """Keep the reason."""
        super().__init__(problem.value)
        self.problem = problem


class TextMatch(StrEnum):
    """How a text is compared with the cleaned text of a row."""

    EXACT = "exact"
    # The row starts with the text. It can end inside a word, because banks cut names short.
    PREFIX = "prefix"


@dataclass(frozen=True)
class IdentifyingText:
    """A text by which one payee is recognized.

    The text and the bank are simplified, so that case and extra spaces do not count. The text is
    not cleaned: the words of a bank stay in it. Raises WrongIdentifyingTextError.
    """

    payee_id: str
    match: TextMatch
    text: str = field(repr=False)
    # Only for accounts at this bank. None: for all.
    bank: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """Simplify both and check the text."""
        text = simple_text(self.text)
        if not text:
            raise WrongIdentifyingTextError(TextProblem.EMPTY)
        if self.match is TextMatch.PREFIX and len(text) < SHORTEST_PREFIX:
            raise WrongIdentifyingTextError(TextProblem.TOO_SHORT)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "bank", _bank(self.bank))


class PayeeOutcome(StrEnum):
    """What is known about the payee of a row."""

    MATCH = "match"
    # Several payees fit equally well. The user decides.
    CONFLICT = "conflict"
    NONE = "none"


@dataclass(frozen=True)
class PayeeResult:
    """The payee of a row and why."""

    # The texts that decided, one for each payee. Several payees are a conflict.
    texts: tuple[IdentifyingText, ...] = ()

    @property
    def outcome(self) -> PayeeOutcome:
        """Say whether there is one payee, several, or none."""
        if not self.texts:
            return PayeeOutcome.NONE
        return PayeeOutcome.MATCH if len(self.texts) == 1 else PayeeOutcome.CONFLICT

    @property
    def payee_id(self) -> str | None:
        """Return the payee, but only if there is exactly one."""
        return self.texts[0].payee_id if self.outcome is PayeeOutcome.MATCH else None


class PayeeFinder:
    """Finds payees by all identifying texts that are in use."""

    def __init__(self, texts: Iterable[IdentifyingText]) -> None:
        """Sort the texts, so that thousands of rows are quick."""
        # By bank, kind and text, then by payee. Two payees at one place are a conflict.
        self._texts: dict[tuple[str | None, TextMatch, str], dict[str, IdentifyingText]] = {}
        for one in texts:
            self._texts.setdefault((one.bank, one.match, one.text), {})[one.payee_id] = one
        self._lengths = sorted(
            {len(text) for _, match, text in self._texts if match is TextMatch.PREFIX}, reverse=True
        )

    def find(self, cleaned_text: str, bank: str | None) -> PayeeResult:
        """Return the payee of a row with this cleaned text, from an account at this bank.

        A text for this bank beats one for all banks, then the whole text beats the start, and
        then a longer start beats a shorter one.
        """
        this_bank = _bank(bank)
        for place in dict.fromkeys((this_bank, None)):
            found = self._texts.get((place, TextMatch.EXACT, cleaned_text))
            for length in self._lengths:
                if found:
                    break
                found = self._texts.get((place, TextMatch.PREFIX, cleaned_text[:length]))
            if found:
                return PayeeResult(tuple(found[payee_id] for payee_id in sorted(found)))
        return PayeeResult()


def _bank(name: str | None) -> str | None:
    """Return the name of a bank as it is compared. Without a name, there is no bank."""
    return simple_text(name or "") or None
