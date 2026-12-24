import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app as fastapi_app
import app.models  # noqa: F401

settings = get_settings()


def _database_identity(url: str) -> tuple[str, str, int, str]:
    """Return non-secret database identity fields for safety comparison."""
    parsed = make_url(url)
    driver = parsed.drivername.split("+", 1)[0].lower()
    host = (parsed.host or "").lower()
    port = parsed.port or (5432 if driver == "postgresql" else 0)
    database = parsed.database or ""
    return driver, host, port, database


def _validate_test_database_isolation() -> None:
    if not settings.DATABASE_URL.strip() or not settings.TEST_DATABASE_URL.strip():
        return
    if _database_identity(settings.DATABASE_URL) == _database_identity(settings.TEST_DATABASE_URL):
        raise RuntimeError(
            "Unsafe test configuration: TEST_DATABASE_URL must identify a different database "
            "from DATABASE_URL before destructive test setup can run."
        )


_validate_test_database_isolation()
TEST_DB_URL = settings.sqlalchemy_test_database_url
engine = create_engine(TEST_DB_URL, pool_pre_ping=True, future=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(fastapi_app) as c:
        yield c
    fastapi_app.dependency_overrides.clear()
