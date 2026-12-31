"""The rules of the user."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    """Create the table. Nothing existing is replaced."""
    op.create_table(
        "rules",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("account_id", sa.Text),
        sa.Column("conditions", sa.Text, nullable=False),
        sa.Column("category_id", sa.Text, nullable=False),
        sa.Column("priority", sa.Text, nullable=False),
        sa.Column("mode", sa.Text, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "name_key"),
        sa.ForeignKeyConstraint(["user_id", "account_id"], ["accounts.user_id", "accounts.id"]),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"], ["categories.user_id", "categories.id"]
        ),
        sa.CheckConstraint("name <> '' AND name = trim(name)"),
        sa.CheckConstraint("name_key <> '' AND name_key = trim(name_key)"),
        sa.CheckConstraint("json_valid(conditions) AND json_type(conditions) = 'array'"),
        sa.CheckConstraint("priority IN ('high', 'normal', 'low')"),
        sa.CheckConstraint("mode IN ('suggest', 'automatic')"),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("revision >= 1"),
        sqlite_strict=True,
    )
