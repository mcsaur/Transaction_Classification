"""The target profiles of the user, with all their versions."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    """Create both tables. Nothing existing is replaced."""
    op.create_table(
        "target_profiles",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("key", sa.Text, primary_key=True, nullable=False),
        sa.Column("program", sa.Text, nullable=False),
        sa.Column("program_key", sa.Text, nullable=False),
        sa.Column("format", sa.Text, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "program_key", "format"),
        sa.CheckConstraint("key GLOB '[a-z0-9]*' AND key NOT GLOB '*[^a-z0-9-]*'"),
        sa.CheckConstraint("program <> '' AND program = trim(program)"),
        sa.CheckConstraint("program_key <> '' AND program_key = trim(program_key)"),
        sa.CheckConstraint("format GLOB '[a-z0-9]*' AND format NOT GLOB '*[^a-z0-9]*'"),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("revision >= 1"),
        sqlite_strict=True,
    )
    op.create_table(
        "target_profile_versions",
        sa.Column("user_id", sa.Text, primary_key=True, nullable=False),
        sa.Column("key", sa.Text, primary_key=True, nullable=False),
        sa.Column("version", sa.Integer, primary_key=True, nullable=False),
        sa.Column("definition", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "key"], ["target_profiles.user_id", "target_profiles.key"]
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.CheckConstraint("version >= 1"),
        sa.CheckConstraint("json_valid(definition) AND json_type(definition) = 'object'"),
        sqlite_strict=True,
    )
    # The preferred profile will name the key. The format decides what the definition can say.
    op.execute(
        "CREATE TRIGGER target_profiles_keep_key BEFORE UPDATE OF user_id, key, format "
        "ON target_profiles "
        "WHEN new.key <> old.key OR new.user_id <> old.user_id OR new.format <> old.format "
        "BEGIN SELECT RAISE(ABORT, 'The key and format of a target profile never change.'); END"
    )
    op.execute(
        "CREATE TRIGGER target_profile_versions_never_change BEFORE UPDATE "
        "ON target_profile_versions "
        "BEGIN SELECT RAISE(ABORT, 'A saved version of a target profile never changes.'); END"
    )
