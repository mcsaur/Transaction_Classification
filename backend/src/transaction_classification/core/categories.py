"""Rules for the names of categories."""

# A colon separates the two levels. In a QIF file, a category in square brackets is a transfer to
# the account with that name, and an import can create that account (Export Design, section 7.1).
FORBIDDEN_IN_NAMES = ":[]"


def has_forbidden_character(name: str) -> bool:
    """Say whether a budget program could take the name for something else."""
    return any(character in name for character in FORBIDDEN_IN_NAMES)
