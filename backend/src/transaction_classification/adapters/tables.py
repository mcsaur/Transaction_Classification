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
    # Another one for everything in bank_category_mappings.
    sa.Column("bank_categories_revision", sa.Integer, nullable=False, server_default=sa.text("1")),
    sa.CheckConstraint("preferences_revision >= 1"),
    sa.CheckConstraint("bank_categories_revision >= 1"),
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
    # For bank files, or for the exports of budget programs.
    sa.Column("kind", sa.Text, nullable=False, server_default="bank"),
    sa.CheckConstraint("kind IN ('bank', 'history')"),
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

# The user's own descriptions of budget programs, like the layouts above.
target_profiles = sa.Table(
    "target_profiles",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("key", sa.Text, primary_key=True, nullable=False),
    # The name of the newest version, and the same as names are compared.
    sa.Column("program", sa.Text, nullable=False),
    sa.Column("program_key", sa.Text, nullable=False),
    sa.Column("format", sa.Text, nullable=False),
    sa.Column("is_active", sa.Integer, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    # One program can read several formats, each with a profile of its own.
    sa.UniqueConstraint("user_id", "program_key", "format"),
    sa.CheckConstraint("key GLOB '[a-z0-9]*' AND key NOT GLOB '*[^a-z0-9-]*'"),
    sa.CheckConstraint("program <> '' AND program = trim(program)"),
    sa.CheckConstraint("program_key <> '' AND program_key = trim(program_key)"),
    # The program knows the formats. A list here would need a new table for each new one.
    sa.CheckConstraint("format GLOB '[a-z0-9]*' AND format NOT GLOB '*[^a-z0-9]*'"),
    sa.CheckConstraint("is_active IN (0, 1)"),
    sa.CheckConstraint("revision >= 1"),
    sqlite_strict=True,
)

# Every version stays as it was saved. A trigger refuses changes.
target_profile_versions = sa.Table(
    "target_profile_versions",
    metadata,
    sa.Column("user_id", sa.Text, primary_key=True, nullable=False),
    sa.Column("key", sa.Text, primary_key=True, nullable=False),
    sa.Column("version", sa.Integer, primary_key=True, nullable=False),
    sa.Column("definition", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(["user_id", "key"], ["target_profiles.user_id", "target_profiles.key"]),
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
    # The program checks the key, so that a new one needs no new table.
    sa.Column("merchant_type", sa.Text),
    sa.CheckConstraint(
        "merchant_type IS NULL OR "
        "(merchant_type <> '' AND kind IN ('merchant', 'payment_service', 'other'))"
    ),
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
    sa.CheckConstraint(
        "match = 'exact' OR (match = 'prefix' AND length(text) >= 2) "
        "OR (match = 'contains' AND length(text) >= 2)"
    ),
    sqlite_strict=True,
)

# What money was for. A category without a parent is a main one; there are two levels.
categories = sa.Table(
    "categories",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    sa.Column("template_key", sa.Text),
    sa.Column("parent_id", sa.Text),
    sa.Column("name", sa.Text, nullable=False),
    # As for payees: in lower case and one form of Unicode.
    sa.Column("name_key", sa.Text, nullable=False),
    sa.Column("description", sa.Text, nullable=False),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("is_active", sa.Integer, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.UniqueConstraint("user_id", "template_key"),
    # The link includes the kind, so that the database refuses a parent of another kind.
    sa.UniqueConstraint("user_id", "id", "kind"),
    sa.ForeignKeyConstraint(
        ["user_id", "parent_id", "kind"],
        ["categories.user_id", "categories.id", "categories.kind"],
    ),
    sa.CheckConstraint("template_key <> ''"),
    sa.CheckConstraint("parent_id <> id"),
    sa.CheckConstraint("name <> '' AND name = trim(name)"),
    # The same characters as in core/categories.py.
    sa.CheckConstraint("instr(name, ':') + instr(name, '[') + instr(name, ']') = 0"),
    sa.CheckConstraint("name_key <> '' AND name_key = trim(name_key)"),
    sa.CheckConstraint("description = trim(description)"),
    sa.CheckConstraint("kind IN ('expense', 'income', 'transfer', 'neutral')"),
    sa.CheckConstraint("is_active IN (0, 1)"),
    sa.CheckConstraint("revision >= 1"),
    # Two indexes, because SQLite treats two NULL values as different: a single one would accept
    # the same main category twice.
    sa.Index(
        "categories_main_name",
        "user_id",
        "name_key",
        unique=True,
        sqlite_where=sa.text("parent_id IS NULL"),
    ),
    sa.Index(
        "categories_child_name",
        "user_id",
        "parent_id",
        "name_key",
        unique=True,
        sqlite_where=sa.text("parent_id IS NOT NULL"),
    ),
    sqlite_strict=True,
)

# What a payee can stand for. Only suggestions: nothing here chooses a category.
payee_categories = sa.Table(
    "payee_categories",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("payee_id", sa.Text, primary_key=True, nullable=False),
    sa.Column("category_id", sa.Text, primary_key=True, nullable=False),
    sa.ForeignKeyConstraint(["user_id", "payee_id"], ["payees.user_id", "payees.id"]),
    sa.ForeignKeyConstraint(["user_id", "category_id"], ["categories.user_id", "categories.id"]),
    sqlite_strict=True,
)

# What the user chose with "always for this payee".
payee_defaults = sa.Table(
    "payee_defaults",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    sa.Column("payee_id", sa.Text, nullable=False),
    sa.Column("direction", sa.Text, nullable=False),
    # Only for this account. NULL: for all.
    sa.Column("account_id", sa.Text),
    sa.Column("transaction_type", sa.Text, nullable=False),
    sa.Column("category_id", sa.Text, nullable=False),
    # What the bank's layout gave the row for which the user chose this.
    sa.Column("layout_type", sa.Text, nullable=False),
    sa.Column("is_active", sa.Integer, nullable=False),
    sa.Column("created_on", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(["user_id", "payee_id"], ["payees.user_id", "payees.id"]),
    sa.ForeignKeyConstraint(["user_id", "account_id"], ["accounts.user_id", "accounts.id"]),
    sa.ForeignKeyConstraint(["user_id", "category_id"], ["categories.user_id", "categories.id"]),
    sa.CheckConstraint("direction IN ('money_out', 'money_in')"),
    sa.CheckConstraint(
        "transaction_type IN ('expense', 'fee', 'refund', 'income', 'transfer_candidate')"
    ),
    sa.CheckConstraint(
        "layout_type IN ('expense', 'fee', 'refund', 'income', 'transfer_candidate', 'unknown')"
    ),
    sa.CheckConstraint("is_active IN (0, 1)"),
    sa.CheckConstraint("created_on IS date(created_on)"),
    # One per payee, direction and account. Two indexes, for the same reason as for categories.
    sa.Index(
        "payee_defaults_all_accounts",
        "user_id",
        "payee_id",
        "direction",
        unique=True,
        sqlite_where=sa.text("account_id IS NULL"),
    ),
    sa.Index(
        "payee_defaults_one_account",
        "user_id",
        "payee_id",
        "direction",
        "account_id",
        unique=True,
        sqlite_where=sa.text("account_id IS NOT NULL"),
    ),
    sqlite_strict=True,
)

# The user's own category for a category of a bank. Both texts are saved as they are compared.
bank_category_mappings = sa.Table(
    "bank_category_mappings",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("institution", sa.Text, primary_key=True, nullable=False),
    sa.Column("bank_category", sa.Text, primary_key=True, nullable=False),
    sa.Column("category_id", sa.Text, nullable=False),
    sa.ForeignKeyConstraint(["user_id", "category_id"], ["categories.user_id", "categories.id"]),
    sa.CheckConstraint("institution <> '' AND institution = trim(institution)"),
    sa.CheckConstraint("bank_category <> '' AND bank_category = trim(bank_category)"),
    sqlite_strict=True,
)

# Rules that choose a category. Their conditions are JSON, and the program checks what they name.
rules = sa.Table(
    "rules",
    metadata,
    sa.Column("user_id", sa.Text, sa.ForeignKey("users.id"), primary_key=True, nullable=False),
    sa.Column("id", sa.Text, primary_key=True, nullable=False),
    sa.Column("name", sa.Text, nullable=False),
    # As for payees: in lower case and one form of Unicode.
    sa.Column("name_key", sa.Text, nullable=False),
    # Only for this account. NULL: a general rule.
    sa.Column("account_id", sa.Text),
    sa.Column("conditions", sa.Text, nullable=False),
    sa.Column("category_id", sa.Text, nullable=False),
    sa.Column("priority", sa.Text, nullable=False),
    sa.Column("mode", sa.Text, nullable=False),
    sa.Column("is_active", sa.Integer, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.UniqueConstraint("user_id", "name_key"),
    sa.ForeignKeyConstraint(["user_id", "account_id"], ["accounts.user_id", "accounts.id"]),
    sa.ForeignKeyConstraint(["user_id", "category_id"], ["categories.user_id", "categories.id"]),
    sa.CheckConstraint("name <> '' AND name = trim(name)"),
    sa.CheckConstraint("name_key <> '' AND name_key = trim(name_key)"),
    sa.CheckConstraint("json_valid(conditions) AND json_type(conditions) = 'array'"),
    sa.CheckConstraint("priority IN ('high', 'normal', 'low')"),
    sa.CheckConstraint("mode IN ('suggest', 'automatic')"),
    sa.CheckConstraint("is_active IN (0, 1)"),
    sa.CheckConstraint("revision >= 1"),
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
