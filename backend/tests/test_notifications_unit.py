"""Isolated notification provider tests; no database or external network is used."""
import json
import urllib.error
from types import SimpleNamespace

import pytest

from app.integrations.notifications import (
    SimulatedDryRunProvider, TwilioSMSProvider, TwilioVoiceCallProvider,
    TwilioWhatsAppProvider, WhatsAppCloudProvider, _default_http_post,
    _select_provider,
)


def test_dry_run_provider_has_no_transport():
    result = SimulatedDryRunProvider("sms").send("+919876543210", "hello")
    assert result.success is True
    assert result.is_dry_run is True
    assert result.delivery_status == "simulated_sent"


@pytest.mark.parametrize("provider_cls, kwargs, expected_url", [
    (WhatsAppCloudProvider, {"api_token": "secret", "phone_number_id": "123"}, "graph.facebook.com/v20.0/123/messages"),
    (TwilioWhatsAppProvider, {"account_sid": "AC1", "auth_token": "secret", "from_whatsapp": "whatsapp:+14155238886"}, "Accounts/AC1/Messages.json"),
])
def test_whatsapp_providers_build_live_requests(provider_cls, kwargs, expected_url):
    captured = {}

    def fake_post(url, body, headers, timeout):
        captured.update(url=url, body=body, headers=headers)
        response = {"messages": [{"id": "WA1"}]} if provider_cls is WhatsAppCloudProvider else {"sid": "SMWA1"}
        return 200, json.dumps(response)

    result = provider_cls(http_post=fake_post, **kwargs).send("9876543210", "Confirm", ["Yes", "No"])
    assert result.success and result.delivery_status == "sent"
    assert expected_url in captured["url"]
    assert "9876543210" in captured["body"].decode()
    assert "Authorization" in captured["headers"]


def test_meta_whatsapp_rejection_is_reported():
    result = WhatsAppCloudProvider("token", "phone", http_post=lambda *args: (401, "invalid")).send("9876543210", "Hi")
    assert result.success is False
    assert result.delivery_status == "failed"
    assert "401" in result.error_message


def test_sms_request_and_provider_id():
    captured = {}

    def fake_post(url, body, headers, timeout):
        captured.update(url=url, body=body.decode(), headers=headers)
        return 201, '{"sid":"SM123"}'

    result = TwilioSMSProvider("AC1", "auth", "+15005550006", http_post=fake_post).send("9876543210", "Confirm")
    assert result.success and result.provider_message_id == "SM123"
    assert "Messages.json" in captured["url"]
    assert "To=%2B919876543210" in captured["body"]


def test_voice_request_contains_inline_twiml_and_id():
    captured = {}

    def fake_post(url, body, headers, timeout):
        captured.update(url=url, body=body.decode(), headers=headers)
        return 201, '{"sid":"CA123"}'

    result = TwilioVoiceCallProvider("AC1", "auth", "+15005550006", http_post=fake_post).send(
        "9876543210", "Order ORD-1 for Rs.99 to pincode 403001"
    )
    assert result.success and result.provider_message_id == "CA123"
    assert "Calls.json" in captured["url"]
    assert "To=%2B919876543210" in captured["body"]
    assert "%3CResponse%3E%3CSay+voice%3D%22alice%22%3E" in captured["body"]


def test_voice_missing_configuration_does_not_call_transport():
    called = False

    def fake_post(*args):
        nonlocal called
        called = True

    result = TwilioVoiceCallProvider("", "", "", http_post=fake_post).send("9876543210", "hello")
    assert result.success is False
    assert called is False
    assert "Missing" in result.error_message


def test_default_transport_converts_network_error_to_failure(monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda *args, **kwargs: (_ for _ in ()).throw(urllib.error.URLError("offline")))
    status, message = _default_http_post("https://example.invalid", b"x", {}, 0.01)
    assert status == 0
    assert "Network error" in message


def test_provider_selection_defaults_to_dry_run(monkeypatch):
    monkeypatch.setattr("app.integrations.notifications.get_settings", lambda: SimpleNamespace(
        WHATSAPP_PROVIDER="meta_cloud", WHATSAPP_API_TOKEN="token", WHATSAPP_PHONE_NUMBER_ID="id",
        SMS_PROVIDER="twilio", SMS_ACCOUNT_SID="AC", SMS_AUTH_TOKEN="auth", SMS_FROM_NUMBER="+1",
        VOICE_PROVIDER="twilio_voice", VOICE_FROM_NUMBER="+1", TWILIO_WHATSAPP_FROM="whatsapp:+1",
    ))
    assert isinstance(_select_provider("sms", {"sms_enabled": False, "sms_mode": "live"}), SimulatedDryRunProvider)
    assert _select_provider("call", {"call_enabled": True, "call_mode": "live"}).__class__.__name__ == "TwilioVoiceCallProvider"
