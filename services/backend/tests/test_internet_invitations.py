"""
Unit tests for dual call room isolation, shareable non-guessable invite codes,
and secure device discovery boundaries (Checkpoint 1 & Checkpoint 2).
"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from livekit import api

from app.core.config import Settings, get_settings
from app.core.security import clear_dev_devices
from app.db.session import get_db
from app.main import app
from app.services.livekit_service import (
    generate_app_room_token,
    generate_peer_room_token,
    generate_worker_room_token,
    get_app_room_name,
    get_peer_room_name,
    get_pstn_room_name,
)


@pytest.fixture
def offline_device_client():
    clear_dev_devices()
    settings = Settings(
        ENVIRONMENT="development",
        DATABASE_URL=None,
        ALLOW_OFFLINE_MOCK_REGISTRATION=True,
    )

    def override_db():
        yield None

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    clear_dev_devices()


def test_device_registration_issues_non_guessable_invite_code_and_allows_rotation(offline_device_client: TestClient):
    res1 = offline_device_client.post(
        "/v1/devices/register",
        json={"installation_id": f"inst-{uuid.uuid4()}", "display_name": "Caller"},
    )
    assert res1.status_code == 200
    body1 = res1.json()
    invite_code_1 = body1["invite_code"]
    assert invite_code_1 is not None
    assert re.match(r"^TB-[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{4}-[23456789ABCDEFGHJKLMNPQRSTUVWXYZ]{4}$", invite_code_1)

    res2 = offline_device_client.post(
        "/v1/devices/register",
        json={"installation_id": f"inst-{uuid.uuid4()}", "display_name": "Other"},
    )
    assert res2.status_code == 200
    body2 = res2.json()

    # Cross-device rotation is forbidden (403)
    forbidden = offline_device_client.post(
        f"/v1/devices/{body1['id']}/invite-code/rotate",
        headers={"Authorization": f"Bearer {body2['device_token']}"},
    )
    assert forbidden.status_code == 403

    # Owner rotation returns fresh distinct code
    rotated = offline_device_client.post(
        f"/v1/devices/{body1['id']}/invite-code/rotate",
        headers={"Authorization": f"Bearer {body1['device_token']}"},
    )
    assert rotated.status_code == 200
    invite_code_2 = rotated.json()["invite_code"]
    assert invite_code_2 != invite_code_1
    assert invite_code_2.startswith("TB-")


def test_no_public_user_directory_endpoint_exists(offline_device_client: TestClient):
    res = offline_device_client.get("/v1/devices")
    assert res.status_code in (404, 405)


def test_room_isolation_app_vs_peer_vs_pstn_tokens():
    session_id = uuid.uuid4()
    caller_id = uuid.uuid4()
    peer_id = uuid.uuid4()
    secret = "test_secret_at_least_32_bytes_long_001"
    verifier = api.TokenVerifier("test_key", secret)

    app_room = get_app_room_name(session_id)
    peer_room = get_peer_room_name(session_id)
    pstn_room = get_pstn_room_name(session_id)

    assert len({app_room, peer_room, pstn_room}) == 3
    assert app_room.endswith("-app")
    assert peer_room.endswith("-peer")
    assert pstn_room.endswith("-pstn")

    issued_app_room, app_jwt = generate_app_room_token("test_key", secret, session_id, caller_id)
    issued_peer_room, peer_jwt = generate_peer_room_token("test_key", secret, session_id, peer_id)

    assert issued_app_room == app_room
    assert issued_peer_room == peer_room

    app_claims = verifier.verify(app_jwt)
    peer_claims = verifier.verify(peer_jwt)
    assert app_claims.video.room == app_room
    assert peer_claims.video.room == peer_room
    assert app_claims.video.room != peer_claims.video.room
    assert peer_claims.identity == str(peer_id)

    # Worker tokens work for all three isolated rooms, never non-canonical room names
    worker_app_jwt = generate_worker_room_token("test_key", secret, app_room, "tb-worker-1")
    worker_peer_jwt = generate_worker_room_token("test_key", secret, peer_room, "tb-worker-1")
    assert verifier.verify(worker_app_jwt).video.room == app_room
    assert verifier.verify(worker_peer_jwt).video.room == peer_room

    with pytest.raises(ValueError, match="canonical naming"):
        generate_worker_room_token("test_key", secret, "arbitrary-room", "tb-worker-1")
