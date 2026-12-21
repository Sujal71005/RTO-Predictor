from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_seller
from app.ml.predictor import score_order
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction
from app.models.seller import Seller
from app.schemas.order import (
    OrderCreateRequest,
    OrderListResponse,
    OrderOut,
    OrderUpdateRequest,
    OutcomeUpdateRequest,
    PredictionSummaryOut,
)
from app.services.intervention_service import create_recommended_intervention
from app.services.order_service import create_and_optionally_score_order

router = APIRouter(prefix="/orders", tags=["Orders"])


def _prediction_to_out(p: Prediction, ext_order_id: Optional[str] = None) -> PredictionSummaryOut:
    return PredictionSummaryOut(
        id=p.id,
        order_id=p.order_id,
        external_order_id=ext_order_id,
        model_version=p.model_version,
        is_demo_model=p.is_demo_model,
        rto_probability=float(p.rto_probability),
        risk_percentage=float(p.risk_percentage),
        risk_category=p.risk_category,
        suggested_action=p.suggested_action,
        explanation_summary=p.explanation_summary,
        feature_contributions=p.feature_contributions or [],
        pincode_data_source=p.pincode_data_source,
        thresholds_used=p.thresholds_used or {},
        predicted_at=p.predicted_at,
    )


def _order_to_out(o: Order) -> OrderOut:
    latest_pred = o.predictions[0] if o.predictions else None
    return OrderOut(
        id=o.id,
        external_order_id=o.external_order_id,
        external_customer_id=o.external_customer_id,
        order_date=o.order_date,
        shipment_date=o.shipment_date,
        pincode=o.pincode,
        order_value=float(o.order_value),
        payment_method=o.payment_method,
        product_category=o.product_category,
        source=o.source,
        is_synthetic=o.is_synthetic,
        outcome_status=o.outcome.outcome_status if o.outcome else "pending",
        outcome_reason=o.outcome.outcome_reason if o.outcome else None,
        latest_prediction=_prediction_to_out(latest_pred, o.external_order_id) if latest_pred else None,
        created_at=o.created_at,
    )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreateRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    try:
        order, _ = create_and_optionally_score_order(db=db, seller=seller, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    loaded = (
        db.query(Order)
        .options(joinedload(Order.outcome), joinedload(Order.predictions))
        .filter(Order.id == order.id, Order.seller_id == seller.id)
        .first()
    )
    return _order_to_out(loaded)


@router.get("", response_model=OrderListResponse)
def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: Optional[str] = Query(default=None),
    payment_method: Optional[str] = Query(default=None),
    outcome_status: Optional[str] = Query(default=None),
    risk_category: Optional[str] = Query(default=None),
    pincode: Optional[str] = Query(default=None),
    product_category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    query = (
        db.query(Order)
        .options(joinedload(Order.outcome), joinedload(Order.predictions))
        .filter(Order.seller_id == seller.id)
    )

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Order.external_order_id.ilike(term),
                Order.external_customer_id.ilike(term),
                Order.pincode.ilike(term),
                Order.product_category.ilike(term),
            )
        )
    if payment_method:
        query = query.filter(Order.payment_method == payment_method.upper())
    if pincode:
        query = query.filter(Order.pincode == pincode.strip())
    if product_category:
        query = query.filter(Order.product_category.ilike(product_category.strip()))
    if outcome_status:
        query = query.join(OrderOutcome, Order.id == OrderOutcome.order_id).filter(
            OrderOutcome.outcome_status == outcome_status.lower()
        )

    all_orders = query.order_by(Order.order_date.desc(), Order.id.desc()).all()

    if risk_category:
        rc = risk_category.upper()
        all_orders = [o for o in all_orders if o.predictions and o.predictions[0].risk_category == rc]

    total = len(all_orders)
    start = (page - 1) * page_size
    page_items = all_orders[start : start + page_size]

    return OrderListResponse(
        items=[_order_to_out(o) for o in page_items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    order = (
        db.query(Order)
        .options(joinedload(Order.outcome), joinedload(Order.predictions))
        .filter(Order.id == order_id, Order.seller_id == seller.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return _order_to_out(order)


@router.patch("/{order_id}", response_model=OrderOut)
def update_order(
    order_id: int,
    payload: OrderUpdateRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    order = (
        db.query(Order)
        .options(joinedload(Order.outcome), joinedload(Order.predictions))
        .filter(Order.id == order_id, Order.seller_id == seller.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if payload.shipment_date is not None:
        order.shipment_date = payload.shipment_date
    if payload.pincode is not None:
        cleaned = payload.pincode.strip()
        if not cleaned.isdigit() or len(cleaned) != 6 or cleaned.startswith("0"):
            raise HTTPException(status_code=400, detail="Invalid 6-digit Indian pincode.")
        order.pincode = cleaned
    if payload.order_value is not None:
        order.order_value = payload.order_value
    if payload.payment_method is not None:
        pm = payload.payment_method.strip().upper()
        if pm not in {"COD", "PREPAID"}:
            raise HTTPException(status_code=400, detail="payment_method must be COD or PREPAID.")
        order.payment_method = pm
    if payload.product_category is not None:
        order.product_category = payload.product_category.strip().title()

    db.commit()
    db.refresh(order)
    return _order_to_out(order)


@router.post("/{order_id}/predict", response_model=PredictionSummaryOut)
def recalculate_order_prediction(
    order_id: int,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    order = db.query(Order).filter(Order.id == order_id, Order.seller_id == seller.id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    try:
        pred = score_order(db=db, seller=seller, order=order)
        create_recommended_intervention(db=db, seller=seller, order=order, prediction=pred)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return _prediction_to_out(pred, order.external_order_id)


@router.put("/{order_id}/outcome", response_model=OrderOut)
def update_order_outcome(
    order_id: int,
    payload: OutcomeUpdateRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    order = (
        db.query(Order)
        .options(joinedload(Order.outcome), joinedload(Order.predictions))
        .filter(Order.id == order_id, Order.seller_id == seller.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.outcome:
        order.outcome.outcome_status = payload.outcome_status
        order.outcome.raw_status = payload.outcome_status
        order.outcome.outcome_reason = payload.outcome_reason
        order.outcome.updated_at = datetime.now(timezone.utc)
    else:
        db.add(
            OrderOutcome(
                seller_id=seller.id,
                order_id=order.id,
                outcome_status=payload.outcome_status,
                raw_status=payload.outcome_status,
                outcome_reason=payload.outcome_reason,
            )
        )
    db.commit()
    db.refresh(order)
    return _order_to_out(order)
