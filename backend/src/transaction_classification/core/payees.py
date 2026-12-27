"""Recognizes the payee of a transaction by identifying texts (Engine Design, section 5.1)."""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from transaction_classification.core.cleanup import simple_text

# A single character would match too many names. As a whole name, it is fine.
SHORTEST_PREFIX = 2
# From this length on, a start can end inside a word. A shorter one matches whole words only, and
# only the user can enter it: the program never proposes it.
SHORTEST_OPEN_PREFIX = 5
SHORTEST_CONTAINED = 5
# A number with the signs before it, for example the branch in "example store #1234".
_NUMBER = re.compile(r"[\W_]*\d+")


class TextProblem(StrEnum):
    """Why a text cannot identify a payee."""

    EMPTY = "empty"
    TOO_SHORT = "too_short"
    # Meant for one bank, but without its name. It must not become a text for all banks.
    NO_BANK = "no_bank"


class WrongIdentifyingTextError(ValueError):
    """The text cannot be used. The message never contains it, because it can name a person."""

    def __init__(self, problem: TextProblem) -> None:
        """Keep the reason."""
        super().__init__(problem.value)
        self.problem = problem


class TextMatch(StrEnum):
    """How a text is compared with the cleaned text of a row."""

    EXACT = "exact"
    # The row starts with the text, see starts_with.
    PREFIX = "prefix"
    # The row has the text somewhere as whole words, see contains_words. The last resort: any
    # other text and the bank's cash pattern come first. Only the user can choose it.
    CONTAINS = "contains"


# An exact text is never too short.
_SHORTEST = {TextMatch.PREFIX: SHORTEST_PREFIX, TextMatch.CONTAINS: SHORTEST_CONTAINED}


@dataclass(frozen=True)
class IdentifyingText:
    """A text by which one payee is recognized.

    The text and the bank are simplified, so that case and extra spaces do not count. The text is
    not cleaned: the words of a bank stay in it. Raises WrongIdentifyingTextError.
    """

    payee_id: str
    match: TextMatch
    text: str = field(repr=False)
    # Only for accounts at this bank. None: for all. An empty name is refused.
    bank: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """Simplify both and check the text."""
        text = simple_text(self.text)
        if not text:
            raise WrongIdentifyingTextError(TextProblem.EMPTY)
        if len(text) < _SHORTEST.get(self.match, 0):
            raise WrongIdentifyingTextError(TextProblem.TOO_SHORT)
        if self.bank is not None and not _bank(self.bank):
            raise WrongIdentifyingTextError(TextProblem.NO_BANK)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "bank", _bank(self.bank))

    def fits(self, cleaned_text: str, bank: str | None) -> bool:
        """Say whether a row fits this text, also if another text decides its payee."""
        if self.bank not in (None, _bank(bank)):
            return False
        if self.match is TextMatch.PREFIX:
            return starts_with(cleaned_text, self.text)
        if self.match is TextMatch.CONTAINS:
            return contains_words(cleaned_text, self.text)
        return cleaned_text == self.text


def starts_with(name: str, start: str) -> bool:
    """Say whether a name matches this start. Both are simplified.

    The start can end inside a word, because banks cut names short. A short one cannot: a space or
    the end of the name must follow, so "mac" matches neither "macys" nor "mac's".
    """
    if not name.startswith(start):
        return False
    return len(start) >= SHORTEST_OPEN_PREFIX or name[len(start) : len(start) + 1] in ("", " ")


def contains_words(name: str, words: str) -> bool:
    """Say whether a name has these whole words somewhere. Both are simplified.

    Letters, digits and apostrophes continue a word; spaces and signs end it. So "lender" is in
    "paypal *lender" and "lender.com", but not in "lenders", "lender12" or "lender's".
    """
    at = name.find(words)
    while at >= 0:
        before, after = name[:at], name[at + len(words) :]
        cuts_start = _continues_word(before[-1:]) and _continues_word(words[0])
        cuts_end = _continues_word(words[-1]) and _continues_word(after[:1])
        if not cuts_start and not cuts_end:
            return True
        at = name.find(words, at + 1)
    return False


def _continues_word(character: str) -> bool:
    """Say whether this character is part of a word. No character is not."""
    return bool(character) and (
        _is_letter(character) or character.isnumeric() or character in "'\u2019"
    )


def possible_starts(name: str) -> tuple[str, ...]:
    """Return the starts that this name could share with other names, the longest first.

    They are the name itself and what comes before each number in it, because the names of one
    store often differ only in the number of the branch.
    """
    simple = simple_text(name)
    starts = [simple, *(simple[: one.start()] for one in reversed([*_NUMBER.finditer(simple)]))]
    return tuple(one for one in starts if len(one) >= SHORTEST_OPEN_PREFIX)


def continues(name: str, start: str) -> bool:
    """Say whether the name goes on after this start without cutting a word or a number.

    Both are simplified. So "store 123" does not continue "store 12", but "store12" does "store".
    """
    if not start or not name.startswith(start) or name == start:
        return False
    before, after = start[-1], name[len(start)]
    cuts_word = _is_letter(before) and _is_letter(after)
    return not cuts_word and not (before.isnumeric() and after.isnumeric())


def _is_letter(character: str) -> bool:
    """Say whether this is a letter or a mark that belongs to the letter before it."""
    return character.isalpha() or unicodedata.category(character).startswith("M")


def shared_start(names: Sequence[str]) -> str | None:
    """Return the longest start of all names that ends with a whole word or number, or None.

    The names are simplified. The last word of a name that the bank cut short is not a whole word
    if another name continues it.
    """
    first, last = min(names), max(names)  # what these two share, all others share too
    start = first[: next((n for n, one in enumerate(first) if last[n : n + 1] != one), len(first))]
    while len(start) >= SHORTEST_OPEN_PREFIX:
        is_whole = all(name == start or continues(name, start) for name in names)
        if (_is_letter(start[-1]) or start[-1].isnumeric()) and is_whole:
            return start
        start = start[:-1]
    return None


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
        lengths: dict[str | None, set[int]] = {}
        contained: dict[str | None, list[str]] = {}
        for bank, match, text in self._texts:
            if match is TextMatch.PREFIX:
                lengths.setdefault(bank, set()).add(len(text))
            elif match is TextMatch.CONTAINS:
                contained.setdefault(bank, []).append(text)
        # The lengths of the starts for each bank, the longest first.
        self._lengths = {bank: sorted(found, reverse=True) for bank, found in lengths.items()}
        # The texts that a name can contain for each bank, the longest first, then by alphabet.
        self._contained = {
            bank: sorted(found, key=lambda text: (-len(text), text))
            for bank, found in contained.items()
        }

    def find(self, cleaned_text: str, bank: str | None) -> PayeeResult:
        """Return the payee of a row with this cleaned text, from an account at this bank.

        Whole names and starts come first, then texts that the name contains.
        """
        found = self.find_name(cleaned_text, bank)
        return found if found.texts else self.find_contained(cleaned_text, bank)

    def find_name(self, cleaned_text: str, bank: str | None) -> PayeeResult:
        """Return the payee by its whole name or its start.

        A text for this bank beats one for all banks, then the whole text beats the start, and
        then a longer start beats a shorter one.
        """
        this_bank = _bank(bank)
        for place in dict.fromkeys((this_bank, None)):
            found = self._texts.get((place, TextMatch.EXACT, cleaned_text))
            for length in self._lengths.get(place, ()):
                if found:
                    break
                start = cleaned_text[:length]
                if starts_with(cleaned_text, start):
                    found = self._texts.get((place, TextMatch.PREFIX, start))
            if found:
                return PayeeResult(tuple(found[payee_id] for payee_id in sorted(found)))
        return PayeeResult()

    def find_contained(self, cleaned_text: str, bank: str | None) -> PayeeResult:
        """Return the payee by a text that the name contains.

        A text for this bank beats one for all banks, then a longer text beats a shorter one. Texts
        of the same length can belong to several payees. That is a conflict.
        """
        this_bank = _bank(bank)
        for place in dict.fromkeys((this_bank, None)):
            found: dict[str, IdentifyingText] = {}
            length = 0
            for text in self._contained.get(place, ()):
                if len(text) < length:
                    break
                if contains_words(cleaned_text, text):
                    length = len(text)
                    found = self._texts[place, TextMatch.CONTAINS, text] | found
            if found:
                return PayeeResult(tuple(found[payee_id] for payee_id in sorted(found)))
        return PayeeResult()


class PayeeReason(StrEnum):
    """Why a row has its payee, or why it has none. A code never changes its meaning."""

    TEXT = "text"
    CASH = "cash"
    # The rows with these reasons have no payee.
    NO_MATCH = "no_match"
    SEVERAL_TEXTS = "several_texts"
    NO_CASH_PAYEE = "no_cash_payee"
    SEVERAL_CASH_PAYEES = "several_cash_payees"


@dataclass(frozen=True)
class RowPayee:
    """The payee of one row and why."""

    reason: PayeeReason
    # The payees that fit. Only a single one is the payee; of several, the user chooses.
    candidates: tuple[str, ...] = ()
    # The text that decided, or that several payees share. None if they have different ones.
    text: IdentifyingText | None = None

    @property
    def payee_id(self) -> str | None:
        """Return the payee, but only if there is exactly one."""
        return self.candidates[0] if len(self.candidates) == 1 else None


def payee_of_row(
    cleaned_text: str,
    bank: str | None,
    *,
    is_cash: bool,
    finder: PayeeFinder,
    cash_payees: Sequence[str],
) -> RowPayee:
    """Return the payee of a row. Whole names and starts, then cash, then texts it contains.

    is_cash is what the layout of the bank says. cash_payees are all payees of the kind cash that
    are in use: their names do not matter.
    """
    # The bank knows cash better than a word somewhere in the name.
    found = finder.find_name(cleaned_text, bank) if is_cash else finder.find(cleaned_text, bank)
    if found.texts:
        candidates = tuple(one.payee_id for one in found.texts)
        reason = PayeeReason.TEXT if found.payee_id else PayeeReason.SEVERAL_TEXTS
        shared = len({one.text for one in found.texts}) == 1
        return RowPayee(reason, candidates, found.texts[0] if shared else None)
    if not is_cash:
        return RowPayee(PayeeReason.NO_MATCH)
    if not cash_payees:
        return RowPayee(PayeeReason.NO_CASH_PAYEE)
    reason = PayeeReason.CASH if len(cash_payees) == 1 else PayeeReason.SEVERAL_CASH_PAYEES
    return RowPayee(reason, tuple(cash_payees))


def _bank(name: str | None) -> str | None:
    """Return the name of a bank as it is compared. Without a name, there is no bank."""
    return simple_text(name or "") or None
