from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("seller_id", "external_order_id", name="uq_seller_external_order"),
        Index("ix_orders_seller_order_date", "seller_id", "order_date"),
        Index("ix_orders_seller_pincode", "seller_id", "pincode"),
        Index("ix_orders_seller_category", "seller_id", "product_category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    data_import_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("data_imports.id", ondelete="SET NULL"), nullable=True, index=True)

    external_order_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    external_customer_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    order_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    shipment_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    pincode: Mapped[str] = mapped_column(String(12), nullable=False, index=True)
    order_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False, index=True)  # COD or PREPAID
    product_category: Mapped[str] = mapped_column(String(120), nullable=False, index=True)

    # Optional point-in-time customer stats supplied at import/order time
    reported_previous_orders: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reported_previous_delivered: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    reported_previous_rto: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    source: Mapped[str] = mapped_column(String(40), default="api", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    seller = relationship("Seller", back_populates="orders")
    customer = relationship("Customer", back_populates="orders")
    product = relationship("Product", back_populates="orders")
    data_import = relationship("DataImport", back_populates="orders")
    outcome = relationship("OrderOutcome", back_populates="order", uselist=False, cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="order", cascade="all, delete-orphan", order_by="Prediction.predicted_at.desc()")
    interventions = relationship("Intervention", back_populates="order", cascade="all, delete-orphan", order_by="Intervention.created_at.desc()")
