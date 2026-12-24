from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.integrations.notifications import dispatch_intervention_notification
from app.models.intervention import Intervention
from app.models.order import Order
from app.models.prediction import Prediction
from app.models.seller import Seller, default_cost_assumptions


def _estimate_action_cost(action: str, seller: Seller) -> Decimal:
    costs = seller.cost_assumptions or default_cost_assumptions()
    mapping = {
        "no_action": 0.0,
        "whatsapp_confirmation": float(costs.get("whatsapp_cost", 1.2)),
        "address_verification": float(costs.get("whatsapp_cost", 1.2)),
        "partial_advance": float(costs.get("whatsapp_cost", 1.2)) + float(costs.get("partial_advance_fee", 5.0)),
        "sms_confirmation": float(costs.get("sms_cost", 0.4)),
        "confirmation_call": float(costs.get("confirmation_call_cost", 12.0)),
        "prepaid_nudge": float(costs.get("whatsapp_cost", 1.2)) + float(costs.get("prepaid_incentive_cost", 50.0)),
        "manual_review": float(costs.get("manual_review_cost", 15.0)),
    }
    return Decimal(f"{mapping.get(action, 0.0):.2f}")


def create_recommended_intervention(
    db: Session,
    seller: Seller,
    order: Order,
    prediction: Prediction,
) -> Optional[Intervention]:
    """Create a pending intervention record whenever the decision engine recommends an action."""
    if prediction.suggested_action == "no_action":
        return None

    intervention = Intervention(
        seller_id=seller.id,
        order_id=order.id,
        prediction_id=prediction.id,
        recommended_action=prediction.suggested_action,
        execution_status="pending_approval",
        customer_response="awaiting_response",
        intervention_cost=Decimal("0.00"),
        provider_mode="dry_run",
    )
    db.add(intervention)
    db.commit()
    db.refresh(intervention)

    # Optional automatic WhatsApp/SMS trigger for HIGH-risk orders (still dry-run by default & consent-guarded).
    notif_cfg = seller.notification_config or {}
    if ((prediction.risk_category == "HIGH" and bool(notif_cfg.get("auto_trigger_high_risk", False))) or
        (prediction.risk_category == "MEDIUM" and bool(notif_cfg.get("auto_trigger_medium_risk", False)))):
        key = "high_risk_auto_action" if prediction.risk_category == "HIGH" else "medium_risk_auto_action"
        auto_action = str(notif_cfg.get(key, "whatsapp_confirmation"))
        if auto_action not in {
            "whatsapp_confirmation",
            "prepaid_nudge",
            "address_verification",
            "partial_advance",
            "sms_confirmation",
            "confirmation_call",
        }:
            auto_action = "whatsapp_confirmation"
        intervention = approve_and_execute_intervention(
            db=db,
            seller=seller,
            intervention=intervention,
            approved_action=auto_action,
            notes=f"Auto-triggered on {prediction.risk_category} RTO risk score",
            execute_now=True,
        )

    return intervention


def approve_and_execute_intervention(
    db: Session,
    seller: Seller,
    intervention: Intervention,
    approved_action: str,
    notes: Optional[str] = None,
    execute_now: bool = True,
) -> Intervention:
    order = db.query(Order).filter(Order.id == intervention.order_id, Order.seller_id == seller.id).first()
    if not order:
        raise ValueError("Associated order not found")

    now = datetime.now(timezone.utc)
    intervention.approved_action = approved_action
    intervention.approved_at = now
    if notes:
        intervention.notes = notes

    if not execute_now:
        intervention.execution_status = "approved"
        db.commit()
        db.refresh(intervention)
        return intervention

    intervention.executed_action = approved_action
    intervention.executed_at = now
    intervention.intervention_cost = _estimate_action_cost(approved_action, seller)

    if approved_action in {"whatsapp_confirmation", "sms_confirmation", "prepaid_nudge", "address_verification", "partial_advance", "confirmation_call"}:
        notif = dispatch_intervention_notification(
            db=db,
            seller=seller,
            order=order,
            intervention=intervention,
            action=approved_action,
        )
        intervention.provider_mode = "dry_run" if notif.is_dry_run else "live"
        if notif.delivery_status == "simulated_sent":
            intervention.execution_status = "executed_dry_run"
        elif notif.delivery_status == "sent":
            intervention.execution_status = "executed_live"
        else:
            intervention.execution_status = "failed"
            intervention.notes = f"{notes or ''} [{notif.error_message}]".strip()
    elif approved_action == "manual_review":
        intervention.provider_mode = "manual"
        intervention.execution_status = "executed_dry_run"
    elif approved_action == "skip":
        intervention.execution_status = "skipped"
        intervention.customer_response = "not_applicable"
        intervention.intervention_cost = Decimal("0.00")
    else:
        intervention.execution_status = "executed_dry_run"

    db.commit()
    db.refresh(intervention)
    return intervention
