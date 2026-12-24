"""add provider message id to notification logs

Revision ID: c3e4f5a6b7c8
Revises: b7d2c8a41f10
"""
from alembic import op
import sqlalchemy as sa

revision = "c3e4f5a6b7c8"
down_revision = "b7d2c8a41f10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("notification_logs", sa.Column("provider_message_id", sa.String(length=255), nullable=True))
    op.create_index("ix_notification_logs_provider_message_id", "notification_logs", ["provider_message_id"])


def downgrade() -> None:
    op.drop_index("ix_notification_logs_provider_message_id", table_name="notification_logs")
    op.drop_column("notification_logs", "provider_message_id")
