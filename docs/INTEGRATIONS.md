# External Integrations Setup Guide

CSV ingestion and the core ML risk-prediction workflow work completely offline with zero external credentials. The adapters below are implemented and ready to activate once you supply valid provider credentials.

## 1. WhatsApp Business Cloud API
- **Default mode**: `dry_run` (`SimulatedDryRunProvider`). No real messages are sent.
- **Required env vars**:
  - `WHATSAPP_PROVIDER=whatsapp_cloud`
  - `WHATSAPP_API_TOKEN=<meta_permanent_token>`
  - `WHATSAPP_PHONE_NUMBER_ID=<meta_phone_number_id>`
- **Seller setting**: Enable `whatsapp_enabled=true` and `whatsapp_mode="live"` in Settings.
- **Compliance**: Customer `messaging_consent` and `opted_out` flags are checked before every dispatch.

## 2. SMS Provider (Twilio / DLT-compliant)
- **Default mode**: `dry_run` (`SimulatedDryRunProvider`).
- **Required env vars**:
  - `SMS_PROVIDER=twilio`
  - `SMS_ACCOUNT_SID=<twilio_sid>`
  - `SMS_AUTH_TOKEN=<twilio_auth_token>`
  - `SMS_FROM_NUMBER=<verified_sender>`
- Note: Sending commercial/transactional SMS in India requires TRAI DLT entity and template registration.

## 3. Shopify Orders Webhook
- **Endpoint**: `POST /api/integrations/shopify/webhooks/orders-create`
- **Verification**: Validates `X-Shopify-Hmac-Sha256` against `SHOPIFY_WEBHOOK_SECRET` using constant-time HMAC comparison.
- **Behavior**: Maps Shopify order payload (`gateway`/`financial_status`, `shipping_address.zip`, `total_price`, `line_items`) into the internal order schema, stores the order, scores it with the active ML model, and queues an intervention if flagged.

## 4. WooCommerce Orders Webhook
- **Endpoint**: `POST /api/integrations/woocommerce/webhooks/orders-create`
- **Verification**: Validates `X-WC-Webhook-Signature` against `WOOCOMMERCE_WEBHOOK_SECRET` using constant-time HMAC comparison.
- **Behavior**: Maps WooCommerce order JSON (`payment_method`, `shipping.postcode`, `total`, `line_items`) into the internal order schema and runs near-real-time scoring.
