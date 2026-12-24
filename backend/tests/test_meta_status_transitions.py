from app.api.integrations import _next_meta_delivery_status


def test_delivery_status_transitions_are_explicit_and_monotonic():
    assert _next_meta_delivery_status("sent", "delivered") == "delivered"
    assert _next_meta_delivery_status("delivered", "read") == "read"
    assert _next_meta_delivery_status("sent", "failed") == "failed"
    assert _next_meta_delivery_status("delivered", "failed") is None
    assert _next_meta_delivery_status("read", "delivered") is None
    assert _next_meta_delivery_status("failed", "delivered") is None
    assert _next_meta_delivery_status("sent", "sent") is None
    assert _next_meta_delivery_status("sent", "unknown") is None
