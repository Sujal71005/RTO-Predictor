from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    seller_id: Mapped[int] = mapped_column(Integer, ForeignKey("sellers.id", ondelete="CASCADE"), nullable=False, index=True)

    version: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    training_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validation_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    test_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    positive_rate: Mapped[Optional[float]] = mapped_column(nullable=True)

    metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    candidate_comparison: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    calibration_report: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    feature_importance: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    fairness_report: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    feature_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    trained_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    seller = relationship("Seller", back_populates="models")
    predictions = relationship("Prediction", back_populates="model_record")
