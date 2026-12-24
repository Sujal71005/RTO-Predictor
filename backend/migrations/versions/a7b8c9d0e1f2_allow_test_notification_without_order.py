"""allow standalone notification test logs

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
"""
from alembic import op

revision = "a7b8c9d0e1f2"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("notification_logs", "order_id", nullable=True)


def downgrade() -> None:
    op.alter_column("notification_logs", "order_id", nullable=False)
