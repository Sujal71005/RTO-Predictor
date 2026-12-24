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
    DATABASE_URL: str = ""
    TEST_DATABASE_URL: str = ""

    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
    MAX_UPLOAD_SIZE_MB: int = 10
    MODELS_DIR: str = str(Path(__file__).resolve().parents[3] / "models")

    # Notification defaults (dry-run by default)
    WHATSAPP_PROVIDER: str = "dry_run"
    WHATSAPP_API_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    TWILIO_WHATSAPP_FROM: str = ""
    SMS_PROVIDER: str = "dry_run"
    SMS_ACCOUNT_SID: str = ""
    SMS_AUTH_TOKEN: str = ""
    SMS_FROM_NUMBER: str = ""
    VOICE_PROVIDER: str = "dry_run"
    VOICE_FROM_NUMBER: str = ""

    # Webhook secrets
    SHOPIFY_WEBHOOK_SECRET: str = ""
    WOOCOMMERCE_WEBHOOK_SECRET: str = ""
    WHATSAPP_WEBHOOK_VERIFY_TOKEN: str = ""
    META_APP_SECRET: str = ""
    WHATSAPP_PHONE_LOOKUP_SECRET: str = ""

    @property
    def sqlalchemy_database_url(self) -> str:
        if not self.DATABASE_URL.strip():
            raise RuntimeError("DATABASE_URL must be configured in the environment before using the database.")
        return normalize_db_url(self.DATABASE_URL)

    @property
    def sqlalchemy_test_database_url(self) -> str:
        if not self.TEST_DATABASE_URL.strip():
            raise RuntimeError("TEST_DATABASE_URL must be configured for database-backed tests.")
        return normalize_db_url(self.TEST_DATABASE_URL)

    def validate_runtime_configuration(self) -> None:
        if not self.DATABASE_URL.strip():
            raise RuntimeError("DATABASE_URL must be configured in .env before starting the application.")
        if not self.JWT_SECRET_KEY.strip():
            raise RuntimeError("JWT_SECRET_KEY must be configured in .env before starting the application.")
        if self.APP_ENV.lower() not in {"development", "dev", "test", "testing"} and len(self.JWT_SECRET_KEY) < 32:
            raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters outside development/test mode.")

    @property
    def cors_origins_list(self) -> List[str]:
        configured = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        # Keep the two local Vite origins available even when an environment
        # override omits one of them. Never use '*' with credentials enabled.
        required_dev = ["http://localhost:5173", "http://127.0.0.1:5173"]
        return list(dict.fromkeys(configured + required_dev))

    @property
    def models_path(self) -> Path:
        p = Path(self.MODELS_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
