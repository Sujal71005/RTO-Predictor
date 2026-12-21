import json
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_seller
from app.models.data_import import DataImport
from app.models.intervention import Intervention
from app.models.notification_log import NotificationLog
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.prediction import Prediction
from app.models.seller import Seller
from app.schemas.order import DataImportOut
from app.services.ingestion_service import ingest_historical_csv, preview_csv_columns

router = APIRouter(prefix="/imports", tags=["Data Imports"])


def _validate_csv_upload(file: UploadFile, content: bytes) -> None:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .csv files are supported.")
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty.")
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )


@router.post("/preview")
async def preview_csv(
    file: UploadFile = File(...),
    seller: Seller = Depends(get_current_seller),
):
    content = await file.read()
    _validate_csv_upload(file, content)
    try:
        return preview_csv_columns(content)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Could not parse CSV: {exc}")


@router.post("/csv", response_model=DataImportOut, status_code=status.HTTP_201_CREATED)
async def upload_csv(
    file: UploadFile = File(...),
    is_synthetic: bool = Query(default=False),
    column_mapping: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    content = await file.read()
    _validate_csv_upload(file, content)

    parsed_mapping: Optional[Dict[str, str]] = None
    if column_mapping:
        try:
            raw_obj = json.loads(column_mapping)
            if not isinstance(raw_obj, dict):
                raise ValueError("column_mapping must be a JSON object")
            parsed_mapping = {str(k): str(v) for k, v in raw_obj.items() if v}
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid column_mapping JSON: {exc}")

    imp = ingest_historical_csv(
        db=db,
        seller_id=seller.id,
        filename=file.filename,
        file_bytes=content,
        is_synthetic=is_synthetic,
        source="csv",
        column_mapping=parsed_mapping,
    )
    return imp


@router.get("", response_model=List[DataImportOut])
def list_imports(
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return (
        db.query(DataImport)
        .filter(DataImport.seller_id == seller.id)
        .order_by(DataImport.created_at.desc())
        .limit(50)
        .all()
    )


@router.delete("/{import_id}")
def delete_import(
    import_id: int,
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    """Delete a CSV import record and all orders (plus dependent rows) created by that import."""
    imp = (
        db.query(DataImport)
        .filter(DataImport.id == import_id, DataImport.seller_id == seller.id)
        .first()
    )
    if not imp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Import record not found.",
        )

    filename = imp.filename
    order_ids_subq = (
        db.query(Order.id)
        .filter(Order.seller_id == seller.id, Order.data_import_id == import_id)
    )

    db.query(NotificationLog).filter(NotificationLog.order_id.in_(order_ids_subq)).delete(synchronize_session=False)
    db.query(Intervention).filter(Intervention.order_id.in_(order_ids_subq)).delete(synchronize_session=False)
    db.query(Prediction).filter(Prediction.order_id.in_(order_ids_subq)).delete(synchronize_session=False)
    db.query(OrderOutcome).filter(OrderOutcome.order_id.in_(order_ids_subq)).delete(synchronize_session=False)
    deleted_orders = (
        db.query(Order)
        .filter(Order.seller_id == seller.id, Order.data_import_id == import_id)
        .delete(synchronize_session=False)
    )

    db.delete(imp)
    db.commit()

    return {
        "deleted_import_id": import_id,
        "filename": filename,
        "deleted_orders": deleted_orders,
    }
