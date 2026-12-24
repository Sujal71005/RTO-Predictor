import base64
import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict


def verify_shopify_webhook(raw_body: bytes, hmac_header: str, webhook_secret: str) -> bool:
    """Verify Shopify X-Shopify-Hmac-Sha256 webhook signature."""
    if not webhook_secret or not hmac_header:
        return False
    digest = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    computed = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(computed, hmac_header.strip())


def map_shopify_order_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a Shopify orders/create webhook JSON payload into internal order fields."""
    shipping = payload.get("shipping_address") or {}
    billing = payload.get("billing_address") or {}
    customer = payload.get("customer") or {}
    line_items = payload.get("line_items") or []

    gateway = str(payload.get("gateway") or payload.get("payment_gateway_names", [""])[0] or "").lower()
    financial_status = str(payload.get("financial_status") or "").lower()
    is_cod = "cod" in gateway or "cash" in gateway or financial_status == "pending"

    created_raw = payload.get("created_at")
    order_date = (
        datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
        if isinstance(created_raw, str) and created_raw
        else datetime.now(timezone.utc)
    )

    first_item = line_items[0] if line_items else {}
    category = str(first_item.get("product_type") or first_item.get("vendor") or "General").strip() or "General"
    pincode = str(shipping.get("zip") or "").replace(" ", "").strip()

    return {
        "external_order_id": f"SHOP-{payload.get('id') or payload.get('order_number')}",
        "external_customer_id": f"SHOP-CUST-{customer.get('id') or payload.get('email') or 'guest'}",
        "order_date": order_date,
        "pincode": pincode,
        "order_value": Decimal(str(payload.get("total_price") or "0")),
        "payment_method": "COD" if is_cod else "PREPAID",
        "product_category": category,
        "source": "shopify_webhook",
        "customer_phone": shipping.get("phone") or billing.get("phone") or customer.get("phone"),
    }
