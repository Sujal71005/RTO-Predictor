"""API-level Meta reply tests; run only with an isolated PostgreSQL TEST_DATABASE_URL."""
import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from sqlalchemy.orm import sessionmaker

from app.integrations.notifications import dispatch_intervention_notification
from app.core.config import get_settings
from app.models.customer import Customer
from app.models.intervention import Intervention
from app.models.meta_whatsapp_integration import MetaWhatsAppIntegration
from app.models.order import Order
from app.models.seller import Seller
from app.models.meta_webhook_event import MetaWebhookEvent
from app.services.phone_lookup import phone_lookup_hash


TEST_META_APP_SECRET = "phase3-controlled-test-secret"


@pytest.fixture(autouse=True)
def controlled_meta_settings(monkeypatch):
    current = get_settings()
    monkeypatch.setattr(
        "app.api.integrations.get_settings",
        lambda: current.model_copy(update={"META_APP_SECRET": TEST_META_APP_SECRET}),
    )


def _payload(phone_id, waba, message):
    return {"object": "whatsapp_business_account", "entry": [{"id": waba, "changes": [{"value": {"metadata": {"phone_number_id": phone_id}, "messages": [message]}}]}]}


def _post(client, payload, secret=TEST_META_APP_SECRET):
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/webhooks/meta/whatsapp", content=raw, headers={"x-hub-signature-256": sig})


def test_controlled_meta_signature_is_accepted_and_wrong_secret_rejected(client):
    payload = _payload("pn-signature", "waba-signature", {"id": "msg-signature", "type": "text", "text": {"body": "UNKNOWN"}})
    assert _post(client, payload).status_code == 200
    assert _post(client, payload, secret="incorrect-test-secret").status_code == 401


def _fixture(db_session, suffix, phone="9876543210"):
    seller = Seller(business_name=f"Phase3 Seller {suffix}")
    db_session.add(seller)
    db_session.flush()
    integration = MetaWhatsAppIntegration(seller_id=seller.id, phone_number_id=f"pn-{suffix}", waba_id=f"waba-{suffix}", is_enabled=True)
    customer = Customer(seller_id=seller.id, external_customer_id=f"cust-{suffix}", phone_masked=phone, phone_lookup_hash=phone_lookup_hash(phone))
    db_session.add_all([integration, customer])
    db_session.flush()
    order = Order(seller_id=seller.id, customer_id=customer.id, external_order_id=f"ord-{suffix}", external_customer_id=customer.external_customer_id,
                  order_date=datetime.now(timezone.utc), pincode="110001", order_value=Decimal("100.00"), payment_method="COD", product_category="Test")
    db_session.add(order)
    db_session.flush()
    intervention = Intervention(seller_id=seller.id, order_id=order.id, recommended_action="whatsapp_confirmation",
                                approved_action="whatsapp_confirmation", execution_status="executed_dry_run", customer_response="awaiting_response")
    db_session.add(intervention)
    db_session.commit()
    return seller, integration, customer, order, intervention


def test_yes_no_prepay_are_recorded_without_order_side_effects(client, db_session):
    for action, expected in (("YES", "confirmed"), ("NO", "declined_confirmation"), ("PREPAY", "prepaid_interest")):
        seller, integration, customer, order, intervention = _fixture(db_session, action.lower())
        before_payment = order.payment_method
        response = _post(client, _payload(integration.phone_number_id, integration.waba_id, {"id": f"msg-{action}", "from": customer.phone_masked, "type": "text", "text": {"body": action}}))
        assert response.status_code == 200, response.text
        db_session.refresh(intervention); db_session.refresh(order)
        assert intervention.customer_response == expected
        assert order.payment_method == before_payment
        assert order.outcome is None


def test_stop_without_active_order_suppresses_future_notification(client, db_session):
    seller, integration, customer, order, intervention = _fixture(db_session, "stop")
    db_session.delete(intervention); db_session.delete(order); db_session.commit()
    response = _post(client, _payload(integration.phone_number_id, integration.waba_id, {"id": "msg-stop", "from": customer.phone_masked, "type": "interactive", "interactive": {"button_reply": {"id": "stop", "title": "STOP"}}}))
    assert response.status_code == 200
    db_session.refresh(customer)
    assert customer.opted_out is True and customer.messaging_consent is False


def test_invalid_signature_and_unknown_customer_do_nothing(client, db_session):
    seller, integration, customer, order, intervention = _fixture(db_session, "unknown")
    payload = _payload(integration.phone_number_id, integration.waba_id, {"id": "msg-bad", "from": "9876543211", "type": "text", "text": {"body": "YES"}})
    raw = json.dumps(payload).encode()
    assert client.post("/api/webhooks/meta/whatsapp", content=raw, headers={"x-hub-signature-256": "sha256=bad"}).status_code == 401
    assert _post(client, payload).status_code == 200
    db_session.refresh(intervention)
    assert intervention.customer_response == "awaiting_response"


def test_duplicate_delivery_is_idempotent(client, db_session):
    seller, integration, customer, order, intervention = _fixture(db_session, "duplicate")
    payload = _payload(integration.phone_number_id, integration.waba_id, {"id": "msg-duplicate", "from": customer.phone_masked, "type": "text", "text": {"body": "YES"}})
    assert _post(client, payload).status_code == 200
    assert _post(client, payload).status_code == 200
    db_session.refresh(intervention)
    assert intervention.customer_response == "confirmed"


def test_delivery_status_reconciliation_regression(client, db_session):
    seller, integration, customer, order, intervention = _fixture(db_session, "status")
    from app.models.notification_log import NotificationLog
    db_session.add(NotificationLog(seller_id=seller.id, order_id=order.id, intervention_id=intervention.id, channel="whatsapp", provider="whatsapp_cloud_api", is_dry_run=False, recipient="x", message_body="x", delivery_status="sent", provider_message_id="wamid-status"))
    db_session.commit()
    payload = {"object": "whatsapp_business_account", "entry": [{"id": integration.waba_id, "changes": [{"value": {"metadata": {"phone_number_id": integration.phone_number_id}, "statuses": [{"id": "wamid-status", "status": "delivered"}]}}]}]}
    assert _post(client, payload).status_code == 200
    log = db_session.query(NotificationLog).filter_by(provider_message_id="wamid-status").one()
    assert log.delivery_status == "delivered"


def test_rejected_event_retries_after_integration_registration(client, db_session):
    seller = Seller(business_name="Retry Seller")
    db_session.add(seller); db_session.flush()
    customer = Customer(seller_id=seller.id, external_customer_id="retry-cust", phone_masked="9876543210", phone_lookup_hash=phone_lookup_hash("9876543210"))
    db_session.add(customer); db_session.commit()
    payload = _payload("pn-retry", "waba-retry", {"id": "msg-retry", "from": "9876543210", "type": "text", "text": {"body": "YES"}})
    assert _post(client, payload).status_code == 200
    event = db_session.query(MetaWebhookEvent).filter_by(event_key="message:pn-retry:msg-retry").one()
    assert event.processing_status == "rejected_unknown_integration"
    integration = MetaWhatsAppIntegration(seller_id=seller.id, phone_number_id="pn-retry", waba_id="waba-retry", is_enabled=True)
    db_session.add(integration); db_session.commit()
    assert _post(client, payload).status_code == 200
    db_session.refresh(event)
    assert event.processing_status == "processed"
    assert event.processing_outcome == "intervention_unmatched"


def test_cross_seller_reply_cannot_modify_competing_customer(client, db_session):
    seller_a, int_a, customer_a, order_a, intervention_a = _fixture(db_session, "seller-a", "9876543210")
    seller_b, int_b, customer_b, order_b, intervention_b = _fixture(db_session, "seller-b", "9876543210")
    payload = _payload(int_a.phone_number_id, int_a.waba_id, {"id": "msg-isolated", "from": "9876543210", "type": "text", "text": {"body": "YES"}})
    assert _post(client, payload).status_code == 200
    db_session.refresh(intervention_a); db_session.refresh(intervention_b)
    assert intervention_a.customer_response == "confirmed"
    assert intervention_b.customer_response == "awaiting_response"


def test_stop_suppresses_normal_dispatch_path(client, db_session):
    seller, integration, customer, order, intervention = _fixture(db_session, "stop-dispatch")
    payload = _payload(integration.phone_number_id, integration.waba_id, {"id": "msg-stop-dispatch", "from": customer.phone_masked, "type": "text", "text": {"body": "STOP"}})
    assert _post(client, payload).status_code == 200
    db_session.refresh(customer)
    log = dispatch_intervention_notification(db_session, seller, order, intervention, "whatsapp_confirmation")
    assert log.delivery_status == "blocked_no_consent"
    assert log.is_dry_run is True


def test_processing_exception_rolls_back_business_and_event(client, db_session, monkeypatch):
    seller, integration, customer, order, intervention = _fixture(db_session, "rollback")
    import app.api.integrations as integrations_api
    original = integrations_api.process_whatsapp_reply
    def fail_after_lookup(*args, **kwargs):
        result = original(*args, **kwargs)
        raise RuntimeError("injected processing failure")
    monkeypatch.setattr(integrations_api, "process_whatsapp_reply", fail_after_lookup)
    payload = _payload(integration.phone_number_id, integration.waba_id, {"id": "msg-rollback", "from": customer.phone_masked, "type": "text", "text": {"body": "YES"}})
    assert _post(client, payload).status_code == 500
    db_session.rollback()
    db_session.refresh(intervention)
    assert intervention.customer_response == "awaiting_response"
    assert db_session.query(MetaWebhookEvent).filter_by(event_key="message:pn-rollback:msg-rollback").count() == 0


def test_concurrent_duplicate_event_has_one_persisted_event(db_session):
    event_key = "message:concurrent-phone:concurrent-message"
    # Independent transaction race at the database boundary. The webhook's
    # unique event key is the final protection against duplicate processing.
    from sqlalchemy.exc import IntegrityError
    TestingSessionLocal = sessionmaker(bind=db_session.bind, autoflush=False, autocommit=False)
    def worker():
        session = TestingSessionLocal()
        try:
            session.add(MetaWebhookEvent(event_key=event_key, event_type="incoming_message", processing_status="processed"))
            session.commit(); return "inserted"
        except IntegrityError:
            session.rollback(); return "duplicate"
        finally:
            session.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert sorted(results) == ["duplicate", "inserted"]
    assert db_session.query(MetaWebhookEvent).filter_by(event_key=event_key).count() == 1
