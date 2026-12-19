"""A revision for the preferences of a user."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    """Add the column. SQLite can do this without replacing the table."""
    op.execute(
        "ALTER TABLE users ADD COLUMN preferences_revision INTEGER DEFAULT 1 NOT NULL "
        "CHECK (preferences_revision >= 1)"
    )
