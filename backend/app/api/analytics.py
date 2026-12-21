from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics.analytics_service import (
    get_dashboard_overview,
    get_detailed_analytics,
    get_pincode_analytics,
    get_product_analytics,
    get_rto_trends,
)
from app.core.database import get_db
from app.core.security import get_current_seller
from app.models.seller import Seller

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
def dashboard_overview(
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return get_dashboard_overview(db=db, seller=seller)


@router.get("/trends")
def rto_trends(
    granularity: str = Query(default="week", pattern="^(day|week|month)$"),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return {"granularity": granularity, "series": get_rto_trends(db=db, seller_id=seller.id, granularity=granularity)}


@router.get("/pincodes")
def pincode_analytics(
    min_samples: int = Query(default=5, ge=1, le=100),
    state: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return get_pincode_analytics(
        db=db,
        seller_id=seller.id,
        min_samples=min_samples,
        state_filter=state,
    )


@router.get("/products")
def product_analytics(
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return {"categories": get_product_analytics(db=db, seller_id=seller.id)}


@router.get("/detailed")
def detailed_analytics(
    split_date: Optional[datetime] = Query(default=None),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return get_detailed_analytics(db=db, seller=seller, split_date=split_date)


@router.get("/holdout-experiment")
def holdout_experiment(
    control_pct: int = Query(default=15, ge=5, le=30),
    min_per_arm: int = Query(default=30, ge=5, le=500),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    from app.analytics.analytics_service import get_holdout_experiment_report

    return get_holdout_experiment_report(
        db=db,
        seller=seller,
        control_pct=control_pct,
        min_per_arm=min_per_arm,
    )
