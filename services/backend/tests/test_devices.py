"""
Tests for device registration and profile API endpoints.
Verifies Document 05 contracts, anonymous installation IDs, E.164 phone validation,
and strict device credential ownership verification.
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
    assert data["device_token"].startswith("tb_dev.")
    assert "id" in data
    # Verify valid UUID returned
    uuid.UUID(data["id"])


def test_register_device_idempotent_with_auth(client: TestClient):
    """Test that re-registering an existing installation with valid credential proof succeeds."""
    install_id = f"test-inst-{uuid.uuid4()}"
    payload1 = {
        "installation_id": install_id,
        "display_name": "Initial Name",
    }
    res1 = client.post("/v1/devices/register", json=payload1)
    assert res1.status_code == 200
    data1 = res1.json()
    id1 = data1["id"]
    token1 = data1["device_token"]

    # Re-register with updated display name using existing Bearer token
    payload2 = {
        "installation_id": install_id,
        "display_name": "Updated Name",
    }
    res2 = client.post(
        "/v1/devices/register",
        json=payload2,
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert res2.status_code == 200
    id2 = res2.json()["id"]

    # Must preserve the same canonical device ID
    assert id1 == id2
    assert res2.json()["display_name"] == "Updated Name"


def test_reregister_device_without_auth_fails_401(client: TestClient):
    """Test that attempting to re-register an existing installation without credentials is rejected."""
    install_id = f"test-inst-{uuid.uuid4()}"
    payload = {
        "installation_id": install_id,
        "display_name": "Original Device",
    }
    res1 = client.post("/v1/devices/register", json=payload)
    assert res1.status_code == 200

    # Attacker tries to hijack or re-register the existing installation ID
    res2 = client.post("/v1/devices/register", json=payload)
    assert res2.status_code == 401
    assert "WWW-Authenticate" in res2.headers


def test_reregister_device_with_invalid_token_fails_403(client: TestClient):
    """Test that re-registering with an invalid or mismatched token is forbidden."""
    install_id1 = f"test-inst-{uuid.uuid4()}"
    res1 = client.post("/v1/devices/register", json={"installation_id": install_id1})
    assert res1.status_code == 200

    install_id2 = f"test-inst-{uuid.uuid4()}"
    res2 = client.post("/v1/devices/register", json={"installation_id": install_id2})
    assert res2.status_code == 200
    token2 = res2.json()["device_token"]

    # Attacker presents token for device 2 while re-registering installation 1
    res3 = client.post(
        "/v1/devices/register",
        json={"installation_id": install_id1, "display_name": "Hijacked"},
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert res3.status_code == 403


def test_get_device_with_valid_auth_success(client: TestClient):
    """Test that an authenticated device can read its own profile."""
    install_id = f"test-inst-{uuid.uuid4()}"
    res = client.post(
        "/v1/devices/register",
        json={"installation_id": install_id, "display_name": "Auth Owner"},
    )
    assert res.status_code == 200
    data = res.json()
    device_id = data["id"]
    token = data["device_token"]

    get_res = client.get(
        f"/v1/devices/{device_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["id"] == device_id
    assert get_res.json()["display_name"] == "Auth Owner"


def test_get_device_without_auth_fails_401(client: TestClient):
    """Test that querying device profile without authentication returns 401."""
    install_id = f"test-inst-{uuid.uuid4()}"
    res = client.post("/v1/devices/register", json={"installation_id": install_id})
    assert res.status_code == 200
    device_id = res.json()["id"]

    get_res = client.get(f"/v1/devices/{device_id}")
    assert get_res.status_code == 401


def test_get_device_cross_device_access_fails_403(client: TestClient):
    """Test that authenticated device cannot access another device's profile."""
    # Register Device A
    res_a = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert res_a.status_code == 200
    token_a = res_a.json()["device_token"]

    # Register Device B
    res_b = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert res_b.status_code == 200
    id_b = res_b.json()["id"]

    # Device A attempts to access Device B's profile
    get_res = client.get(
        f"/v1/devices/{id_b}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert get_res.status_code == 403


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


def test_register_push_token_success(client: TestClient):
    """Test registering an FCM push token for an authenticated device."""
    install_id = f"test-inst-{uuid.uuid4()}"
    res = client.post("/v1/devices/register", json={"installation_id": install_id})
    assert res.status_code == 200
    device_id = res.json()["id"]
    token = res.json()["device_token"]

    push_payload = {
        "provider": "fcm",
        "token": "fcm_test_device_token_xyz_9876543210_valid",
    }
    push_res = client.post(
        f"/v1/devices/{device_id}/push-token",
        json=push_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert push_res.status_code == 200
    push_data = push_res.json()
    assert push_data["device_id"] == device_id
    assert push_data["provider"] == "fcm"
    assert push_data["active"] is True
    assert "token_hash" in push_data
    # Plaintext token MUST NOT be leaked in response
    assert "fcm_test" not in str(push_data)


def test_register_push_token_unauthenticated_fails_401(client: TestClient):
    """Test that registering a push token without Bearer auth is rejected with 401."""
    fake_id = uuid.uuid4()
    push_payload = {
        "provider": "fcm",
        "token": "fcm_sample_token_unauthenticated_123",
    }
    push_res = client.post(f"/v1/devices/{fake_id}/push-token", json=push_payload)
    assert push_res.status_code == 401


def test_register_push_token_cross_device_fails_403(client: TestClient):
    """Test that a device cannot register a push token on behalf of another device."""
    res_a = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert res_a.status_code == 200
    token_a = res_a.json()["device_token"]

    res_b = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert res_b.status_code == 200
    id_b = res_b.json()["id"]

    # Device A attempts to register token for Device B
    push_res = client.post(
        f"/v1/devices/{id_b}/push-token",
        json={"provider": "fcm", "token": "attacker_push_token_attempt_1234"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert push_res.status_code == 403


def test_register_push_token_invalid_payload_fails_422(client: TestClient):
    """Test that short or invalid push tokens fail validation."""
    install_id = f"test-inst-{uuid.uuid4()}"
    res = client.post("/v1/devices/register", json={"installation_id": install_id})
    assert res.status_code == 200
    device_id = res.json()["id"]
    token = res.json()["device_token"]

    push_res = client.post(
        f"/v1/devices/{device_id}/push-token",
        json={"provider": "fcm", "token": "short"},  # Min length is 10
        headers={"Authorization": f"Bearer {token}"},
    )
    assert push_res.status_code == 422
