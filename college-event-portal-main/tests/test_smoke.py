import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["SEED_SAMPLE_DATA"] = "true"
os.environ["SESSION_SECRET"] = "test-secret"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_dashboard_loads():
    with TestClient(app) as client:
        response = client.get("/dashboard")
        assert response.status_code == 200
        assert "College Event Statistics Dashboard" in response.text


def test_healthz():
    with TestClient(app) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"
