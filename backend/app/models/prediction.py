from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_seller_predicted_at", "seller_id", "predicted_at"),
        Index("ix_predictions_seller_category", "seller_id", "risk_category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    model_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("model_registry.id", ondelete="SET NULL"), nullable=True, index=True)

    model_version: Mapped[str] = mapped_column(String(60), nullable=False)
    is_demo_model: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    rto_probability: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    risk_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    risk_category: Mapped[str] = mapped_column(String(20), nullable=False)  # LOW, MEDIUM, HIGH
    suggested_action: Mapped[str] = mapped_column(String(60), nullable=False)

    explanation_summary: Mapped[str] = mapped_column(Text, nullable=False)
    feature_contributions: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    feature_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    pincode_data_source: Mapped[str] = mapped_column(String(40), default="insufficient_data", nullable=False)
    thresholds_used: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    order = relationship("Order", back_populates="predictions")
    model_record = relationship("ModelRegistry", back_populates="predictions")
    interventions = relationship("Intervention", back_populates="prediction")
