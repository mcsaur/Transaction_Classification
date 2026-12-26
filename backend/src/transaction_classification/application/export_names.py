"""Finds the names that a budget program would get in another way (Export Design, section 2.2)."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from transaction_classification.application.categories import Category
from transaction_classification.application.export_file import (
    Entry,
    FileWriter,
    category_text,
)
from transaction_classification.application.targets import (
    Content,
    FileFormat,
    TargetProfile,
)
from transaction_classification.core.cleanup import simple_text


class NameKind(StrEnum):
    """What has the name, in the order of the page. A code never changes its meaning."""

    ACCOUNT = "account"
    PAYEE = "payee"
    CATEGORY = "category"


@dataclass(frozen=True)
class ChangedName:
    """A name that is written differently. The budget program could add it as a new one."""

    kind: NameKind
    name: str = field(repr=False)
    written: str = field(repr=False)


@dataclass(frozen=True)
class SameCategory:
    """Different categories that would become one in the budget program."""

    written: str = field(repr=False)
    names: tuple[str, ...] = field(repr=False)
    row_ids: tuple[str, ...]


@dataclass(frozen=True)
class NameCheck:
    """What the file does to the names in it."""

    # Each name once.
    changed: tuple[ChangedName, ...]
    # Entries whose note is not exactly the text of the bank.
    changed_notes: int
    same_categories: tuple[SameCategory, ...]
    # Accounts that get a linked transfer, although the file cannot name them.
    accounts_not_writable: tuple[str, ...]
    rows_to_them: tuple[str, ...]


def check_names(
    entries: Sequence[Entry],
    accounts: Mapping[str, str],
    categories: Mapping[str, Category],
    target: TargetProfile,
    writer: FileWriter,
) -> NameCheck:
    """Compare every name with what the writer makes of it. accounts has the names by ID."""
    style = target.options.category_style
    # By category. A linked transfer names an account instead.
    rows: defaultdict[str, list[str]] = defaultdict(list)
    for one in entries:
        if style is not None and one.to_account_id is None and one.category_id is not None:
            rows[one.category_id] += one.row_ids
    originals: dict[str, str] = {}
    written: dict[str, str] = {}
    if style is not None:
        plain = style.model_copy(update={"replace": {}})
        for one_id in rows:
            originals[one_id] = category_text(categories[one_id], categories, plain)
            as_in_file = category_text(categories[one_id], categories, style)
            written[one_id] = writer.as_written(as_in_file)

    names = {(NameKind.CATEGORY, originals[one]): written[one] for one in rows}
    for kind, name in _other_names(entries, accounts, target):
        names[kind, name] = writer.as_written(name)
    order = list(NameKind)
    changed = sorted(
        (ChangedName(kind, name, new) for (kind, name), new in names.items() if new != name),
        key=lambda one: (order.index(one.kind), simple_text(one.name)),
    )
    has_notes = target.options.note is not None
    to_them = [
        one
        for one in entries
        if one.to_account_id is not None and not writer.can_link_to(accounts[one.to_account_id])
    ]
    return NameCheck(
        changed=tuple(changed),
        changed_notes=sum(
            has_notes and writer.as_written(one.original_text) != one.original_text
            for one in entries
        ),
        same_categories=_same_categories(originals, written, rows),
        accounts_not_writable=tuple(dict.fromkeys(str(one.to_account_id) for one in to_them)),
        rows_to_them=tuple(row_id for one in to_them for row_id in one.row_ids),
    )


def _other_names(
    entries: Iterable[Entry], accounts: Mapping[str, str], target: TargetProfile
) -> Iterable[tuple[NameKind, str]]:
    columns = target.options.columns or ()
    has_accounts = target.format is FileFormat.QIF or any(
        one.content is Content.ACCOUNT for one in columns
    )
    for one in entries:
        yield NameKind.ACCOUNT if one.payee_is_account else NameKind.PAYEE, one.payee
        if has_accounts:
            yield NameKind.ACCOUNT, accounts[one.account_id]
            if one.to_account_id is not None:
                yield NameKind.ACCOUNT, accounts[one.to_account_id]


def _same_categories(
    originals: Mapping[str, str], written: Mapping[str, str], rows: Mapping[str, Sequence[str]]
) -> tuple[SameCategory, ...]:
    # Capitals do not count, because a budget program can ignore them.
    groups: defaultdict[str, list[str]] = defaultdict(list)
    for category_id, text in written.items():
        groups[simple_text(text)].append(category_id)
    return tuple(
        SameCategory(
            written[ids[0]],
            tuple(sorted(originals[one] for one in ids)),
            tuple(row_id for one in ids for row_id in rows[one]),
        )
        for _, ids in sorted(groups.items())
        if len(ids) > 1
    )
