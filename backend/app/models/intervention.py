from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Intervention(Base):
    __tablename__ = "interventions"
    __table_args__ = (
        Index("ix_interventions_seller_status", "seller_id", "execution_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True, index=True)

    recommended_action: Mapped[str] = mapped_column(String(60), nullable=False)
    approved_action: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    executed_action: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)

    # pending_approval, approved, executed_dry_run, executed_live, skipped, failed
    execution_status: Mapped[str] = mapped_column(String(40), default="pending_approval", nullable=False)
    # awaiting_response, confirmed, cancelled_by_customer, converted_to_prepaid, no_response, not_applicable
    customer_response: Mapped[str] = mapped_column(String(40), default="awaiting_response", nullable=False)

    intervention_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(30), default="dry_run", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    order = relationship("Order", back_populates="interventions")
    prediction = relationship("Prediction", back_populates="interventions")
    notifications = relationship("NotificationLog", back_populates="intervention", cascade="all, delete-orphan")
