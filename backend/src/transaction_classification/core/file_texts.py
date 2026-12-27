"""Makes texts safe for a file that other programs open (Export Design, section 7.2)."""

from unicodedata import category

# Some spreadsheets take the wide signs, which are common in East Asian texts, for the normal ones.
_FORMULA_SIGNS = frozenset("=+-@\uff1d\uff0b\uff0d\uff20")
_SEPARATORS = frozenset(";|\t")
# Control characters, and what ends a line or a paragraph.
_BREAKS = frozenset({"Cc", "Zl", "Zp"})
# Spaces, and characters that nobody sees.
_NOT_SEEN = frozenset({"Zs", "Cf"})


def in_one_line(text: str) -> str:
    """Write a space for every line break, tab and other control character."""
    return "".join(" " if category(one) in _BREAKS else one for one in text)


def without_formula(text: str, delimiter: str = ",") -> str:
    """Return the text in one line, so that no part of it can run as a formula.

    A sign that starts a formula gets an apostrophe in front, at the start of the text and after a
    character at which some spreadsheets split a line into cells, whatever the file says. A comma
    is no danger in a file that has commas itself, because the text is in quotation marks there.
    """
    separators = _SEPARATORS if delimiter == "," else _SEPARATORS | {","}
    start = next((index for index, one in enumerate(text) if not _is_not_seen(one)), len(text))
    safe: list[str] = []
    could_start = False
    for one in text[start:]:
        if could_start and one in _FORMULA_SIGNS:
            safe.append("'")
        # The quotation marks of a split cell disappear.
        could_start = one in separators or (could_start and (one == '"' or _is_not_seen(one)))
        safe.append(one)
    in_front = "'" if text[start : start + 1] in _FORMULA_SIGNS else ""
    return in_front + in_one_line(text[:start] + "".join(safe))


def _is_not_seen(one: str) -> bool:
    return category(one) in _BREAKS | _NOT_SEEN
