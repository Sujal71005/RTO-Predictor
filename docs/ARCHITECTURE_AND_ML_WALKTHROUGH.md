# AI-Based RTO Risk Predictor — Architecture & ML Walkthrough

A concise engineering and ML reference for internship evaluation, project demos, and viva defense.

## 1. Problem Statement & Core Guardrails

Indian D2C/e-commerce sellers lose forward shipping, reverse shipping, packaging, and handling costs whenever a Cash-on-Delivery (COD) order becomes a **Return to Origin (RTO)**. This platform predicts RTO risk **before dispatch** and recommends proportional, human-friendly preventive interventions (WhatsApp/SMS confirmation, prepaid nudge, manual call review).

**Non-negotiable design principles:**
- **Zero fake benchmarks:** No verified public Indian RTO dataset exists. All bundled demo data (320 synthetic orders) is explicitly tagged `DEMO`, and synthetic accuracy is never presented as real-world merchant accuracy.
- **Never auto-reject orders:** Risk scores trigger verification nudges—never silent cancellations based on score or pincode alone.
- **Strict seller isolation:** Every table, query, CSV import, model artifact, and analytics endpoint is scoped by `seller_id`.
- **Safe notification defaults:** WhatsApp Cloud API and Twilio SMS default to `dry_run` simulated mode unless explicit credentials and live flags are set in `.env`.

## 2. System Architecture (Modular Monolith)

```mermaid
flowchart LR
    UI["React 18 + TypeScript + Vite\n(Tailwind, Recharts, Leaflet)"]
    API["FastAPI Modular Monolith\n(11 routers, JWT + bcrypt)"]
    DB["PostgreSQL 15+\n(SQLAlchemy 2.0 + Alembic)"]
    ML["Scikit-learn Pipeline\n(Point-in-Time Features,\nPlatt Calibration, Joblib)"]
    GEO["Offline GeoNames Index\n(19,238 Indian Pincodes,\nCC BY 4.0)"]
    INT["Adapters\n(Shopify/WooCommerce HMAC,\nWhatsApp Cloud & Twilio SMS)"]

    UI <-->|Axios REST / JSON| API
    API <--> DB
    API <--> ML
    API --> GEO
    API <--> INT
```

- **Frontend (`frontend/src/`):** 10 pages covering Dashboard, Orders, CSV Imports (2-step flexible column mapper), Predictions, Interventions, Analytics (including Holdout A/B Evaluation), Pan-India Pincode Heatmap, Products, and Settings/ML Calibration/Integrations.
- **Backend (`backend/app/`):** Clean separation between API routers (`api/`), business services (`services/`), ML lifecycle (`ml/`), analytics/geocoding (`analytics/`), and external adapters (`integrations/`).

## 3. Point-in-Time, Zero-Leakage ML Pipeline

Every feature for a target order at time $t$ uses **strictly** prior orders (`order_date < t`) whose final outcome (`delivered` or `rto`) is eligible:

1. **Label hygiene:** `pending`, `cancelled_pre_shipment`, and `unresolved` orders are excluded from training labels and RTO rate denominators.
2. **Customer trust score:** Bayesian-smoothed historical delivery ratio with neutral prior `0.5` for first-time buyers (never penalizing new customers unfairly).
3. **Pincode risk encoding:** Empirical Bayes smoothing toward the seller's global RTO rate with a minimum sample threshold (`min_samples`). Low-sample pincodes fall back gracefully rather than overfitting to 1–2 orders.
4. **Order value bands:** Quantile bins fit **only** on the chronological training split to avoid distribution leakage.
5. **Chronological 70 / 15 / 15 split:** Train / Validation / Test are ordered strictly by `order_date` to simulate future production forecasting.
6. **Candidate comparison:** Compares `LogisticRegression`, `RandomForestClassifier`, and `HistGradientBoostingClassifier` on validation ROC-AUC, PR-AUC, F1, and Brier score.
7. **Platt probability calibration:** Applies sigmoid calibration (`PlattCalibratedPipeline`, compatible across scikit-learn 1.4–1.10+) and reports uncalibrated vs. calibrated Brier score.
8. **Cost-driven threshold optimization:** Searches `(low_risk_threshold, high_risk_threshold)` using seller-configured per-RTO direct costs, intervention costs, and assumed save rates to maximize expected net benefit per 100 orders (thresholds remain marked `provisional` on synthetic data).
9. **Local explanations & fairness audit:** Model-agnostic baseline-perturbation feature contributions produce human-readable explanations (explicitly framed as correlations, not causation), paired with a fairness audit across payment methods and pincode buckets.

## 4. Pan-India Pincode Geocoding (Track 2)

- Powered by an offline gzipped centroid index (`backend/app/data/in_pincodes_geonames.csv.gz`, ~168 KB) built reproducibly via `backend/scripts/build_pincode_centroids.py` from **GeoNames India Postal Codes (CC BY 4.0)**.
- Covers **19,238** unique 6-digit Indian pincodes with state/district summaries, interactive search, and Leaflet `fitBounds`.
- Pincodes absent from the index return `geocoded: false` (`lat: null, lng: null`)—coordinates are never fabricated.

## 5. Live Integrations & Security (Track 3)

- **Shopify & WooCommerce webhooks:** Verified with constant-time `hmac.compare_digest` HMAC-SHA256 signatures before payload mapping and ingestion.
- **Built-in Webhook Simulator:** `POST /api/integrations/simulate-webhook` lets evaluators test the full HMAC verify → map → ingest → ML score flow without a live store.
- **WhatsApp Cloud API & Twilio SMS:** Real outbound HTTP dispatch via stdlib `urllib.request` with E.164 Indian phone normalization (`+91XXXXXXXXXX`), consent/opt-out enforcement (`consent_guard`), and full `NotificationLog` audit history.

## 6. Observational vs. Causal Savings Evaluation (Track 4)

- **Observational before/after metrics** on the Dashboard and Analytics pages are explicitly labeled as observational correlations.
- **Holdout A/B Experiment endpoint (`GET /api/analytics/holdout-experiment`):** Deterministically assigns orders to **Treatment** vs. **Holdout Control** via `SHA-256(seller_id:order_id:salt)` and computes a two-proportion z-test (`p_value`, `z_score`, absolute lift in percentage points, estimated causal gross savings).
- Enforces an honest **minimum sample-size gate** (default 30 orders per arm) so underpowered experiments clearly warn instead of overclaiming statistical significance.

## 7. Quick Viva Q&A

- **Why a chronological split instead of random k-fold?**  
  Orders happen over time; random splitting leaks future pincode/customer behavior into past training rows and inflates accuracy unrealistically.
- **Why Empirical Bayes smoothing for pincodes?**  
  A pincode with 1 RTO out of 1 order has a raw 100% RTO rate, which is noise. Smoothing shrinks small samples toward the global average until enough orders accumulate.
- **Why calibrate probabilities with Platt scaling?**  
  Decision thresholds optimize expected ₹ savings, which requires predicted probabilities to match real observed frequencies (measured by Brier score)—not just good ranking (ROC-AUC).
- **How do you measure if the system actually saves money?**  
  By holding out a deterministic randomized control fraction (e.g., 15%) of flagged MEDIUM/HIGH orders and running a two-proportion z-test on confirmed RTO rates between Treatment and Control once sample size is sufficient.
- **Why modular monolith instead of microservices?**  
  For an MVP serving D2C sellers, FastAPI + PostgreSQL + Scikit-learn in one deployable unit eliminates Kafka/Redis/Kubernetes operational overhead while keeping clean internal module boundaries for future extraction.
