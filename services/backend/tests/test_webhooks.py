"""
Unit tests for LiveKit and Exotel verified webhook ingestion (Sprint 4 Checkpoint 3).
Verifies cryptographic signature validation, fail-closed behaviour, replay protection,
duplicate idempotency, terminal state protection, and sanitized metadata persistence.
"""

import hashlib
import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from livekit import api

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import app
from app.models.call import CallSession
from app.services.call_session_service import (
    _dev_events,
    clear_dev_call_stores,
    register_dev_call_session,
)
from app.services.webhook_service import _dev_webhook_events, clear_dev_webhook_stores

LK_KEY = "lk_webhook_key"
LK_SECRET = "lk_webhook_secret_must_be_at_least_32_bytes_long"
EXO_TOKEN = "exotel-shared-webhook-secret-token"


@pytest.fixture
def webhook_client():
    clear_dev_call_stores()
    clear_dev_webhook_stores()
    settings = Settings(
        ENVIRONMENT="development",
        DATABASE_URL=None,
        LIVEKIT_API_KEY=LK_KEY,
        LIVEKIT_API_SECRET=LK_SECRET,
        EXOTEL_WEBHOOK_TOKEN=EXO_TOKEN,
    )

    def override_db():
        yield None

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        yield client, settings

    app.dependency_overrides.clear()
    clear_dev_call_stores()
    clear_dev_webhook_stores()


def _sign_livekit_body(body_dict: dict, api_key: str = LK_KEY, api_secret: str = LK_SECRET) -> tuple[str, str]:
    raw_body = json.dumps(body_dict, separators=(",", ":"))
    sha = hashlib.sha256(raw_body.encode("utf-8")).digest()
    import base64

    sha_b64 = base64.b64encode(sha).decode("utf-8")
    jwt_token = api.AccessToken(api_key, api_secret).with_sha256(sha_b64).to_jwt()
    return raw_body, jwt_token


def _create_session(status_val: str = "connecting", provider_call_id: str = "SCL_TEST_1") -> CallSession:
    sid = uuid.uuid4()
    sess = CallSession(
        id=sid,
        device_id=uuid.uuid4(),
        direction="outgoing",
        status=status_val,
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        callee_e164="+919876543210",
        app_room_name=f"tb-call-{sid}-app",
        pstn_room_name=f"tb-call-{sid}-pstn",
        sip_participant_identity="sip-callee",
        provider_call_id=provider_call_id,
    )
    register_dev_call_session(sess)
    return sess


def test_livekit_webhook_rejects_missing_or_tampered_signature_and_fails_closed(webhook_client):
    """LiveKit webhook fails 401 on missing/tampered signature and 503 when credentials unset."""
    client, settings = webhook_client
    sess = _create_session()
    payload = {"event": "room_started", "id": "EV_1", "room": {"name": sess.pstn_room_name}}
    raw_body, token = _sign_livekit_body(payload)

    # Missing Authorization header
    assert client.post("/v1/webhooks/livekit", content=raw_body).status_code == 401

    # Tampered body with valid signature for original body
    tampered_body = raw_body.replace("room_started", "room_finished")
    assert (
        client.post(
            "/v1/webhooks/livekit",
            content=tampered_body,
            headers={"Authorization": token},
        ).status_code
        == 401
    )

    # Fail closed when LiveKit secret missing
    settings.LIVEKIT_API_SECRET = None
    assert (
        client.post(
            "/v1/webhooks/livekit",
            content=raw_body,
            headers={"Authorization": token},
        ).status_code
        == 503
    )


def test_livekit_webhook_replay_protection_rejects_stale_timestamp(webhook_client):
    """Events older than the replay window are rejected with 401."""
    client, _ = webhook_client
    sess = _create_session()
    stale_ts = int(time.time()) - 600
    payload = {
        "event": "participant_joined",
        "id": "EV_STALE",
        "createdAt": stale_ts,
        "room": {"name": sess.pstn_room_name},
    }
    raw_body, token = _sign_livekit_body(payload)
    res = client.post("/v1/webhooks/livekit", content=raw_body, headers={"Authorization": token})
    assert res.status_code == 401


def test_livekit_sip_call_status_lifecycle_idempotency_and_terminal_guard(webhook_client):
    """Authoritative SIP active status activates call; duplicates and out-of-order late events are safe."""
    client, _ = webhook_client
    sess = _create_session(status_val="connecting")

    # 1. Ringing event
    p_ring = {
        "event": "participant_joined",
        "id": "EV_RING_1",
        "createdAt": int(time.time()),
        "room": {"name": sess.pstn_room_name},
        "participant": {"identity": "sip-callee", "kind": "SIP", "attributes": {"sip.callStatus": "ringing"}},
    }
    raw_ring, tok_ring = _sign_livekit_body(p_ring)
    r1 = client.post("/v1/webhooks/livekit", content=raw_ring, headers={"Authorization": tok_ring})
    assert r1.status_code == 200
    assert r1.json()["status"] == "processed"
    assert sess.status == "ringing"
    assert sess.answered_at is None

    # 2. Active event -> transitions to active and records answered_at
    p_active = {
        "event": "participant_attributes_changed",
        "id": "EV_ACT_1",
        "createdAt": int(time.time()),
        "room": {"name": sess.pstn_room_name},
        "participant": {"identity": "sip-callee", "kind": "SIP", "attributes": {"sip.callStatus": "active"}},
    }
    raw_act, tok_act = _sign_livekit_body(p_active)
    r2 = client.post("/v1/webhooks/livekit", content=raw_act, headers={"Authorization": tok_act})
    assert r2.status_code == 200
    assert r2.json()["status"] == "processed"
    assert sess.status == "active"
    assert sess.answered_at is not None

    # 3. Duplicate EV_ACT_1 ignored cleanly
    r2_dup = client.post("/v1/webhooks/livekit", content=raw_act, headers={"Authorization": tok_act})
    assert r2_dup.status_code == 200
    assert r2_dup.json()["status"] == "duplicate_ignored"

    # 4. Hangup event -> ended
    p_hang = {
        "event": "participant_left",
        "id": "EV_HANG_1",
        "createdAt": int(time.time()),
        "room": {"name": sess.pstn_room_name},
        "participant": {"identity": "sip-callee", "kind": "SIP", "attributes": {"sip.callStatus": "hangup"}},
    }
    raw_hang, tok_hang = _sign_livekit_body(p_hang)
    r3 = client.post("/v1/webhooks/livekit", content=raw_hang, headers={"Authorization": tok_hang})
    assert r3.status_code == 200
    assert sess.status == "ended"
    assert sess.ended_at is not None

    # 5. Late out-of-order ringing after ended MUST NOT resurrect call
    p_late = {
        "event": "participant_joined",
        "id": "EV_LATE_RING",
        "createdAt": int(time.time()),
        "room": {"name": sess.pstn_room_name},
        "participant": {"identity": "sip-callee", "kind": "SIP", "attributes": {"sip.callStatus": "ringing"}},
    }
    raw_late, tok_late = _sign_livekit_body(p_late)
    r4 = client.post("/v1/webhooks/livekit", content=raw_late, headers={"Authorization": tok_late})
    assert r4.status_code == 200
    assert r4.json()["status"] == "ignored"
    assert sess.status == "ended"
    assert len(_dev_webhook_events) == 4


def test_exotel_webhook_auth_https_and_status_mapping(webhook_client):
    """Exotel webhook validates shared token, enforces HTTPS in production, and maps statuses safely."""
    client, settings = webhook_client
    sess = _create_session(status_val="connecting", provider_call_id="EXO_SID_100")

    # Missing auth -> 401
    assert client.post("/v1/webhooks/exotel", data={"CallSid": "EXO_SID_100", "Status": "ringing"}).status_code == 401

    # Valid form-urlencoded callback with Bearer token -> ringing
    res1 = client.post(
        "/v1/webhooks/exotel",
        data={"CallSid": "EXO_SID_100", "Status": "ringing", "Direction": "outbound-api"},
        headers={"Authorization": f"Bearer {EXO_TOKEN}"},
    )
    assert res1.status_code == 200
    assert res1.json()["status"] == "processed"
    assert sess.status == "ringing"

    # Duplicate Exotel callback -> duplicate_ignored
    res1_dup = client.post(
        "/v1/webhooks/exotel",
        data={"CallSid": "EXO_SID_100", "Status": "ringing", "Direction": "outbound-api"},
        headers={"Authorization": f"Bearer {EXO_TOKEN}"},
    )
    assert res1_dup.status_code == 200
    assert res1_dup.json()["status"] == "duplicate_ignored"

    # Exotel 'completed' maps to DB-valid 'ended' (never 'completed')
    res2 = client.post(
        "/v1/webhooks/exotel",
        data={"CallSid": "EXO_SID_100", "Status": "completed"},
        headers={"Authorization": f"Bearer {EXO_TOKEN}"},
    )
    assert res2.status_code == 200
    assert sess.status == "ended"
    assert sess.end_reason == "exotel_completed"

    # Production mode rejects plain HTTP without HTTPS
    settings.ENVIRONMENT = "production"
    res_http = client.post(
        "/v1/webhooks/exotel",
        data={"CallSid": "EXO_SID_100", "Status": "busy"},
        headers={"Authorization": f"Bearer {EXO_TOKEN}"},
    )
    assert res_http.status_code == 403

    # Verify stored events contain NO audio/transcripts/secrets
    serialized = str([e.event_metadata for e in _dev_events])
    assert EXO_TOKEN not in serialized
    assert LK_SECRET not in serialized


def _create_internet_session(status_val: str = "connecting") -> CallSession:
    sid = uuid.uuid4()
    caller_id = uuid.uuid4()
    peer_id = uuid.uuid4()
    sess = CallSession(
        id=sid,
        device_id=caller_id,
        peer_device_id=peer_id,
        call_type="internet",
        direction="outgoing",
        status=status_val,
        mode="passthrough",
        my_language="ta-IN",
        other_language="te-IN",
        callee_e164="",
        app_room_name=f"tb-call-{sid}-app",
        peer_room_name=f"tb-call-{sid}-peer",
        pstn_room_name=f"tb-call-{sid}-peer",
    )
    register_dev_call_session(sess)
    return sess


def test_livekit_internet_call_participant_reconciliation_and_disconnect(webhook_client):
    """Internet call webhooks reconcile -app/-peer joins, reject spoofed/3rd-party participants, and end on leave/room_finished."""
    client, _ = webhook_client
    sess = _create_internet_session(status_val="connecting")

    # 1. Unauthorized 3rd-party identity in -app room must not mark caller connected or activate
    p_intruder = {
        "event": "participant_joined",
        "id": "EV_NET_INTRUDER",
        "createdAt": int(time.time()),
        "room": {"name": sess.app_room_name},
        "participant": {"identity": str(uuid.uuid4()), "kind": "STANDARD"},
    }
    raw_intr, tok_intr = _sign_livekit_body(p_intruder)
    r_intr = client.post("/v1/webhooks/livekit", content=raw_intr, headers={"Authorization": tok_intr})
    assert r_intr.status_code == 200
    assert sess.status == "connecting"
    assert sess.caller_webrtc_connected_at is None
    assert sess.peer_webrtc_connected_at is None

    # 2. Caller joins -app room -> still connecting until peer joins -peer room
    p_caller = {
        "event": "participant_joined",
        "id": "EV_NET_CALLER",
        "createdAt": int(time.time()),
        "room": {"name": sess.app_room_name},
        "participant": {"identity": str(sess.device_id), "kind": "STANDARD"},
    }
    raw_c, tok_c = _sign_livekit_body(p_caller)
    r_c = client.post("/v1/webhooks/livekit", content=raw_c, headers={"Authorization": tok_c})
    assert r_c.status_code == 200
    assert sess.caller_webrtc_connected_at is not None
    assert sess.peer_webrtc_connected_at is None
    assert sess.status == "connecting"

    # 3. Peer joins -peer room -> transitions connecting -> active
    p_peer = {
        "event": "participant_joined",
        "id": "EV_NET_PEER",
        "createdAt": int(time.time()),
        "room": {"name": sess.peer_room_name},
        "participant": {"identity": str(sess.peer_device_id), "kind": "STANDARD"},
    }
    raw_p, tok_p = _sign_livekit_body(p_peer)
    r_p = client.post("/v1/webhooks/livekit", content=raw_p, headers={"Authorization": tok_p})
    assert r_p.status_code == 200
    assert sess.peer_webrtc_connected_at is not None
    assert sess.status == "active"

    # 4. Peer leaves -peer room -> ends session
    p_left = {
        "event": "participant_left",
        "id": "EV_NET_LEFT",
        "createdAt": int(time.time()),
        "room": {"name": sess.peer_room_name},
        "participant": {"identity": str(sess.peer_device_id), "kind": "STANDARD"},
    }
    raw_l, tok_l = _sign_livekit_body(p_left)
    r_l = client.post("/v1/webhooks/livekit", content=raw_l, headers={"Authorization": tok_l})
    assert r_l.status_code == 200
    assert sess.status == "ended"
    assert sess.end_reason == "peer_disconnected"


def test_livekit_internet_call_room_finished_ends_session_and_stops_worker(webhook_client):
    """room_finished on an active internet call ends session and stops the managed worker."""
    from app.services.worker_manager import FakeWorkerCoordinator, get_worker_coordinator

    client, _ = webhook_client
    sess = _create_internet_session(status_val="active")

    fake_coord = FakeWorkerCoordinator()
    fake_coord.mark_worker_ready(call_id=sess.id)
    app.dependency_overrides[get_worker_coordinator] = lambda: fake_coord

    p_fin = {
        "event": "room_finished",
        "id": "EV_NET_ROOM_FIN",
        "createdAt": int(time.time()),
        "room": {"name": sess.app_room_name},
    }
    raw_f, tok_f = _sign_livekit_body(p_fin)
    r_f = client.post("/v1/webhooks/livekit", content=raw_f, headers={"Authorization": tok_f})
    assert r_f.status_code == 200
    assert sess.status == "ended"
    assert sess.end_reason == "livekit_room_finished"
    assert sess.id in fake_coord.stopped_calls
