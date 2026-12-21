from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TrainModelRequest(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=500)
    min_pincode_samples: int = Field(default=5, ge=1, le=100)
    activate_if_valid: bool = True


class ModelRegistryOut(BaseModel):
    id: int
    version: str
    algorithm: str
    is_active: bool
    is_synthetic_demo: bool
    training_rows: int
    validation_rows: int
    test_rows: int
    positive_rate: Optional[float]
    metrics: Dict[str, Any]
    candidate_comparison: Dict[str, Any]
    calibration_report: Dict[str, Any]
    feature_importance: Dict[str, Any]
    fairness_report: Dict[str, Any]
    feature_metadata: Dict[str, Any]
    notes: Optional[str]
    trained_at: datetime


class MonitoringOut(BaseModel):
    active_model_version: Optional[str]
    is_demo_model: bool
    total_predictions: int
    risk_distribution: Dict[str, int]
    realized_outcomes_count: int
    realized_metrics: Dict[str, Any]
    feature_drift: Dict[str, Any]
    alerts: List[str]
