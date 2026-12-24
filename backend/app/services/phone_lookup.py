"""Privacy-preserving seller-scoped customer phone lookup helpers."""
import hashlib
import hmac
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.notifications import normalize_indian_e164
from app.models.customer import Customer


@dataclass(frozen=True)
class CustomerPhoneMatch:
    customer: Optional[Customer]
    reason: str


def phone_lookup_hash(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    normalized = normalize_indian_e164(phone)
    if not normalized.startswith("+91") or len(normalized) != 13 or not normalized[1:].isdigit():
        return None
    secret = get_settings().WHATSAPP_PHONE_LOOKUP_SECRET
    if not secret:
        return None
    return hmac.new(secret.encode(), normalized.encode(), hashlib.sha256).hexdigest()


def find_customer_by_phone(db: Session, seller_id: int, phone: Optional[str]) -> CustomerPhoneMatch:
    digest = phone_lookup_hash(phone)
    if not digest:
        return CustomerPhoneMatch(None, "invalid" if phone else "unmatched")
    matches = db.query(Customer).filter(
        Customer.seller_id == seller_id,
        Customer.phone_lookup_hash == digest,
    ).all()
    if len(matches) == 1:
        return CustomerPhoneMatch(matches[0], "matched")
    return CustomerPhoneMatch(None, "ambiguous" if len(matches) > 1 else "unmatched")
