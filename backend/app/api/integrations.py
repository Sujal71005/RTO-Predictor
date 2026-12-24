import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import hashlib
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_seller
from app.integrations.notifications import _select_provider
from app.integrations.shopify import map_shopify_order_payload, verify_shopify_webhook
from app.integrations.woocommerce import map_woocommerce_order_payload, verify_woocommerce_webhook
from app.models.seller import Seller
from app.models.meta_webhook_event import MetaWebhookEvent
from app.models.notification_log import NotificationLog
from app.models.meta_whatsapp_integration import MetaWhatsAppIntegration
from app.schemas.order import OrderCreateRequest
from app.services.order_service import create_and_optionally_score_order
from app.services.whatsapp_replies import parse_whatsapp_reply, process_whatsapp_reply

router = APIRouter(prefix="/integrations", tags=["Integrations"])
meta_webhook_router = APIRouter(prefix="/webhooks/meta", tags=["Meta WhatsApp Webhooks"])
logger = logging.getLogger(__name__)


def _inspect_meta_whatsapp_events(payload: Dict[str, Any]) -> Dict[str, Any]:
    event_types: list[str] = []
    message_ids: list[str] = []
    if payload.get("object") != "whatsapp_business_account" or not isinstance(payload.get("entry"), list):
        return {"event_types": event_types, "message_ids": message_ids, "valid_object": False}
    for entry in payload["entry"]:
        if not isinstance(entry, dict):
            continue
        changes = entry.get("changes") if isinstance(entry.get("changes"), list) else []
        for change in changes:
            value = change.get("value") if isinstance(change, dict) and isinstance(change.get("value"), dict) else {}
            messages = value.get("messages") if isinstance(value.get("messages"), list) else []
            statuses = value.get("statuses") if isinstance(value.get("statuses"), list) else []
            for message in messages:
                if isinstance(message, dict):
                    event_types.append("incoming_message")
                    if message.get("id"):
                        message_ids.append(str(message["id"]))
            for status_item in statuses:
                if isinstance(status_item, dict):
                    event_types.append(f"delivery_status:{status_item.get('status', 'unknown')}")
                    if status_item.get("id"):
                        message_ids.append(str(status_item["id"]))
    return {"event_types": event_types, "message_ids": message_ids, "valid_object": True}


_META_STATUSES = {"sent", "delivered", "read", "failed"}


def _next_meta_delivery_status(current: str, incoming: str) -> Optional[str]:
    """Return an explicit monotonic transition, or None when it is ignored."""
    if incoming not in _META_STATUSES:
        return None
    if current == incoming:
        return None
    if current == "read":
        return None
    if current == "delivered" and incoming in {"sent", "failed"}:
        return None
    if current == "delivered" and incoming == "read":
        return incoming
    if current == "failed" and incoming in {"sent", "delivered", "read"}:
        return None
    if current == "sent" and incoming in {"delivered", "read", "failed"}:
        return incoming
    if current not in _META_STATUSES and incoming in _META_STATUSES:
        return incoming
    return None


def _reconcile_meta_status(db: Session, message_id: str, status_name: str, error_message: Optional[str] = None, seller_id: Optional[int] = None) -> bool:
    """Update only the uniquely matching WhatsApp notification, never downgrade it."""
    matches = db.query(NotificationLog).filter(
        NotificationLog.provider == "whatsapp_cloud_api",
        NotificationLog.provider_message_id == message_id,
        *( [NotificationLog.seller_id == seller_id] if seller_id is not None else [] ),
    ).all()
    if len(matches) != 1:
        return False
    notification = matches[0]
    next_status = _next_meta_delivery_status(notification.delivery_status, status_name)
    if next_status is None:
        return True
    notification.delivery_status = next_status
    if next_status == "failed" and error_message:
        notification.error_message = error_message[:2000]
    return True


def _resolve_meta_integration(db: Session, phone_number_id: Optional[str], waba_id: Optional[str]):
    if not phone_number_id:
        return None
    integration = db.query(MetaWhatsAppIntegration).filter(
        MetaWhatsAppIntegration.phone_number_id == phone_number_id,
        MetaWhatsAppIntegration.is_enabled.is_(True),
    ).first()
    if integration and waba_id and integration.waba_id != waba_id:
        return None
    return integration


def _event_keys(phone_number_id: Optional[str], kind: str, message_id: str, status_name: Optional[str] = None):
    identity = phone_number_id or "unknown"
    new_key = f"{kind}:{identity}:{message_id}" + (f":{status_name}" if status_name else "")
    legacy_key = f"{kind}:{message_id}" + (f":{status_name}" if status_name else "")
    return new_key, legacy_key


@meta_webhook_router.get("/whatsapp")
def verify_meta_whatsapp_webhook(
    hub_mode: Optional[str] = Query(default=None, alias="hub.mode"),
    hub_verify_token: Optional[str] = Query(default=None, alias="hub.verify_token"),
    hub_challenge: Optional[str] = Query(default=None, alias="hub.challenge"),
):
    settings = get_settings()
    if (hub_mode != "subscribe" or not hub_verify_token or not hub_challenge or
            not settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN or
            not hmac.compare_digest(hub_verify_token, settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid Meta webhook verification.")
    return Response(content=hub_challenge, media_type="text/plain")


@meta_webhook_router.post("/whatsapp")
async def receive_meta_whatsapp_webhook(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.META_APP_SECRET:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Meta webhook secret is not configured.")
    raw_body = await request.body()
    signature = request.headers.get("x-hub-signature-256", "")
    expected = "sha256=" + hmac.new(settings.META_APP_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Meta webhook signature.")
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed JSON webhook payload.")
    inspection = _inspect_meta_whatsapp_events(payload)
    if not inspection["valid_object"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid WhatsApp webhook payload.")
    event_count = 0
    def persist_event(event: MetaWebhookEvent) -> bool:
        """Insert once; a concurrent unique conflict is an acknowledged duplicate."""
        try:
            db.add(event)
            db.commit()
            return True
        except IntegrityError:
            db.rollback()
            existing = db.query(MetaWebhookEvent).filter(MetaWebhookEvent.event_key == event.event_key).first()
            if existing:
                return False
            raise
    try:
        for entry in payload["entry"]:
            if not isinstance(entry, dict):
                continue
            for change in entry.get("changes", []) if isinstance(entry.get("changes"), list) else []:
                value = change.get("value", {}) if isinstance(change, dict) else {}
                if not isinstance(value, dict):
                    continue
                metadata = value.get("metadata") if isinstance(value.get("metadata"), dict) else {}
                meta_phone_id = str(metadata.get("phone_number_id")) if metadata.get("phone_number_id") else None
                meta_waba_id = str(entry.get("id")) if entry.get("id") else None
                integration = _resolve_meta_integration(db, meta_phone_id, meta_waba_id)
                ownership_rejected = integration is None
                for message in value.get("messages", []) if isinstance(value.get("messages"), list) else []:
                    if not isinstance(message, dict) or not message.get("id"):
                        continue
                    event_key, legacy_key = _event_keys(meta_phone_id, "message", str(message["id"]))
                    existing = db.query(MetaWebhookEvent).filter(
                        MetaWebhookEvent.event_key.in_([event_key, legacy_key])
                    ).first()
                    if existing:
                        if existing.processing_status == "rejected_unknown_integration" and integration:
                            existing.seller_id = integration.seller_id
                            existing.meta_integration_id = integration.id
                            existing.phone_number_id = meta_phone_id
                            existing.waba_id = meta_waba_id
                            parsed = parse_whatsapp_reply(message)
                            result = process_whatsapp_reply(db, integration.seller_id, str(message.get("from", "")), parsed)
                            existing.reply_type = parsed.reply_type.value if parsed.reply_type else None
                            existing.processing_outcome = result.outcome
                            existing.customer_id = result.customer_id
                            existing.order_id = result.order_id
                            existing.intervention_id = result.intervention_id
                            existing.processing_status = "processed"
                            existing.processed_at = datetime.now(timezone.utc)
                            db.commit()
                        continue
                    event = MetaWebhookEvent(event_key=event_key, event_type="incoming_message",
                        message_id=str(message["id"]), phone_number_id=meta_phone_id, waba_id=meta_waba_id,
                        seller_id=integration.seller_id if integration else None,
                        meta_integration_id=integration.id if integration else None,
                        processing_status="rejected_unknown_integration" if ownership_rejected else "received")
                    try:
                        db.add(event)
                        db.flush()
                        if integration:
                            parsed = parse_whatsapp_reply(message)
                            result = process_whatsapp_reply(db, integration.seller_id, str(message.get("from", "")), parsed)
                            event.reply_type = parsed.reply_type.value if parsed.reply_type else None
                            event.processing_outcome = result.outcome
                            event.customer_id = result.customer_id
                            event.order_id = result.order_id
                            event.intervention_id = result.intervention_id
                            event.processing_status = "processed"
                            event.processed_at = datetime.now(timezone.utc)
                        db.commit()
                        event_count += 1
                    except IntegrityError:
                        db.rollback()
                        if not db.query(MetaWebhookEvent).filter(MetaWebhookEvent.event_key.in_([event_key, legacy_key])).first():
                            raise
                for status_item in value.get("statuses", []) if isinstance(value.get("statuses"), list) else []:
                    if not isinstance(status_item, dict) or not status_item.get("id"):
                        continue
                    status_name = str(status_item.get("status", "unknown"))
                    event_key, legacy_key = _event_keys(meta_phone_id, "status", str(status_item["id"]), status_name)
                    existing = db.query(MetaWebhookEvent).filter(
                        MetaWebhookEvent.event_key.in_([event_key, legacy_key])
                    ).first()
                    if existing:
                        if existing.processing_status == "rejected_unknown_integration" and integration:
                            existing.seller_id = integration.seller_id
                            existing.meta_integration_id = integration.id
                            existing.phone_number_id = meta_phone_id
                            existing.waba_id = meta_waba_id
                            _reconcile_meta_status(db, str(status_item["id"]), status_name,
                                str(status_item.get("errors")) if status_item.get("errors") else None,
                                seller_id=integration.seller_id)
                            existing.processing_status = "processed"
                            existing.processed_at = datetime.now(timezone.utc)
                            db.commit()
                        continue
                    event = MetaWebhookEvent(event_key=event_key, event_type="delivery_status",
                        message_id=str(status_item["id"]), event_status=status_name, phone_number_id=meta_phone_id,
                        waba_id=meta_waba_id, seller_id=integration.seller_id if integration else None,
                        meta_integration_id=integration.id if integration else None,
                        processing_status="received")
                    try:
                        db.add(event)
                        db.flush()
                        if integration:
                            _reconcile_meta_status(db, str(status_item["id"]), status_name,
                                str(status_item.get("errors")) if status_item.get("errors") else None,
                                seller_id=integration.seller_id)
                        else:
                            event.processing_status = "rejected_unknown_integration"
                        if integration:
                            event.processing_status = "processed"
                            event.processed_at = datetime.now(timezone.utc)
                        db.commit()
                        event_count += 1
                    except IntegrityError:
                        db.rollback()
                        if not db.query(MetaWebhookEvent).filter(MetaWebhookEvent.event_key == event_key).first():
                            raise
    except Exception as exc:
        db.rollback()
        correlation = hashlib.sha256(raw_body).hexdigest()[:16]
        logger.exception("Meta webhook persistence failed correlation=%s error=%s", correlation, type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Webhook event could not be persisted.")
    logger.info("Accepted Meta WhatsApp webhook: event_types=%s new_event_count=%d", inspection["event_types"], event_count)
    return {"status": "accepted", "event_types": inspection["event_types"], "message_count": len(inspection["message_ids"]), "new_event_count": event_count}


class TestNotificationRequest(BaseModel):
    channel: Literal["whatsapp", "sms", "call"] = "whatsapp"
    recipient: str = Field(default="+919876543210", min_length=6, max_length=30)
    message: Optional[str] = Field(default=None, max_length=500)
    send_live: bool = False


class MetaIntegrationRequest(BaseModel):
    phone_number_id: str = Field(min_length=1, max_length=100)
    waba_id: str = Field(min_length=1, max_length=100)
    display_phone_number: Optional[str] = Field(default=None, max_length=40)
    business_name: Optional[str] = Field(default=None, max_length=200)
    is_enabled: bool = False


@router.post("/meta/whatsapp", status_code=201)
def create_meta_integration(payload: MetaIntegrationRequest, seller: Seller = Depends(get_current_seller), db: Session = Depends(get_db)):
    existing = db.query(MetaWhatsAppIntegration).filter(MetaWhatsAppIntegration.phone_number_id == payload.phone_number_id).first()
    if existing and existing.seller_id != seller.id:
        raise HTTPException(status_code=409, detail="Meta phone number is already owned by another seller.")
    integration = existing or MetaWhatsAppIntegration(seller_id=seller.id, phone_number_id=payload.phone_number_id, waba_id=payload.waba_id)
    integration.waba_id = payload.waba_id
    integration.display_phone_number = payload.display_phone_number
    integration.business_name = payload.business_name
    integration.is_enabled = payload.is_enabled
    db.add(integration)
    db.commit()
    db.refresh(integration)
    return {"id": integration.id, "seller_id": integration.seller_id, "phone_number_id": integration.phone_number_id,
            "waba_id": integration.waba_id, "display_phone_number": integration.display_phone_number,
            "business_name": integration.business_name, "is_enabled": integration.is_enabled,
            "webhook_verified": integration.webhook_verified}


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
        "call": {
            "provider": settings.VOICE_PROVIDER,
            "mode": notif_cfg.get("call_mode", "dry_run"),
            "credentials_configured": bool(settings.SMS_ACCOUNT_SID and settings.SMS_AUTH_TOKEN and settings.VOICE_FROM_NUMBER),
            "required_env_vars": ["VOICE_PROVIDER=twilio_voice", "SMS_ACCOUNT_SID", "SMS_AUTH_TOKEN", "VOICE_FROM_NUMBER"],
        },
    }


@router.post("/test-notification")
def test_notification(
    payload: TestNotificationRequest,
    seller: Seller = Depends(get_current_seller),
    db: Session = Depends(get_db),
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
    if payload.channel == "whatsapp" and payload.send_live:
        db.add(NotificationLog(
            seller_id=seller.id,
            order_id=None,
            intervention_id=None,
            channel=payload.channel,
            provider=result.provider,
            is_dry_run=result.is_dry_run,
            recipient=payload.recipient,
            message_body=message,
            delivery_status=result.delivery_status,
            retry_count=result.retry_count,
            error_message=result.error_message,
            provider_message_id=result.provider_message_id,
        ))
        db.commit()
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
            "customer": {"id": ext_customer_id, "phone": "+919876543210"},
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
            "shipping": {"postcode": payload.pincode, "phone": "+919876543210"},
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
        customer_phone=mapped.get("customer_phone"),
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
        customer_phone=mapped.get("customer_phone"),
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
        customer_phone=mapped.get("customer_phone"),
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
