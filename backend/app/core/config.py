from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_db_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AI-Based RTO Risk Predictor"
    APP_ENV: str = "development"
    DATABASE_URL: str = "postgresql+psycopg2://rto_user:rto_dev_password@127.0.0.1:5432/rto_predictor"
    TEST_DATABASE_URL: str = "postgresql+psycopg2://rto_user:rto_dev_password@127.0.0.1:5432/rto_predictor_test"

    JWT_SECRET_KEY: str = "dev-only-local-rto-predictor-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
    MAX_UPLOAD_SIZE_MB: int = 10
    MODELS_DIR: str = str(Path(__file__).resolve().parents[3] / "models")

    # Notification defaults (dry-run by default)
    WHATSAPP_PROVIDER: str = "dry_run"
    WHATSAPP_API_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    TWILIO_WHATSAPP_FROM: str = "whatsapp:+14155238886"
    SMS_PROVIDER: str = "dry_run"
    SMS_ACCOUNT_SID: str = ""
    SMS_AUTH_TOKEN: str = ""
    SMS_FROM_NUMBER: str = ""

    # Webhook secrets
    SHOPIFY_WEBHOOK_SECRET: str = ""
    WOOCOMMERCE_WEBHOOK_SECRET: str = ""

    @property
    def sqlalchemy_database_url(self) -> str:
        return normalize_db_url(self.DATABASE_URL)

    @property
    def sqlalchemy_test_database_url(self) -> str:
        return normalize_db_url(self.TEST_DATABASE_URL)

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def models_path(self) -> Path:
        p = Path(self.MODELS_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
