from typing import Any, Dict, List

import numpy as np
from sklearn.metrics import brier_score_loss, f1_score, precision_score, recall_score, roc_auc_score
from sqlalchemy.orm import Session

from app.models.model_registry import ModelRegistry
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction


def get_model_monitoring(db: Session, seller_id: int) -> Dict[str, Any]:
    active_model = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.seller_id == seller_id, ModelRegistry.is_active.is_(True))
        .order_by(ModelRegistry.trained_at.desc())
        .first()
    )
    preds = (
        db.query(Prediction)
        .filter(Prediction.seller_id == seller_id)
        .order_by(Prediction.predicted_at.desc())
        .all()
    )

    risk_dist = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    for p in preds:
        if p.risk_category in risk_dist:
            risk_dist[p.risk_category] += 1

    # Evaluate realized performance where final outcomes exist
    joined = (
        db.query(Prediction, OrderOutcome)
        .join(Order, Prediction.order_id == Order.id)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(
            Prediction.seller_id == seller_id,
            OrderOutcome.outcome_status.in_(["delivered", "rto"]),
        )
        .all()
    )

    realized_metrics: Dict[str, Any] = {}
    alerts: List[str] = []

    if len(joined) >= 5:
        y_true = np.array([1 if out.outcome_status == "rto" else 0 for _, out in joined])
        y_prob = np.array([float(p.rto_probability) for p, _ in joined])
        y_pred = (y_prob >= 0.5).astype(int)
        realized_metrics = {
            "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
            "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
            "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
            "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if len(np.unique(y_true)) == 2 else None,
        }
        if active_model and active_model.metrics.get("test", {}).get("brier_score") is not None:
            train_brier = float(active_model.metrics["test"]["brier_score"])
            if realized_metrics["brier_score"] - train_brier > 0.08:
                alerts.append(
                    f"Calibration degradation detected: realized Brier score ({realized_metrics['brier_score']}) exceeds test baseline ({train_brier}). Consider retraining."
                )

    # Feature drift check against training baseline
    feature_drift: Dict[str, Any] = {}
    if active_model and preds:
        baselines = active_model.feature_metadata.get("feature_baselines", {})
        base_cod = baselines.get("cod_share")
        base_val = baselines.get("avg_order_value")

        recent_cod = [p.feature_snapshot.get("is_cod") for p in preds[:100] if "is_cod" in p.feature_snapshot]
        recent_val = [p.feature_snapshot.get("order_value") for p in preds[:100] if "order_value" in p.feature_snapshot]

        if recent_cod and base_cod is not None:
            cur_cod = float(np.mean(recent_cod))
            cod_shift = round(cur_cod - float(base_cod), 4)
            feature_drift["cod_share_baseline"] = base_cod
            feature_drift["cod_share_recent"] = round(cur_cod, 4)
            feature_drift["cod_share_shift"] = cod_shift
            if abs(cod_shift) > 0.15:
                alerts.append(f"COD share shifted by {cod_shift:+.1%} compared to training baseline.")

        if recent_val and base_val:
            cur_val = float(np.mean(recent_val))
            pct_shift = round((cur_val - float(base_val)) / max(float(base_val), 1.0), 4)
            feature_drift["avg_order_value_baseline"] = base_val
            feature_drift["avg_order_value_recent"] = round(cur_val, 2)
            feature_drift["avg_order_value_pct_shift"] = pct_shift
            if abs(pct_shift) > 0.25:
                alerts.append(f"Average order value shifted by {pct_shift:+.1%} compared to training baseline.")

    if active_model and active_model.is_synthetic_demo:
        alerts.append("Active model is trained on synthetic DEMO data. Retrain on genuine seller CSV history before production use.")

    return {
        "active_model_version": active_model.version if active_model else None,
        "is_demo_model": active_model.is_synthetic_demo if active_model else False,
        "total_predictions": len(preds),
        "risk_distribution": risk_dist,
        "realized_outcomes_count": len(joined),
        "realized_metrics": realized_metrics,
        "feature_drift": feature_drift,
        "alerts": alerts,
    }
