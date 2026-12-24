"""The user's own categories for the categories of a bank."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    """Create the table, and its revision in users. Nothing existing is replaced."""
    op.create_table(
        "bank_category_mappings",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("institution", sa.Text, primary_key=True, nullable=False),
        sa.Column("bank_category", sa.Text, primary_key=True, nullable=False),
        sa.Column("category_id", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"], ["categories.user_id", "categories.id"]
        ),
        sa.CheckConstraint("institution <> '' AND institution = trim(institution)"),
        sa.CheckConstraint("bank_category <> '' AND bank_category = trim(bank_category)"),
        sqlite_strict=True,
    )
    op.execute(
        "ALTER TABLE users ADD COLUMN bank_categories_revision INTEGER DEFAULT 1 NOT NULL"
        " CHECK (bank_categories_revision >= 1)"
    )
