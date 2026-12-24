import base64
import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict


def verify_woocommerce_webhook(raw_body: bytes, signature_header: str, webhook_secret: str) -> bool:
    """Verify WooCommerce X-WC-Webhook-Signature (base64 HMAC-SHA256)."""
    if not webhook_secret or not signature_header:
        return False
    digest = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).digest()
    computed = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(computed, signature_header.strip())


def map_woocommerce_order_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a WooCommerce order.created webhook JSON payload into internal order fields."""
    shipping = payload.get("shipping") or {}
    billing = payload.get("billing") or {}
    line_items = payload.get("line_items") or []

    payment_method = str(payload.get("payment_method") or payload.get("payment_method_title") or "").lower()
    is_cod = "cod" in payment_method or "cash" in payment_method

    created_raw = payload.get("date_created_gmt") or payload.get("date_created")
    try:
        order_date = (
            datetime.fromisoformat(str(created_raw).replace("Z", "+00:00"))
            if created_raw
            else datetime.now(timezone.utc)
        )
        if order_date.tzinfo is None:
            order_date = order_date.replace(tzinfo=timezone.utc)
    except ValueError:
        order_date = datetime.now(timezone.utc)

    first_item = line_items[0] if line_items else {}
    category = str(first_item.get("category") or first_item.get("name") or "General").strip()[:120] or "General"
    pincode = str(shipping.get("postcode") or billing.get("postcode") or "").replace(" ", "").strip()

    return {
        "external_order_id": f"WC-{payload.get('id') or payload.get('number')}",
        "external_customer_id": f"WC-CUST-{payload.get('customer_id') or (payload.get('billing') or {}).get('email') or 'guest'}",
        "order_date": order_date,
        "pincode": pincode,
        "order_value": Decimal(str(payload.get("total") or "0")),
        "payment_method": "COD" if is_cod else "PREPAID",
        "product_category": category,
        "source": "woocommerce_webhook",
        "customer_phone": billing.get("phone") or shipping.get("phone"),
    }
