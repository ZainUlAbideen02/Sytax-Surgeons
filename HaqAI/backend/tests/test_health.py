from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_ready_endpoint(client) -> None:
    test_client, _, _, _ = client
    response = test_client.get("/api/v1/health/ready")
    # Note: storage in test_settings uses dummy URL, so readiness check returns 503 if storage unreachable
    assert response.status_code in (200, 503)
    body = response.json()
    assert "checks" in body
    assert "database" in body["checks"]
    assert body["checks"]["database"]["ok"] is True
