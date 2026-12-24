from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=True, index=True)
    intervention_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("interventions.id", ondelete="SET NULL"), nullable=True, index=True)

    channel: Mapped[str] = mapped_column(String(30), nullable=False)  # whatsapp, sms, call_reminder
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    is_dry_run: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    recipient: Mapped[str] = mapped_column(String(80), nullable=False)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False)  # simulated_sent, sent, failed, blocked_no_consent
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provider_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    intervention = relationship("Intervention", back_populates="notifications")
