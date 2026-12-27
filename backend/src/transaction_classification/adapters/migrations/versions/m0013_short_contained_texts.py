"""Texts that a name contains with fewer than five characters."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    """Replace the table to change its check. Nothing links to it, and it has no triggers."""
    op.create_table(
        "new_payee_aliases",
        sa.Column("user_id", sa.Text, primary_key=True, nullable=False),
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sa.Column("payee_id", sa.Text, nullable=False),
        sa.Column("institution", sa.Text, nullable=False),
        sa.Column("match", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(["user_id", "payee_id"], ["payees.user_id", "payees.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint("user_id", "institution", "match", "text"),
        sa.CheckConstraint("institution = trim(institution)"),
        sa.CheckConstraint("text <> '' AND text = trim(text)"),
        # Only the length. That a text matches whole words is a rule for comparing.
        sa.CheckConstraint(
            "match = 'exact' OR (match = 'prefix' AND length(text) >= 2) "
            "OR (match = 'contains' AND length(text) >= 2)"
        ),
        sqlite_strict=True,
    )
    op.execute(
        "INSERT INTO new_payee_aliases (user_id, id, payee_id, institution, match, text) "
        "SELECT user_id, id, payee_id, institution, match, text FROM payee_aliases"
    )
    op.execute("DROP TABLE payee_aliases")
    op.execute("ALTER TABLE new_payee_aliases RENAME TO payee_aliases")
