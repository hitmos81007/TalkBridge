"""
Tests for device registration and profile API endpoints.
Verifies Document 05 contracts, anonymous installation IDs, and E.164 phone validation.
"""

import uuid

from fastapi.testclient import TestClient


def test_register_device_success(client: TestClient):
    """Test registering a new anonymous installation."""
    install_id = f"test-inst-{uuid.uuid4()}"
    payload = {
        "installation_id": install_id,
        "display_name": "Test Device 1",
    }
    response = client.post("/v1/devices/register", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["installation_id"] == install_id
    assert data["display_name"] == "Test Device 1"
    assert data["status"] == "active"
    assert data["device_token"] is not None
    assert data["device_token"].startswith("tb_dev_")
    assert "id" in data
    # Verify valid UUID returned
    uuid.UUID(data["id"])


def test_register_device_idempotent(client: TestClient):
    """Test that re-registering an existing installation is idempotent."""
    install_id = f"test-inst-{uuid.uuid4()}"
    payload1 = {
        "installation_id": install_id,
        "display_name": "Initial Name",
    }
    res1 = client.post("/v1/devices/register", json=payload1)
    assert res1.status_code == 200
    id1 = res1.json()["id"]

    # Re-register with updated display name
    payload2 = {
        "installation_id": install_id,
        "display_name": "Updated Name",
    }
    res2 = client.post("/v1/devices/register", json=payload2)
    assert res2.status_code == 200
    id2 = res2.json()["id"]

    # Must preserve the same canonical device ID
    assert id1 == id2
    assert res2.json()["display_name"] == "Updated Name"


def test_register_device_with_phone_and_fcm(client: TestClient):
    """Test registering with valid E.164 phone and FCM push token."""
    install_id = f"test-inst-{uuid.uuid4()}"
    payload = {
        "installation_id": install_id,
        "phone_e164": "+919876543210",
        "fcm_token": "fcm_test_token_abcdef123456",
    }
    response = client.post("/v1/devices/register", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["phone_e164"] == "+919876543210"


def test_register_device_rejects_invalid_phone(client: TestClient):
    """Test that non-E.164 phone formats are strictly rejected with 422."""
    install_id = f"test-inst-{uuid.uuid4()}"
    payload = {
        "installation_id": install_id,
        "phone_e164": "9876543210",  # Missing leading '+'
    }
    response = client.post("/v1/devices/register", json=payload)
    assert response.status_code == 422
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "VALIDATION_ERROR"


def test_register_device_rejects_too_short_installation_id(client: TestClient):
    """Test that installation IDs below minimum length are rejected."""
    payload = {
        "installation_id": "abc",  # min_length is 8
    }
    response = client.post("/v1/devices/register", json=payload)
    assert response.status_code == 422


def test_both_v1_and_api_v1_routes_work(client: TestClient):
    """Verify routing compatibility across /v1 and /api/v1 prefixes."""
    install_id1 = f"test-inst-{uuid.uuid4()}"
    res1 = client.post("/v1/devices/register", json={"installation_id": install_id1})
    assert res1.status_code == 200

    install_id2 = f"test-inst-{uuid.uuid4()}"
    res2 = client.post("/api/v1/devices/register", json={"installation_id": install_id2})
    assert res2.status_code == 200


def test_get_nonexistent_device_returns_404(client: TestClient):
    """Test that querying a non-existent device returns 404."""
    random_id = uuid.uuid4()
    response = client.get(f"/v1/devices/{random_id}")
    assert response.status_code == 404
