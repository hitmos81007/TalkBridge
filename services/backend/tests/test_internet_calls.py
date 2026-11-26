"""
Comprehensive unit tests for Mode A (Internet Call) backend lifecycle,
role-scoped tokens (-app vs -peer), invite expiry, atomic one-time accept,
dual consent, worker lifecycle fail-closed gates, and teardown.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from livekit import api

from app.api.routes.calls import get_sip_gateway
from app.api.routes.internet_calls import get_push_dispatcher, get_worker_coordinator
from app.core.config import Settings, get_settings
from app.core.security import (
    clear_dev_devices,
    create_worker_session_token,
    get_device_secret,
    get_worker_secret,
)
from app.db.session import get_db
from app.main import app
from app.services.call_session_service import _dev_events, clear_dev_call_stores
from app.services.internet_call_service import _dev_invitations, clear_dev_internet_stores
from app.services.livekit_service import FakeLiveKitSipGateway
from app.services.push_dispatcher import FakePushDispatcher
from app.services.worker_manager import FakeWorkerCoordinator


@pytest.fixture
def internet_call_client():
    clear_dev_devices()
    clear_dev_call_stores()
    clear_dev_internet_stores()

    fake_sip = FakeLiveKitSipGateway()
    fake_worker = FakeWorkerCoordinator(auto_ready=True)
    fake_push = FakePushDispatcher()
    secret = "lk_test_secret_must_be_32_bytes_long_enough"
    test_settings = Settings(
        ENVIRONMENT="development",
        DATABASE_URL=None,
        ALLOW_OFFLINE_MOCK_REGISTRATION=True,
        LIVEKIT_URL="wss://test.livekit.cloud",
        LIVEKIT_API_KEY="lk_test_key",
        LIVEKIT_API_SECRET=secret,
    )

    def override_db():
        yield None

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: fake_sip
    app.dependency_overrides[get_worker_coordinator] = lambda: fake_worker
    app.dependency_overrides[get_push_dispatcher] = lambda: fake_push

    with TestClient(app) as client:
        yield client, fake_sip, fake_worker, fake_push, test_settings

    app.dependency_overrides.clear()
    clear_dev_devices()
    clear_dev_call_stores()
    clear_dev_internet_stores()


def _register(client: TestClient, name: str) -> dict:
    res = client.post(
        "/v1/devices/register",
        json={"installation_id": f"inst-{name}-{uuid.uuid4()}", "display_name": name},
    )
    assert res.status_code == 200
    return res.json()


def test_internet_call_full_lifecycle_role_tokens_dual_consent_and_cleanup(internet_call_client):
    client, fake_sip, fake_worker, fake_push, settings = internet_call_client
    caller = _register(client, "CallerA")
    peer = _register(client, "PeerB")
    intruder = _register(client, "IntruderC")

    c_headers = {"Authorization": f"Bearer {caller['device_token']}"}
    p_headers = {"Authorization": f"Bearer {peer['device_token']}"}
    i_headers = {"Authorization": f"Bearer {intruder['device_token']}"}

    # 1. Cannot invite self
    self_res = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": caller["invite_code"]},
        headers=c_headers,
    )
    assert self_res.status_code == 400

    # 2. Unknown invite code -> 404
    unk_res = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": "TB-ZZZZ-ZZZZ"},
        headers=c_headers,
    )
    assert unk_res.status_code == 404

    # 3. Create invitation with idempotency key
    inv_res = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": peer["invite_code"], "my_language": "ta-IN", "other_language": "te-IN"},
        headers={**c_headers, "Idempotency-Key": "idem-invite-1"},
    )
    assert inv_res.status_code == 200
    body = inv_res.json()
    inv_id = body["invitation"]["id"]
    call_id = body["session"]["id"]

    assert body["idempotent_replay"] is False
    assert body["session"]["call_type"] == "internet"
    assert body["session"]["status"] == "waiting_for_app"  # Never marked active yet!
    assert body["session"]["pstn_room_name"] is None
    assert body["app_room_token"]["room_name"].endswith("-app")
    assert len(fake_push.sent_signals) == 1
    assert fake_push.sent_signals[0].call_type == "internet"

    # Idempotent replay preserves invite & call IDs without double signal
    replay = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": peer["invite_code"], "my_language": "ta-IN", "other_language": "te-IN"},
        headers={**c_headers, "Idempotency-Key": "idem-invite-1"},
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["invitation"]["id"] == inv_id
    assert len(fake_push.sent_signals) == 1

    # 4. Recipient sees incoming invite; third party does not
    pending_peer = client.get("/v1/internet-calls/invitations/pending", headers=p_headers).json()
    assert len(pending_peer["incoming"]) == 1
    assert pending_peer["incoming"][0]["id"] == inv_id
    pending_intruder = client.get("/v1/internet-calls/invitations/pending", headers=i_headers).json()
    assert pending_intruder["incoming"] == []

    # 5. Caller and Intruder CANNOT accept recipient's invite (403)
    assert client.post(f"/v1/internet-calls/invitations/{inv_id}/accept", headers=c_headers).status_code == 403
    assert client.post(f"/v1/internet-calls/invitations/{inv_id}/accept", headers=i_headers).status_code == 403

    # 6. Recipient accepts -> status moves to 'connecting' (still NOT active!) and issues -peer token ONLY
    acc_res = client.post(f"/v1/internet-calls/invitations/{inv_id}/accept", headers=p_headers)
    assert acc_res.status_code == 200
    acc_body = acc_res.json()
    assert acc_body["session"]["status"] == "connecting"
    assert acc_body["peer_room_token"]["room_name"].endswith("-peer")
    assert len(fake_worker.started_calls) == 1

    # Verify JWT claims scope strictly (-app vs -peer)
    verifier = api.TokenVerifier(settings.LIVEKIT_API_KEY, settings.LIVEKIT_API_SECRET)
    c_claims = verifier.verify(body["app_room_token"]["token"])
    p_claims = verifier.verify(acc_body["peer_room_token"]["token"])
    assert c_claims.video.room == f"tb-call-{call_id}-app"
    assert p_claims.video.room == f"tb-call-{call_id}-peer"

    # Duplicate acceptance by same recipient rejected (one-time invite!)
    assert client.post(f"/v1/internet-calls/invitations/{inv_id}/accept", headers=p_headers).status_code == 410

    # Intruder cannot mint token or inspect call (403)
    assert client.post(f"/v1/internet-calls/{call_id}/token", headers=i_headers).status_code == 403
    assert client.get(f"/v1/internet-calls/{call_id}", headers=i_headers).status_code == 403

    # 7. Trusted LiveKit connection state: false /connected WITHOUT joining LiveKit is REJECTED (409)!
    assert client.post(f"/v1/internet-calls/{call_id}/connected", headers=c_headers).status_code == 409

    # Register caller in -app room on LiveKit server -> /connected succeeds for caller, remains 'connecting'
    app_room = f"tb-call-{call_id}-app"
    peer_room = f"tb-call-{call_id}-peer"
    fake_sip.add_room_participant(app_room, caller["id"])

    # 3rd-party or peer attempting /connected while NOT in -peer room is REJECTED (409)
    fake_sip.add_room_participant(peer_room, intruder["id"])
    assert client.post(f"/v1/internet-calls/{call_id}/connected", headers=p_headers).status_code == 409

    c_conn = client.post(f"/v1/internet-calls/{call_id}/connected", headers=c_headers)
    assert c_conn.status_code == 200
    assert c_conn.json()["status"] == "connecting"

    # Cannot enable translation before both connected (409)
    assert (
        client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers).status_code
        == 409
    )

    # Peer joins -peer room -> /connected verifies LiveKit presence and activates call!
    fake_sip.add_room_participant(peer_room, peer["id"])
    p_conn = client.post(f"/v1/internet-calls/{call_id}/connected", headers=p_headers)
    assert p_conn.status_code == 200
    assert p_conn.json()["status"] == "active"

    # 8. Dual AI consent required before enabling translated mode
    assert (
        client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers).status_code
        == 400
    )
    cons_c = client.post(f"/v1/internet-calls/{call_id}/consent", json={"consented": True}, headers=c_headers)
    assert cons_c.status_code == 200
    assert cons_c.json()["both_consented"] is False

    # Still blocked until peer also consents!
    assert (
        client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers).status_code
        == 400
    )
    cons_p = client.post(f"/v1/internet-calls/{call_id}/consent", json={"consented": True}, headers=p_headers)
    assert cons_p.status_code == 200
    assert cons_p.json()["both_consented"] is True

    # 9. Both consented + worker ready -> translated mode succeeds!
    mode_on = client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers)
    assert mode_on.status_code == 200
    assert mode_on.json()["session"]["mode"] == "translated"

    # Pause back to passthrough
    mode_off = client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "passthrough"}, headers=p_headers)
    assert mode_off.status_code == 200
    assert mode_off.json()["session"]["mode"] == "passthrough"

    # 10. End call tears down BOTH -app and -peer rooms + stops worker
    end_res = client.post(f"/v1/internet-calls/{call_id}/end", headers=c_headers)
    assert end_res.status_code == 200
    assert end_res.json()["session"]["status"] == "ended"
    assert uuid.UUID(call_id) in fake_worker.stopped_calls
    assert any(r[0].endswith("-app") and r[1].endswith("-peer") for r in fake_sip.disconnected_rooms)
    assert any(e.event_type == "internet_invite_accepted" for e in _dev_events)


def test_internet_call_worker_not_ready_fails_closed_and_worker_secret_enforced(internet_call_client):
    client, fake_sip, fake_worker, _, settings = internet_call_client
    fake_worker.auto_ready = False  # Starts in 'starting' instead of 'ready'

    caller = _register(client, "CallerA")
    peer = _register(client, "PeerB")
    c_headers = {"Authorization": f"Bearer {caller['device_token']}"}
    p_headers = {"Authorization": f"Bearer {peer['device_token']}"}

    inv_res = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": peer["invite_code"]},
        headers=c_headers,
    ).json()
    inv_id = inv_res["invitation"]["id"]
    call_id = inv_res["session"]["id"]

    client.post(f"/v1/internet-calls/invitations/{inv_id}/accept", headers=p_headers)
    fake_sip.add_room_participant(f"tb-call-{call_id}-app", caller["id"])
    fake_sip.add_room_participant(f"tb-call-{call_id}-peer", peer["id"])
    client.post(f"/v1/internet-calls/{call_id}/connected", headers=c_headers)
    client.post(f"/v1/internet-calls/{call_id}/connected", headers=p_headers)
    client.post(f"/v1/internet-calls/{call_id}/consent", json={"consented": True}, headers=c_headers)
    client.post(f"/v1/internet-calls/{call_id}/consent", json={"consented": True}, headers=p_headers)

    # Worker still 'starting' -> must fail closed 503 and stay passthrough!
    fail_mode = client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers)
    assert fail_mode.status_code == 503

    # Device auth secret and cross-session worker tokens MUST be rejected (401)
    assert (
        client.post(
            f"/v1/internet-calls/{call_id}/worker-status",
            json={"worker_status": "ready"},
            headers={"X-TalkBridge-Worker-Secret": get_device_secret(settings)},
        ).status_code
        == 401
    )
    other_session_tok = create_worker_session_token(uuid.uuid4(), get_worker_secret(settings))
    assert (
        client.post(
            f"/v1/internet-calls/{call_id}/worker-status",
            json={"worker_status": "ready"},
            headers={"Authorization": f"Bearer {other_session_tok}"},
        ).status_code
        == 401
    )

    # Session-scoped tb_wrk token marks worker ready -> translated mode now succeeds!
    session_tok = create_worker_session_token(uuid.UUID(call_id), get_worker_secret(settings))
    ok_worker = client.post(
        f"/v1/internet-calls/{call_id}/worker-status",
        json={"worker_status": "ready", "pstn_consent_played": True, "translation_ready": True, "pid": 4321},
        headers={"Authorization": f"Bearer {session_tok}"},
    )
    assert ok_worker.status_code == 200
    assert ok_worker.json()["worker_status"] == "ready"

    ok_mode = client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers)
    assert ok_mode.status_code == 200
    assert ok_mode.json()["session"]["mode"] == "translated"
    assert (uuid.UUID(call_id), "translated", True) in fake_worker.mode_commands

    # Revoking consent by peer immediately forces passthrough on worker & backend!
    revoke = client.post(f"/v1/internet-calls/{call_id}/consent", json={"consented": False}, headers=p_headers)
    assert revoke.status_code == 200
    assert revoke.json()["both_consented"] is False
    assert revoke.json()["session"]["mode"] == "passthrough"
    assert (uuid.UUID(call_id), "passthrough", False) in fake_worker.mode_commands

    # Re-grant consent, then test worker rejecting mode sync -> fails closed 503
    client.post(f"/v1/internet-calls/{call_id}/consent", json={"consented": True}, headers=p_headers)
    fake_worker.fail_mode_sync = True
    sync_fail = client.post(f"/v1/internet-calls/{call_id}/mode", json={"mode": "translated"}, headers=c_headers)
    assert sync_fail.status_code == 503
    assert client.get(f"/v1/internet-calls/{call_id}", headers=c_headers).json()["mode"] == "passthrough"


def test_internet_invitation_expiry_decline_and_cancel(internet_call_client):
    client, _, _, _, _ = internet_call_client
    caller = _register(client, "CallerA")
    peer = _register(client, "PeerB")
    c_headers = {"Authorization": f"Bearer {caller['device_token']}"}
    p_headers = {"Authorization": f"Bearer {peer['device_token']}"}

    # Case 1: Expiry auto-marks expired and blocks late acceptance (410)
    inv1 = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": peer["invite_code"]},
        headers=c_headers,
    ).json()
    inv1_id = inv1["invitation"]["id"]
    _dev_invitations[inv1_id].expires_at = datetime.now(UTC) - timedelta(seconds=5)

    assert client.post(f"/v1/internet-calls/invitations/{inv1_id}/accept", headers=p_headers).status_code == 410
    assert client.get("/v1/internet-calls/invitations/pending", headers=p_headers).json()["incoming"] == []

    # Case 2: Decline frees both caller & peer cleanly
    inv2 = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": peer["invite_code"]},
        headers=c_headers,
    ).json()
    inv2_id = inv2["invitation"]["id"]
    dec_res = client.post(f"/v1/internet-calls/invitations/{inv2_id}/decline", headers=p_headers)
    assert dec_res.status_code == 200
    assert dec_res.json()["invitation"]["status"] == "declined"
    assert dec_res.json()["session"]["status"] == "ended"

    # Case 3: Caller cancels before peer answers
    inv3 = client.post(
        "/v1/internet-calls/invitations",
        json={"recipient_invite_code": peer["invite_code"]},
        headers=c_headers,
    ).json()
    inv3_id = inv3["invitation"]["id"]
    can_res = client.post(f"/v1/internet-calls/invitations/{inv3_id}/cancel", headers=c_headers)
    assert can_res.status_code == 200
    assert can_res.json()["invitation"]["status"] == "cancelled"
    assert can_res.json()["session"]["status"] == "ended"
