from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

NUMERIC_FEATURES = [
    "pincode_rto_rate_smoothed",
    "pincode_order_count",
    "pincode_delivery_rate",
    "order_value",
    "is_cod",
    "cust_prev_orders",
    "cust_prev_delivered",
    "cust_prev_rto",
    "cust_delivery_rate",
    "cust_trust_score",
    "is_first_time_customer",
    "category_rto_rate_smoothed",
]

CATEGORICAL_FEATURES = [
    "order_value_band",
    "payment_method",
    "product_category",
    "pincode_data_source",
]

ALL_MODEL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


class ExternalPincodeBenchmarkAdapter:
    """
    Interface for a verified external Indian pincode RTO benchmark dataset.
    Currently returns None because no verified public Indian RTO dataset is bundled.
    Never fabricates benchmark statistics.
    """

    def __init__(self, benchmark_map: Optional[Dict[str, Dict[str, Any]]] = None):
        self._benchmark_map = benchmark_map or {}

    def lookup(self, pincode: str) -> Optional[Dict[str, Any]]:
        return self._benchmark_map.get(pincode)


@dataclass
class OrderRecord:
    order_id: int
    external_customer_id: str
    order_date: datetime
    pincode: str
    order_value: float
    payment_method: str
    product_category: str
    outcome_status: str  # delivered, rto, pending, cancelled_pre_shipment, unresolved


def compute_order_value_bins(train_values: pd.Series) -> List[float]:
    """Derive order value band boundaries from training data quantiles (no hardcoded arbitrary bands)."""
    vals = pd.to_numeric(train_values, errors="coerce").dropna()
    if len(vals) < 4:
        return [0.0, 500.0, 1500.0, 3500.0, float("inf")]
    q25, q50, q75 = np.quantile(vals, [0.25, 0.50, 0.75])
    edges = sorted(set([0.0, round(float(q25), 2), round(float(q50), 2), round(float(q75), 2), float("inf")]))
    if len(edges) < 3:
        return [0.0, float(vals.median()), float("inf")]
    return edges


def assign_order_value_band(value: float, bins: List[float]) -> str:
    for idx in range(len(bins) - 1):
        low, high = bins[idx], bins[idx + 1]
        if idx == len(bins) - 2:
            if value >= low:
                return f"band_{idx + 1}_({int(low)}+)"
        elif low <= value < high:
            return f"band_{idx + 1}_({int(low)}-{int(high)})"
    return "band_unknown"


def _smoothed_rate(rto_count: int, total_eligible: int, prior_rate: float, smoothing_m: float = 10.0) -> float:
    return float((rto_count + smoothing_m * prior_rate) / (total_eligible + smoothing_m))


def _customer_trust_score(prev_delivered: int, prev_rto: int) -> Tuple[float, float, int]:
    """
    Compute delivery success rate, Bayesian trust score, and first-time flag.
    First-time customers receive a neutral trust score (0.50) rather than being penalized.
    """
    prev_eligible = prev_delivered + prev_rto
    if prev_eligible == 0:
        return 0.5, 0.5, 1
    delivery_rate = prev_delivered / prev_eligible
    # Smoothed trust score with Beta(2, 2) neutral prior
    trust_score = (prev_delivered + 2.0) / (prev_eligible + 4.0)
    return float(delivery_rate), float(trust_score), 0


def build_point_in_time_training_dataframe(
    records: List[OrderRecord],
    min_pincode_samples: int = 5,
    smoothing_m: float = 10.0,
    benchmark_adapter: Optional[ExternalPincodeBenchmarkAdapter] = None,
) -> Tuple[pd.DataFrame, float]:
    """
    Build strictly leakage-free point-in-time features for historical orders.
    Orders are sorted chronologically by order_date; each order's pincode, category,
    and customer statistics use ONLY strictly earlier eligible orders (delivered/rto).
    """
    adapter = benchmark_adapter or ExternalPincodeBenchmarkAdapter()
    ordered = sorted(records, key=lambda r: (r.order_date, r.order_id))

    pin_stats: Dict[str, List[int]] = {}  # pincode -> [delivered, rto]
    cat_stats: Dict[str, List[int]] = {}  # category -> [delivered, rto]
    cust_stats: Dict[str, List[int]] = {}  # customer_id -> [delivered, rto]
    global_delivered = 0
    global_rto = 0

    rows: List[Dict[str, Any]] = []
    for rec in ordered:
        global_eligible = global_delivered + global_rto
        running_prior = (global_rto / global_eligible) if global_eligible > 0 else 0.25

        # Pincode point-in-time stats
        p_del, p_rto = pin_stats.get(rec.pincode, [0, 0])
        p_total = p_del + p_rto
        if p_total >= min_pincode_samples:
            pin_source = "seller_derived"
            pin_rate_smoothed = _smoothed_rate(p_rto, p_total, running_prior, smoothing_m)
            pin_del_rate = p_del / p_total
        elif p_total > 0:
            pin_source = "insufficient_data"
            pin_rate_smoothed = _smoothed_rate(p_rto, p_total, running_prior, smoothing_m)
            pin_del_rate = p_del / p_total
        else:
            ext = adapter.lookup(rec.pincode)
            if ext and "rto_rate" in ext:
                pin_source = "externally_sourced"
                pin_rate_smoothed = float(ext["rto_rate"])
                pin_del_rate = 1.0 - pin_rate_smoothed
            else:
                pin_source = "unavailable"
                pin_rate_smoothed = running_prior
                pin_del_rate = 1.0 - running_prior

        # Category point-in-time stats
        c_del, c_rto = cat_stats.get(rec.product_category, [0, 0])
        c_total = c_del + c_rto
        cat_rate_smoothed = _smoothed_rate(c_rto, c_total, running_prior, smoothing_m)

        # Customer point-in-time stats
        u_del, u_rto = cust_stats.get(rec.external_customer_id, [0, 0])
        u_total = u_del + u_rto
        cust_del_rate, cust_trust, is_first_time = _customer_trust_score(u_del, u_rto)

        if rec.outcome_status in {"delivered", "rto"}:
            rows.append(
                {
                    "order_id": rec.order_id,
                    "order_date": rec.order_date,
                    "pincode": rec.pincode,
                    "pincode_rto_rate_smoothed": round(pin_rate_smoothed, 5),
                    "pincode_order_count": p_total,
                    "pincode_delivery_rate": round(pin_del_rate, 5),
                    "pincode_data_source": pin_source,
                    "order_value": float(rec.order_value),
                    "payment_method": rec.payment_method,
                    "is_cod": 1 if rec.payment_method == "COD" else 0,
                    "cust_prev_orders": u_total,
                    "cust_prev_delivered": u_del,
                    "cust_prev_rto": u_rto,
                    "cust_delivery_rate": round(cust_del_rate, 5),
                    "cust_trust_score": round(cust_trust, 5),
                    "is_first_time_customer": is_first_time,
                    "product_category": rec.product_category,
                    "category_rto_rate_smoothed": round(cat_rate_smoothed, 5),
                    "target_rto": 1 if rec.outcome_status == "rto" else 0,
                }
            )

            # Update running historical counters AFTER emitting this row (strict point-in-time)
            if rec.outcome_status == "rto":
                global_rto += 1
                pin_stats.setdefault(rec.pincode, [0, 0])[1] += 1
                cat_stats.setdefault(rec.product_category, [0, 0])[1] += 1
                cust_stats.setdefault(rec.external_customer_id, [0, 0])[1] += 1
            else:
                global_delivered += 1
                pin_stats.setdefault(rec.pincode, [0, 0])[0] += 1
                cat_stats.setdefault(rec.product_category, [0, 0])[0] += 1
                cust_stats.setdefault(rec.external_customer_id, [0, 0])[0] += 1

    final_prior = (global_rto / (global_delivered + global_rto)) if (global_delivered + global_rto) > 0 else 0.25
    return pd.DataFrame(rows), float(final_prior)


def build_single_order_features(
    target_order: OrderRecord,
    prior_eligible_orders: List[OrderRecord],
    order_value_bins: List[float],
    global_prior_rto: float,
    min_pincode_samples: int = 5,
    smoothing_m: float = 10.0,
    benchmark_adapter: Optional[ExternalPincodeBenchmarkAdapter] = None,
) -> Dict[str, Any]:
    """
    Compute strictly pre-dispatch features for one target order using only
    eligible orders strictly earlier than target_order.order_date.
    """
    adapter = benchmark_adapter or ExternalPincodeBenchmarkAdapter()
    eligible = [
        r
        for r in prior_eligible_orders
        if r.order_id != target_order.order_id
        and r.order_date < target_order.order_date
        and r.outcome_status in {"delivered", "rto"}
    ]

    g_rto = sum(1 for r in eligible if r.outcome_status == "rto")
    g_total = len(eligible)
    prior = (g_rto / g_total) if g_total > 0 else global_prior_rto

    p_rows = [r for r in eligible if r.pincode == target_order.pincode]
    p_rto = sum(1 for r in p_rows if r.outcome_status == "rto")
    p_del = len(p_rows) - p_rto
    p_total = len(p_rows)

    if p_total >= min_pincode_samples:
        pin_source = "seller_derived"
        pin_rate_smoothed = _smoothed_rate(p_rto, p_total, prior, smoothing_m)
        pin_del_rate = p_del / p_total
    elif p_total > 0:
        pin_source = "insufficient_data"
        pin_rate_smoothed = _smoothed_rate(p_rto, p_total, prior, smoothing_m)
        pin_del_rate = p_del / p_total
    else:
        ext = adapter.lookup(target_order.pincode)
        if ext and "rto_rate" in ext:
            pin_source = "externally_sourced"
            pin_rate_smoothed = float(ext["rto_rate"])
            pin_del_rate = 1.0 - pin_rate_smoothed
        else:
            pin_source = "unavailable"
            pin_rate_smoothed = prior
            pin_del_rate = 1.0 - prior

    c_rows = [r for r in eligible if r.product_category == target_order.product_category]
    c_rto = sum(1 for r in c_rows if r.outcome_status == "rto")
    cat_rate_smoothed = _smoothed_rate(c_rto, len(c_rows), prior, smoothing_m)

    u_rows = [r for r in eligible if r.external_customer_id == target_order.external_customer_id]
    u_rto = sum(1 for r in u_rows if r.outcome_status == "rto")
    u_del = len(u_rows) - u_rto
    cust_del_rate, cust_trust, is_first_time = _customer_trust_score(u_del, u_rto)

    return {
        "pincode_rto_rate_smoothed": round(pin_rate_smoothed, 5),
        "pincode_order_count": p_total,
        "pincode_delivery_rate": round(pin_del_rate, 5),
        "pincode_data_source": pin_source,
        "order_value": float(target_order.order_value),
        "order_value_band": assign_order_value_band(float(target_order.order_value), order_value_bins),
        "payment_method": target_order.payment_method,
        "is_cod": 1 if target_order.payment_method == "COD" else 0,
        "cust_prev_orders": len(u_rows),
        "cust_prev_delivered": u_del,
        "cust_prev_rto": u_rto,
        "cust_delivery_rate": round(cust_del_rate, 5),
        "cust_trust_score": round(cust_trust, 5),
        "is_first_time_customer": is_first_time,
        "product_category": target_order.product_category,
        "category_rto_rate_smoothed": round(cat_rate_smoothed, 5),
    }
