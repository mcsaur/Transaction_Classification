"""The tables of the settings file (Settings Storage, section 2).

Every table except users has a user_id, also as part of its key. A link to another settings table
must include it, so that the database refuses a link between two users (ADR-020).

A change here needs a migration. A test compares both.
"""

import sqlalchemy as sa

metadata = sa.MetaData()

users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    # One revision for all preferences of the user in app_settings.
    sa.Column("preferences_revision", sa.Integer, nullable=False, server_default=sa.text("1")),
    sa.CheckConstraint("preferences_revision >= 1"),
    sqlite_strict=True,
)

accounts = sa.Table(
    "accounts",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    sa.Column("reference_key", sa.Text, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("institution", sa.Text, nullable=False),
    sa.Column("currency_code", sa.Text, nullable=False),
    sa.Column("changeover_date", sa.Text),
    sa.Column("is_imported", sa.Integer, nullable=False),
    sa.Column("is_active", sa.Integer, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.UniqueConstraint("user_id", "reference_key"),
    sa.UniqueConstraint("user_id", "name"),
    sa.CheckConstraint("reference_key <> '' AND reference_key = trim(reference_key)"),
    sa.CheckConstraint("name <> '' AND name = trim(name)"),
    sa.CheckConstraint("currency_code GLOB '[A-Z][A-Z][A-Z]'"),
    # date() corrects an impossible day such as 2026-02-30, so it is not the same text any more.
    sa.CheckConstraint("changeover_date IS date(changeover_date)"),
    sa.CheckConstraint("is_imported IN (0, 1)"),
    sa.CheckConstraint("is_active IN (0, 1)"),
    sa.CheckConstraint("revision >= 1"),
    sqlite_strict=True,
)

# One row per layout. Its versions are below. A layout is switched off, never deleted.
import_profiles = sa.Table(
    "import_profiles",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("key", sa.Text, primary_key=True, nullable=False),
    # The name of the newest version, so that the database can refuse a name twice.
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

# Every version stays as it was saved. A trigger refuses changes.
import_profile_versions = sa.Table(
    "import_profile_versions",
    metadata,
    sa.Column("user_id", sa.Text, primary_key=True, nullable=False),
    sa.Column("key", sa.Text, primary_key=True, nullable=False),
    sa.Column("version", sa.Integer, primary_key=True, nullable=False),
    sa.Column("definition", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(["user_id", "key"], ["import_profiles.user_id", "import_profiles.key"]),
    sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    sa.CheckConstraint("version >= 1"),
    sa.CheckConstraint("json_valid(definition) AND json_type(definition) = 'object'"),
    sqlite_strict=True,
)

# A payee is a store, a person, a bank and so on. Deleting it deletes its texts too.
payees = sa.Table(
    "payees",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    # The name in lower case and one form of Unicode, so that the database can refuse it twice.
    # The comparison in SQLite itself ignores case only for letters without accents.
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

# The texts that identify a payee, simplified.
payee_aliases = sa.Table(
    "payee_aliases",
    metadata,
    sa.Column("user_id", sa.Text, primary_key=True, nullable=False),
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    sa.Column("payee_id", sa.Text, nullable=False),
    # Empty: for all banks. Never NULL, because SQLite would then accept the same text twice.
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

app_settings = sa.Table(
    "app_settings",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("key", sa.Text, primary_key=True, nullable=False),
    sa.Column("value", sa.Text, nullable=False),
    sqlite_strict=True,
)
