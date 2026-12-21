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

Copy `.env.example` to `.env` and update secrets before running in production:

| Variable | Description | Default / Example |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://rto_user:rto_dev_password@127.0.0.1:5432/rto_predictor` |
| `TEST_DATABASE_URL` | PostgreSQL test database URL | `postgresql://rto_user:rto_dev_password@127.0.0.1:5432/rto_predictor_test` |
| `JWT_SECRET_KEY` | Signing secret for JWT access tokens | Change to a 64-char random secret |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Token expiry in minutes | `120` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173,http://127.0.0.1:5173` |
| `MAX_UPLOAD_SIZE_MB` | Maximum CSV upload size | `10` |
| `MODELS_DIR` | Directory for Joblib model artifacts | `../models` |
| `WHATSAPP_PROVIDER`, `WHATSAPP_API_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | Optional Meta Cloud API credentials | `dry_run` (default) |
| `SMS_PROVIDER`, `SMS_ACCOUNT_SID`, `SMS_AUTH_TOKEN`, `SMS_FROM_NUMBER` | Optional Twilio SMS credentials | `dry_run` (default) |
| `SHOPIFY_WEBHOOK_SECRET`, `WOOCOMMERCE_WEBHOOK_SECRET` | Optional store webhook HMAC secrets | empty (disabled) |
| `VITE_API_BASE_URL` | Backend API base URL for Vite frontend | `http://127.0.0.1:8000/api` |

---

## Running Locally

### 1. Database Setup & Migrations
Ensure PostgreSQL is running with database `rto_predictor` and user `rto_user`, then run:

```bash
cd backend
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

A demo account can be seeded or registered directly in the UI:
- **Demo Email**: `demo@rtorisk.in`
- **Demo Password**: `DemoPass123!`
- After logging in, click **"Load / Reset Synthetic Demo Data"** on the Dashboard to generate 320 synthetic Indian D2C orders, train the 3-model comparison pipeline, and score pending orders.
