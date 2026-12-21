from decimal import Decimal
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, model_validator


class SellerSettingsOut(BaseModel):
    seller_id: int
    business_name: str
    store_platform: str
    currency: str
    low_risk_threshold: float
    high_risk_threshold: float
    thresholds_are_provisional: bool
    intervention_rules: Dict[str, Any]
    cost_assumptions: Dict[str, Any]
    notification_config: Dict[str, Any]
    integration_config: Dict[str, Any]


class SellerSettingsUpdateRequest(BaseModel):
    business_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    store_platform: Optional[str] = Field(default=None, max_length=50)
    low_risk_threshold: Optional[Decimal] = Field(default=None, gt=Decimal("0.0"), lt=Decimal("1.0"))
    high_risk_threshold: Optional[Decimal] = Field(default=None, gt=Decimal("0.0"), lt=Decimal("1.0"))
    thresholds_are_provisional: Optional[bool] = None
    intervention_rules: Optional[Dict[str, Any]] = None
    cost_assumptions: Optional[Dict[str, Any]] = None
    notification_config: Optional[Dict[str, Any]] = None
    integration_config: Optional[Dict[str, Any]] = None

    @model_validator(mode="after")
    def check_thresholds(self) -> "SellerSettingsUpdateRequest":
        if self.low_risk_threshold is not None and self.high_risk_threshold is not None:
            if self.low_risk_threshold >= self.high_risk_threshold:
                raise ValueError("low_risk_threshold must be strictly less than high_risk_threshold")
        return self
