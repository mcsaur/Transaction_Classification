"""The bank layouts of the user, with all their versions."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    """Create both tables. Nothing existing is replaced."""
    op.create_table(
        "import_profiles",
        sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
        sa.Column("key", sa.Text, primary_key=True, nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("is_active", sa.Integer, nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.UniqueConstraint("user_id", "name"),
        sa.CheckConstraint("key GLOB '[a-z0-9]*' AND key NOT GLOB '*[^a-z0-9-]*'"),
        sa.CheckConstraint("name <> '' AND name = trim(name)"),
        sa.CheckConstraint("is_active IN (0, 1)"),
        sa.CheckConstraint("revision >= 1"),
        sqlite_strict=True,
    )
    op.create_table(
        "import_profile_versions",
        sa.Column("user_id", sa.Text, primary_key=True, nullable=False),
        sa.Column("key", sa.Text, primary_key=True, nullable=False),
        sa.Column("version", sa.Integer, primary_key=True, nullable=False),
        sa.Column("definition", sa.Text, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "key"], ["import_profiles.user_id", "import_profiles.key"]
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.CheckConstraint("version >= 1"),
        sa.CheckConstraint("json_valid(definition) AND json_type(definition) = 'object'"),
        sqlite_strict=True,
    )
    # A key names the layout in shared files and in older versions. It never changes.
    op.execute(
        "CREATE TRIGGER import_profiles_keep_key BEFORE UPDATE OF user_id, key ON import_profiles "
        "WHEN new.key <> old.key OR new.user_id <> old.user_id "
        "BEGIN SELECT RAISE(ABORT, 'The key of a layout never changes.'); END"
    )
    # A saved version is what files were read with. A change is a new version.
    op.execute(
        "CREATE TRIGGER import_profile_versions_never_change BEFORE UPDATE "
        "ON import_profile_versions "
        "BEGIN SELECT RAISE(ABORT, 'A saved version of a layout never changes.'); END"
    )
