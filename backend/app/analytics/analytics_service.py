from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.analytics.pincode_geocoder import get_geocoder_metadata, lookup_pincode
from app.models.intervention import Intervention
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction
from app.models.seller import Seller, default_cost_assumptions


def _safe_rto_rate(rto: int, delivered: int) -> float:
    eligible = rto + delivered
    if eligible == 0:
        return 0.0
    return round((rto / eligible) * 100.0, 2)


def get_dashboard_overview(db: Session, seller: Seller) -> Dict[str, Any]:
    rows = (
        db.query(Order, OrderOutcome)
        .outerjoin(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(Order.seller_id == seller.id)
        .all()
    )

    total_orders = len(rows)
    delivered = 0
    rto = 0
    pending = 0
    cancelled_pre_shipment = 0
    unresolved = 0
    has_synthetic_data = False

    for order, outcome in rows:
        if order.is_synthetic:
            has_synthetic_data = True
        st = outcome.outcome_status if outcome else "pending"
        if st == "delivered":
            delivered += 1
        elif st == "rto":
            rto += 1
        elif st == "cancelled_pre_shipment":
            cancelled_pre_shipment += 1
        elif st == "pending":
            pending += 1
        else:
            unresolved += 1

    eligible_orders = delivered + rto
    overall_rto_rate = _safe_rto_rate(rto, delivered)

    # Latest prediction per order for risk distribution
    preds = (
        db.query(Prediction)
        .filter(Prediction.seller_id == seller.id)
        .order_by(Prediction.predicted_at.desc())
        .all()
    )
    latest_by_order: Dict[int, Prediction] = {}
    for p in preds:
        if p.order_id not in latest_by_order:
            latest_by_order[p.order_id] = p

    risk_dist = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    for p in latest_by_order.values():
        if p.risk_category in risk_dist:
            risk_dist[p.risk_category] += 1

    # Interventions & cost calculations
    interventions = db.query(Intervention).filter(Intervention.seller_id == seller.id).all()
    executed_interventions = [
        i for i in interventions if i.execution_status in {"executed_dry_run", "executed_live"}
    ]
    total_intervention_cost = sum(float(i.intervention_cost) for i in executed_interventions)

    # Cost assumptions
    costs = seller.cost_assumptions or default_cost_assumptions()
    per_rto_direct_cost = (
        float(costs.get("forward_shipping_cost", 75.0))
        + float(costs.get("reverse_shipping_cost", 85.0))
        + float(costs.get("packaging_cost", 25.0))
        + float(costs.get("operational_handling_cost", 20.0))
    )
    estimated_total_rto_loss = round(rto * per_rto_direct_cost, 2)

    # Observational avoided RTO estimate:
    # Count executed interventions where customer cancelled before shipment or converted to prepaid and delivered.
    # Clearly marked observational (not causal proof without control group).
    outcome_by_order = {o.id: (out.outcome_status if out else "pending") for o, out in rows}
    avoided_candidates = 0
    for inter in executed_interventions:
        if inter.customer_response == "cancelled_by_customer":
            avoided_candidates += 1
        elif inter.customer_response == "converted_to_prepaid" and outcome_by_order.get(inter.order_id) == "delivered":
            avoided_candidates += 1

    estimated_avoided_rto_cost = round(avoided_candidates * per_rto_direct_cost, 2)
    estimated_net_savings = round(estimated_avoided_rto_cost - total_intervention_cost, 2)

    return {
        "total_orders": total_orders,
        "eligible_orders": eligible_orders,
        "delivered_orders": delivered,
        "rto_orders": rto,
        "pending_orders": pending,
        "cancelled_pre_shipment_orders": cancelled_pre_shipment,
        "unresolved_orders": unresolved,
        "overall_rto_rate": overall_rto_rate,
        "high_risk_orders": risk_dist["HIGH"],
        "risk_distribution": risk_dist,
        "interventions_summary": {
            "total_recommended": len(interventions),
            "executed": len(executed_interventions),
            "pending_approval": sum(1 for i in interventions if i.execution_status == "pending_approval"),
            "confirmed_by_customer": sum(1 for i in interventions if i.customer_response == "confirmed"),
            "converted_to_prepaid": sum(1 for i in interventions if i.customer_response == "converted_to_prepaid"),
            "cancelled_by_customer": sum(1 for i in interventions if i.customer_response == "cancelled_by_customer"),
        },
        "financials": {
            "currency": seller.currency,
            "per_rto_direct_cost": round(per_rto_direct_cost, 2),
            "estimated_total_rto_loss": estimated_total_rto_loss,
            "total_intervention_cost": round(total_intervention_cost, 2),
            "avoided_rto_candidates": avoided_candidates,
            "estimated_avoided_rto_cost": estimated_avoided_rto_cost,
            "estimated_net_savings": estimated_net_savings,
            "cost_assumptions": costs,
            "methodology_note": (
                "Observational estimate only: Avoided RTO cost counts executed interventions resulting in "
                "pre-shipment customer cancellation or prepaid conversion followed by delivery. "
                "A randomized holdout/control group is required for causal attribution."
            ),
        },
        "has_synthetic_data": has_synthetic_data,
    }


def get_rto_trends(db: Session, seller_id: int, granularity: str = "week") -> List[Dict[str, Any]]:
    rows = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller_id,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .order_by(Order.order_date.asc())
        .all()
    )

    buckets: Dict[str, Dict[str, int]] = defaultdict(lambda: {"delivered": 0, "rto": 0})
    for order, outcome in rows:
        dt = order.order_date
        if granularity == "month":
            key = dt.strftime("%Y-%m")
        elif granularity == "day":
            key = dt.strftime("%Y-%m-%d")
        else:
            iso_year, iso_week, _ = dt.isocalendar()
            key = f"{iso_year}-W{iso_week:02d}"

        if outcome.outcome_status == "rto":
            buckets[key]["rto"] += 1
        else:
            buckets[key]["delivered"] += 1

    result = []
    for period in sorted(buckets.keys()):
        d = buckets[period]["delivered"]
        r = buckets[period]["rto"]
        result.append(
            {
                "period": period,
                "delivered": d,
                "rto": r,
                "eligible_orders": d + r,
                "rto_rate": _safe_rto_rate(r, d),
            }
        )
    return result


def get_pincode_analytics(
    db: Session,
    seller_id: int,
    min_samples: int = 5,
    state_filter: Optional[str] = None,
) -> Dict[str, Any]:
    rows = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller_id,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .all()
    )

    stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"delivered": 0, "rto": 0, "cod": 0, "total_value": 0.0})
    for order, outcome in rows:
        entry = stats[order.pincode]
        if outcome.outcome_status == "rto":
            entry["rto"] += 1
        else:
            entry["delivered"] += 1
        if order.payment_method == "COD":
            entry["cod"] += 1
        entry["total_value"] += float(order.order_value)

    geocoder_meta = get_geocoder_metadata()
    all_items: List[Dict[str, Any]] = []
    state_buckets: Dict[str, Dict[str, int]] = defaultdict(lambda: {"delivered": 0, "rto": 0, "pincodes": 0})

    for pincode, s in stats.items():
        total = s["delivered"] + s["rto"]
        geo = lookup_pincode(pincode)
        state_name = geo["state"] if geo and geo.get("state") else None
        if state_name:
            state_buckets[state_name]["delivered"] += s["delivered"]
            state_buckets[state_name]["rto"] += s["rto"]
            state_buckets[state_name]["pincodes"] += 1

        all_items.append(
            {
                "pincode": pincode,
                "eligible_orders": total,
                "delivered_orders": s["delivered"],
                "rto_orders": s["rto"],
                "rto_rate": _safe_rto_rate(s["rto"], s["delivered"]),
                "cod_share": round((s["cod"] / total) * 100.0, 1) if total else 0.0,
                "avg_order_value": round(s["total_value"] / total, 2) if total else 0.0,
                "reliable_sample": total >= min_samples,
                "data_source": "seller_derived" if total >= min_samples else "insufficient_data",
                "geocoded": geo is not None,
                "geocoding_source": geo["geocoding_source"] if geo else None,
                "city": geo["city"] if geo else None,
                "state": state_name,
                "lat": geo["lat"] if geo else None,
                "lng": geo["lng"] if geo else None,
            }
        )

    available_states = sorted(state_buckets.keys())
    state_summary = [
        {
            "state": st,
            "pincode_count": b["pincodes"],
            "eligible_orders": b["delivered"] + b["rto"],
            "delivered_orders": b["delivered"],
            "rto_orders": b["rto"],
            "rto_rate": _safe_rto_rate(b["rto"], b["delivered"]),
        }
        for st, b in state_buckets.items()
    ]
    state_summary.sort(key=lambda x: (-x["rto_rate"], -x["eligible_orders"]))

    normalized_filter = state_filter.strip().lower() if state_filter and state_filter.strip() else None
    if normalized_filter:
        items = [
            item for item in all_items if (item["state"] or "").lower() == normalized_filter
        ]
    else:
        items = all_items

    items.sort(key=lambda x: (not x["reliable_sample"], -x["rto_rate"], -x["eligible_orders"]))

    total_pincodes = len(items)
    geocoded_count = sum(1 for item in items if item["geocoded"])
    unmapped_count = total_pincodes - geocoded_count
    coverage_pct = round((geocoded_count / total_pincodes) * 100.0, 1) if total_pincodes else 0.0

    return {
        "min_sample_threshold": min_samples,
        "state_filter": state_filter.strip() if state_filter and state_filter.strip() else None,
        "total_pincodes": total_pincodes,
        "geocoded_pincodes": geocoded_count,
        "unmapped_pincodes": unmapped_count,
        "map_coverage_percentage": coverage_pct,
        "geocoder_source": geocoder_meta["source_label"],
        "geocoder_attribution_url": geocoder_meta["attribution_url"],
        "geocoder_indexed_pincodes": geocoder_meta["indexed_pincodes"],
        "map_coverage_note": (
            f"Map displays {geocoded_count} of {total_pincodes} pincodes ({coverage_pct}%) using "
            f"{geocoder_meta['indexed_pincodes']:,} open-license Indian postal centroids from GeoNames (CC BY 4.0). "
            "Any unmapped pincodes remain in the ranked table below; no coordinates are fabricated."
        ),
        "available_states": available_states,
        "state_summary": state_summary,
        "pincodes": items,
    }


def get_product_analytics(db: Session, seller_id: int) -> List[Dict[str, Any]]:
    rows = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller_id,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .all()
    )

    stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"delivered": 0, "rto": 0, "cod": 0, "value_sum": 0.0})
    for order, outcome in rows:
        entry = stats[order.product_category]
        if outcome.outcome_status == "rto":
            entry["rto"] += 1
        else:
            entry["delivered"] += 1
        if order.payment_method == "COD":
            entry["cod"] += 1
        entry["value_sum"] += float(order.order_value)

    items = []
    for cat, s in stats.items():
        total = s["delivered"] + s["rto"]
        items.append(
            {
                "product_category": cat,
                "eligible_orders": total,
                "delivered_orders": s["delivered"],
                "rto_orders": s["rto"],
                "rto_rate": _safe_rto_rate(s["rto"], s["delivered"]),
                "cod_share": round((s["cod"] / total) * 100.0, 1) if total else 0.0,
                "avg_order_value": round(s["value_sum"] / total, 2) if total else 0.0,
            }
        )
    items.sort(key=lambda x: (-x["rto_rate"], -x["eligible_orders"]))
    return items


def get_detailed_analytics(db: Session, seller: Seller, split_date: Optional[datetime] = None) -> Dict[str, Any]:
    rows = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller.id,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .order_by(Order.order_date.asc())
        .all()
    )

    # COD vs Prepaid
    pm_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"delivered": 0, "rto": 0})
    # Order value bands
    band_defs = [(0, 500, "Under Rs.500"), (500, 1500, "Rs.500 - Rs.1,500"), (1500, 3500, "Rs.1,500 - Rs.3,500"), (3500, 10**9, "Rs.3,500+")]
    val_stats: Dict[str, Dict[str, int]] = {label: {"delivered": 0, "rto": 0} for _, _, label in band_defs}

    for order, outcome in rows:
        key = "rto" if outcome.outcome_status == "rto" else "delivered"
        pm_stats[order.payment_method][key] += 1
        v = float(order.order_value)
        for lo, hi, label in band_defs:
            if lo <= v < hi:
                val_stats[label][key] += 1
                break

    payment_comparison = [
        {
            "payment_method": pm,
            "delivered": s["delivered"],
            "rto": s["rto"],
            "eligible_orders": s["delivered"] + s["rto"],
            "rto_rate": _safe_rto_rate(s["rto"], s["delivered"]),
        }
        for pm, s in sorted(pm_stats.items())
    ]

    value_band_analysis = [
        {
            "band": label,
            "delivered": val_stats[label]["delivered"],
            "rto": val_stats[label]["rto"],
            "eligible_orders": val_stats[label]["delivered"] + val_stats[label]["rto"],
            "rto_rate": _safe_rto_rate(val_stats[label]["rto"], val_stats[label]["delivered"]),
        }
        for _, _, label in band_defs
    ]

    # Before / After observational comparison
    before_after: Dict[str, Any] = {
        "observational_disclaimer": "Before/after comparison is observational and does not establish causal impact without a control group.",
        "split_date": None,
        "before": None,
        "after": None,
        "relative_rto_change_pct": None,
    }
    if len(rows) >= 10:
        if split_date is None:
            mid_idx = len(rows) // 2
            split_dt = rows[mid_idx][0].order_date
        else:
            split_dt = split_date if split_date.tzinfo else split_date.replace(tzinfo=timezone.utc)

        before_del = sum(1 for o, out in rows if o.order_date < split_dt and out.outcome_status == "delivered")
        before_rto = sum(1 for o, out in rows if o.order_date < split_dt and out.outcome_status == "rto")
        after_del = sum(1 for o, out in rows if o.order_date >= split_dt and out.outcome_status == "delivered")
        after_rto = sum(1 for o, out in rows if o.order_date >= split_dt and out.outcome_status == "rto")

        before_rate = _safe_rto_rate(before_rto, before_del)
        after_rate = _safe_rto_rate(after_rto, after_del)
        rel_change = round(((after_rate - before_rate) / before_rate) * 100.0, 2) if before_rate > 0 else None

        before_after.update(
            {
                "split_date": split_dt.isoformat(),
                "before": {
                    "eligible_orders": before_del + before_rto,
                    "delivered": before_del,
                    "rto": before_rto,
                    "rto_rate": before_rate,
                },
                "after": {
                    "eligible_orders": after_del + after_rto,
                    "delivered": after_del,
                    "rto": after_rto,
                    "rto_rate": after_rate,
                },
                "relative_rto_change_pct": rel_change,
            }
        )

    return {
        "payment_comparison": payment_comparison,
        "value_band_analysis": value_band_analysis,
        "before_after": before_after,
    }


def assign_holdout_bucket(seller_id: int, order_id: int, control_pct: int = 15, salt: str = "rto_ab_v1") -> str:
    """
    Deterministically assign an order to 'control' or 'treatment' via SHA-256 hashing.
    Zero schema migration required; assignment is reproducible and audit-friendly.
    """
    import hashlib

    digest = hashlib.sha256(f"{seller_id}:{order_id}:{salt}".encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 100
    return "control" if bucket < control_pct else "treatment"


def get_holdout_experiment_report(
    db: Session,
    seller: Seller,
    control_pct: int = 15,
    min_per_arm: int = 30,
) -> Dict[str, Any]:
    """
    Evaluate randomized holdout / A/B experiment design across eligible orders
    scored MEDIUM or HIGH risk. Computes two-proportion z-test p-value and flags
    underpowered samples honestly so causal savings are never overstated.
    """
    import math

    rows = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Order.seller_id == seller.id,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .all()
    )

    preds = (
        db.query(Prediction)
        .filter(Prediction.seller_id == seller.id)
        .order_by(Prediction.predicted_at.desc())
        .all()
    )
    latest_pred_by_order: Dict[int, Prediction] = {}
    for p in preds:
        if p.order_id not in latest_pred_by_order:
            latest_pred_by_order[p.order_id] = p

    # If seller has predictions on eligible orders, restrict to flagged MEDIUM/HIGH orders;
    # otherwise include all eligible orders as a dry-run power preview clearly labeled.
    flagged_rows = [
        (o, out)
        for o, out in rows
        if o.id in latest_pred_by_order and latest_pred_by_order[o.id].risk_category in {"MEDIUM", "HIGH"}
    ]
    evaluation_scope = "flagged_medium_high_orders" if flagged_rows else "all_eligible_orders_simulation"
    target_rows = flagged_rows if flagged_rows else rows

    arms: Dict[str, Dict[str, int]] = {
        "treatment": {"delivered": 0, "rto": 0},
        "control": {"delivered": 0, "rto": 0},
    }
    for order, outcome in target_rows:
        arm = assign_holdout_bucket(seller.id, order.id, control_pct=control_pct)
        if outcome.outcome_status == "rto":
            arms[arm]["rto"] += 1
        else:
            arms[arm]["delivered"] += 1

    t_del, t_rto = arms["treatment"]["delivered"], arms["treatment"]["rto"]
    c_del, c_rto = arms["control"]["delivered"], arms["control"]["rto"]
    n_t = t_del + t_rto
    n_c = c_del + c_rto

    rate_t = _safe_rto_rate(t_rto, t_del)
    rate_c = _safe_rto_rate(c_rto, c_del)
    abs_lift_pp = round(rate_c - rate_t, 2)  # positive means treatment lowered RTO rate

    # Two-proportion z-test (two-sided)
    p_value: Optional[float] = None
    z_score: Optional[float] = None
    statistically_significant = False
    sufficient_power = n_t >= min_per_arm and n_c >= min_per_arm

    if n_t > 0 and n_c > 0:
        p1 = t_rto / n_t
        p2 = c_rto / n_c
        pooled = (t_rto + c_rto) / (n_t + n_c)
        se = math.sqrt(max(pooled * (1.0 - pooled) * (1.0 / n_t + 1.0 / n_c), 0.0))
        if se > 0:
            z_score = round((p2 - p1) / se, 3)
            p_value = round(math.erfc(abs(z_score) / math.sqrt(2.0)), 4)
            statistically_significant = sufficient_power and p_value < 0.05

    costs = seller.cost_assumptions or default_cost_assumptions()
    per_rto_cost = (
        float(costs.get("forward_shipping_cost", 75.0))
        + float(costs.get("reverse_shipping_cost", 85.0))
        + float(costs.get("packaging_cost", 25.0))
        + float(costs.get("operational_handling_cost", 20.0))
    )
    estimated_rtos_prevented = round((abs_lift_pp / 100.0) * n_t, 2) if n_t > 0 else 0.0
    estimated_causal_gross_savings = round(estimated_rtos_prevented * per_rto_cost, 2)

    if not sufficient_power:
        verdict = (
            f"Underpowered sample (requires >= {min_per_arm} eligible orders per arm; "
            f"currently {n_t} treatment / {n_c} control). Collect more live randomized outcomes before claiming causality."
        )
    elif statistically_significant and abs_lift_pp > 0:
        verdict = f"Statistically significant RTO reduction of {abs_lift_pp:.2f} percentage points (p = {p_value:.4f})."
    elif statistically_significant and abs_lift_pp < 0:
        verdict = f"Warning: Treatment RTO rate is higher by {abs(abs_lift_pp):.2f} percentage points (p = {p_value:.4f}). Review intervention UX."
    else:
        verdict = f"No statistically significant difference yet (p = {p_value if p_value is not None else 'n/a'})."

    return {
        "evaluation_scope": evaluation_scope,
        "control_pct": control_pct,
        "assignment_method": "deterministic_sha256_hash",
        "min_per_arm": min_per_arm,
        "sufficient_power": sufficient_power,
        "treatment": {
            "eligible_orders": n_t,
            "delivered": t_del,
            "rto": t_rto,
            "rto_rate": rate_t,
        },
        "control": {
            "eligible_orders": n_c,
            "delivered": c_del,
            "rto": c_rto,
            "rto_rate": rate_c,
        },
        "absolute_rto_reduction_pp": abs_lift_pp,
        "z_score": z_score,
        "p_value": p_value,
        "statistically_significant_95pct": statistically_significant,
        "estimated_rtos_prevented_in_treatment": estimated_rtos_prevented,
        "estimated_causal_gross_savings": estimated_causal_gross_savings,
        "per_rto_direct_cost": round(per_rto_cost, 2),
        "verdict": verdict,
        "disclaimer": (
            "Causal claims require genuine randomized treatment vs. holdout execution on live traffic. "
            "On synthetic DEMO data or retrospective orders, treat this panel as an evaluation framework demonstration."
        ),
    }
