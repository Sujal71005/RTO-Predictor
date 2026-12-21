from decimal import Decimal
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_seller
from app.ml.monitoring import get_model_monitoring
from app.ml.trainer import train_seller_model
from app.models.model_registry import ModelRegistry
from app.models.seller import Seller
from app.schemas.ml import ModelRegistryOut, MonitoringOut, TrainModelRequest

router = APIRouter(prefix="/ml", tags=["Machine Learning"])


@router.post("/train", response_model=ModelRegistryOut, status_code=status.HTTP_201_CREATED)
def trigger_training(
    payload: TrainModelRequest = TrainModelRequest(),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    try:
        model_record = train_seller_model(
            db=db,
            seller_id=seller.id,
            min_pincode_samples=payload.min_pincode_samples,
            notes=payload.notes,
            activate_if_valid=payload.activate_if_valid,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return model_record


@router.get("/models", response_model=List[ModelRegistryOut])
def list_models(
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return (
        db.query(ModelRegistry)
        .filter(ModelRegistry.seller_id == seller.id)
        .order_by(ModelRegistry.trained_at.desc())
        .all()
    )


@router.post("/models/{model_id}/activate", response_model=ModelRegistryOut)
def activate_model(
    model_id: int,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    target = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.id == model_id, ModelRegistry.seller_id == seller.id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found.")

    db.query(ModelRegistry).filter(
        ModelRegistry.seller_id == seller.id,
        ModelRegistry.is_active.is_(True),
    ).update({"is_active": False})
    target.is_active = True
    db.commit()
    db.refresh(target)
    return target


@router.post("/models/{model_id}/apply-thresholds")
def apply_recommended_thresholds(
    model_id: int,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    target = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.id == model_id, ModelRegistry.seller_id == seller.id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found.")

    rec = (target.calibration_report or {}).get("recommended_thresholds")
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This model version does not have cost-tuned threshold recommendations. Retrain to generate them.",
        )

    seller.low_risk_threshold = Decimal(f"{float(rec['low_risk_threshold']):.4f}")
    seller.high_risk_threshold = Decimal(f"{float(rec['high_risk_threshold']):.4f}")
    # Keep provisional=True if model was trained on synthetic DEMO data
    seller.thresholds_are_provisional = bool(target.is_synthetic_demo)
    db.commit()
    db.refresh(seller)

    return {
        "applied_from_model": target.version,
        "low_risk_threshold": float(seller.low_risk_threshold),
        "high_risk_threshold": float(seller.high_risk_threshold),
        "thresholds_are_provisional": seller.thresholds_are_provisional,
    }


@router.get("/monitoring", response_model=MonitoringOut)
def model_monitoring(
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return get_model_monitoring(db=db, seller_id=seller.id)
