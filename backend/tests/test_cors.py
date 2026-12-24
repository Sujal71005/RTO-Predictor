from fastapi.testclient import TestClient

from app.main import app


def test_cors_allows_localhost_vite_origin_and_credentials():
    response = TestClient(app).get(
        "/api/interventions/notifications",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_cors_preflight_allows_loopback_vite_origin():
    response = TestClient(app).options(
        "/api/interventions/notifications",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "GET" in response.headers["access-control-allow-methods"]


def test_cors_does_not_allow_unconfigured_origin():
    response = TestClient(app).get(
        "/api/interventions/notifications",
        headers={"Origin": "http://evil.example"},
    )
    assert "access-control-allow-origin" not in response.headers
