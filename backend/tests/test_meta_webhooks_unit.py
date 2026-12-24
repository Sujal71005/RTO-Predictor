import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.core.database import get_db


class _Query:
    def filter(self, *args): return self
    def in_(self, *args): return self
    def first(self): return None
    def all(self): return []


class _DB:
    def query(self, *args): return _Query()
    def add(self, item): pass
    def commit(self): pass
    def flush(self): pass
    def rollback(self): pass


def _db_override():
    yield _DB()


def _settings(monkeypatch, verify="verify-test", secret="app-secret"):
    current = get_settings()
    monkeypatch.setattr("app.api.integrations.get_settings", lambda: current.model_copy(update={
        "WHATSAPP_WEBHOOK_VERIFY_TOKEN": verify,
        "META_APP_SECRET": secret,
    }))
    app.dependency_overrides[get_db] = _db_override


def _signed(payload, secret="app-secret"):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return body, signature


def test_meta_verification_success(monkeypatch):
    _settings(monkeypatch)
    response = TestClient(app).get("/api/webhooks/meta/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "verify-test", "hub.challenge": "challenge-123",
    })
    assert response.status_code == 200
    assert response.text == "challenge-123"
    app.dependency_overrides.clear()


def test_meta_verification_rejects_bad_or_missing_params(monkeypatch):
    _settings(monkeypatch)
    client = TestClient(app)
    assert client.get("/api/webhooks/meta/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "bad", "hub.challenge": "x"}).status_code == 403
    assert client.get("/api/webhooks/meta/whatsapp").status_code == 403
    app.dependency_overrides.clear()


def test_meta_webhook_accepts_incoming_message(monkeypatch):
    _settings(monkeypatch)
    body, signature = _signed({"object": "whatsapp_business_account", "entry": [{"changes": [{"value": {"messages": [{"id": "wamid-1", "type": "text"}]}}]}]})
    response = TestClient(app).post("/api/webhooks/meta/whatsapp", content=body, headers={"X-Hub-Signature-256": signature})
    assert response.status_code == 200
    assert response.json()["event_types"] == ["incoming_message"]
    app.dependency_overrides.clear()


def test_meta_webhook_accepts_delivery_status(monkeypatch):
    _settings(monkeypatch)
    body, signature = _signed({"object": "whatsapp_business_account", "entry": [{"changes": [{"value": {"statuses": [{"id": "wamid-1", "status": "delivered"}]}}]}]})
    response = TestClient(app).post("/api/webhooks/meta/whatsapp", content=body, headers={"X-Hub-Signature-256": signature})
    assert response.status_code == 200
    assert response.json()["event_types"] == ["delivery_status:delivered"]
    app.dependency_overrides.clear()


def test_meta_webhook_rejects_signature_missing_signature_and_malformed_json(monkeypatch):
    _settings(monkeypatch)
    client = TestClient(app)
    payload = {"object": "whatsapp_business_account", "entry": []}
    body, signature = _signed(payload)
    assert client.post("/api/webhooks/meta/whatsapp", content=body, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code == 401
    assert client.post("/api/webhooks/meta/whatsapp", content=body).status_code == 401
    bad_body = b"{not-json"
    bad_sig = "sha256=" + hmac.new(b"app-secret", bad_body, hashlib.sha256).hexdigest()
    assert client.post("/api/webhooks/meta/whatsapp", content=bad_body, headers={"X-Hub-Signature-256": bad_sig}).status_code == 400
    app.dependency_overrides.clear()


def test_meta_webhook_rejects_unknown_payload(monkeypatch):
    _settings(monkeypatch)
    body, signature = _signed({"object": "not_whatsapp", "entry": []})
    response = TestClient(app).post("/api/webhooks/meta/whatsapp", content=body, headers={"X-Hub-Signature-256": signature})
    assert response.status_code == 400
    app.dependency_overrides.clear()
