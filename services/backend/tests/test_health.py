"""Tests for health and readiness endpoints."""

from fastapi.testclient import TestClient


def test_health_endpoint_returns_200_and_expected_schema(client: TestClient):
    """
    Test Step 5 & 8:
    GET /health returns HTTP 200 and exact schema:
    {
      "status": "ok",
      "service": "talkbridge-backend",
      "version": "0.1.0"
    }
    """
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "status": "ok",
        "service": "talkbridge-backend",
        "version": "0.1.0",
    }


def test_api_v1_health_endpoint_matches_root_health(client: TestClient):
    """
    Test that /api/v1/health is also reachable and returns identical schema.
    """
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "talkbridge-backend"
    assert data["version"] == "0.1.0"


def test_health_endpoint_does_not_expose_secrets_or_require_external_services(client: TestClient):
    """
    Test that health response does not leak credentials or external configuration.
    """
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    # Confirm no credentials or secret keys are present in response payload
    forbidden_keys = {"api_key", "secret", "token", "password", "database_url"}
    assert not any(k in data for k in forbidden_keys)


def test_readiness_probe_distinguishes_process_from_external_dependencies(client: TestClient):
    """
    Test that /health/ready clearly separates process health from unconfigured dependencies
    without failing or claiming external connections are active.
    """
    response = client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert "dependencies" in data
    # Does NOT claim live connected status when external services are unconfigured
    assert isinstance(data["dependencies"], dict)
    assert data["dependencies"]["database"] in ("configured", "not_configured")
