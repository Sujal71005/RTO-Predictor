import csv
import io
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.ml.predictor import score_order
from app.ml.trainer import train_seller_model
from app.models.customer import Customer
from app.models.data_import import DataImport
from app.models.intervention import Intervention
from app.models.model_registry import ModelRegistry
from app.models.notification_log import NotificationLog
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction
from app.models.product import Product
from app.models.seller import Seller
from app.services.ingestion_service import ingest_historical_csv
from app.services.intervention_service import create_recommended_intervention

DEMO_PINCODES = [
    # (pincode, base_rto_risk_modifier)
    ("110001", 0.04),
    ("110045", 0.14),
    ("400001", -0.05),
    ("400053", 0.02),
    ("560001", -0.06),
    ("560034", -0.03),
    ("500001", 0.03),
    ("600001", -0.02),
    ("700001", 0.08),
    ("411001", 0.00),
    ("380001", 0.05),
    ("302001", 0.16),
    ("226001", 0.20),
    ("201301", 0.12),
    ("800001", 0.24),
    # Two valid Indian pincodes intentionally outside the small static centroid table
    # to demonstrate honest partial map coverage
    ("492001", 0.15),
    ("781001", 0.11),
]

DEMO_CATEGORIES = [
    ("Fashion Apparel", 0.10, (550, 2600)),
    ("Footwear", 0.08, (800, 3200)),
    ("Electronics Accessories", 0.12, (400, 4800)),
    ("Beauty & Personal Care", -0.04, (300, 1600)),
    ("Home & Kitchen", 0.02, (450, 3500)),
    ("Health & Supplements", -0.05, (500, 2200)),
]


def generate_synthetic_demo_csv_bytes(num_orders: int = 320, seed: int = 42) -> bytes:
    """
    Generate a controlled synthetic Indian D2C dataset strictly for development,
    pipeline testing, and UI demonstration. Never represents real merchant data.
    """
    rng = random.Random(seed)
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=120)

    customer_ids = [f"DEMO-CUST-{i:04d}" for i in range(1, 95)]
    cust_history: Dict[str, List[int]] = {cid: [0, 0, 0] for cid in customer_ids}  # orders, del, rto

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "order_id",
            "order_date",
            "pincode",
            "order_value",
            "payment_method",
            "customer_id",
            "product_category",
            "previous_orders",
            "previous_delivered",
            "previous_rto",
            "order_status",
            "shipment_date",
        ]
    )

    for i in range(1, num_orders + 1):
        # Chronological progression over 120 days
        day_offset = int((i / num_orders) * 118)
        order_dt = start_date + timedelta(days=day_offset, hours=rng.randint(8, 22), minutes=rng.randint(0, 59))

        pincode, pin_mod = rng.choice(DEMO_PINCODES)
        category, cat_mod, (val_lo, val_hi) = rng.choice(DEMO_CATEGORIES)
        order_value = round(rng.uniform(val_lo, val_hi), 2)
        payment_method = "COD" if rng.random() < 0.64 else "PREPAID"
        cust_id = rng.choice(customer_ids)
        prev_orders, prev_del, prev_rto = cust_history[cust_id]

        # Last 18 orders include pending / pre-shipment cancelled to exercise non-eligible handling
        if i > num_orders - 14:
            status = "pending"
            ship_dt_str = ""
        elif i % 37 == 0:
            status = "cancelled_pre_shipment"
            ship_dt_str = ""
        else:
            # Synthetic statistical risk generation (for pipeline testing only)
            prob = 0.14
            prob += 0.22 if payment_method == "COD" else -0.08
            prob += pin_mod
            prob += cat_mod
            if order_value > 2500 and payment_method == "COD":
                prob += 0.12
            if prev_rto > 0:
                prob += 0.18
            elif prev_del >= 2:
                prob -= 0.10
            prob = max(0.03, min(0.88, prob))

            status = "rto" if rng.random() < prob else "delivered"
            ship_dt = order_dt + timedelta(hours=rng.randint(6, 36))
            ship_dt_str = ship_dt.isoformat()

            cust_history[cust_id][0] += 1
            if status == "delivered":
                cust_history[cust_id][1] += 1
            else:
                cust_history[cust_id][2] += 1

        writer.writerow(
            [
                f"DEMO-ORD-{10000 + i}",
                order_dt.isoformat(),
                pincode,
                f"{order_value:.2f}",
                payment_method,
                cust_id,
                category,
                prev_orders,
                prev_del,
                prev_rto,
                status,
                ship_dt_str,
            ]
        )

    return buf.getvalue().encode("utf-8")


def reset_and_seed_demo_data(db: Session, seller: Seller, num_orders: int = 320) -> Dict[str, Any]:
    """
    Clear previously seeded synthetic demo records for this seller, generate a fresh
    synthetic CSV, ingest it, train a clearly labelled DEMO model, and score pending orders.
    """
    # Remove prior synthetic orders & demo models for clean reset
    synthetic_order_ids = [
        r[0] for r in db.query(Order.id).filter(Order.seller_id == seller.id, Order.is_synthetic.is_(True)).all()
    ]
    if synthetic_order_ids:
        db.query(NotificationLog).filter(NotificationLog.order_id.in_(synthetic_order_ids)).delete(synchronize_session=False)
        db.query(Intervention).filter(Intervention.order_id.in_(synthetic_order_ids)).delete(synchronize_session=False)
        db.query(Prediction).filter(Prediction.order_id.in_(synthetic_order_ids)).delete(synchronize_session=False)
        db.query(OrderOutcome).filter(OrderOutcome.order_id.in_(synthetic_order_ids)).delete(synchronize_session=False)
        db.query(Order).filter(Order.id.in_(synthetic_order_ids)).delete(synchronize_session=False)

    db.query(DataImport).filter(DataImport.seller_id == seller.id, DataImport.is_synthetic.is_(True)).delete(synchronize_session=False)
    db.query(ModelRegistry).filter(ModelRegistry.seller_id == seller.id, ModelRegistry.is_synthetic_demo.is_(True)).delete(synchronize_session=False)
    db.commit()

    csv_bytes = generate_synthetic_demo_csv_bytes(num_orders=num_orders, seed=42)

    # Save copy to data/demo/synthetic_demo_orders.csv for inspection/download
    demo_dir = Path(__file__).resolve().parents[3] / "data" / "demo"
    demo_dir.mkdir(parents=True, exist_ok=True)
    (demo_dir / "synthetic_demo_orders.csv").write_bytes(csv_bytes)

    imp = ingest_historical_csv(
        db=db,
        seller_id=seller.id,
        filename="synthetic_demo_orders.csv",
        file_bytes=csv_bytes,
        is_synthetic=True,
        source="demo_seed",
    )

    model_record = train_seller_model(
        db=db,
        seller_id=seller.id,
        min_pincode_samples=5,
        notes="DEMO model trained on controlled synthetic Indian D2C dataset.",
        activate_if_valid=True,
    )

    # Score all pending synthetic orders so dashboard/orders/interventions are immediately populated
    pending_orders = (
        db.query(Order)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller.id,
            Order.is_synthetic.is_(True),
            OrderOutcome.outcome_status == "pending",
        )
        .all()
    )
    scored_count = 0
    interventions_created = 0
    for ord_obj in pending_orders:
        pred = score_order(db=db, seller=seller, order=ord_obj, model_record=model_record)
        scored_count += 1
        inter = create_recommended_intervention(db=db, seller=seller, order=ord_obj, prediction=pred)
        if inter is not None:
            interventions_created += 1

    return {
        "is_synthetic_demo": True,
        "import_id": imp.id,
        "rows_imported": imp.successful_rows,
        "model_version": model_record.version,
        "selected_algorithm": model_record.algorithm,
        "pending_orders_scored": scored_count,
        "interventions_created": interventions_created,
        "disclaimer": "All seeded records and model metrics are SYNTHETIC DEMO DATA for testing and demonstration only.",
    }
