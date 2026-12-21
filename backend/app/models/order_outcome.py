from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# Valid normalized outcome statuses:
# - delivered
# - rto
# - pending
# - cancelled_pre_shipment
# - unresolved
ELIGIBLE_TRAINING_STATUSES = {"delivered", "rto"}


class OrderOutcome(Base):
    __tablename__ = "order_outcomes"
    __table_args__ = (
        Index("ix_order_outcomes_seller_status", "seller_id", "outcome_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)

    outcome_status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    raw_status: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    outcome_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    order = relationship("Order", back_populates="outcome")
