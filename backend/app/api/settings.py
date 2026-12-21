from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_seller
from app.models.seller import Seller
from app.schemas.settings import SellerSettingsOut, SellerSettingsUpdateRequest

router = APIRouter(prefix="/settings", tags=["Settings"])


def _seller_to_settings(seller: Seller) -> SellerSettingsOut:
    return SellerSettingsOut(
        seller_id=seller.id,
        business_name=seller.business_name,
        store_platform=seller.store_platform,
        currency=seller.currency,
        low_risk_threshold=float(seller.low_risk_threshold),
        high_risk_threshold=float(seller.high_risk_threshold),
        thresholds_are_provisional=seller.thresholds_are_provisional,
        intervention_rules=seller.intervention_rules or {},
        cost_assumptions=seller.cost_assumptions or {},
        notification_config=seller.notification_config or {},
        integration_config=seller.integration_config or {},
    )


@router.get("", response_model=SellerSettingsOut)
def get_settings_endpoint(seller: Seller = Depends(get_current_seller)):
    return _seller_to_settings(seller)


@router.put("", response_model=SellerSettingsOut)
def update_settings_endpoint(
    payload: SellerSettingsUpdateRequest,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    new_low = payload.low_risk_threshold if payload.low_risk_threshold is not None else seller.low_risk_threshold
    new_high = payload.high_risk_threshold if payload.high_risk_threshold is not None else seller.high_risk_threshold
    if new_low >= new_high:
        raise HTTPException(status_code=400, detail="low_risk_threshold must be strictly less than high_risk_threshold.")

    if payload.business_name is not None:
        seller.business_name = payload.business_name.strip()
    if payload.store_platform is not None:
        seller.store_platform = payload.store_platform.strip().lower()
    if payload.low_risk_threshold is not None:
        seller.low_risk_threshold = payload.low_risk_threshold
    if payload.high_risk_threshold is not None:
        seller.high_risk_threshold = payload.high_risk_threshold
    if payload.thresholds_are_provisional is not None:
        seller.thresholds_are_provisional = payload.thresholds_are_provisional
    if payload.intervention_rules is not None:
        seller.intervention_rules = payload.intervention_rules
    if payload.cost_assumptions is not None:
        seller.cost_assumptions = payload.cost_assumptions
    if payload.notification_config is not None:
        seller.notification_config = payload.notification_config
    if payload.integration_config is not None:
        seller.integration_config = payload.integration_config

    db.commit()
    db.refresh(seller)
    return _seller_to_settings(seller)
