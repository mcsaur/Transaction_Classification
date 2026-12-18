"""The local user, accounts and preferences.

A migration never changes after a release. It repeats the tables on purpose instead of using
tables.py, which always shows the newest state.
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    """Create the first tables."""
    op.create_table(
        "users",
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sqlite_strict=True,
    )
    op.create_table(
        "accounts",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sa.Column("reference_key", sa.Text, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("institution", sa.Text, nullable=False),
        sa.Column("currency_code", sa.Text, nullable=False),
        sa.Column("changeover_date", sa.Text),
        sa.Column("is_imported", sa.Integer, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "reference_key"),
        sa.UniqueConstraint("user_id", "name"),
        sa.CheckConstraint("reference_key <> '' AND reference_key = trim(reference_key)"),
        sa.CheckConstraint("name <> '' AND name = trim(name)"),
        sa.CheckConstraint("currency_code GLOB '[A-Z][A-Z][A-Z]'"),
        sa.CheckConstraint("changeover_date IS date(changeover_date)"),
        sa.CheckConstraint("is_imported IN (0, 1)"),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("revision >= 1"),
        sqlite_strict=True,
    )
    op.create_table(
        "app_settings",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("key", sa.Text, primary_key=True, nullable=False),
        sa.Column("value", sa.Text, nullable=False),
        sqlite_strict=True,
    )
    # Another key would give every transaction of the account a new number, and the budget program
    # would add all of them again.
    op.execute(
        "CREATE TRIGGER accounts_keep_reference_key BEFORE UPDATE OF reference_key ON accounts "
        "WHEN new.reference_key <> old.reference_key "
        "BEGIN SELECT RAISE(ABORT, 'The reference key of an account never changes.'); END"
    )
