from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_seller,
    get_current_user,
    hash_password,
    verify_password,
)
from app.models.seller import Seller
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_out(user: User, seller: Seller) -> UserOut:
    return UserOut(
        id=user.id,
        seller_id=seller.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        business_name=seller.business_name,
        created_at=user.created_at,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    if db.query(User).filter(User.email == email_norm).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    seller = Seller(
        business_name=payload.business_name.strip(),
        store_platform=payload.store_platform.strip().lower(),
    )
    db.add(seller)
    db.flush()

    user = User(
        seller_id=seller.id,
        email=email_norm,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role="owner",
    )
    db.add(user)
    db.commit()
    db.refresh(seller)
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(user_id=user.id, seller_id=seller.id, email=user.email)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_user_out(user, seller),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    seller = db.query(Seller).filter(Seller.id == user.seller_id).first()
    if not seller:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Seller account not found.")

    settings = get_settings()
    token = create_access_token(user_id=user.id, seller_id=seller.id, email=user.email)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_user_out(user, seller),
    )


@router.get("/me", response_model=UserOut)
def get_me(
    current_user: User = Depends(get_current_user),
    current_seller: Seller = Depends(get_current_seller),
):
    return _user_out(current_user, current_seller)
