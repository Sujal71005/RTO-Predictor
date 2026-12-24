"""add seller-scoped keyed phone lookup hash

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
"""
from alembic import op
import sqlalchemy as sa

revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customers", sa.Column("phone_lookup_hash", sa.String(64), nullable=True))
    op.create_index("ix_customers_seller_phone_lookup_hash", "customers", ["seller_id", "phone_lookup_hash"])


def downgrade() -> None:
    op.drop_index("ix_customers_seller_phone_lookup_hash", table_name="customers")
    op.drop_column("customers", "phone_lookup_hash")
