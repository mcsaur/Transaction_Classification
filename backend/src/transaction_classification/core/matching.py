"""Matches bank rows with equal entries of a budget by count (Export Design, section 6)."""

from collections.abc import Hashable, Sequence


def matched_by_count(texts: Sequence[str], entries: Sequence[Hashable]) -> int | None:
    """Return how many rows and entries match, for the same account, date and amount.

    texts are the cleaned texts of the bank rows. entries are what the budget says about each of
    its entries. The first ones on both sides belong together, and the rest has no match.

    Return None if it is not clear which belongs to which. Then nothing is matched.
    """
    matched = min(len(texts), len(entries))
    # If one side is all the same and nothing of the other side is left, the order does not matter.
    # Otherwise it would be a guess who belongs together, or who is left.
    entries_are_alike = len(set(entries)) <= 1 and matched == len(texts)
    texts_are_alike = len(set(texts)) <= 1 and matched == len(entries)
    return matched if matched == 0 or entries_are_alike or texts_are_alike else None
