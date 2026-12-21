from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import get_current_seller
from app.models.order import Order
from app.models.prediction import Prediction
from app.models.seller import Seller
from app.schemas.order import PredictionSummaryOut

router = APIRouter(prefix="/predictions", tags=["Predictions"])


@router.get("", response_model=List[PredictionSummaryOut])
def list_predictions(
    risk_category: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    query = (
        db.query(Prediction)
        .options(joinedload(Prediction.order))
        .filter(Prediction.seller_id == seller.id)
    )
    if risk_category:
        query = query.filter(Prediction.risk_category == risk_category.upper())

    preds = query.order_by(Prediction.predicted_at.desc()).limit(limit).all()
    return [
        PredictionSummaryOut(
            id=p.id,
            order_id=p.order_id,
            external_order_id=p.order.external_order_id if p.order else None,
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
        for p in preds
    ]
