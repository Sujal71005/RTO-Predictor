from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

class MetaWhatsAppIntegration(Base):
    __tablename__ = "meta_whatsapp_integrations"
    __table_args__ = (UniqueConstraint("phone_number_id", name="uq_meta_phone_number_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    phone_number_id: Mapped[str] = mapped_column(String(100), nullable=False)
    waba_id: Mapped[str] = mapped_column(String(100), nullable=False)
    display_phone_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    business_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    webhook_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    seller = relationship("Seller", back_populates="meta_whatsapp_integrations")
