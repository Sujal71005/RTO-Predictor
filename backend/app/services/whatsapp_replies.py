"""Safe, seller-scoped processing for inbound WhatsApp customer replies.

This module is deliberately not connected to the webhook yet. It performs no
shipping, cancellation, payment, or outbound notification actions.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.intervention import Intervention
from app.models.order import Order
from app.services.phone_lookup import find_customer_by_phone


class ReplyType(str, Enum):
    YES = "YES"
    NO = "NO"
    PREPAY = "PREPAY"
    STOP = "STOP"


@dataclass(frozen=True)
class ParsedReply:
    reply_type: Optional[ReplyType]
    normalized: Optional[str]
    valid: bool
    reason: str


@dataclass(frozen=True)
class ReplyProcessResult:
    outcome: str
    reply_type: Optional[ReplyType] = None
    customer_id: Optional[int] = None
    intervention_id: Optional[int] = None
    order_id: Optional[int] = None


_ALIASES = {
    "YES": ReplyType.YES,
    "Y": ReplyType.YES,
    "CONFIRM": ReplyType.YES,
    "CONFIRMED": ReplyType.YES,
    "CONFIRMORDER": ReplyType.YES,
    "NO": ReplyType.NO,
    "N": ReplyType.NO,
    "DECLINE": ReplyType.NO,
    "PREPAY": ReplyType.PREPAY,
    "PREPAID": ReplyType.PREPAY,
    "PAYONLINE": ReplyType.PREPAY,
    "PAY ONLINE": ReplyType.PREPAY,
    "STOP": ReplyType.STOP,
    "UNSUBSCRIBE": ReplyType.STOP,
}


def _clean(value: Any) -> str:
    text = str(value or "").strip().upper()
    return " ".join("".join(ch if ch.isalnum() or ch.isspace() else "" for ch in text).split())


def parse_whatsapp_reply(message: dict[str, Any]) -> ParsedReply:
    """Parse text or Meta interactive button replies; reject everything else."""
    candidates: list[str] = []
    if message.get("type") == "text" and isinstance(message.get("text"), dict):
        candidates.append(message["text"].get("body", ""))
    if message.get("type") == "interactive" and isinstance(message.get("interactive"), dict):
        interactive = message["interactive"]
        button = interactive.get("button_reply")
        if isinstance(button, dict):
            candidates.extend([button.get("id", ""), button.get("title", "")])
        list_reply = interactive.get("list_reply")
        if isinstance(list_reply, dict):
            candidates.extend([list_reply.get("id", ""), list_reply.get("title", "")])
    for candidate in candidates:
        normalized = _clean(candidate)
        if normalized in _ALIASES:
            return ParsedReply(_ALIASES[normalized], normalized, True, "supported")
    return ParsedReply(None, _clean(candidates[0]) if candidates else None, False, "unsupported")


def process_whatsapp_reply(
    db: Session,
    seller_id: int,
    sender_phone: str,
    parsed: ParsedReply,
) -> ReplyProcessResult:
    """Apply one safe reply atomically within the caller's transaction."""
    if not parsed.valid or not parsed.reply_type:
        return ReplyProcessResult("invalid_reply")
    match = find_customer_by_phone(db, seller_id, sender_phone)
    if not match.customer:
        return ReplyProcessResult(f"customer_{match.reason}", parsed.reply_type)
    customer: Customer = match.customer
    if parsed.reply_type == ReplyType.STOP:
        customer.opted_out = True
        customer.messaging_consent = False
        return ReplyProcessResult("opted_out", parsed.reply_type, customer_id=customer.id)

    interventions = db.query(Intervention).join(Order, Intervention.order_id == Order.id).filter(
        Intervention.seller_id == seller_id,
        Order.seller_id == seller_id,
        Order.customer_id == customer.id,
        Intervention.customer_response == "awaiting_response",
        Intervention.execution_status.in_({"approved", "executed_dry_run", "executed_live"}),
    ).all()
    if len(interventions) != 1:
        return ReplyProcessResult("intervention_ambiguous" if len(interventions) > 1 else "intervention_unmatched", parsed.reply_type, customer.id)
    intervention = interventions[0]
    intervention.customer_response = {
        ReplyType.YES: "confirmed",
        ReplyType.NO: "declined_confirmation",
        ReplyType.PREPAY: "prepaid_interest",
    }[parsed.reply_type]
    intervention.responded_at = datetime.now(timezone.utc)
    marker = {
        ReplyType.YES: "Customer confirmed via WhatsApp; dispatch remains seller-controlled.",
        ReplyType.NO: "Customer declined confirmation via WhatsApp; seller review required.",
        ReplyType.PREPAY: "Customer expressed prepaid interest via WhatsApp; seller follow-up required; payment unverified.",
    }[parsed.reply_type]
    intervention.notes = f"{intervention.notes}\n{marker}" if intervention.notes else marker
    return ReplyProcessResult("processed", parsed.reply_type, customer.id, intervention.id, intervention.order_id)
