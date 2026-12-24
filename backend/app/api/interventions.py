from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_seller
from pydantic import BaseModel

from app.integrations.notifications import INTERVENTION_PLAYBOOK
from app.models.customer import Customer
from app.models.intervention import Intervention
from app.models.notification_log import NotificationLog
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.seller import Seller
from app.schemas.intervention import (
    InterventionApproveRequest,
    InterventionOut,
    InterventionResponseUpdateRequest,
    NotificationLogOut,
)
from app.services.intervention_service import approve_and_execute_intervention

router = APIRouter(prefix="/interventions", tags=["Interventions"])


def _to_out(inter: Intervention) -> InterventionOut:
    ord_obj = inter.order
    pred = inter.prediction
    return InterventionOut(
        id=inter.id,
        order_id=inter.order_id,
        external_order_id=ord_obj.external_order_id if ord_obj else str(inter.order_id),
        pincode=ord_obj.pincode if ord_obj else "",
        order_value=float(ord_obj.order_value) if ord_obj else 0.0,
        payment_method=ord_obj.payment_method if ord_obj else "",
        risk_category=pred.risk_category if pred else None,
        rto_probability=float(pred.rto_probability) if pred else None,
        recommended_action=inter.recommended_action,
        approved_action=inter.approved_action,
        executed_action=inter.executed_action,
        execution_status=inter.execution_status,
        customer_response=inter.customer_response,
        intervention_cost=float(inter.intervention_cost),
        provider_mode=inter.provider_mode,
        order_outcome=ord_obj.outcome.outcome_status if (ord_obj and ord_obj.outcome) else "pending",
        notes=inter.notes,
        created_at=inter.created_at,
        approved_at=inter.approved_at,
        executed_at=inter.executed_at,
        responded_at=inter.responded_at,
    )


@router.get("", response_model=List[InterventionOut])
def list_interventions(
    execution_status: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    query = (
        db.query(Intervention)
        .options(
            joinedload(Intervention.order).joinedload(Order.outcome),
            joinedload(Intervention.prediction),
        )
        .filter(Intervention.seller_id == seller.id)
    )
    if execution_status:
        query = query.filter(Intervention.execution_status == execution_status)
    rows = query.order_by(Intervention.created_at.desc()).limit(limit).all()
    return [_to_out(r) for r in rows]


@router.post("/{intervention_id}/approve", response_model=InterventionOut)
def approve_intervention(
    intervention_id: int,
    payload: InterventionApproveRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    inter = (
        db.query(Intervention)
        .options(
            joinedload(Intervention.order).joinedload(Order.outcome),
            joinedload(Intervention.prediction),
        )
        .filter(Intervention.id == intervention_id, Intervention.seller_id == seller.id)
        .first()
    )
    if not inter:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intervention not found.")

    try:
        updated = approve_and_execute_intervention(
            db=db,
            seller=seller,
            intervention=inter,
            approved_action=payload.approved_action,
            notes=payload.notes,
            execute_now=payload.execute_now,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _to_out(updated)


@router.patch("/{intervention_id}/response", response_model=InterventionOut)
def record_customer_response(
    intervention_id: int,
    payload: InterventionResponseUpdateRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    inter = (
        db.query(Intervention)
        .options(
            joinedload(Intervention.order).joinedload(Order.outcome),
            joinedload(Intervention.prediction),
        )
        .filter(Intervention.id == intervention_id, Intervention.seller_id == seller.id)
        .first()
    )
    if not inter:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intervention not found.")

    inter.customer_response = payload.customer_response
    inter.responded_at = datetime.now(timezone.utc)
    if payload.notes:
        inter.notes = payload.notes
    db.commit()
    db.refresh(inter)
    return _to_out(inter)


@router.get("/notifications", response_model=List[NotificationLogOut])
def list_notification_logs(
    limit: int = Query(default=100, ge=1, le=500),
    provider_message_id: Optional[str] = Query(default=None, min_length=1, max_length=255),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    query = db.query(NotificationLog).filter(NotificationLog.seller_id == seller.id)
    if provider_message_id:
        query = query.filter(NotificationLog.provider_message_id == provider_message_id)
    return (
        query
        .order_by(NotificationLog.created_at.desc())
        .limit(limit)
        .all()
    )


class SimulatedReplyRequest(BaseModel):
    reply_action: str


@router.get("/playbook")
def get_intervention_playbook(seller: Seller = Depends(get_current_seller)):
    """Return all supported RTO-reduction intervention techniques and their WhatsApp/SMS copy."""
    return [
        {"action": key, **value}
        for key, value in INTERVENTION_PLAYBOOK.items()
    ]


@router.post("/{intervention_id}/simulate-reply", response_model=InterventionOut)
def simulate_customer_reply(
    intervention_id: int,
    payload: SimulatedReplyRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    """Simulate an incoming WhatsApp/SMS customer reply to close the intervention loop."""
    inter = (
        db.query(Intervention)
        .options(
            joinedload(Intervention.order).joinedload(Order.outcome),
            joinedload(Intervention.prediction),
        )
        .filter(Intervention.id == intervention_id, Intervention.seller_id == seller.id)
        .first()
    )
    if not inter:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intervention not found.")

    action = payload.reply_action.strip().lower()
    now = datetime.now(timezone.utc)
    order = inter.order

    if action == "confirm_order":
        inter.customer_response = "confirmed"
        inter.notes = "Simulated reply: Customer confirmed order"
    elif action == "verify_address":
        inter.customer_response = "confirmed"
        inter.notes = "Simulated reply: Customer verified address & landmark"
    elif action == "convert_to_prepaid":
        inter.customer_response = "converted_to_prepaid"
        inter.notes = "Simulated reply: Customer converted COD order to PREPAID"
        if order:
            order.payment_method = "PREPAID"
    elif action == "pay_partial_advance":
        inter.customer_response = "converted_to_prepaid"
        inter.notes = "Simulated reply: Customer paid Rs.99 token advance (balance on delivery)"
    elif action == "cancel_order":
        inter.customer_response = "cancelled_by_customer"
        inter.notes = "Simulated reply: Customer cancelled order pre-shipment"
        if order:
            if order.outcome:
                order.outcome.outcome_status = "cancelled_pre_shipment"
                order.outcome.raw_status = "cancelled_by_customer"
            else:
                db.add(
                    OrderOutcome(
                        seller_id=seller.id,
                        order_id=order.id,
                        outcome_status="cancelled_pre_shipment",
                        raw_status="cancelled_by_customer",
                    )
                )
    elif action == "opt_out":
        inter.customer_response = "no_response"
        inter.notes = "Simulated reply: Customer opted out of WhatsApp/SMS notifications"
        if order and order.customer_id:
            cust = db.query(Customer).filter(Customer.id == order.customer_id, Customer.seller_id == seller.id).first()
            if cust:
                cust.opted_out = True
                cust.messaging_consent = False
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported reply_action. Use confirm_order, verify_address, convert_to_prepaid, pay_partial_advance, cancel_order, or opt_out.",
        )

    inter.responded_at = now
    db.commit()
    db.refresh(inter)
    return _to_out(inter)
