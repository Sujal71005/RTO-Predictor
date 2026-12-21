import base64
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from app.integrations.shopify import map_shopify_order_payload, verify_shopify_webhook
from app.integrations.woocommerce import map_woocommerce_order_payload, verify_woocommerce_webhook
from app.ml.feature_engineering import OrderRecord, build_point_in_time_training_dataframe
from app.services.demo_service import generate_synthetic_demo_csv_bytes


def _register_and_header(client, email: str, business: str):
    resp = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test Owner",
            "business_name": business,
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, resp.json()["user"]


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_auth_and_seller_isolation(client):
    headers_a, user_a = _register_and_header(client, "seller_a@example.com", "Seller A D2C")
    headers_b, user_b = _register_and_header(client, "seller_b@example.com", "Seller B D2C")
    assert user_a["seller_id"] != user_b["seller_id"]

    # Login verification
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "seller_a@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200

    # Seller A creates an order
    create_resp = client.post(
        "/api/orders",
        headers=headers_a,
        json={
            "external_order_id": "ISO-ORD-1",
            "external_customer_id": "ISO-CUST-1",
            "pincode": "400001",
            "order_value": 1299.50,
            "payment_method": "COD",
            "product_category": "Fashion Apparel",
            "score_immediately": False,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    order_id = create_resp.json()["id"]

    # Seller B MUST NOT be able to view Seller A's order
    forbidden_resp = client.get(f"/api/orders/{order_id}", headers=headers_b)
    assert forbidden_resp.status_code == 404

    # Seller B's order list must be empty
    list_b = client.get("/api/orders", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0


def test_csv_upload_validation_and_duplicate_detection(client):
    headers, _ = _register_and_header(client, "csv_seller@example.com", "CSV Store")

    csv_content = (
        "order_id,order_date,pincode,order_value,payment_method,customer_id,product_category,order_status\n"
        "CSV-1,2026-01-01T10:00:00Z,560001,1200,COD,C1,Footwear,delivered\n"
        "CSV-1,2026-01-01T10:00:00Z,560001,1200,COD,C1,Footwear,delivered\n"  # duplicate
        "CSV-2,2026-01-02T10:00:00Z,999,1200,COD,C2,Footwear,rto\n"  # invalid pincode
        "CSV-3,2026-01-03T10:00:00Z,110001,-50,PREPAID,C3,Apparel,delivered\n"  # invalid order value
        "CSV-4,2026-01-04T10:00:00Z,110001,850,UPI,C4,Apparel,cancelled\n"  # normalized PREPAID + cancelled_pre_shipment
    ).encode("utf-8")

    resp = client.post(
        "/api/imports/csv",
        headers=headers,
        files={"file": ("orders.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["total_rows"] == 5
    assert data["successful_rows"] == 2
    assert data["duplicate_rows"] == 1
    assert data["failed_rows"] == 2
    assert len(data["errors"]) == 2

    # Import history check
    hist = client.get("/api/imports", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) == 1


def test_point_in_time_feature_engineering_no_leakage():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    records = [
        OrderRecord(1, "C1", t0, "400001", 1000.0, "COD", "Apparel", "rto"),
        OrderRecord(2, "C1", t0 + timedelta(days=1), "400001", 1000.0, "COD", "Apparel", "delivered"),
        OrderRecord(3, "C1", t0 + timedelta(days=2), "400001", 1000.0, "COD", "Apparel", "pending"),
    ]
    df, _ = build_point_in_time_training_dataframe(records, min_pincode_samples=5)
    # Pending order must be excluded from training rows
    assert len(df) == 2
    # Row 1 must NOT see its own outcome or future row 2
    assert df.iloc[0]["cust_prev_orders"] == 0
    assert df.iloc[0]["cust_prev_rto"] == 0
    assert df.iloc[0]["pincode_order_count"] == 0
    # Row 2 sees only Row 1 (1 prior order, 1 prior RTO)
    assert df.iloc[1]["cust_prev_orders"] == 1
    assert df.iloc[1]["cust_prev_rto"] == 1
    assert df.iloc[1]["pincode_order_count"] == 1


def test_full_ml_prediction_intervention_and_analytics_workflow(client):
    headers, _ = _register_and_header(client, "full_flow@example.com", "Full Flow D2C")

    # 1. Seed synthetic demo dataset + train DEMO model + score pending orders
    seed_resp = client.post("/api/demo/seed", headers=headers)
    assert seed_resp.status_code == 200, seed_resp.text
    seed_data = seed_resp.json()
    assert seed_data["is_synthetic_demo"] is True
    assert seed_data["rows_imported"] == 320
    assert seed_data["pending_orders_scored"] >= 10

    # 2. Verify model registry & monitoring
    models_resp = client.get("/api/ml/models", headers=headers)
    assert models_resp.status_code == 200
    models = models_resp.json()
    assert len(models) == 1
    assert models[0]["is_active"] is True
    assert models[0]["is_synthetic_demo"] is True
    assert set(models[0]["candidate_comparison"].keys()) == {
        "logistic_regression",
        "random_forest",
        "hist_gradient_boosting",
    }

    # 3. Create a brand new high-risk COD order and verify near-real-time scoring + explanation
    new_order_resp = client.post(
        "/api/orders",
        headers=headers,
        json={
            "external_order_id": "LIVE-NEW-999",
            "external_customer_id": "DEMO-CUST-0001",
            "pincode": "800001",
            "order_value": 3899.00,
            "payment_method": "COD",
            "product_category": "Electronics Accessories",
            "score_immediately": True,
        },
    )
    assert new_order_resp.status_code == 201, new_order_resp.text
    order_data = new_order_resp.json()
    assert order_data["latest_prediction"] is not None
    pred = order_data["latest_prediction"]
    assert 0.0 <= pred["rto_probability"] <= 1.0
    assert pred["risk_category"] in {"LOW", "MEDIUM", "HIGH"}
    assert "correlations" in pred["explanation_summary"].lower()
    assert len(pred["feature_contributions"]) > 0

    # 4. Approve and execute an intervention in dry-run mode + record customer response + final outcome
    inter_list = client.get("/api/interventions", headers=headers)
    assert inter_list.status_code == 200
    interventions = inter_list.json()
    assert len(interventions) > 0
    inter_id = interventions[0]["id"]
    inter_order_id = interventions[0]["order_id"]

    approve_resp = client.post(
        f"/api/interventions/{inter_id}/approve",
        headers=headers,
        json={"approved_action": "whatsapp_confirmation", "notes": "Approved for dry-run check", "execute_now": True},
    )
    assert approve_resp.status_code == 200, approve_resp.text
    assert approve_resp.json()["execution_status"] == "executed_dry_run"
    assert approve_resp.json()["provider_mode"] == "dry_run"

    resp_update = client.patch(
        f"/api/interventions/{inter_id}/response",
        headers=headers,
        json={"customer_response": "cancelled_by_customer"},
    )
    assert resp_update.status_code == 200
    assert resp_update.json()["customer_response"] == "cancelled_by_customer"

    # Update final order outcome
    out_resp = client.put(
        f"/api/orders/{inter_order_id}/outcome",
        headers=headers,
        json={"outcome_status": "cancelled_pre_shipment", "outcome_reason": "Customer cancelled after WhatsApp check"},
    )
    assert out_resp.status_code == 200
    assert out_resp.json()["outcome_status"] == "cancelled_pre_shipment"

    # Verify notification log recorded dry-run message
    notifs = client.get("/api/interventions/notifications", headers=headers)
    assert notifs.status_code == 200
    assert len(notifs.json()) >= 1
    assert notifs.json()[0]["is_dry_run"] is True

    # 5. Analytics verification (overview, trends, pincodes, products, detailed)
    overview = client.get("/api/analytics/overview", headers=headers).json()
    assert overview["eligible_orders"] == overview["delivered_orders"] + overview["rto_orders"]
    expected_rate = round((overview["rto_orders"] / overview["eligible_orders"]) * 100.0, 2)
    assert overview["overall_rto_rate"] == expected_rate
    assert overview["financials"]["avoided_rto_candidates"] >= 1
    assert "observational" in overview["financials"]["methodology_note"].lower()

    pincodes = client.get("/api/analytics/pincodes", headers=headers).json()
    assert pincodes["total_pincodes"] > 0
    assert pincodes["map_coverage_percentage"] == 100.0  # all 17 demo Indian pincodes covered by GeoNames
    assert pincodes["geocoder_indexed_pincodes"] > 15000

    products = client.get("/api/analytics/products", headers=headers).json()
    assert len(products["categories"]) >= 5

    detailed = client.get("/api/analytics/detailed", headers=headers).json()
    assert len(detailed["payment_comparison"]) == 2
    assert detailed["before_after"]["before"] is not None

    monitoring = client.get("/api/ml/monitoring", headers=headers).json()
    assert monitoring["active_model_version"] == seed_data["model_version"]
    assert monitoring["total_predictions"] >= 10


def test_webhook_hmac_verification_and_mappers():
    secret = "test_webhook_secret_123"
    body = b'{"id": 12345, "total_price": "1499.00", "gateway": "Cash on Delivery (COD)"}'
    sig = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()

    assert verify_shopify_webhook(body, sig, secret) is True
    assert verify_shopify_webhook(body, "invalid-sig", secret) is False
    assert verify_woocommerce_webhook(body, sig, secret) is True
    assert verify_woocommerce_webhook(body, "wrong", secret) is False

    mapped_shop = map_shopify_order_payload(
        {
            "id": 9001,
            "total_price": "1999.00",
            "gateway": "Cash on Delivery",
            "shipping_address": {"zip": "560001"},
            "customer": {"id": 55},
            "line_items": [{"product_type": "Footwear"}],
        }
    )
    assert mapped_shop["payment_method"] == "COD"
    assert mapped_shop["pincode"] == "560001"

    mapped_wc = map_woocommerce_order_payload(
        {
            "id": 7001,
            "total": "899.00",
            "payment_method": "razorpay",
            "shipping": {"postcode": "400001"},
            "customer_id": 88,
            "line_items": [{"name": "Running Shoes"}],
        }
    )
    assert mapped_wc["payment_method"] == "PREPAID"
    assert mapped_wc["pincode"] == "400001"


def test_csv_preview_and_custom_column_mapping(client):
    import json

    headers, _ = _register_and_header(client, "mapper_seller@example.com", "Shopify Export Store")

    # Non-standard Shopify/Shiprocket-style headers
    custom_csv = (
        "Name,Created at,Shipping Zip,Total Price,Payment Mode,Buyer Email,Product Type,Delivery Status\n"
        "SHP-1001,2026-02-01T10:00:00Z,400001,1499.00,Cash on Delivery (COD),buyer1@example.com,Footwear,RTO Delivered\n"
        "SHP-1002,2026-02-02T11:00:00Z,560001,899.00,Razorpay,buyer2@example.com,Apparel,Delivered\n"
    ).encode("utf-8")

    preview_resp = client.post(
        "/api/imports/preview",
        headers=headers,
        files={"file": ("shopify_export.csv", custom_csv, "text/csv")},
    )
    assert preview_resp.status_code == 200, preview_resp.text
    preview = preview_resp.json()
    assert preview["missing_required_after_auto_map"] == []
    assert preview["suggested_mapping"]["order_id"] == "Name"
    assert preview["suggested_mapping"]["pincode"] == "Shipping Zip"
    assert len(preview["sample_rows"]) == 2

    # Upload using the suggested column mapping
    upload_resp = client.post(
        "/api/imports/csv?is_synthetic=true",
        headers=headers,
        files={"file": ("shopify_export.csv", custom_csv, "text/csv")},
        data={"column_mapping": json.dumps(preview["suggested_mapping"])},
    )
    assert upload_resp.status_code == 201, upload_resp.text
    imp = upload_resp.json()
    assert imp["successful_rows"] == 2
    assert imp["failed_rows"] == 0


def test_calibration_and_apply_recommended_thresholds(client):
    headers, _ = _register_and_header(client, "cal_seller@example.com", "Calibrated Store")

    seed_resp = client.post("/api/demo/seed", headers=headers)
    assert seed_resp.status_code == 200, seed_resp.text

    models = client.get("/api/ml/models", headers=headers).json()
    m = models[0]
    cal = m["calibration_report"]
    assert cal["method"] == "platt_sigmoid"
    assert cal["uncalibrated_brier_score"] is not None
    assert cal["calibrated_brier_score"] is not None
    assert "recommended_thresholds" in cal

    rec = cal["recommended_thresholds"]
    assert 0.0 < rec["low_risk_threshold"] < rec["high_risk_threshold"] < 1.0

    apply_resp = client.post(f"/api/ml/models/{m['id']}/apply-thresholds", headers=headers)
    assert apply_resp.status_code == 200, apply_resp.text
    applied = apply_resp.json()
    assert applied["low_risk_threshold"] == rec["low_risk_threshold"]
    assert applied["high_risk_threshold"] == rec["high_risk_threshold"]
    # Because demo data is synthetic, thresholds must remain marked provisional
    assert applied["thresholds_are_provisional"] is True


def test_pan_india_geonames_pincode_geocoding_and_honest_unmapped(client):
    from app.analytics.pincode_geocoder import get_geocoder_metadata, lookup_pincode

    meta = get_geocoder_metadata()
    assert meta["indexed_pincodes"] > 15000
    assert meta["license"] == "CC BY 4.0"

    # Metro + Tier-2/3 Indian pincodes must resolve with valid India coordinates
    for pin in ("110001", "403001", "492001", "781001", "682001"):
        geo = lookup_pincode(pin)
        assert geo is not None, f"Expected {pin} to resolve"
        assert 6.0 <= geo["lat"] <= 38.0
        assert 68.0 <= geo["lng"] <= 98.0
        assert geo["state"]
        assert geo["geocoding_source"] == "geonames_in_cc_by_4"

    # Unknown pincode must never be fabricated
    assert lookup_pincode("999999") is None

    headers, _ = _register_and_header(client, "geo_seller@example.com", "Pan India Store")
    csv_rows = (
        "order_id,order_date,customer_id,pincode,payment_method,order_value,product_category,order_status\n"
        "GEO-1,2026-01-01T10:00:00Z,C-1,492001,COD,1200,Fashion Apparel,rto\n"
        "GEO-2,2026-01-02T10:00:00Z,C-2,781001,COD,1500,Footwear,delivered\n"
        "GEO-3,2026-01-03T10:00:00Z,C-3,999999,COD,900,Fashion Apparel,rto\n"
    ).encode("utf-8")

    upload_resp = client.post(
        "/api/imports/csv",
        headers=headers,
        files={"file": ("geo_orders.csv", csv_rows, "text/csv")},
    )
    assert upload_resp.status_code == 201, upload_resp.text

    resp = client.get("/api/analytics/pincodes?min_samples=1", headers=headers)
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    assert payload["geocoder_indexed_pincodes"] > 15000
    assert payload["total_pincodes"] == 3
    assert payload["geocoded_pincodes"] == 2
    assert payload["unmapped_pincodes"] == 1
    assert len(payload["state_summary"]) == 2

    by_pin = {row["pincode"]: row for row in payload["pincodes"]}
    assert by_pin["492001"]["geocoded"] is True
    assert by_pin["781001"]["geocoded"] is True
    assert by_pin["999999"]["geocoded"] is False
    assert by_pin["999999"]["lat"] is None
    assert by_pin["999999"]["lng"] is None

    # State filter narrows returned pincodes while keeping available_states populated
    assam_resp = client.get("/api/analytics/pincodes?min_samples=1&state=Assam", headers=headers)
    assert assam_resp.status_code == 200, assam_resp.text
    assam_data = assam_resp.json()
    assert assam_data["total_pincodes"] == 1
    assert assam_data["pincodes"][0]["pincode"] == "781001"
    assert "Assam" in assam_data["available_states"]


def test_live_notification_providers_http_dispatch_and_webhook_simulator(client):
    from app.integrations.notifications import TwilioSMSProvider, WhatsAppCloudProvider, normalize_indian_e164

    assert normalize_indian_e164("9876543210") == "+919876543210"
    assert normalize_indian_e164("919876543210") == "+919876543210"
    assert normalize_indian_e164("+919876543210") == "+919876543210"

    captured = {}

    def fake_wa_post(url, body, headers, timeout):
        captured["wa_url"] = url
        captured["wa_headers"] = headers
        captured["wa_body"] = body.decode("utf-8")
        return 200, '{"messages": [{"id": "wamid.TEST123"}]}'

    wa = WhatsAppCloudProvider(api_token="tok_test", phone_number_id="123456", http_post=fake_wa_post)
    wa_res = wa.send("9876543210", "Confirm order ORD-1")
    assert wa_res.success is True
    assert wa_res.delivery_status == "sent"
    assert wa_res.provider_message_id == "wamid.TEST123"
    assert "graph.facebook.com/v20.0/123456/messages" in captured["wa_url"]
    assert captured["wa_headers"]["Authorization"] == "Bearer tok_test"
    assert '"to": "919876543210"' in captured["wa_body"]

    def fake_sms_post(url, body, headers, timeout):
        captured["sms_url"] = url
        captured["sms_headers"] = headers
        captured["sms_body"] = body.decode("utf-8")
        return 201, '{"sid": "SM_TEST_999"}'

    sms = TwilioSMSProvider(
        account_sid="AC123",
        auth_token="sec456",
        from_number="+15005550006",
        http_post=fake_sms_post,
    )
    sms_res = sms.send("9876543210", "Confirm order ORD-1")
    assert sms_res.success is True
    assert sms_res.delivery_status == "sent"
    assert sms_res.provider_message_id == "SM_TEST_999"
    assert "api.twilio.com/2010-04-01/Accounts/AC123/Messages.json" in captured["sms_url"]
    assert captured["sms_headers"]["Authorization"].startswith("Basic ")
    assert "To=%2B919876543210" in captured["sms_body"]

    # Error handling when provider returns HTTP 401
    bad_wa = WhatsAppCloudProvider(
        api_token="bad",
        phone_number_id="123456",
        http_post=lambda u, b, h, t: (401, '{"error": "Invalid OAuth token"}'),
    )
    bad_res = bad_wa.send("9876543210", "Hello")
    assert bad_res.success is False
    assert bad_res.delivery_status == "failed"
    assert "401" in (bad_res.error_message or "")

    # End-to-end API tests: test-notification (dry-run) + simulate-webhook (Shopify & WooCommerce)
    headers, _ = _register_and_header(client, "int_seller@example.com", "Integrations Store")
    seed_resp = client.post("/api/demo/seed", headers=headers)
    assert seed_resp.status_code == 200, seed_resp.text

    notif_resp = client.post(
        "/api/integrations/test-notification",
        headers=headers,
        json={"channel": "whatsapp", "recipient": "9876543210", "send_live": False},
    )
    assert notif_resp.status_code == 200, notif_resp.text
    assert notif_resp.json()["is_dry_run"] is True
    assert notif_resp.json()["delivery_status"] == "simulated_sent"

    for platform in ("shopify", "woocommerce"):
        sim_resp = client.post(
            "/api/integrations/simulate-webhook",
            headers=headers,
            json={
                "platform": platform,
                "pincode": "403001",
                "order_value": 1999.0,
                "payment_method": "COD",
                "product_category": "Footwear",
            },
        )
        assert sim_resp.status_code == 200, sim_resp.text
        sim_data = sim_resp.json()
        assert sim_data["hmac_verified"] is True
        assert sim_data["risk_category"] in {"LOW", "MEDIUM", "HIGH"}
        assert sim_data["rto_probability"] is not None


def test_holdout_ab_experiment_evaluation(client):
    from app.analytics.analytics_service import assign_holdout_bucket

    # Deterministic repeatability check
    b1 = assign_holdout_bucket(seller_id=1, order_id=101, control_pct=15)
    b2 = assign_holdout_bucket(seller_id=1, order_id=101, control_pct=15)
    assert b1 == b2
    assert b1 in {"control", "treatment"}

    headers, _ = _register_and_header(client, "ab_seller@example.com", "AB Eval Store")
    seed_resp = client.post("/api/demo/seed", headers=headers)
    assert seed_resp.status_code == 200, seed_resp.text

    resp = client.get("/api/analytics/holdout-experiment?control_pct=15&min_per_arm=30", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["assignment_method"] == "deterministic_sha256_hash"
    assert data["control_pct"] == 15
    assert data["treatment"]["eligible_orders"] + data["control"]["eligible_orders"] > 0
    assert data["verdict"]
    assert "disclaimer" in data
