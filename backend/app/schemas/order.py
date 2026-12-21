from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class OrderCreateRequest(BaseModel):
    external_order_id: str = Field(min_length=1, max_length=120)
    external_customer_id: str = Field(min_length=1, max_length=120)
    order_date: Optional[datetime] = None
    shipment_date: Optional[datetime] = None
    pincode: str = Field(min_length=6, max_length=12)
    order_value: Decimal = Field(gt=0)
    payment_method: str = Field(min_length=2, max_length=30)
    product_category: str = Field(min_length=1, max_length=120)
    product_sku: Optional[str] = Field(default=None, max_length=120)
    product_name: Optional[str] = Field(default=None, max_length=200)
    customer_phone: Optional[str] = Field(default=None, max_length=40)
    messaging_consent: bool = True
    score_immediately: bool = True

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned.isdigit() or len(cleaned) != 6 or cleaned.startswith("0"):
            raise ValueError("Indian pincode must be a valid 6-digit number not starting with 0")
        return cleaned

    @field_validator("payment_method")
    @classmethod
    def normalize_payment(cls, v: str) -> str:
        val = v.strip().upper()
        if val in {"COD", "CASH ON DELIVERY", "CASH_ON_DELIVERY"}:
            return "COD"
        if val in {"PREPAID", "UPI", "CARD", "NETBANKING", "ONLINE", "WALLET"}:
            return "PREPAID"
        raise ValueError("payment_method must be COD or PREPAID")


class OrderUpdateRequest(BaseModel):
    shipment_date: Optional[datetime] = None
    pincode: Optional[str] = None
    order_value: Optional[Decimal] = Field(default=None, gt=0)
    payment_method: Optional[str] = None
    product_category: Optional[str] = None


class OutcomeUpdateRequest(BaseModel):
    outcome_status: str = Field(description="delivered, rto, pending, cancelled_pre_shipment, or unresolved")
    outcome_reason: Optional[str] = Field(default=None, max_length=255)

    @field_validator("outcome_status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"delivered", "rto", "pending", "cancelled_pre_shipment", "unresolved"}
        val = v.strip().lower()
        if val not in allowed:
            raise ValueError(f"outcome_status must be one of: {', '.join(sorted(allowed))}")
        return val


class PredictionSummaryOut(BaseModel):
    id: int
    order_id: int
    external_order_id: Optional[str] = None
    model_version: str
    is_demo_model: bool
    rto_probability: float
    risk_percentage: float
    risk_category: str
    suggested_action: str
    explanation_summary: str
    feature_contributions: List[Dict[str, Any]]
    pincode_data_source: str
    thresholds_used: Dict[str, Any]
    predicted_at: datetime


class OrderOut(BaseModel):
    id: int
    external_order_id: str
    external_customer_id: str
    order_date: datetime
    shipment_date: Optional[datetime]
    pincode: str
    order_value: float
    payment_method: str
    product_category: str
    source: str
    is_synthetic: bool
    outcome_status: str
    outcome_reason: Optional[str] = None
    latest_prediction: Optional[PredictionSummaryOut] = None
    created_at: datetime


class OrderListResponse(BaseModel):
    items: List[OrderOut]
    total: int
    page: int
    page_size: int


class DataImportOut(BaseModel):
    id: int
    filename: str
    source: str
    status: str
    total_rows: int
    successful_rows: int
    failed_rows: int
    duplicate_rows: int
    is_synthetic: bool
    errors: List[Dict[str, Any]]
    warnings: List[Dict[str, Any]]
    created_at: datetime
