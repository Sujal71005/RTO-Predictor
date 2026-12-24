from types import SimpleNamespace

from app.models.notification_log import NotificationLog

from test_end_to_end import _register_and_header


def _fake_provider(monkeypatch, result):
    class Provider:
        def send(self, **kwargs):
            return result
    monkeypatch.setattr("app.api.integrations._select_provider", lambda **kwargs: Provider())


def test_live_meta_acceptance_persists_wamid_and_seller_scope(client, db_session, monkeypatch):
    headers, user = _register_and_header(client, "persist_live@example.com", "Persist Live")
    _fake_provider(monkeypatch, SimpleNamespace(success=True, provider="whatsapp_cloud_api", is_dry_run=False,
        delivery_status="sent", retry_count=0, error_message=None, provider_message_id="wamid.test"))
    response = client.post("/api/integrations/test-notification", headers=headers,
        json={"channel": "whatsapp", "recipient": "+919876543210", "send_live": True})
    assert response.status_code == 200
    log = db_session.query(NotificationLog).order_by(NotificationLog.id.desc()).first()
    assert log.seller_id == user["seller_id"]
    assert log.provider_message_id == "wamid.test"
    assert log.delivery_status == "sent"
    assert log.order_id is None


def test_live_meta_error_and_missing_wamid_are_persisted(client, db_session, monkeypatch):
    headers, _ = _register_and_header(client, "persist_error@example.com", "Persist Error")
    _fake_provider(monkeypatch, SimpleNamespace(success=False, provider="whatsapp_cloud_api", is_dry_run=False,
        delivery_status="failed", retry_count=0, error_message="HTTP 401", provider_message_id=None))
    response = client.post("/api/integrations/test-notification", headers=headers,
        json={"channel": "whatsapp", "recipient": "+919876543210", "send_live": True})
    assert response.status_code == 200
    log = db_session.query(NotificationLog).order_by(NotificationLog.id.desc()).first()
    assert log.delivery_status == "failed"
    assert log.provider_message_id is None
    assert log.error_message == "HTTP 401"


def test_dry_run_test_does_not_create_live_log(client, db_session):
    headers, user = _register_and_header(client, "persist_dry@example.com", "Persist Dry")
    before = db_session.query(NotificationLog).filter(NotificationLog.seller_id == user["seller_id"]).count()
    response = client.post("/api/integrations/test-notification", headers=headers,
        json={"channel": "whatsapp", "recipient": "+919876543210", "send_live": False})
    assert response.status_code == 200
    assert response.json()["is_dry_run"] is True
    assert db_session.query(NotificationLog).filter(NotificationLog.seller_id == user["seller_id"]).count() == before


def test_live_test_logs_are_isolated_between_sellers(client, db_session, monkeypatch):
    headers_a, user_a = _register_and_header(client, "persist_a@example.com", "Persist A")
    headers_b, user_b = _register_and_header(client, "persist_b@example.com", "Persist B")
    _fake_provider(monkeypatch, SimpleNamespace(success=True, provider="whatsapp_cloud_api", is_dry_run=False,
        delivery_status="sent", retry_count=0, error_message=None, provider_message_id="wamid.a"))
    assert client.post("/api/integrations/test-notification", headers=headers_a,
        json={"channel": "whatsapp", "recipient": "+919876543210", "send_live": True}).status_code == 200
    assert db_session.query(NotificationLog).filter(NotificationLog.seller_id == user_a["seller_id"]).count() == 1
    assert db_session.query(NotificationLog).filter(NotificationLog.seller_id == user_b["seller_id"]).count() == 0


def test_notification_endpoint_serializes_standalone_and_order_logs(client, db_session, monkeypatch):
    headers, user = _register_and_header(client, "persist_list@example.com", "Persist List")
    _fake_provider(monkeypatch, SimpleNamespace(success=True, provider="whatsapp_cloud_api", is_dry_run=False,
        delivery_status="sent", retry_count=0, error_message=None, provider_message_id="wamid.list"))
    created = client.post("/api/integrations/test-notification", headers=headers,
        json={"channel": "whatsapp", "recipient": "+919876543210", "send_live": True})
    assert created.status_code == 200
    response = client.get("/api/interventions/notifications", headers=headers,
        params={"provider_message_id": "wamid.list", "limit": 1})
    assert response.status_code == 200, response.text
    assert response.json()[0]["order_id"] is None
