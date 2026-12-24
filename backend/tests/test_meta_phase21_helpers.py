from app.api.integrations import _event_keys, _next_meta_delivery_status


def test_new_event_keys_include_phone_number_identity():
    message, legacy_message = _event_keys("phone-a", "message", "msg-1")
    status, legacy_status = _event_keys("phone-b", "status", "msg-1", "delivered")
    assert message == "message:phone-a:msg-1"
    assert status == "status:phone-b:msg-1:delivered"
    assert message != _event_keys("phone-b", "message", "msg-1")[0]
    assert legacy_message == "message:msg-1"
    assert legacy_status == "status:msg-1:delivered"


def test_rejected_delivery_states_are_not_forwarded_to_processed():
    assert _next_meta_delivery_status("delivered", "failed") is None
    assert _next_meta_delivery_status("read", "failed") is None
    assert _next_meta_delivery_status("failed", "read") is None
