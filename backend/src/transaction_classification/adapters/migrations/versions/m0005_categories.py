"""The user's own categories in two levels."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    """Create the table. Nothing existing is replaced."""
    op.create_table(
        "categories",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("id", sa.Text, primary_key=True, nullable=False),
        sa.Column("template_key", sa.Text),
        sa.Column("parent_id", sa.Text),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "template_key"),
        sa.UniqueConstraint("user_id", "id", "kind"),
        sa.ForeignKeyConstraint(
            ["user_id", "parent_id", "kind"],
            ["categories.user_id", "categories.id", "categories.kind"],
        ),
        sa.CheckConstraint("template_key <> ''"),
        sa.CheckConstraint("parent_id <> id"),
        sa.CheckConstraint("name <> '' AND name = trim(name)"),
        sa.CheckConstraint("instr(name, ':') + instr(name, '[') + instr(name, ']') = 0"),
        sa.CheckConstraint("name_key <> '' AND name_key = trim(name_key)"),
        sa.CheckConstraint("description = trim(description)"),
        sa.CheckConstraint("kind IN ('expense', 'income', 'transfer', 'neutral')"),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("revision >= 1"),
        sqlite_strict=True,
    )
    op.create_index(
        "categories_main_name",
        "categories",
        ["user_id", "name_key"],
        unique=True,
        sqlite_where=sa.text("parent_id IS NULL"),
    )
    op.create_index(
        "categories_child_name",
        "categories",
        ["user_id", "parent_id", "name_key"],
        unique=True,
        sqlite_where=sa.text("parent_id IS NOT NULL"),
    )
