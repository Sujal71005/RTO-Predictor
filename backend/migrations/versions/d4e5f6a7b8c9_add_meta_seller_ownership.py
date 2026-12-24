"""add seller-owned Meta WhatsApp integrations and event ownership

Revision ID: d4e5f6a7b8c9
Revises: c3e4f5a6b7c8
"""
from alembic import op
import sqlalchemy as sa

revision = "d4e5f6a7b8c9"
down_revision = "c3e4f5a6b7c8"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("meta_whatsapp_integrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("seller_id", sa.Integer(), sa.ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("phone_number_id", sa.String(100), nullable=False),
        sa.Column("waba_id", sa.String(100), nullable=False),
        sa.Column("display_phone_number", sa.String(40), nullable=True),
        sa.Column("business_name", sa.String(200), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("webhook_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("phone_number_id", name="uq_meta_phone_number_id"))
    op.create_index("ix_meta_whatsapp_integrations_id", "meta_whatsapp_integrations", ["id"])
    op.create_index("ix_meta_whatsapp_integrations_seller_id", "meta_whatsapp_integrations", ["seller_id"])
    op.add_column("meta_webhook_events", sa.Column("seller_id", sa.Integer(), nullable=True))
    op.add_column("meta_webhook_events", sa.Column("meta_integration_id", sa.Integer(), nullable=True))
    op.add_column("meta_webhook_events", sa.Column("phone_number_id", sa.String(100), nullable=True))
    op.add_column("meta_webhook_events", sa.Column("waba_id", sa.String(100), nullable=True))
    op.create_foreign_key("fk_meta_events_seller", "meta_webhook_events", "sellers", ["seller_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_meta_events_integration", "meta_webhook_events", "meta_whatsapp_integrations", ["meta_integration_id"], ["id"], ondelete="SET NULL")
    for name in ("seller_id", "meta_integration_id", "phone_number_id", "waba_id"):
        op.create_index(f"ix_meta_webhook_events_{name}", "meta_webhook_events", [name])

def downgrade() -> None:
    for name in ("seller_id", "meta_integration_id", "phone_number_id", "waba_id"):
        op.drop_index(f"ix_meta_webhook_events_{name}", table_name="meta_webhook_events")
    op.drop_constraint("fk_meta_events_integration", "meta_webhook_events", type_="foreignkey")
    op.drop_constraint("fk_meta_events_seller", "meta_webhook_events", type_="foreignkey")
    for name in ("seller_id", "meta_integration_id", "phone_number_id", "waba_id"):
        op.drop_column("meta_webhook_events", name)
    op.drop_index("ix_meta_whatsapp_integrations_seller_id", table_name="meta_whatsapp_integrations")
    op.drop_index("ix_meta_whatsapp_integrations_id", table_name="meta_whatsapp_integrations")
    op.drop_table("meta_whatsapp_integrations")
