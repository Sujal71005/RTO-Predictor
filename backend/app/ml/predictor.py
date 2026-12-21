from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import pandas as pd
from sqlalchemy.orm import Session

from app.ml.feature_engineering import (
    ALL_MODEL_FEATURES,
    OrderRecord,
    build_single_order_features,
)
from app.models.model_registry import ModelRegistry
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction
from app.models.seller import Seller
from app.services.decision_engine import evaluate_risk_decision

FEATURE_LABELS = {
    "payment_method": "Payment method (COD vs Prepaid)",
    "is_cod": "Cash on Delivery payment",
    "order_value": "Order value",
    "order_value_band": "Order value band",
    "pincode_rto_rate_smoothed": "Historical pincode RTO frequency",
    "pincode_order_count": "Pincode historical sample size",
    "pincode_delivery_rate": "Pincode delivery success rate",
    "pincode_data_source": "Pincode data reliability",
    "cust_prev_orders": "Customer prior order count",
    "cust_prev_delivered": "Customer prior deliveries",
    "cust_prev_rto": "Customer prior RTO count",
    "cust_delivery_rate": "Customer historical delivery rate",
    "cust_trust_score": "Repeat-customer trust score",
    "is_first_time_customer": "First-time customer indicator",
    "product_category": "Product category",
    "category_rto_rate_smoothed": "Product category historical RTO rate",
}


def _compute_local_contributions(
    pipeline: Any,
    features: Dict[str, Any],
    baselines: Dict[str, Any],
    base_prob: float,
) -> List[Dict[str, Any]]:
    """
    Compute model-agnostic per-order feature contributions by measuring probability shift
    when each feature is replaced with its training-set baseline (mean/mode).
    Works uniformly for Logistic Regression, Random Forest, and HistGradientBoosting.
    """
    numeric_means = baselines.get("numeric_means", {})
    cat_modes = baselines.get("categorical_modes", {})

    contributions: List[Dict[str, Any]] = []
    key_features = [
        "is_cod",
        "order_value",
        "pincode_rto_rate_smoothed",
        "cust_trust_score",
        "category_rto_rate_smoothed",
        "product_category",
    ]
    for feat in key_features:
        perturbed = dict(features)
        if feat in numeric_means:
            perturbed[feat] = numeric_means[feat]
            if feat == "is_cod":
                perturbed["payment_method"] = "PREPAID" if numeric_means[feat] < 0.5 else "COD"
        elif feat in cat_modes:
            perturbed[feat] = cat_modes[feat]
        else:
            continue

        row_df = pd.DataFrame([{k: perturbed[k] for k in ALL_MODEL_FEATURES}])
        alt_prob = float(pipeline.predict_proba(row_df)[0, 1])
        delta = round(base_prob - alt_prob, 4)
        contributions.append(
            {
                "feature": feat,
                "label": FEATURE_LABELS.get(feat, feat),
                "value": features[feat],
                "impact_on_probability": delta,
                "direction": "increases_risk" if delta > 0.005 else ("decreases_risk" if delta < -0.005 else "neutral"),
            }
        )

    contributions.sort(key=lambda x: abs(x["impact_on_probability"]), reverse=True)
    return contributions


def _build_human_explanation(
    risk_category: str,
    features: Dict[str, Any],
    contributions: List[Dict[str, Any]],
    is_demo: bool,
) -> str:
    reasons: List[str] = []
    if features["payment_method"] == "COD":
        reasons.append("it is a Cash on Delivery (COD) order")
    else:
        reasons.append("it is a prepaid order")

    pin_src = features["pincode_data_source"]
    pin_rate_pct = round(features["pincode_rto_rate_smoothed"] * 100, 1)
    if pin_src == "seller_derived":
        reasons.append(
            f"available historical pincode data ({features['pincode_order_count']} prior orders) shows a smoothed RTO rate of {pin_rate_pct}%"
        )
    elif pin_src == "insufficient_data":
        reasons.append(
            f"pincode history is sparse ({features['pincode_order_count']} prior orders), so a smoothed prior ({pin_rate_pct}%) was used"
        )
    else:
        reasons.append("no prior seller history exists for this pincode (global baseline prior applied)")

    if features["is_first_time_customer"] == 1:
        reasons.append("the customer has no prior order history (neutral cold-start trust score)")
    else:
        reasons.append(
            f"the repeat customer has {features['cust_prev_delivered']} prior deliveries and {features['cust_prev_rto']} prior RTOs"
        )

    top_driver = contributions[0] if contributions else None
    driver_clause = ""
    if top_driver and abs(top_driver["impact_on_probability"]) >= 0.01:
        direction_word = "upward" if top_driver["impact_on_probability"] > 0 else "downward"
        driver_clause = f" Strongest associated model factor: {top_driver['label']} ({direction_word} shift)."

    demo_prefix = "[DEMO MODEL - Synthetic Data] " if is_demo else ""
    return (
        f"{demo_prefix}This order received a {risk_category} risk classification based on statistical associations: "
        + ", ".join(reasons)
        + f".{driver_clause} These factors reflect historical correlations, not proof of causation."
    )


def score_order(
    db: Session,
    seller: Seller,
    order: Order,
    model_record: Optional[ModelRegistry] = None,
) -> Prediction:
    """
    Score a single order using the seller's active trained ML model,
    strictly using point-in-time historical data before order.order_date.
    """
    active_model = model_record or (
        db.query(ModelRegistry)
        .filter(ModelRegistry.seller_id == seller.id, ModelRegistry.is_active.is_(True))
        .order_by(ModelRegistry.trained_at.desc())
        .first()
    )
    if not active_model:
        raise ValueError("No active trained ML model found for this seller. Train a model first.")

    artifact_path = Path(active_model.artifact_path)
    if not artifact_path.exists():
        raise ValueError(f"Model artifact file not found on disk for version {active_model.version}. Please retrain.")

    bundle = joblib.load(artifact_path)
    pipeline = bundle["pipeline"]
    order_value_bins = bundle["order_value_bins"]
    global_prior = float(bundle["global_prior_rto"])
    min_pincode_samples = int(bundle.get("min_pincode_samples", 5))
    baselines = bundle.get("feature_baselines", {})

    # Load strictly earlier eligible orders for point-in-time feature lookup
    prior_rows = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller.id,
            Order.order_date < order.order_date,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .all()
    )
    prior_records = [
        OrderRecord(
            order_id=o.id,
            external_customer_id=o.external_customer_id,
            order_date=o.order_date,
            pincode=o.pincode,
            order_value=float(o.order_value),
            payment_method=o.payment_method,
            product_category=o.product_category,
            outcome_status=out.outcome_status,
        )
        for o, out in prior_rows
    ]

    target_rec = OrderRecord(
        order_id=order.id,
        external_customer_id=order.external_customer_id,
        order_date=order.order_date,
        pincode=order.pincode,
        order_value=float(order.order_value),
        payment_method=order.payment_method,
        product_category=order.product_category,
        outcome_status="pending",
    )

    features = build_single_order_features(
        target_order=target_rec,
        prior_eligible_orders=prior_records,
        order_value_bins=order_value_bins,
        global_prior_rto=global_prior,
        min_pincode_samples=min_pincode_samples,
    )

    row_df = pd.DataFrame([{k: features[k] for k in ALL_MODEL_FEATURES}])
    prob = float(pipeline.predict_proba(row_df)[0, 1])
    prob = max(0.0, min(1.0, prob))
    risk_pct = round(prob * 100.0, 2)

    decision = evaluate_risk_decision(probability=prob, seller=seller)
    contributions = _compute_local_contributions(pipeline, features, baselines, prob)
    explanation = _build_human_explanation(
        risk_category=decision["risk_category"],
        features=features,
        contributions=contributions,
        is_demo=active_model.is_synthetic_demo,
    )

    prediction = Prediction(
        seller_id=seller.id,
        order_id=order.id,
        model_id=active_model.id,
        model_version=active_model.version,
        is_demo_model=active_model.is_synthetic_demo,
        rto_probability=Decimal(f"{prob:.5f}"),
        risk_percentage=Decimal(f"{risk_pct:.2f}"),
        risk_category=decision["risk_category"],
        suggested_action=decision["suggested_action"],
        explanation_summary=explanation,
        feature_contributions=contributions,
        feature_snapshot=features,
        pincode_data_source=features["pincode_data_source"],
        thresholds_used=decision["thresholds_used"],
    )
    db.add(prediction)
    db.commit()
    db.refresh(prediction)
    return prediction
