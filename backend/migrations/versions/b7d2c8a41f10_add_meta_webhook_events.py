"""add durable Meta webhook events

Revision ID: b7d2c8a41f10
Revises: 939ac618fd50
"""
from alembic import op
import sqlalchemy as sa

revision = "b7d2c8a41f10"
down_revision = "939ac618fd50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "meta_webhook_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("message_id", sa.String(length=255), nullable=True),
        sa.Column("event_status", sa.String(length=40), nullable=True),
        sa.Column("processing_status", sa.String(length=30), nullable=False, server_default="received"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("event_key", name="uq_meta_webhook_event_key"),
    )
    op.create_index("ix_meta_webhook_events_id", "meta_webhook_events", ["id"])
    op.create_index("ix_meta_webhook_events_message_id", "meta_webhook_events", ["message_id"])


def downgrade() -> None:
    op.drop_index("ix_meta_webhook_events_message_id", table_name="meta_webhook_events")
    op.drop_index("ix_meta_webhook_events_id", table_name="meta_webhook_events")
    op.drop_table("meta_webhook_events")
