"""Layouts for the exports of budget programs, next to those for bank files."""

from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    """Add the column. All layouts so far are for bank files. No table is replaced."""
    op.execute(
        "ALTER TABLE import_profiles ADD COLUMN kind TEXT DEFAULT 'bank' NOT NULL "
        "CHECK (kind IN ('bank', 'history'))"
    )
    # The saved versions of a layout would not fit another kind.
    op.execute(
        "CREATE TRIGGER import_profiles_keep_kind BEFORE UPDATE OF kind ON import_profiles "
        "WHEN new.kind <> old.kind "
        "BEGIN SELECT RAISE(ABORT, 'The kind of a layout never changes.'); END"
    )
