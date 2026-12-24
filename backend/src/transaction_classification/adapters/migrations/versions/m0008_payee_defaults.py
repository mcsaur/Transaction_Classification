"""The "always" choices for a payee."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    """Create the table. Nothing existing is replaced."""
    op.create_table(
        "payee_defaults",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sa.Column("payee_id", sa.Text, nullable=False),
        sa.Column("direction", sa.Text, nullable=False),
        sa.Column("account_id", sa.Text),
        sa.Column("transaction_type", sa.Text, nullable=False),
        sa.Column("category_id", sa.Text, nullable=False),
        sa.Column("layout_type", sa.Text, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("created_on", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(["user_id", "payee_id"], ["payees.user_id", "payees.id"]),
        sa.ForeignKeyConstraint(["user_id", "account_id"], ["accounts.user_id", "accounts.id"]),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"], ["categories.user_id", "categories.id"]
        ),
        sa.CheckConstraint("direction IN ('money_out', 'money_in')"),
        sa.CheckConstraint(
            "transaction_type IN ('expense', 'fee', 'refund', 'income', 'transfer_candidate')"
        ),
        sa.CheckConstraint(
            "layout_type IN ('expense', 'fee', 'refund', 'income', 'transfer_candidate', 'unknown')"
        ),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("created_on IS date(created_on)"),
        sqlite_strict=True,
    )
    op.create_index(
        "payee_defaults_all_accounts",
        "payee_defaults",
        ["user_id", "payee_id", "direction"],
        unique=True,
        sqlite_where=sa.text("account_id IS NULL"),
    )
    op.create_index(
        "payee_defaults_one_account",
        "payee_defaults",
        ["user_id", "payee_id", "direction", "account_id"],
        unique=True,
        sqlite_where=sa.text("account_id IS NOT NULL"),
    )
