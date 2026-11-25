"""
Tests for call session routes and LiveKit room token generation.
Verifies Document 02 & Document 05 specifications, including strict room isolation
between App and PSTN rooms and least-privilege token grants.
"""

import uuid

import jwt
from fastapi.testclient import TestClient

from app.api.routes.calls import register_dev_call_session
from app.models.call import CallSession
from app.services.livekit_service import (
    generate_app_room_token,
    get_app_room_name,
    get_pstn_room_name,
)


def test_room_name_helpers_strictly_isolated():
    """Verify that App and PSTN room names have distinct suffixes and cannot be conflated."""
    session_id = uuid.uuid4()
    app_room = get_app_room_name(session_id)
    pstn_room = get_pstn_room_name(session_id)

    assert app_room.startswith("tb-call-")
    assert app_room.endswith("-app")
    assert pstn_room.startswith("tb-call-")
    assert pstn_room.endswith("-pstn")
    assert app_room != pstn_room
    assert "-pstn" not in app_room
    assert "-app" not in pstn_room


def test_generate_app_room_token_grants():
    """Verify LiveKit AccessToken grants are least-privilege and strictly scoped to App room."""
    session_id = uuid.uuid4()
    device_id = uuid.uuid4()
    api_key = "test-api-key"
    api_secret = "test-api-secret-must-be-at-least-32-bytes-long"

    room_name, token = generate_app_room_token(
        api_key=api_key,
        api_secret=api_secret,
        session_id=session_id,
        device_id=device_id,
        display_name="Tester",
    )

    assert room_name == f"tb-call-{session_id}-app"
    assert token is not None

    # Decode JWT payload
    decoded = jwt.decode(token, api_secret, algorithms=["HS256"], audience=None, options={"verify_aud": False})
    assert decoded["sub"] == str(device_id)
    assert decoded["name"] == "Tester"
    assert decoded["iss"] == api_key

    # Video grants verification
    video_grants = decoded.get("video", {})
    assert video_grants.get("roomJoin") is True
    assert video_grants.get("room") == room_name
    assert video_grants.get("canPublish") is True
    assert video_grants.get("canSubscribe") is True
    assert video_grants.get("canPublishData") is True
    # Must NOT have administrative privileges
    assert video_grants.get("roomAdmin") is not True
    assert video_grants.get("roomCreate") is not True
    assert video_grants.get("roomRecord") is not True


def test_get_call_room_token_endpoint_success(client: TestClient):
    """Test authenticated device requesting a LiveKit room token for an owned session."""
    # 1. Register device
    install_id = f"test-inst-{uuid.uuid4()}"
    reg_res = client.post("/v1/devices/register", json={"installation_id": install_id, "display_name": "Call Tester"})
    assert reg_res.status_code == 200
    token = reg_res.json()["device_token"]
    device_id = uuid.UUID(reg_res.json()["id"])
    session_id = uuid.uuid4()

    # Register an active session owned by this device
    active_session = CallSession(
        id=session_id,
        device_id=device_id,
        direction="outgoing",
        caller_e164="+918047369999",
        callee_e164="+919876543210",
        status="connecting",
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        app_room_name=f"tb-call-{session_id}-app",
        pstn_room_name=f"tb-call-{session_id}-pstn",
    )
    register_dev_call_session(active_session)

    # 2. Request room token
    res = client.post(
        "/v1/calls/token",
        json={"call_session_id": str(session_id)},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert "server_url" in data
    assert data["room_name"] == f"tb-call-{session_id}-app"
    assert data["expires_in"] == 900
    assert "token" in data
    assert len(data["token"]) > 20


def test_get_call_room_token_nonexistent_session_fails_404(client: TestClient):
    """Test that requesting a call room token for a nonexistent session returns 404."""
    # 1. Register device
    reg_res = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert reg_res.status_code == 200
    token = reg_res.json()["device_token"]

    nonexistent_session_id = uuid.uuid4()
    res = client.post(
        "/v1/calls/token",
        json={"call_session_id": str(nonexistent_session_id)},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404
    msg = res.json().get("detail") or res.json().get("error", {}).get("message", "")
    assert "not found" in msg.lower()


def test_get_call_room_token_terminated_session_fails_410(client: TestClient):
    """Test that requesting a call room token for an already ended call session returns 410 Gone."""
    # 1. Register device
    reg_res = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert reg_res.status_code == 200
    token = reg_res.json()["device_token"]
    device_id = uuid.UUID(reg_res.json()["id"])
    ended_session_id = uuid.uuid4()

    ended_session = CallSession(
        id=ended_session_id,
        device_id=device_id,
        direction="outgoing",
        caller_e164="+918047369999",
        callee_e164="+919876543210",
        status="ended",
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        app_room_name=f"tb-call-{ended_session_id}-app",
        pstn_room_name=f"tb-call-{ended_session_id}-pstn",
    )
    register_dev_call_session(ended_session)

    res = client.post(
        "/v1/calls/token",
        json={"call_session_id": str(ended_session_id)},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 410
    msg = res.json().get("detail") or res.json().get("error", {}).get("message", "")
    assert "terminated" in msg.lower()


def test_get_call_room_token_unauthenticated_fails_401(client: TestClient):
    """Test that requesting a call room token without authentication returns 401."""
    session_id = uuid.uuid4()
    res = client.post(
        "/v1/calls/token",
        json={"call_session_id": str(session_id)},
    )
    assert res.status_code == 401


def test_get_call_room_token_cross_device_fails_403(client: TestClient):
    """Test that requesting a token for another device's call session is forbidden."""
    # Register Device A
    res_a = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert res_a.status_code == 200
    id_a = uuid.UUID(res_a.json()["id"])

    # Register Device B
    res_b = client.post("/v1/devices/register", json={"installation_id": f"test-inst-{uuid.uuid4()}"})
    assert res_b.status_code == 200
    token_b = res_b.json()["device_token"]

    # Create a call session belonging to Device A directly in DB if session is active
    from app.db.session import get_db

    db_gen = client.app.dependency_overrides.get(get_db, get_db)()
    db = next(db_gen) if db_gen else None

    sess_id = uuid.uuid4()
    call_sess = CallSession(
        id=sess_id,
        device_id=id_a,
        direction="outgoing",
        caller_e164="+918047369999",
        callee_e164="+919876543210",
        status="created",
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        app_room_name=f"tb-{sess_id}-app",
        pstn_room_name=f"tb-{sess_id}-pstn",
    )
    register_dev_call_session(call_sess)

    if db is not None:
        db.add(call_sess)
        db.commit()
        db.refresh(call_sess)

    # Device B attempts to get token for Device A's call
    res_cross = client.post(
        "/v1/calls/token",
        json={"call_session_id": str(call_sess.id)},
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res_cross.status_code == 403
