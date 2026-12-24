# AI-Based RTO Risk Predictor for D2C / E-commerce Sellers

An end-to-end, modular monolithic web application that helps Indian D2C and e-commerce sellers identify high-risk Return-to-Origin (RTO) orders **before shipment**, apply risk-tiered preventive interventions without blindly rejecting customers, and monitor historical RTO trends, pincode performance, product categories, and estimated cost savings.

---

## Architecture & Tech Stack

- **Frontend (`/frontend`)**: React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Recharts, Leaflet, Vitest + React Testing Library.
- **Backend (`/backend`)**: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0 ORM, Alembic migrations, JWT (`PyJWT`), bcrypt password hashing.
- **Database**: PostgreSQL 15+ (strict seller-level ownership isolation across all tables and APIs).
- **Machine Learning (`/backend/app/ml`)**: Pandas, NumPy, Scikit-learn (`LogisticRegression`, `RandomForestClassifier`, `HistGradientBoostingClassifier` inside reproducible `Pipeline`s), Joblib versioned artifacts, model-agnostic per-order feature contribution explanations, calibration & fairness audits, and drift monitoring.

---

## Key Safeguards & Honest Data Limitations

1. **No Fabricated Public Dataset**: No verified public Indian order-level RTO dataset is bundled. A deterministic **synthetic DEMO dataset** (`data/demo/synthetic_demo_orders.csv` / `POST /api/demo/seed`) is provided strictly for pipeline testing and UI demonstration. All synthetic records and models are explicitly labelled `DEMO` and never presented as real-world merchant accuracy.
2. **Zero Data Leakage**: Historical pincode, category, and repeat-customer features are recomputed strictly chronologically (`order_date < target_order.order_date`) using only eligible confirmed outcomes (`delivered` or `rto`). Pending and pre-shipment cancelled orders are excluded from training labels and RTO rate denominators.
3. **Fairness & No Auto-Rejection**: Sparse pincodes use Empirical Bayes smoothing and minimum-sample thresholds. The decision engine never automatically rejects or cancels an order solely from a risk score or pincode.
4. **Dry-Run Notifications by Default**: WhatsApp and SMS integrations default to a clearly labelled `dry_run` simulated provider until real credentials are configured and live mode is explicitly enabled.
5. **Observational Savings**: Net savings (`Estimated Avoided RTO Costs - Intervention Costs`) display full cost assumptions and are explicitly marked observational unless backed by a randomized holdout/control group.

---

## Environment Variables

Copy `.env.example` to `.env`, replace every placeholder with local or deployment-specific values, and keep `.env` untracked. Never commit provider tokens, passwords, JWT secrets or webhook secrets.

| Variable | Description | Default / Example |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://DB_USER:DB_PASSWORD@127.0.0.1:5432/DB_NAME` |
| `TEST_DATABASE_URL` | Dedicated disposable PostgreSQL test URL | `postgresql://TEST_DB_USER:TEST_DB_PASSWORD@127.0.0.1:5433/TEST_DB_NAME` |
| `JWT_SECRET_KEY` | Signing secret for JWT access tokens | Change to a 64-char random secret |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiry in minutes | `120` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,http://127.0.0.1:5173` |
| `MAX_UPLOAD_SIZE_MB` | Maximum CSV upload size | `10` |
| `MODELS_DIR` | Directory for Joblib model artifacts | `../models` |
| `WHATSAPP_PROVIDER`, `WHATSAPP_API_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Optional Meta Cloud API credentials | `dry_run` (default) |
| `TWILIO_WHATSAPP_FROM` | Optional Twilio WhatsApp sender | empty (dry-run default) |
| `SMS_PROVIDER`, `SMS_ACCOUNT_SID`, `SMS_AUTH_TOKEN`, `SMS_FROM_NUMBER` | Optional Twilio SMS credentials | `dry_run` (default) |
| `VOICE_PROVIDER`, `VOICE_FROM_NUMBER` | Optional Twilio voice settings | `dry_run` (default) |
| `SHOPIFY_WEBHOOK_SECRET`, `WOOCOMMERCE_WEBHOOK_SECRET` | Optional store webhook HMAC secrets | empty (disabled) |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `META_APP_SECRET`, `WHATSAPP_PHONE_LOOKUP_SECRET` | Meta webhook and seller-scoped phone lookup secrets | empty (disabled until configured) |
| `VITE_API_BASE_URL` | Backend API base URL for Vite frontend | `http://127.0.0.1:8000/api` |

---

## Running Locally

### 1. Database Setup & Migrations
Create a PostgreSQL database and set both `DATABASE_URL` and `JWT_SECRET_KEY` in `.env`, then run:

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
```

### 2. Start Backend API
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 3. Start Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Docker Compose (Optional)
```bash
cp .env.example .env
docker compose up --build
```

---

## Running Tests

### Backend Tests (Pytest + PostgreSQL)
Set `TEST_DATABASE_URL` to a separate disposable test database before running pytest. Test fixtures may drop and recreate tables. Never point it at the populated application database.

```bash
cd backend
pytest -v
```

### Frontend Tests & Build (Vitest + TypeScript + Vite)
```bash
cd frontend
npm run test
npm run build
```

---

## Demo Account & Quickstart

A demo account can be seeded or registered directly in the UI. Use only disposable local credentials; no demo password is published here. After logging in, click **"Load / Reset Synthetic Demo Data"** on the Dashboard to generate 320 synthetic Indian D2C orders, train the 3-model comparison pipeline, and score pending orders.

## WhatsApp production notes

Meta WhatsApp Cloud API credentials remain server-side in `.env`. Configure the Meta phone number, access token, webhook verification token and app secret only in the deployment environment. Register `/api/webhooks/meta/whatsapp` and subscribe the required WhatsApp message/status fields. An HTTP 2xx response means Meta accepted the outbound request; it does not guarantee delivery. Delivery and read states arrive asynchronously through Meta webhooks. Keep dry-run enabled during development and use an approved test recipient for any live sandbox test.
