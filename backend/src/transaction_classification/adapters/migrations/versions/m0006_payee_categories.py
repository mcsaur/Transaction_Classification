"""The possible categories of a payee."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    """Create the table. Nothing existing is replaced."""
    op.create_table(
        "payee_categories",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("payee_id", sa.Text, primary_key=True, nullable=False),
        sa.Column("category_id", sa.Text, primary_key=True, nullable=False),
        sa.ForeignKeyConstraint(["user_id", "payee_id"], ["payees.user_id", "payees.id"]),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"], ["categories.user_id", "categories.id"]
        ),
        sqlite_strict=True,
    )
