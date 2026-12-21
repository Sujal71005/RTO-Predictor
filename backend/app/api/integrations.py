import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_seller
from app.integrations.notifications import _select_provider
from app.integrations.shopify import map_shopify_order_payload, verify_shopify_webhook
from app.integrations.woocommerce import map_woocommerce_order_payload, verify_woocommerce_webhook
from app.models.seller import Seller
from app.schemas.order import OrderCreateRequest
from app.services.order_service import create_and_optionally_score_order

router = APIRouter(prefix="/integrations", tags=["Integrations"])


class TestNotificationRequest(BaseModel):
    channel: Literal["whatsapp", "sms"] = "whatsapp"
    recipient: str = Field(default="+919876543210", min_length=6, max_length=30)
    message: Optional[str] = Field(default=None, max_length=500)
    send_live: bool = False


class SimulateWebhookRequest(BaseModel):
    platform: Literal["shopify", "woocommerce"] = "shopify"
    pincode: str = Field(default="403001", min_length=6, max_length=6)
    order_value: float = Field(default=1899.0, gt=0)
    payment_method: Literal["COD", "PREPAID"] = "COD"
    product_category: str = Field(default="Footwear", min_length=1, max_length=120)
    external_customer_id: Optional[str] = None
    external_order_id: Optional[str] = None


@router.get("/status")
def integration_status(seller: Seller = Depends(get_current_seller)):
    settings = get_settings()
    cfg = seller.integration_config or {}
    notif_cfg = seller.notification_config or {}
    return {
        "shopify": {
            "configured": bool((cfg.get("shopify") or {}).get("configured")),
            "webhook_secret_set": bool(settings.SHOPIFY_WEBHOOK_SECRET),
            "webhook_endpoint": "/api/integrations/shopify/webhooks/orders-create",
            "status": "ready_for_credentials" if not settings.SHOPIFY_WEBHOOK_SECRET else "webhook_secret_configured",
        },
        "woocommerce": {
            "configured": bool((cfg.get("woocommerce") or {}).get("configured")),
            "webhook_secret_set": bool(settings.WOOCOMMERCE_WEBHOOK_SECRET),
            "webhook_endpoint": "/api/integrations/woocommerce/webhooks/orders-create",
            "status": "ready_for_credentials" if not settings.WOOCOMMERCE_WEBHOOK_SECRET else "webhook_secret_configured",
        },
        "whatsapp": {
            "provider": settings.WHATSAPP_PROVIDER,
            "mode": notif_cfg.get("whatsapp_mode", "dry_run"),
            "credentials_configured": (
                bool(settings.SMS_ACCOUNT_SID and settings.SMS_AUTH_TOKEN and settings.TWILIO_WHATSAPP_FROM)
                if settings.WHATSAPP_PROVIDER in {"twilio_whatsapp", "twilio"}
                else bool(settings.WHATSAPP_API_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)
            ),
            "required_env_vars": (
                ["WHATSAPP_PROVIDER=twilio_whatsapp", "SMS_ACCOUNT_SID", "SMS_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM"]
                if settings.WHATSAPP_PROVIDER in {"twilio_whatsapp", "twilio"}
                else ["WHATSAPP_PROVIDER=meta_cloud", "WHATSAPP_API_TOKEN", "WHATSAPP_PHONE_NUMBER_ID"]
            ),
        },
        "sms": {
            "provider": settings.SMS_PROVIDER,
            "mode": notif_cfg.get("sms_mode", "dry_run"),
            "credentials_configured": bool(settings.SMS_ACCOUNT_SID and settings.SMS_AUTH_TOKEN and settings.SMS_FROM_NUMBER),
            "required_env_vars": ["SMS_PROVIDER=twilio", "SMS_ACCOUNT_SID", "SMS_AUTH_TOKEN", "SMS_FROM_NUMBER"],
        },
    }


@router.post("/test-notification")
def test_notification(
    payload: TestNotificationRequest,
    seller: Seller = Depends(get_current_seller),
):
    cfg = seller.notification_config or {}
    message = payload.message or (
        f"Test RTO risk confirmation for {seller.business_name}: "
        "Please reply YES to confirm your COD order or PREPAY for faster dispatch."
    )
    provider = _select_provider(
        channel=payload.channel,
        seller_config=cfg,
        force_dry_run=not payload.send_live,
    )
    result = provider.send(recipient=payload.recipient, message=message)
    return {
        "channel": payload.channel,
        "provider": result.provider,
        "is_dry_run": result.is_dry_run,
        "success": result.success,
        "delivery_status": result.delivery_status,
        "provider_message_id": result.provider_message_id,
        "error_message": result.error_message,
        "message_preview": message,
    }


@router.post("/simulate-webhook")
def simulate_webhook(
    payload: SimulateWebhookRequest,
    seller: Seller = Depends(get_current_seller),
    db: Session = Depends(get_db),
):
    """
    Build a realistic Shopify or WooCommerce orders/create webhook payload,
    sign it with HMAC-SHA256, verify the signature using the exact production
    verifier, map it, ingest the order, and run immediate ML risk scoring.
    """
    settings = get_settings()
    ts_tag = datetime.now(timezone.utc).strftime("%H%M%S%f")[:10]
    ext_order_id = payload.external_order_id or f"{payload.platform.upper()}-SIM-{ts_tag}"
    ext_customer_id = payload.external_customer_id or f"SIM-CUST-{ts_tag[-6:]}"

    if payload.platform == "shopify":
        sample_body: Dict[str, Any] = {
            "id": ext_order_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "total_price": f"{payload.order_value:.2f}",
            "gateway": "Cash on Delivery (COD)" if payload.payment_method == "COD" else "razorpay",
            "shipping_address": {"zip": payload.pincode},
            "customer": {"id": ext_customer_id},
            "line_items": [{"product_type": payload.product_category}],
        }
        raw_bytes = json.dumps(sample_body).encode("utf-8")
        secret = settings.SHOPIFY_WEBHOOK_SECRET or "ephemeral-local-webhook-test-secret"
        sig = base64.b64encode(hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).digest()).decode("utf-8")
        verified = verify_shopify_webhook(raw_bytes, sig, secret)
        mapped = map_shopify_order_payload(sample_body)
        source_name = "shopify_webhook_simulated"
    else:
        sample_body = {
            "id": ext_order_id,
            "date_created_gmt": datetime.now(timezone.utc).isoformat(),
            "total": f"{payload.order_value:.2f}",
            "payment_method": "cod" if payload.payment_method == "COD" else "razorpay",
            "shipping": {"postcode": payload.pincode},
            "customer_id": ext_customer_id,
            "line_items": [{"name": payload.product_category}],
        }
        raw_bytes = json.dumps(sample_body).encode("utf-8")
        secret = settings.WOOCOMMERCE_WEBHOOK_SECRET or "ephemeral-local-webhook-test-secret"
        sig = base64.b64encode(hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).digest()).decode("utf-8")
        verified = verify_woocommerce_webhook(raw_bytes, sig, secret)
        mapped = map_woocommerce_order_payload(sample_body)
        source_name = "woocommerce_webhook_simulated"

    if not verified:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Simulated HMAC verification failed.")

    req = OrderCreateRequest(
        external_order_id=mapped["external_order_id"],
        external_customer_id=mapped["external_customer_id"],
        order_date=mapped["order_date"],
        pincode=mapped["pincode"],
        order_value=mapped["order_value"],
        payment_method=mapped["payment_method"],
        product_category=mapped["product_category"],
        score_immediately=True,
    )
    try:
        order, pred = create_and_optionally_score_order(db=db, seller=seller, payload=req, source=source_name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {
        "status": "ingested_and_verified",
        "platform": payload.platform,
        "hmac_verified": verified,
        "hmac_signature_preview": f"{sig[:20]}...",
        "used_server_secret": bool(
            settings.SHOPIFY_WEBHOOK_SECRET if payload.platform == "shopify" else settings.WOOCOMMERCE_WEBHOOK_SECRET
        ),
        "order_id": order.id,
        "external_order_id": order.external_order_id,
        "pincode": order.pincode,
        "payment_method": order.payment_method,
        "risk_category": pred.risk_category if pred else None,
        "rto_probability": round(float(pred.rto_probability), 4) if pred else None,
        "suggested_action": pred.suggested_action if pred else None,
    }


@router.post("/shopify/webhooks/orders-create")
async def shopify_order_webhook(
    request: Request,
    x_shopify_hmac_sha256: str = Header(default=""),
    seller: Seller = Depends(get_current_seller),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_body = await request.body()
    if not settings.SHOPIFY_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SHOPIFY_WEBHOOK_SECRET is not configured on the server.",
        )
    if not verify_shopify_webhook(raw_body, x_shopify_hmac_sha256, settings.SHOPIFY_WEBHOOK_SECRET):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Shopify webhook HMAC signature.")

    payload: Dict[str, Any] = await request.json()
    mapped = map_shopify_order_payload(payload)
    req = OrderCreateRequest(
        external_order_id=mapped["external_order_id"],
        external_customer_id=mapped["external_customer_id"],
        order_date=mapped["order_date"],
        pincode=mapped["pincode"],
        order_value=mapped["order_value"],
        payment_method=mapped["payment_method"],
        product_category=mapped["product_category"],
        score_immediately=True,
    )
    try:
        order, pred = create_and_optionally_score_order(db=db, seller=seller, payload=req, source="shopify_webhook")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {
        "status": "ingested",
        "order_id": order.id,
        "external_order_id": order.external_order_id,
        "risk_category": pred.risk_category if pred else None,
        "rto_probability": float(pred.rto_probability) if pred else None,
    }


@router.post("/woocommerce/webhooks/orders-create")
async def woocommerce_order_webhook(
    request: Request,
    x_wc_webhook_signature: str = Header(default=""),
    seller: Seller = Depends(get_current_seller),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw_body = await request.body()
    if not settings.WOOCOMMERCE_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="WOOCOMMERCE_WEBHOOK_SECRET is not configured on the server.",
        )
    if not verify_woocommerce_webhook(raw_body, x_wc_webhook_signature, settings.WOOCOMMERCE_WEBHOOK_SECRET):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid WooCommerce webhook signature.")

    payload: Dict[str, Any] = await request.json()
    mapped = map_woocommerce_order_payload(payload)
    req = OrderCreateRequest(
        external_order_id=mapped["external_order_id"],
        external_customer_id=mapped["external_customer_id"],
        order_date=mapped["order_date"],
        pincode=mapped["pincode"],
        order_value=mapped["order_value"],
        payment_method=mapped["payment_method"],
        product_category=mapped["product_category"],
        score_immediately=True,
    )
    try:
        order, pred = create_and_optionally_score_order(db=db, seller=seller, payload=req, source="woocommerce_webhook")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {
        "status": "ingested",
        "order_id": order.id,
        "external_order_id": order.external_order_id,
        "risk_category": pred.risk_category if pred else None,
        "rto_probability": float(pred.rto_probability) if pred else None,
    }
