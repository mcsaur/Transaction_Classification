"""What sort of store a payee is, for rules."""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    """Add the column. No payee has a merchant type yet, and no table is replaced."""
    op.execute(
        "ALTER TABLE payees ADD COLUMN merchant_type TEXT "
        "CHECK (merchant_type IS NULL OR "
        "(merchant_type <> '' AND kind IN ('merchant', 'payment_service', 'other')))"
    )
