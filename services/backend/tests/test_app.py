"""Tests for general FastAPI application setup, OpenAPI spec, and error handlers."""

from fastapi.testclient import TestClient


def test_application_root_endpoint(client: TestClient):
    """Test that the root endpoint returns service info."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "TalkBridge API"
    assert data["status"] == "online"


def test_openapi_documentation_accessible(client: TestClient):
    """Test that OpenAPI schema and Swagger UI endpoints are operational."""
    openapi_res = client.get("/openapi.json")
    assert openapi_res.status_code == 200
    schema = openapi_res.json()
    assert schema["info"]["title"] == "TalkBridge API"
    assert schema["info"]["version"] == "0.1.0"
    assert "/health" in schema["paths"]
    assert "/api/v1/health" in schema["paths"]

    docs_res = client.get("/docs")
    assert docs_res.status_code == 200


def test_structured_error_response_for_nonexistent_routes(client: TestClient):
    """Test that 404 responses follow the structured error response format."""
    response = client.get("/api/v1/nonexistent-route-xyz")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "HTTP_404"
    assert "Not Found" in data["error"]["message"]
