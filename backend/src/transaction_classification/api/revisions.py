"""Revisions as they are written in the headers ETag and If-Match (API Specification, section 2)."""

import re

from transaction_classification.application.settings import OldRevisionError


def revision_out(revision: int) -> str:
    """Return the header for a revision, for example "3" with the quotation marks."""
    return f'"{revision}"'


def revision_in(if_match: str) -> int:
    """Return the revision from a header such as "3", with the quotation marks."""
    found = re.fullmatch(r'"([1-9][0-9]{0,15})"', if_match)
    if not found:  # no revision that this program gave out
        raise OldRevisionError
    return int(found[1])
