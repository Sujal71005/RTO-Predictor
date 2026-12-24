from abc import ABC, abstractmethod
import base64
from dataclasses import dataclass
import json
from typing import Any, Callable, Dict, List, Optional, Tuple
import urllib.error
import urllib.parse
import urllib.request

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.customer import Customer
from app.models.intervention import Intervention
from app.models.notification_log import NotificationLog
from app.models.order import Order
from app.models.seller import Seller


# Type alias for injectable HTTP POST transport (used in unit tests)
HttpPostFn = Callable[[str, bytes, Dict[str, str], float], Tuple[int, str]]


def _default_http_post(url: str, body: bytes, headers: Dict[str, str], timeout: float = 10.0) -> Tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return int(exc.code), err_body
    except urllib.error.URLError as exc:
        return 0, f"Network error: {exc.reason}"


def normalize_indian_e164(phone: str) -> str:
    """Normalize common Indian mobile formats into E.164 (+91XXXXXXXXXX) when possible."""
    raw = str(phone or "").strip()
    digits = "".join(ch for ch in raw if ch.isdigit())
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    if raw.startswith("+") and len(digits) >= 10:
        return f"+{digits}"
    return raw


# Multi-technique RTO reduction playbook (Indian D2C best practices).
# Default messages remain dry-run until live Meta WhatsApp / DLT SMS credentials are provided.
INTERVENTION_PLAYBOOK: Dict[str, Dict[str, Any]] = {
    "whatsapp_confirmation": {
        "label": "WhatsApp COD Confirmation",
        "channel": "whatsapp",
        "template": "Hi! Please confirm your COD order {order_id} (Rs.{order_value}) to pincode {pincode}. Tap below to confirm or cancel before dispatch.",
        "buttons": ["Confirm Order", "Cancel Order"],
        "purpose": "Verifies purchase intent before shipping to avoid fake or impulsive COD orders.",
    },
    "prepaid_nudge": {
        "label": "Prepaid Conversion Incentive",
        "channel": "whatsapp",
        "template": "Order {order_id} (Rs.{order_value}): Switch from COD to UPI/online payment now and save Rs.50 instantly!",
        "buttons": ["Pay Online & Save", "Keep COD"],
        "purpose": "Converts high-risk COD orders to prepaid, dramatically lowering refusal risk.",
    },
    "address_verification": {
        "label": "Address & Landmark Check",
        "channel": "whatsapp",
        "template": "Quick delivery check for order {order_id} to pincode {pincode}. Is your street address and nearby landmark complete for our courier?",
        "buttons": ["Address Correct", "Update Landmark"],
        "purpose": "Reduces failed deliveries caused by incomplete or ambiguous Indian addresses.",
    },
    "partial_advance": {
        "label": "Small Token Advance (Rs.99)",
        "channel": "whatsapp",
        "template": "For order {order_id} (Rs.{order_value}), pay a refundable Rs.99 token advance via UPI to lock priority dispatch. Pay the balance on delivery.",
        "buttons": ["Pay Rs.99 Advance", "Request Call"],
        "purpose": "Adds light commitment for high-value or high-risk COD orders without blocking the buyer.",
    },
    "sms_confirmation": {
        "label": "SMS Fallback Confirmation",
        "channel": "sms",
        "template": "Confirm order {order_id} for Rs.{order_value} to pincode {pincode}. Reply YES to ship or NO to cancel.",
        "buttons": [],
        "purpose": "Lightweight DLT-ready fallback when WhatsApp is unavailable or unreachable.",
    },
    "confirmation_call": {
        "label": "Phone Call Verification",
        "channel": "call_reminder",
        "template": "Action required: Place a confirmation call for order {order_id} (Rs.{order_value}) to pincode {pincode}.",
        "buttons": [],
        "purpose": "Human-in-the-loop outreach for very high-value or repeat-risk orders.",
    },
}


@dataclass
class NotificationResult:
    success: bool
    provider: str
    is_dry_run: bool
    delivery_status: str
    retry_count: int = 0
    error_message: Optional[str] = None
    provider_message_id: Optional[str] = None


class NotificationProvider(ABC):
    @abstractmethod
    def send(self, recipient: str, message: str, buttons: Optional[List[str]] = None) -> NotificationResult:
        raise NotImplementedError


class SimulatedDryRunProvider(NotificationProvider):
    """Default safe provider when live credentials are not configured or live sending is disabled."""

    def __init__(self, channel: str):
        self.channel = channel

    def send(self, recipient: str, message: str, buttons: Optional[List[str]] = None) -> NotificationResult:
        return NotificationResult(
            success=True,
            provider=f"simulated_{self.channel}_dry_run",
            is_dry_run=True,
            delivery_status="simulated_sent",
            retry_count=0,
            error_message=None,
            provider_message_id=f"dryrun-{self.channel}",
        )


class WhatsAppCloudProvider(NotificationProvider):
    """
    Meta WhatsApp Business Cloud API provider (Graph API v20.0).
    Requires WHATSAPP_API_TOKEN and WHATSAPP_PHONE_NUMBER_ID environment variables,
    and WHATSAPP_PROVIDER=meta_cloud when seller enables live mode.
    """

    def __init__(
        self,
        api_token: str,
        phone_number_id: str,
        api_version: str = "v20.0",
        http_post: Optional[HttpPostFn] = None,
        timeout_seconds: float = 10.0,
    ):
        self.api_token = api_token
        self.phone_number_id = phone_number_id
        self.api_version = api_version
        self._http_post = http_post or _default_http_post
        self.timeout_seconds = timeout_seconds

    def send(self, recipient: str, message: str, buttons: Optional[List[str]] = None) -> NotificationResult:
        if not self.api_token or not self.phone_number_id:
            return NotificationResult(
                success=False,
                provider="whatsapp_cloud_api",
                is_dry_run=False,
                delivery_status="failed",
                error_message="Missing WHATSAPP_API_TOKEN or WHATSAPP_PHONE_NUMBER_ID credentials.",
            )

        to_number = normalize_indian_e164(recipient).lstrip("+")
        url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"
        if buttons:
            # Meta WhatsApp Cloud API interactive reply buttons (max 3 buttons, 20 chars each)
            payload: Dict[str, Any] = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_number,
                "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {"text": message},
                    "action": {
                        "buttons": [
                            {
                                "type": "reply",
                                "reply": {"id": f"btn_{idx}", "title": str(label)[:20]},
                            }
                            for idx, label in enumerate(buttons[:3])
                        ]
                    },
                },
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_number,
                "type": "text",
                "text": {"preview_url": False, "body": message},
            }
        headers = {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }
        status_code, resp_text = self._http_post(
            url,
            json.dumps(payload).encode("utf-8"),
            headers,
            self.timeout_seconds,
        )

        if 200 <= status_code < 300:
            msg_id = None
            try:
                data = json.loads(resp_text)
                messages = data.get("messages") or []
                if messages and isinstance(messages[0], dict):
                    msg_id = messages[0].get("id")
            except ValueError:
                pass
            return NotificationResult(
                success=True,
                provider="whatsapp_cloud_api",
                is_dry_run=False,
                delivery_status="sent",
                retry_count=0,
                provider_message_id=msg_id,
            )

        err_msg = f"WhatsApp Cloud API returned HTTP {status_code}: {resp_text[:280]}"
        return NotificationResult(
            success=False,
            provider="whatsapp_cloud_api",
            is_dry_run=False,
            delivery_status="failed",
            error_message=err_msg,
        )


class TwilioSMSProvider(NotificationProvider):
    """
    Twilio Programmable SMS REST API provider.
    Requires SMS_ACCOUNT_SID, SMS_AUTH_TOKEN, and SMS_FROM_NUMBER environment variables,
    and SMS_PROVIDER=twilio when seller enables live mode.
    """

    def __init__(
        self,
        account_sid: str,
        auth_token: str,
        from_number: str,
        http_post: Optional[HttpPostFn] = None,
        timeout_seconds: float = 10.0,
    ):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number
        self._http_post = http_post or _default_http_post
        self.timeout_seconds = timeout_seconds

    def send(self, recipient: str, message: str, buttons: Optional[List[str]] = None) -> NotificationResult:
        if not self.account_sid or not self.auth_token or not self.from_number:
            return NotificationResult(
                success=False,
                provider="twilio_sms",
                is_dry_run=False,
                delivery_status="failed",
                error_message="Missing Twilio SMS credentials (SMS_ACCOUNT_SID, SMS_AUTH_TOKEN, SMS_FROM_NUMBER).",
            )

        to_number = normalize_indian_e164(recipient)
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        form_bytes = urllib.parse.urlencode(
            {
                "To": to_number,
                "From": self.from_number,
                "Body": message,
            }
        ).encode("utf-8")
        basic_token = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode("utf-8")).decode("ascii")
        headers = {
            "Authorization": f"Basic {basic_token}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        status_code, resp_text = self._http_post(url, form_bytes, headers, self.timeout_seconds)

        if 200 <= status_code < 300:
            msg_id = None
            try:
                data = json.loads(resp_text)
                msg_id = data.get("sid")
            except ValueError:
                pass
            return NotificationResult(
                success=True,
                provider="twilio_sms",
                is_dry_run=False,
                delivery_status="sent",
                retry_count=0,
                provider_message_id=msg_id,
            )

        err_msg = f"Twilio SMS API returned HTTP {status_code}: {resp_text[:280]}"
        return NotificationResult(
            success=False,
            provider="twilio_sms",
            is_dry_run=False,
            delivery_status="failed",
            error_message=err_msg,
        )

class TwilioVoiceCallProvider(NotificationProvider):
    def __init__(self, account_sid: str, auth_token: str, from_number: str, http_post: Optional[HttpPostFn] = None, timeout_seconds: float = 10.0):
        self.account_sid, self.auth_token, self.from_number = account_sid, auth_token, from_number
        self._http_post, self.timeout_seconds = http_post or _default_http_post, timeout_seconds

    def send(self, recipient: str, message: str, buttons: Optional[List[str]] = None) -> NotificationResult:
        if not self.account_sid or not self.auth_token or not self.from_number:
            return NotificationResult(False, "twilio_voice", False, "failed", error_message="Missing Twilio Voice credentials.")
        twiml = f'<Response><Say voice="alice">{message}</Say></Response>'
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Calls.json"
        body = urllib.parse.urlencode({"To": normalize_indian_e164(recipient), "From": self.from_number, "Twiml": twiml}).encode()
        token = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode()).decode("ascii")
        code, response = self._http_post(url, body, {"Authorization": f"Basic {token}", "Content-Type": "application/x-www-form-urlencoded"}, self.timeout_seconds)
        if 200 <= code < 300:
            try: sid = json.loads(response).get("sid")
            except ValueError: sid = None
            return NotificationResult(True, "twilio_voice", False, "sent", provider_message_id=sid)
        return NotificationResult(False, "twilio_voice", False, "failed", error_message=f"Twilio Voice API returned HTTP {code}: {response[:280]}")



class TwilioWhatsAppProvider(NotificationProvider):
    """
    Twilio WhatsApp Sandbox / Business Messaging REST API provider.
    Uses SMS_ACCOUNT_SID, SMS_AUTH_TOKEN, and TWILIO_WHATSAPP_FROM (default sandbox: whatsapp:+14155238886)
    with WHATSAPP_PROVIDER=twilio_whatsapp when seller enables live mode.
    """

    def __init__(
        self,
        account_sid: str,
        auth_token: str,
        from_whatsapp: str = "whatsapp:+14155238886",
        http_post: Optional[HttpPostFn] = None,
        timeout_seconds: float = 10.0,
    ):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_whatsapp = from_whatsapp if from_whatsapp.startswith("whatsapp:") else f"whatsapp:{from_whatsapp}"
        self._http_post = http_post or _default_http_post
        self.timeout_seconds = timeout_seconds

    def send(self, recipient: str, message: str, buttons: Optional[List[str]] = None) -> NotificationResult:
        if not self.account_sid or not self.auth_token or not self.from_whatsapp:
            return NotificationResult(
                success=False,
                provider="twilio_whatsapp",
                is_dry_run=False,
                delivery_status="failed",
                error_message="Missing Twilio WhatsApp credentials (SMS_ACCOUNT_SID, SMS_AUTH_TOKEN, TWILIO_WHATSAPP_FROM).",
            )

        to_e164 = normalize_indian_e164(recipient)
        to_wa = to_e164 if to_e164.startswith("whatsapp:") else f"whatsapp:{to_e164}"

        body_text = message
        if buttons:
            opts = " | ".join(f"{idx + 1}: {label}" for idx, label in enumerate(buttons[:3]))
            body_text = f"{message}\n\nReply with -> {opts}"

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        form_bytes = urllib.parse.urlencode(
            {
                "To": to_wa,
                "From": self.from_whatsapp,
                "Body": body_text,
            }
        ).encode("utf-8")
        basic_token = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode("utf-8")).decode("ascii")
        headers = {
            "Authorization": f"Basic {basic_token}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        status_code, resp_text = self._http_post(url, form_bytes, headers, self.timeout_seconds)

        if 200 <= status_code < 300:
            msg_id = None
            try:
                data = json.loads(resp_text)
                msg_id = data.get("sid")
            except ValueError:
                pass
            return NotificationResult(
                success=True,
                provider="twilio_whatsapp",
                is_dry_run=False,
                delivery_status="sent",
                retry_count=0,
                provider_message_id=msg_id,
            )

        err_msg = f"Twilio WhatsApp API returned HTTP {status_code}: {resp_text[:280]}"
        return NotificationResult(
            success=False,
            provider="twilio_whatsapp",
            is_dry_run=False,
            delivery_status="failed",
            error_message=err_msg,
        )


def _select_provider(channel: str, seller_config: Dict[str, Any], force_dry_run: bool = False) -> NotificationProvider:
    if force_dry_run:
        return SimulatedDryRunProvider(channel)
    settings = get_settings()
    if channel == "whatsapp":
        enabled = bool(seller_config.get("whatsapp_enabled", False))
        mode = str(seller_config.get("whatsapp_mode", "dry_run"))
        if enabled and mode == "live" and settings.WHATSAPP_PROVIDER != "dry_run":
            if settings.WHATSAPP_PROVIDER in {"twilio_whatsapp", "twilio"}:
                return TwilioWhatsAppProvider(
                    settings.SMS_ACCOUNT_SID,
                    settings.SMS_AUTH_TOKEN,
                    settings.TWILIO_WHATSAPP_FROM,
                )
            return WhatsAppCloudProvider(settings.WHATSAPP_API_TOKEN, settings.WHATSAPP_PHONE_NUMBER_ID)
        return SimulatedDryRunProvider("whatsapp")

    if channel == "sms":
        enabled = bool(seller_config.get("sms_enabled", False))
        mode = str(seller_config.get("sms_mode", "dry_run"))
        if enabled and mode == "live" and settings.SMS_PROVIDER != "dry_run":
            return TwilioSMSProvider(settings.SMS_ACCOUNT_SID, settings.SMS_AUTH_TOKEN, settings.SMS_FROM_NUMBER)
        return SimulatedDryRunProvider("sms")

    if channel in {"call", "call_reminder"}:
        if seller_config.get("call_enabled", False) and seller_config.get("call_mode", "dry_run") == "live" and settings.VOICE_PROVIDER == "twilio_voice":
            return TwilioVoiceCallProvider(settings.SMS_ACCOUNT_SID, settings.SMS_AUTH_TOKEN, settings.VOICE_FROM_NUMBER)
        return SimulatedDryRunProvider("call")

    return SimulatedDryRunProvider(channel)


def dispatch_intervention_notification(
    db: Session,
    seller: Seller,
    order: Order,
    intervention: Intervention,
    action: str,
) -> NotificationLog:
    """
    Dispatch a confirmation/nudge message via the configured notification provider.
    Enforces customer messaging consent and opt-out rules, defaults to dry-run mode,
    and records full NotificationLog history.
    """
    cfg = seller.notification_config or {}
    playbook_entry = INTERVENTION_PLAYBOOK.get(action)
    if playbook_entry:
        channel = str(playbook_entry["channel"])
        default_tpl = str(playbook_entry["template"])
        buttons: List[str] = list(playbook_entry.get("buttons", []))
    else:
        channel = "whatsapp" if "whatsapp" in action or action == "prepaid_nudge" else ("sms" if "sms" in action else "call_reminder")
        default_tpl = "Please confirm your order {order_id} (Rs.{order_value}) to pincode {pincode}."
        buttons = []

    customer: Optional[Customer] = None
    if order.customer_id:
        customer = db.query(Customer).filter(Customer.id == order.customer_id, Customer.seller_id == seller.id).first()

    recipient = (customer.phone_masked if customer and customer.phone_masked else f"cust:{order.external_customer_id}")

    # Allow custom seller override only for base confirmation actions
    if action == "whatsapp_confirmation" and cfg.get("whatsapp_template"):
        template = str(cfg["whatsapp_template"])
    elif action == "sms_confirmation" and cfg.get("sms_template"):
        template = str(cfg["sms_template"])
    else:
        template = default_tpl

    try:
        message = template.format(
            order_id=order.external_order_id,
            order_value=f"{float(order.order_value):.2f}",
            pincode=order.pincode,
        )
    except Exception:
        message = default_tpl.format(
            order_id=order.external_order_id,
            order_value=f"{float(order.order_value):.2f}",
            pincode=order.pincode,
        )

    # Consent / opt-out check
    require_consent = bool(cfg.get("require_customer_consent", True))
    if require_consent and customer and (customer.opted_out or not customer.messaging_consent):
        log = NotificationLog(
            seller_id=seller.id,
            order_id=order.id,
            intervention_id=intervention.id,
            channel=channel,
            provider="consent_guard",
            is_dry_run=True,
            recipient=recipient,
            message_body=message,
            delivery_status="blocked_no_consent",
            retry_count=0,
            error_message="Customer has opted out or has not granted messaging consent.",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    provider = _select_provider(channel, cfg)
    result = provider.send(recipient=recipient, message=message, buttons=buttons or None)

    log = NotificationLog(
        seller_id=seller.id,
        order_id=order.id,
        intervention_id=intervention.id,
        channel=channel,
        provider=result.provider,
        is_dry_run=result.is_dry_run,
        recipient=recipient,
        message_body=message,
        delivery_status=result.delivery_status,
        retry_count=result.retry_count,
        error_message=result.error_message,
    )
    db.add(log)
    if not result.success and channel == "whatsapp" and cfg.get("auto_fallback_to_sms", False):
        fallback = _select_provider("sms", cfg).send(recipient=recipient, message=message)
        log.error_message = f"{result.error_message or 'WhatsApp delivery failed'}; fallback attempted via SMS"
        log.retry_count = 1
        db.add(NotificationLog(seller_id=seller.id, order_id=order.id, intervention_id=intervention.id,
            channel="sms", provider=fallback.provider, is_dry_run=fallback.is_dry_run, recipient=recipient,
            message_body=message, delivery_status=fallback.delivery_status, retry_count=1,
            error_message=fallback.error_message))
    db.commit()
    db.refresh(log)
    return log
