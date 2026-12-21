from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_seller
from app.models.seller import Seller
from app.services.demo_service import generate_synthetic_demo_csv_bytes, reset_and_seed_demo_data

router = APIRouter(prefix="/demo", tags=["Demo Data"])


@router.post("/seed")
def seed_demo(
    db: Session = Depends(get_db),
    seller: Seller = Depends(get_current_seller),
):
    return reset_and_seed_demo_data(db=db, seller=seller, num_orders=320)


@router.get("/sample-csv")
def download_sample_csv(seller: Seller = Depends(get_current_seller)):
    csv_bytes = generate_synthetic_demo_csv_bytes(num_orders=120, seed=42)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=synthetic_demo_orders.csv"},
    )
