from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("seller_id", "external_customer_id", name="uq_seller_external_customer"),
        Index("ix_customers_seller_phone_lookup_hash", "seller_id", "phone_lookup_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    external_customer_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    phone_masked: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    phone_lookup_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    messaging_consent: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    seller = relationship("Seller", back_populates="customers")
    orders = relationship("Order", back_populates="customer")
