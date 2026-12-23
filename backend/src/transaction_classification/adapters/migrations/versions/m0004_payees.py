"""Payees and the texts that identify them."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    """Create both tables. Nothing existing is replaced."""
    op.create_table(
        "payees",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("ask_each_time", sa.Integer, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "name_key"),
        sa.CheckConstraint("name <> '' AND name = trim(name)"),
        sa.CheckConstraint("name_key <> '' AND name_key = trim(name_key)"),
        sa.CheckConstraint(
            "kind IN ('merchant', 'person', 'payment_service', 'own_account', 'cash', 'other')"
        ),
        sa.CheckConstraint("ask_each_time IN (0, 1)"),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("revision >= 1"),
        sqlite_strict=True,
    )
    op.create_table(
        "payee_aliases",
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
        sa.CheckConstraint("match = 'exact' OR (match = 'prefix' AND length(text) >= 5)"),
        sqlite_strict=True,
    )
