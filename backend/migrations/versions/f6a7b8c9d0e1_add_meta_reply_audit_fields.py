"""add inbound Meta reply audit fields

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
"""
from alembic import op
import sqlalchemy as sa

revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name, typ in (("customer_id", sa.Integer()), ("order_id", sa.Integer()), ("intervention_id", sa.Integer())):
        op.add_column("meta_webhook_events", sa.Column(name, typ, nullable=True))
        op.create_foreign_key(f"fk_meta_events_{name}", "meta_webhook_events", name.removesuffix("_id") + "s", [name], ["id"], ondelete="SET NULL")
        op.create_index(f"ix_meta_webhook_events_{name}", "meta_webhook_events", [name])
    op.add_column("meta_webhook_events", sa.Column("reply_type", sa.String(20), nullable=True))
    op.add_column("meta_webhook_events", sa.Column("processing_outcome", sa.String(50), nullable=True))


def downgrade() -> None:
    for name in ("intervention_id", "order_id", "customer_id"):
        op.drop_index(f"ix_meta_webhook_events_{name}", table_name="meta_webhook_events")
        op.drop_constraint(f"fk_meta_events_{name}", "meta_webhook_events", type_="foreignkey")
        op.drop_column("meta_webhook_events", name)
    op.drop_column("meta_webhook_events", "processing_outcome")
    op.drop_column("meta_webhook_events", "reply_type")
