"""
Unit tests for the Call Session Control Plane (Sprint 4 Checkpoint 2).
Uses offline dependency overrides (db=None) and FakeLiveKitSipGateway so tests run
deterministically in milliseconds without hitting live PostgreSQL or billing SIP trunks.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.routes.calls import get_sip_gateway
from app.core.config import Settings, get_settings
from app.core.security import create_worker_session_token, get_device_secret, get_worker_secret
from app.db.session import get_db
from app.main import app
from app.models.call import CallSession
from app.services.call_session_service import (
    _dev_events,
    clear_dev_call_stores,
    register_dev_call_session,
)
from app.services.livekit_service import FakeLiveKitSipGateway, LiveKitSipError
from app.services.worker_manager import FakeWorkerCoordinator, get_worker_coordinator


@pytest.fixture
def control_plane_client():
    """Provides a fast isolated TestClient with fake DB (dev mode) and FakeLiveKitSipGateway."""
    clear_dev_call_stores()
    fake_sip = FakeLiveKitSipGateway()
    fake_worker = FakeWorkerCoordinator(auto_ready=True)
    test_settings = Settings(
        ENVIRONMENT="development",
        DATABASE_URL=None,
        LIVEKIT_URL="wss://test.livekit.cloud",
        LIVEKIT_API_KEY="lk_test_key",
        LIVEKIT_API_SECRET="lk_test_secret_must_be_32_bytes_long_enough",
        LIVEKIT_SIP_OUTBOUND_TRUNK_ID="ST_OUT_FAKE_001",
        EXOTEL_DID_E164="+918047291593",
        DEMO_ALLOWED_DESTINATIONS="+919876543210,+919123456789",
        CALL_OUTGOING_RATE_LIMIT_PER_MINUTE=3,
    )

    def override_db():
        yield None

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: fake_sip
    app.dependency_overrides[get_worker_coordinator] = lambda: fake_worker

    with TestClient(app) as client:
        yield client, fake_sip, test_settings

    app.dependency_overrides.clear()
    clear_dev_call_stores()


def _register_device(client: TestClient, name: str = "Tester") -> tuple[str, str]:
    res = client.post(
        "/v1/devices/register",
        json={"installation_id": f"inst-{uuid.uuid4()}", "display_name": name},
    )
    assert res.status_code == 200
    data = res.json()
    return data["id"], data["device_token"]


def test_outgoing_call_creates_connecting_session_not_active_and_idempotent(control_plane_client):
    """
    CreateSIPParticipant success leaves session in 'connecting' (never prematurely 'active'),
    issues ONLY -app room token, and prevents duplicate billable SIP attempts on idempotent replay.
    """
    client, fake_sip, _ = control_plane_client
    device_id, token = _register_device(client)
    headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": "idem-call-001"}

    res1 = client.post(
        "/v1/calls/outgoing",
        json={"destination_e164": "+919876543210", "my_language": "ta-IN", "other_language": "te-IN"},
        headers=headers,
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["idempotent_replay"] is False
    sess = body1["session"]
    assert sess["status"] == "connecting"  # NOT active until authoritative SIP answer!
    assert sess["device_id"] == device_id
    assert sess["app_room_name"].endswith("-app")
    assert sess["pstn_room_name"].endswith("-pstn")
    assert sess["provider_call_id"] == "SCL_FAKE_1"
    assert body1["app_room_token"]["room_name"] == sess["app_room_name"]
    assert len(fake_sip.originated_calls) == 1

    # Replay with identical Idempotency-Key -> MUST NOT trigger a second SIP attempt!
    res2 = client.post(
        "/v1/calls/outgoing",
        json={"destination_e164": "+919876543210", "my_language": "ta-IN", "other_language": "te-IN"},
        headers=headers,
    )
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["idempotent_replay"] is True
    assert body2["session"]["id"] == sess["id"]
    assert len(fake_sip.originated_calls) == 1


def test_outgoing_call_blocks_unauthenticated_and_non_allowlisted_numbers(control_plane_client):
    """Unauthenticated callers get 401; non-allowlisted destinations get 403."""
    client, fake_sip, _ = control_plane_client

    unauth = client.post("/v1/calls/outgoing", json={"destination_e164": "+919876543210"})
    assert unauth.status_code == 401

    _, token = _register_device(client)
    blocked = client.post(
        "/v1/calls/outgoing",
        json={"destination_e164": "+919999999999"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert blocked.status_code == 403
    assert len(fake_sip.originated_calls) == 0


def test_outgoing_call_missing_trunk_returns_honest_failed_state(control_plane_client):
    """If outbound SIP trunk is unconfigured, session fails honestly without creating SIP leg or app token."""
    client, fake_sip, test_settings = control_plane_client
    test_settings.LIVEKIT_SIP_OUTBOUND_TRUNK_ID = None
    _, token = _register_device(client)

    res = client.post(
        "/v1/calls/outgoing",
        json={"destination_e164": "+919876543210"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["session"]["status"] == "failed"
    assert body["session"]["end_reason"] == "provider_sip_unconfigured"
    assert body["app_room_token"] is None
    assert len(fake_sip.originated_calls) == 0


def test_outgoing_call_sip_error_marks_failed_and_prevents_concurrent_active_calls(control_plane_client):
    """SIP origination errors transition session cleanly to failed; active sessions block a 2nd concurrent call."""
    client, fake_sip, _ = control_plane_client
    _, token = _register_device(client)
    headers = {"Authorization": f"Bearer {token}"}

    # Case 1: SIP provider error -> failed
    fake_sip.fail_origination = LiveKitSipError("SIP_TRUNK_ERROR", "Upstream rejected invite")
    res_fail = client.post("/v1/calls/outgoing", json={"destination_e164": "+919876543210"}, headers=headers)
    assert res_fail.status_code == 200
    assert res_fail.json()["session"]["status"] == "failed"
    assert res_fail.json()["session"]["end_reason"] == "SIP_TRUNK_ERROR"

    # Case 2: Successful origination -> active call blocks second concurrent call (409)
    fake_sip.fail_origination = None
    res_ok = client.post("/v1/calls/outgoing", json={"destination_e164": "+919876543210"}, headers=headers)
    assert res_ok.status_code == 200
    call_id = res_ok.json()["session"]["id"]

    res_dup = client.post("/v1/calls/outgoing", json={"destination_e164": "+919123456789"}, headers=headers)
    assert res_dup.status_code == 409

    # End call idempotently and confirm room teardown
    res_end = client.post(f"/v1/calls/{call_id}/end", headers=headers)
    assert res_end.status_code == 200
    assert res_end.json()["session"]["status"] == "ended"
    assert len(fake_sip.disconnected_rooms) == 1

    # Second end is idempotent
    res_end2 = client.post(f"/v1/calls/{call_id}/end", headers=headers)
    assert res_end2.status_code == 200
    assert res_end2.json()["session"]["status"] == "ended"


def test_cross_device_authorization_and_expired_token_rejection(control_plane_client):
    """Other devices cannot view, mode-toggle, or end another device's call; expired status returns 410."""
    client, _, _ = control_plane_client
    id_a, tok_a = _register_device(client, "DeviceA")
    _, tok_b = _register_device(client, "DeviceB")

    res = client.post(
        "/v1/calls/outgoing",
        json={"destination_e164": "+919876543210"},
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    call_id = res.json()["session"]["id"]

    assert client.get(f"/v1/calls/{call_id}", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 403
    assert client.post(f"/v1/calls/{call_id}/end", headers={"Authorization": f"Bearer {tok_b}"}).status_code == 403

    # Expired session rejects token issuance with 410 Gone (matching PostgreSQL check constraint)
    exp_id = uuid.uuid4()
    register_dev_call_session(
        CallSession(
            id=exp_id,
            device_id=uuid.UUID(id_a),
            direction="incoming",
            status="expired",
            mode="passthrough",
            my_language="ta-IN",
            other_language="te-IN",
            callee_e164="+918047291593",
            app_room_name=f"tb-call-{exp_id}-app",
            pstn_room_name=f"tb-call-{exp_id}-pstn",
        )
    )
    tok_res = client.post(
        "/v1/calls/token",
        json={"call_session_id": str(exp_id)},
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert tok_res.status_code == 410


def test_mode_change_requires_active_call_and_consent_notice(control_plane_client):
    """Translation mode ignores client-supplied worker_ready/consent flags and requires server+worker+remote consent."""
    client, _, test_settings = control_plane_client
    coord = FakeWorkerCoordinator(auto_ready=False)
    app.dependency_overrides[get_worker_coordinator] = lambda: coord
    dev_id, tok = _register_device(client)
    headers = {"Authorization": f"Bearer {tok}"}

    sess_id = uuid.uuid4()
    sess = CallSession(
        id=sess_id,
        device_id=uuid.UUID(dev_id),
        call_type="regular_number",
        direction="incoming",
        status="waiting_for_app",
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        callee_e164="+918047291593",
        app_room_name=f"tb-call-{sess_id}-app",
        pstn_room_name=f"tb-call-{sess_id}-pstn",
    )
    register_dev_call_session(sess)

    # Accept incoming call -> connecting + app token
    acc = client.post(f"/v1/calls/{sess_id}/accept", headers=headers)
    assert acc.status_code == 200
    assert acc.json()["session"]["status"] == "connecting"
    assert acc.json()["app_room_token"]["room_name"].endswith("-app")

    # Cannot enter translated mode while not active yet
    m1 = client.post(
        f"/v1/calls/{sess_id}/mode",
        json={"mode": "translated", "consent_notice_played": True, "worker_ready": True},
        headers=headers,
    )
    assert m1.status_code == 409

    # Active state -> client claiming worker_ready=True and consent_notice_played=True is IGNORED -> 503 worker not ready!
    sess.status = "active"
    m_spoofed = client.post(
        f"/v1/calls/{sess_id}/mode",
        json={"mode": "translated", "consent_notice_played": True, "worker_ready": True},
        headers=headers,
    )
    assert m_spoofed.status_code == 503
    assert sess.mode == "passthrough"

    # Worker reports ready WITHOUT having published PSTN disclosure yet -> 400 disclosure missing!
    wrk_tok = create_worker_session_token(sess_id, get_worker_secret(test_settings))
    wrk_headers = {"Authorization": f"Bearer {wrk_tok}"}
    assert (
        client.post(
            f"/v1/internet-calls/{sess_id}/worker-status",
            json={"worker_status": "ready", "pstn_consent_played": False, "translation_ready": True},
            headers=wrk_headers,
        ).status_code
        == 200
    )
    m_no_notice = client.post(
        f"/v1/calls/{sess_id}/mode",
        json={"mode": "translated", "consent_notice_played": True},
        headers=headers,
    )
    assert m_no_notice.status_code == 400
    assert sess.mode == "passthrough"

    # Worker publishes PSTN audible disclosure -> still requires positive remote human consent (403)!
    assert (
        client.post(
            f"/v1/internet-calls/{sess_id}/worker-status",
            json={"worker_status": "ready", "pstn_consent_played": True, "translation_ready": True},
            headers=wrk_headers,
        ).status_code
        == 200
    )
    m_no_remote_consent = client.post(f"/v1/calls/{sess_id}/mode", json={"mode": "translated"}, headers=headers)
    assert m_no_remote_consent.status_code == 403
    assert sess.mode == "passthrough"

    # Spoofed caller / device-secret attempt on /pstn-consent-confirm is REJECTED (401)
    assert (
        client.post(
            f"/v1/calls/{sess_id}/pstn-consent-confirm",
            headers={"X-TalkBridge-Worker-Secret": get_device_secret(test_settings)},
        ).status_code
        == 401
    )
    assert client.post(f"/v1/calls/{sess_id}/pstn-consent-confirm", headers=headers).status_code == 401

    # Valid session-scoped worker confirms remote PSTN consent -> translated mode succeeds!
    assert client.post(f"/v1/calls/{sess_id}/pstn-consent-confirm", headers=wrk_headers).status_code == 200
    m3 = client.post(f"/v1/calls/{sess_id}/mode", json={"mode": "translated"}, headers=headers)
    assert m3.status_code == 200
    assert m3.json()["session"]["mode"] == "translated"
    assert m3.json()["session"]["consent_notice_at"] is not None
    assert m3.json()["session"]["peer_consent_confirmed_at"] is not None
    assert any(e.event_type == "mode_changed" for e in _dev_events)
