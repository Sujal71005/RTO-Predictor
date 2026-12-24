from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.ml.predictor import score_order
from app.models.customer import Customer
from app.models.model_registry import ModelRegistry
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction
from app.models.product import Product
from app.models.seller import Seller
from app.schemas.order import OrderCreateRequest
from app.services.intervention_service import create_recommended_intervention
from app.services.phone_lookup import phone_lookup_hash


def create_and_optionally_score_order(
    db: Session,
    seller: Seller,
    payload: OrderCreateRequest,
    source: str = "api",
) -> Tuple[Order, Optional[Prediction]]:
    existing = (
        db.query(Order)
        .filter(Order.seller_id == seller.id, Order.external_order_id == payload.external_order_id)
        .first()
    )
    if existing:
        raise ValueError(f"Order '{payload.external_order_id}' already exists for this seller.")

    cust = (
        db.query(Customer)
        .filter(Customer.seller_id == seller.id, Customer.external_customer_id == payload.external_customer_id)
        .first()
    )
    if not cust:
        cust = Customer(
            seller_id=seller.id,
            external_customer_id=payload.external_customer_id,
            phone_masked=payload.customer_phone,
            phone_lookup_hash=phone_lookup_hash(payload.customer_phone),
            messaging_consent=payload.messaging_consent,
        )
        db.add(cust)
        db.flush()
    elif payload.customer_phone and not cust.phone_masked:
        cust.phone_masked = payload.customer_phone
        cust.phone_lookup_hash = phone_lookup_hash(payload.customer_phone)
        if payload.messaging_consent:
            cust.messaging_consent = True
        db.flush()

    cat_norm = payload.product_category.strip().title()
    sku = payload.product_sku or f"CAT-{cat_norm.upper().replace(' ', '_')}"
    prod = db.query(Product).filter(Product.seller_id == seller.id, Product.sku == sku).first()
    if not prod:
        prod = Product(
            seller_id=seller.id,
            sku=sku,
            name=payload.product_name or f"{cat_norm} Item",
            category=cat_norm,
            unit_price=payload.order_value,
        )
        db.add(prod)
        db.flush()

    order_dt = payload.order_date or datetime.now(timezone.utc)
    if order_dt.tzinfo is None:
        order_dt = order_dt.replace(tzinfo=timezone.utc)

    order = Order(
        seller_id=seller.id,
        customer_id=cust.id,
        product_id=prod.id,
        external_order_id=payload.external_order_id.strip(),
        external_customer_id=payload.external_customer_id.strip(),
        order_date=order_dt,
        shipment_date=payload.shipment_date,
        pincode=payload.pincode,
        order_value=payload.order_value,
        payment_method=payload.payment_method,
        product_category=cat_norm,
        source=source,
        is_synthetic=False,
    )
    db.add(order)
    db.flush()

    outcome = OrderOutcome(
        seller_id=seller.id,
        order_id=order.id,
        outcome_status="pending",
        raw_status="pending",
    )
    db.add(outcome)
    db.commit()
    db.refresh(order)

    prediction: Optional[Prediction] = None
    if payload.score_immediately:
        has_active_model = (
            db.query(ModelRegistry)
            .filter(ModelRegistry.seller_id == seller.id, ModelRegistry.is_active.is_(True))
            .first()
        )
        if has_active_model and has_active_model.artifact_path and Path(has_active_model.artifact_path).exists():
            prediction = score_order(db=db, seller=seller, order=order, model_record=has_active_model)
            create_recommended_intervention(db=db, seller=seller, order=order, prediction=prediction)

    db.refresh(order)
    return order, prediction
