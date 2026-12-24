from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict

from sqlalchemy import Boolean, DateTime, Integer, JSON, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def default_intervention_rules() -> Dict[str, Any]:
    return {
        "LOW": {
            "recommended_action": "no_action",
            "auto_execute": False,
            "description": "Proceed with standard fulfillment without extra friction.",
        },
        "MEDIUM": {
            "recommended_action": "whatsapp_confirmation",
            "fallback_action": "sms_confirmation",
            "auto_execute": False,
            "description": "Send lightweight WhatsApp/SMS order confirmation.",
        },
        "HIGH": {
            "recommended_action": "manual_review",
            "secondary_actions": ["whatsapp_confirmation", "prepaid_nudge", "address_verification", "partial_advance", "confirmation_call"],
            "auto_execute": False,
            "description": "Route to manual review queue with confirmation call or prepaid nudge option (never auto-reject).",
        },
    }


def default_cost_assumptions() -> Dict[str, float]:
    return {
        "forward_shipping_cost": 75.0,
        "reverse_shipping_cost": 85.0,
        "packaging_cost": 25.0,
        "operational_handling_cost": 20.0,
        "whatsapp_cost": 1.2,
        "sms_cost": 0.4,
        "confirmation_call_cost": 12.0,
        "prepaid_incentive_cost": 50.0,
        "manual_review_cost": 15.0,
    }


def default_notification_config() -> Dict[str, Any]:
    return {
        "whatsapp_enabled": False,
        "whatsapp_mode": "dry_run",
        "sms_enabled": False,
        "sms_mode": "dry_run",
        "require_customer_consent": True,
        "auto_trigger_high_risk": False,
        "auto_trigger_medium_risk": False,
        "high_risk_auto_action": "whatsapp_confirmation",
        "medium_risk_auto_action": "whatsapp_confirmation",
        "auto_fallback_to_sms": False,
        "call_enabled": False,
        "call_mode": "dry_run",
        "whatsapp_template": "Hi! Please confirm your order {order_id} (Rs.{order_value}) to pincode {pincode}. Reply YES to confirm or NO to cancel.",
        "sms_template": "Confirm order {order_id} for Rs.{order_value}. Reply YES to ship.",
    }


def default_integration_config() -> Dict[str, Any]:
    return {
        "shopify": {
            "configured": False,
            "store_domain": "",
            "api_version": "2024-10",
            "webhook_verified": False,
        },
        "woocommerce": {
            "configured": False,
            "store_url": "",
            "webhook_verified": False,
        },
    }


class Seller(Base):
    __tablename__ = "sellers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    business_name: Mapped[str] = mapped_column(String(200), nullable=False)
    store_platform: Mapped[str] = mapped_column(String(50), default="csv", nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)

    # Provisional configurable risk thresholds (0.0 to 1.0)
    low_risk_threshold: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("0.3000"), nullable=False)
    high_risk_threshold: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=Decimal("0.6000"), nullable=False)
    thresholds_are_provisional: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Configurable policy, cost, notification & store integration JSON blobs
    intervention_rules: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_intervention_rules, nullable=False)
    cost_assumptions: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_cost_assumptions, nullable=False)
    notification_config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_notification_config, nullable=False)
    integration_config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=default_integration_config, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    users = relationship("User", back_populates="seller", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="seller", cascade="all, delete-orphan")
    customers = relationship("Customer", back_populates="seller", cascade="all, delete-orphan")
    products = relationship("Product", back_populates="seller", cascade="all, delete-orphan")
    data_imports = relationship("DataImport", back_populates="seller", cascade="all, delete-orphan")
    models = relationship("ModelRegistry", back_populates="seller", cascade="all, delete-orphan")
    meta_whatsapp_integrations = relationship("MetaWhatsAppIntegration", back_populates="seller", cascade="all, delete-orphan")
