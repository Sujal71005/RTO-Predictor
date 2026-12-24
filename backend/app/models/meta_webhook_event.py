from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class MetaWebhookEvent(Base):
    __tablename__ = "meta_webhook_events"
    __table_args__ = (UniqueConstraint("event_key", name="uq_meta_webhook_event_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_key: Mapped[str] = mapped_column(String(255), nullable=False)
    seller_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="SET NULL"), nullable=True, index=True)
    meta_integration_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("meta_whatsapp_integrations.id", ondelete="SET NULL"), nullable=True, index=True)
    customer_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    intervention_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("interventions.id", ondelete="SET NULL"), nullable=True, index=True)
    phone_number_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    waba_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    event_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    processing_status: Mapped[str] = mapped_column(String(30), nullable=False, default="received")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reply_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    processing_outcome: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    seller = relationship("Seller")
    meta_integration = relationship("MetaWhatsAppIntegration")
