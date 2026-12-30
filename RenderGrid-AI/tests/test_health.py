"""Basic pytest check for the master FastAPI /health endpoint."""

from fastapi.testclient import TestClient


def test_health_endpoint_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "rendergrid-master"
    assert body["phase"] == "10"
    assert "timestamp" in body
