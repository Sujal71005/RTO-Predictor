from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class InterventionApproveRequest(BaseModel):
    approved_action: str = Field(min_length=2, max_length=60)
    notes: Optional[str] = Field(default=None, max_length=500)
    execute_now: bool = True


class InterventionResponseUpdateRequest(BaseModel):
    customer_response: str
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("customer_response")
    @classmethod
    def validate_response(cls, v: str) -> str:
        allowed = {
            "awaiting_response",
            "confirmed",
            "declined_confirmation",
            "prepaid_interest",
            "cancelled_by_customer",
            "converted_to_prepaid",
            "no_response",
            "not_applicable",
        }
        val = v.strip().lower()
        if val not in allowed:
            raise ValueError(f"customer_response must be one of: {', '.join(sorted(allowed))}")
        return val


class InterventionOut(BaseModel):
    id: int
    order_id: int
    external_order_id: str
    pincode: str
    order_value: float
    payment_method: str
    risk_category: Optional[str] = None
    rto_probability: Optional[float] = None
    recommended_action: str
    approved_action: Optional[str]
    executed_action: Optional[str]
    execution_status: str
    customer_response: str
    intervention_cost: float
    provider_mode: str
    order_outcome: str
    notes: Optional[str]
    created_at: datetime
    approved_at: Optional[datetime]
    executed_at: Optional[datetime]
    responded_at: Optional[datetime]


class NotificationLogOut(BaseModel):
    id: int
    order_id: Optional[int] = None
    intervention_id: Optional[int] = None
    channel: str
    provider: str
    is_dry_run: bool
    recipient: str
    message_body: str
    delivery_status: str
    retry_count: int
    error_message: Optional[str] = None
    created_at: datetime
