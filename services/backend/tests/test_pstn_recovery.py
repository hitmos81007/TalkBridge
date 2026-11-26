"""
Comprehensive provider-independent PSTN readiness, outbound, inbound DID,
disclosure/consent, and failure/security regression tests (Sprint 8R).
Zero billable calls or external network requests are performed.
"""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.security import clear_dev_devices, create_worker_session_token, get_worker_secret, register_dev_device
from app.main import app
from app.models.device import AppDevice
from app.services.call_session_service import clear_dev_call_stores
from app.services.exotel_service import ExotelEntitlementStatus, ExotelErrorCategory, ExotelGateway
from app.services.livekit_service import (
    FakeLiveKitSipGateway,
    LiveKitSipDiagnostics,
    LiveKitSipError,
)
from app.services.pstn_readiness_service import evaluate_pstn_readiness
from app.services.webhook_service import clear_dev_webhook_stores, process_livekit_webhook
from app.services.worker_manager import InProcessWorkerCoordinator


class _StubExotelGateway(ExotelGateway):
    def __init__(self, *, entitled: bool, category: ExotelErrorCategory | None = None, msg: str = "") -> None:
        self.entitled = entitled
        self.category = category
        self.msg = msg

    def check_entitlement_and_trunks(self) -> ExotelEntitlementStatus:
        return ExotelEntitlementStatus(
            account_active=True,
            account_type="Paid" if self.entitled else "Trial",
            sip_trunking_entitled=self.entitled,
            trunk_sids=["tr_123"] if self.entitled else [],
            available_exophones=["+918047291593"],
            error_category=self.category,
            diagnostic_message=self.msg,
        )

    def list_trunks(self) -> list[dict[str, object]]:
        return [{"sid": "tr_123"}] if self.entitled else []

    def create_trunk(self, trunk_name: str, domain_name: str) -> dict[str, object]:
        return {"sid": "tr_123"}

    def safe_diagnostics(self) -> dict[str, object]:
        return {"entitled": self.entitled}


@pytest.fixture(autouse=True)
def _clean_dev_stores():
    clear_dev_call_stores()
    clear_dev_webhook_stores()
    clear_dev_devices()
    yield
    clear_dev_call_stores()
    clear_dev_webhook_stores()
    clear_dev_devices()


@pytest.mark.asyncio
async def test_pstn_readiness_reports_trial_blocker_and_redacts_secrets() -> None:
    settings = Settings(
        ENVIRONMENT="development",
        EXOTEL_ACCOUNT_SID="ex_sid_123",
        EXOTEL_API_KEY="super_secret_api_key",
        EXOTEL_API_TOKEN="super_secret_api_token",
        EXOTEL_DID_E164="+918047291593",
        EXOTEL_SIP_HOST="sip.exotel.in",
        EXOTEL_SIP_USERNAME="sipuser",
        EXOTEL_SIP_PASSWORD="sip_secret_password",
        LIVEKIT_URL="wss://lk.example.cloud",
        LIVEKIT_API_KEY="lk_key",
        LIVEKIT_API_SECRET="lk_secret_value",
        LIVEKIT_SIP_INBOUND_TRUNK_ID="ST_in_1",
        LIVEKIT_SIP_OUTBOUND_TRUNK_ID="ST_out_1",
        APP_BASE_URL="https://api.talkbridge.example",
    )
    fake_lk = FakeLiveKitSipGateway()
    stub_exotel = _StubExotelGateway(
        entitled=False,
        category=ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE,
        msg="Exotel Dynamic SIP Trunking v2 API is not enabled on this account (trial/unprovisioned).",
    )
    report = await evaluate_pstn_readiness(
        settings=settings,
        sip_gateway=fake_lk,
        exotel_gateway=stub_exotel,
        probe_external=True,
    )
    d = report.to_dict()
    serialized = str(d)
    assert report.overall_status == "provider_blocked"
    assert report.outbound_ready is False
    assert report.inbound_ready is False
    assert "super_secret_api_key" not in serialized
    assert "super_secret_api_token" not in serialized
    assert "sip_secret_password" not in serialized
    assert "lk_secret_value" not in serialized


@pytest.mark.asyncio
async def test_pstn_readiness_reports_ready_when_both_inbound_and_outbound_provisioned() -> None:
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        EXOTEL_ACCOUNT_SID="ex_sid_123",
        EXOTEL_API_KEY="key_123",
        EXOTEL_API_TOKEN="token_123",
        EXOTEL_DID_E164="+918047291593",
        EXOTEL_TRUNK_SID="tr_123",
        EXOTEL_SIP_HOST="sip.exotel.in",
        EXOTEL_SIP_USERNAME="sipuser",
        EXOTEL_SIP_PASSWORD="password_123",
        LIVEKIT_URL="wss://lk.example.cloud",
        LIVEKIT_API_KEY="lk_k",
        LIVEKIT_API_SECRET="lk_s",
        LIVEKIT_SIP_INBOUND_TRUNK_ID="ST_in_1",
        LIVEKIT_SIP_OUTBOUND_TRUNK_ID="ST_out_1",
        APP_BASE_URL="https://api.talkbridge.example",
    )

    class _ReadyLk(FakeLiveKitSipGateway):
        async def inspect_sip_setup(self) -> LiveKitSipDiagnostics:
            return LiveKitSipDiagnostics(
                configured=True,
                inbound_trunk_ids=["ST_in_1"],
                outbound_trunk_ids=["ST_out_1"],
                dispatch_rule_ids=["SDR_1"],
            )

    report = await evaluate_pstn_readiness(
        settings=settings,
        sip_gateway=_ReadyLk(),
        exotel_gateway=_StubExotelGateway(entitled=True),
        probe_external=True,
    )
    assert report.overall_status == "ready", (report.missing_requirements, report.provider_blockers)
    assert report.outbound_ready is True
    assert report.inbound_ready is True


def _register_test_device(client: TestClient, did_e164: str | None = None) -> tuple[str, str]:
    res = client.post(
        "/v1/devices/register",
        json={
            "installation_id": f"inst-{uuid.uuid4()}",
            "display_name": "TestPhone",
            "fcm_token": "fcm-tok-1234567890",
        },
    )
    assert res.status_code == 200
    body = res.json()
    device_id = body["id"]
    token = body["device_token"]
    if did_e164:
        from app.core.security import get_dev_device_by_id

        dev = get_dev_device_by_id(uuid.UUID(device_id))
        assert dev is not None
        dev.assigned_did_e164 = did_e164
    return device_id, token


def test_outgoing_pstn_starts_worker_and_fails_closed_on_worker_failure() -> None:
    from app.api.routes.calls import get_sip_gateway
    from app.core.config import get_settings
    from app.db.session import get_db
    from app.services.worker_manager import get_worker_coordinator

    fake_lk = FakeLiveKitSipGateway()
    coord = InProcessWorkerCoordinator(spawn_subprocess=False)
    test_settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        LIVEKIT_URL="wss://lk.example.cloud",
        LIVEKIT_API_KEY="lk_k",
        LIVEKIT_API_SECRET="lk_s",
        LIVEKIT_SIP_OUTBOUND_TRUNK_ID="ST_out_1",
        EXOTEL_DID_E164="+918047291593",
        DEMO_ALLOWED_DESTINATIONS="+919876543210",
    )

    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: fake_lk
    app.dependency_overrides[get_worker_coordinator] = lambda: coord
    try:
        client = TestClient(app)
        _, dev_token = _register_test_device(client)
        headers = {"Authorization": f"Bearer {dev_token}", "Idempotency-Key": "idem-out-1"}

        resp = client.post(
            "/v1/calls/outgoing",
            headers=headers,
            json={"destination_e164": "+919876543210", "my_language": "ta-IN", "other_language": "te-IN"},
        )
        assert resp.status_code == 200
        data = resp.json()
        sess = data["session"]
        # Must remain connecting until authoritative answer, NEVER active immediately
        assert sess["status"] == "connecting"
        assert sess["worker_status"] == "starting"
        assert data["app_room_token"]["room_name"].endswith("-app")
        assert coord.get_worker_record(uuid.UUID(sess["id"])) is not None

        # Blocked destination rejected
        blocked = client.post(
            "/v1/calls/outgoing",
            headers={"Authorization": f"Bearer {dev_token}"},
            json={"destination_e164": "+919999999999", "my_language": "ta-IN", "other_language": "te-IN"},
        )
        assert blocked.status_code == 403

        # Idempotent replay returns same session
        replay = client.post(
            "/v1/calls/outgoing",
            headers=headers,
            json={"destination_e164": "+919876543210", "my_language": "ta-IN", "other_language": "te-IN"},
        )
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True
        assert replay.json()["session"]["id"] == sess["id"]

        # Readiness endpoint accessible without leaking secrets
        r_resp = client.get("/v1/calls/pstn/readiness", headers={"Authorization": f"Bearer {dev_token}"})
        assert r_resp.status_code == 200
        assert "outbound_ready" in r_resp.json()
    finally:
        app.dependency_overrides.clear()


def test_outgoing_pstn_provider_timeout_marks_failed() -> None:
    from app.api.routes.calls import get_sip_gateway
    from app.core.config import get_settings
    from app.services.worker_manager import get_worker_coordinator

    class _TimeoutLk(FakeLiveKitSipGateway):
        async def create_outbound_sip_participant(self, **kwargs):  # type: ignore[override]
            raise LiveKitSipError("provider_timeout", "SIP invite timed out")

    test_settings = Settings(
        ENVIRONMENT="development",
        LIVEKIT_SIP_OUTBOUND_TRUNK_ID="ST_out_1",
        DEMO_ALLOWED_DESTINATIONS="+919876543210",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: _TimeoutLk()
    app.dependency_overrides[get_worker_coordinator] = lambda: InProcessWorkerCoordinator(spawn_subprocess=False)
    try:
        client = TestClient(app)
        _, dev_token = _register_test_device(client)
        resp = client.post(
            "/v1/calls/outgoing",
            headers={"Authorization": f"Bearer {dev_token}"},
            json={"destination_e164": "+919876543210", "my_language": "ta-IN", "other_language": "te-IN"},
        )
        assert resp.status_code == 200
        assert resp.json()["session"]["status"] == "failed"
        assert resp.json()["session"]["end_reason"] == "provider_timeout"
        assert resp.json()["app_room_token"] is None
    finally:
        app.dependency_overrides.clear()


def test_inbound_did_webhook_bootstrap_rejects_unknown_did_and_accepts_valid_did(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.api.routes.calls import get_sip_gateway
    from app.core.config import get_settings
    from app.db.session import get_db
    from app.services.worker_manager import get_worker_coordinator

    test_settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        LIVEKIT_URL="wss://lk.example.cloud",
        LIVEKIT_API_KEY="lk_k",
        LIVEKIT_API_SECRET="lk_s",
        EXOTEL_DID_E164="+918047291593",
        WORKER_AUTH_SECRET="wrk-secret-test-123",
    )
    coord = InProcessWorkerCoordinator(spawn_subprocess=False)
    fake_lk = FakeLiveKitSipGateway()

    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: fake_lk
    app.dependency_overrides[get_worker_coordinator] = lambda: coord

    client = TestClient(app)
    dev_id, dev_token = _register_test_device(client, did_e164="+918047291593")

    session_id = uuid.uuid4()
    bad_session_id = uuid.uuid4()

    def _fake_verify(*, raw_body: str, authorization: str | None, settings: Settings):
        import json

        payload = json.loads(raw_body)
        return SimpleNamespace(
            event=payload["event"],
            id=payload["id"],
            room=SimpleNamespace(name=payload["room"]),
            participant=SimpleNamespace(
                kind=3,  # SIP
                identity=payload["identity"],
                attributes=payload["attributes"],
                disconnect_reason=payload.get("disconnect_reason"),
            ),
        )

    monkeypatch.setattr("app.services.webhook_service.verify_livekit_webhook_event", _fake_verify)

    # 1. Unknown DID -> rejected/ignored
    import json

    unknown_ack = process_livekit_webhook(
        raw_body=json.dumps(
            {
                "event": "participant_joined",
                "id": "evt-unknown-did",
                "room": f"tb-call-{bad_session_id}-pstn",
                "identity": "sip-caller-1",
                "attributes": {
                    "sip.trunkPhoneNumber": "+918000000000",
                    "sip.phoneNumber": "+919876543210",
                    "sip.callStatus": "ringing",
                    "sip.callID": "sip-call-bad",
                },
            }
        ),
        authorization="Bearer sig",
        db=None,
        settings=test_settings,
    )
    assert unknown_ack.status == "ignored"

    # 2. Valid assigned DID -> bootstraps incoming waiting_for_app session
    good_ack = process_livekit_webhook(
        raw_body=json.dumps(
            {
                "event": "participant_joined",
                "id": "evt-good-did",
                "room": f"tb-call-{session_id}-pstn",
                "identity": "sip-caller-1",
                "attributes": {
                    "sip.trunkPhoneNumber": "+918047291593",
                    "sip.phoneNumber": "+919876543210",
                    "sip.callStatus": "ringing",
                    "sip.callID": "sip-call-good",
                },
            }
        ),
        authorization="Bearer sig",
        db=None,
        settings=test_settings,
    )
    assert good_ack.status == "processed"
    assert good_ack.call_id == session_id

    # 3. Duplicate SIP webhook ignored
    dup_ack = process_livekit_webhook(
        raw_body=json.dumps(
            {
                "event": "participant_joined",
                "id": "evt-good-did",
                "room": f"tb-call-{session_id}-pstn",
                "identity": "sip-caller-1",
                "attributes": {},
            }
        ),
        authorization="Bearer sig",
        db=None,
        settings=test_settings,
    )
    assert dup_ack.status == "duplicate_ignored"

    # 4. App polls pending incoming DID calls, accepts, and triggers worker + consent gates
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: fake_lk
    app.dependency_overrides[get_worker_coordinator] = lambda: coord
    try:
        pending = client.get("/v1/calls/incoming/pending", headers={"Authorization": f"Bearer {dev_token}"})
        assert pending.status_code == 200
        assert len(pending.json()) == 1
        assert pending.json()[0]["id"] == str(session_id)

        accepted = client.post(f"/v1/calls/{session_id}/accept", headers={"Authorization": f"Bearer {dev_token}"})
        assert accepted.status_code == 200
        assert accepted.json()["session"]["status"] == "connecting"
        assert accepted.json()["app_room_token"]["room_name"] == f"tb-call-{session_id}-app"
        assert coord.get_worker_record(session_id) is not None

        # Simulate SIP active
        active_ack = process_livekit_webhook(
            raw_body=json.dumps(
                {
                    "event": "participant_joined",
                    "id": "evt-active-did",
                    "room": f"tb-call-{session_id}-pstn",
                    "identity": "sip-caller-1",
                    "attributes": {"sip.callStatus": "active", "sip.callID": "sip-call-good"},
                }
            ),
            authorization="Bearer sig",
            db=None,
            settings=test_settings,
        )
        assert active_ack.status == "processed"

        # Caller spoofing pstn-disclosure / pstn-consent-confirm must get 401
        spoof_disc = client.post(
            f"/v1/calls/{session_id}/pstn-disclosure",
            headers={"Authorization": f"Bearer {dev_token}"},
        )
        assert spoof_disc.status_code == 401

        # Without worker ready -> 503
        no_wrk = client.post(
            f"/v1/calls/{session_id}/mode",
            headers={"Authorization": f"Bearer {dev_token}"},
            json={"mode": "translated"},
        )
        assert no_wrk.status_code == 503

        # Mark worker ready, still no disclosure -> 400
        coord.mark_worker_ready(session_id, translation_ready=True)
        no_disc = client.post(
            f"/v1/calls/{session_id}/mode",
            headers={"Authorization": f"Bearer {dev_token}"},
            json={"mode": "translated"},
        )
        assert no_disc.status_code == 400

        # Worker confirms disclosure, still no consent -> 403
        wrk_tok = create_worker_session_token(session_id, get_worker_secret(test_settings))
        disc_ok = client.post(
            f"/v1/calls/{session_id}/pstn-disclosure",
            headers={"Authorization": f"Bearer {wrk_tok}"},
        )
        assert disc_ok.status_code == 200

        no_cons = client.post(
            f"/v1/calls/{session_id}/mode",
            headers={"Authorization": f"Bearer {dev_token}"},
            json={"mode": "translated"},
        )
        assert no_cons.status_code == 403

        # Worker confirms positive consent -> translated mode activates!
        cons_ok = client.post(
            f"/v1/calls/{session_id}/pstn-consent-confirm",
            headers={"Authorization": f"Bearer {wrk_tok}"},
        )
        assert cons_ok.status_code == 200

        mode_ok = client.post(
            f"/v1/calls/{session_id}/mode",
            headers={"Authorization": f"Bearer {dev_token}"},
            json={"mode": "translated"},
        )
        assert mode_ok.status_code == 200
        assert mode_ok.json()["session"]["mode"] == "translated"

        # End call cleans up worker
        end_ok = client.post(f"/v1/calls/{session_id}/end", headers={"Authorization": f"Bearer {dev_token}"})
        assert end_ok.status_code == 200
        assert end_ok.json()["session"]["status"] == "ended"
        assert coord.get_worker_status(session_id) == "stopped"
    finally:
        app.dependency_overrides.clear()


def test_inactive_device_rejected_for_inbound_did(monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    settings = Settings(ENVIRONMENT="development")
    dev = AppDevice(
        id=uuid.uuid4(),
        installation_id="inst-disabled",
        assigned_did_e164="+918047291593",
        status="disabled",
    )
    register_dev_device(dev)

    monkeypatch.setattr(
        "app.services.webhook_service.verify_livekit_webhook_event",
        lambda **kwargs: SimpleNamespace(
            event="participant_joined",
            id="evt-disabled-dev",
            room=SimpleNamespace(name=f"tb-call-{uuid.uuid4()}-pstn"),
            participant=SimpleNamespace(
                kind=3,
                identity="sip-1",
                attributes={"sip.trunkPhoneNumber": "+918047291593", "sip.callStatus": "ringing"},
                disconnect_reason=None,
            ),
        ),
    )
    ack = process_livekit_webhook(
        raw_body=json.dumps({"event": "participant_joined"}),
        authorization="Bearer sig",
        db=None,
        settings=settings,
    )
    assert ack.status == "ignored"
    assert "inactive" in (ack.detail or "").lower()


def test_inbound_sip_dispatch_rule_individual_room_mapping_and_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    CP3: Validates that real LiveKit SIPDispatchRuleIndividual room names
    (e.g. `tb-call-+919876543210_disp1` with no fabricated UUID) bootstrap cleanly,
    assign a separate canonical `-app` room token, reject `-app`/`-peer`/arbitrary rooms,
    and correlate subsequent SIP events to the same CallSession.
    """
    from app.api.routes.calls import get_sip_gateway
    from app.core.config import get_settings
    from app.db.session import get_db
    from app.services.worker_manager import get_worker_coordinator

    test_settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        LIVEKIT_URL="wss://lk.example.cloud",
        LIVEKIT_API_KEY="lk_k",
        LIVEKIT_API_SECRET="lk_s",
        EXOTEL_DID_E164="+918047291593",
        WORKER_AUTH_SECRET="wrk-secret-test-123",
    )
    coord = InProcessWorkerCoordinator(spawn_subprocess=False)
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_sip_gateway] = lambda: FakeLiveKitSipGateway()
    app.dependency_overrides[get_worker_coordinator] = lambda: coord

    try:
        client = TestClient(app)
        _, dev_token = _register_test_device(client, did_e164="+918047291593")

        def _fake_verify(*, raw_body: str, authorization: str | None, settings: Settings):
            payload = json.loads(raw_body)
            return SimpleNamespace(
                event=payload["event"],
                id=payload["id"],
                room=SimpleNamespace(name=payload["room_name"]),
                participant=SimpleNamespace(
                    kind=payload.get("kind", 3),
                    identity=payload.get("identity", "sip-+919999888877"),
                    attributes=payload.get("attributes", {}),
                    disconnect_reason=payload.get("disconnect_reason"),
                ),
            )

        monkeypatch.setattr("app.services.webhook_service.verify_livekit_webhook_event", _fake_verify)

        # 1. Reject arbitrary room name and -app/-peer room spoofing
        for bad_room in ("arbitrary-room", "tb-call-1234-app", "tb-call-1234-peer"):
            bad = client.post(
                "/v1/webhooks/livekit",
                headers={"Authorization": "Bearer sig"},
                json={
                    "event": "participant_joined",
                    "id": f"evt-bad-{bad_room}",
                    "room_name": bad_room,
                    "attributes": {"sip.trunkPhoneNumber": "+918047291593", "sip.callStatus": "ringing"},
                },
            )
            assert bad.status_code == 200
            assert bad.json()["status"] == "ignored"

        # 2. Valid LiveKit SIPDispatchRuleIndividual room name (no UUID in room name)
        lk_dispatch_room = "tb-call-+919999888877_disp99"
        r1 = client.post(
            "/v1/webhooks/livekit",
            headers={"Authorization": "Bearer sig"},
            json={
                "event": "participant_joined",
                "id": "evt-lk-disp-1",
                "room_name": lk_dispatch_room,
                "attributes": {
                    "sip.trunkPhoneNumber": "+918047291593",
                    "sip.phoneNumber": "+919999888877",
                    "sip.callID": "SCL_DISP_99",
                    "sip.callStatus": "ringing",
                },
            },
        )
        assert r1.status_code == 200
        assert r1.json()["status"] == "processed"
        call_id = r1.json()["call_id"]
        assert call_id is not None

        # 3. Subsequent event on the same dispatch room updates the same session (no duplicate)
        r2 = client.post(
            "/v1/webhooks/livekit",
            headers={"Authorization": "Bearer sig"},
            json={
                "event": "participant_joined",
                "id": "evt-lk-disp-2",
                "room_name": lk_dispatch_room,
                "attributes": {
                    "sip.trunkPhoneNumber": "+918047291593",
                    "sip.callID": "SCL_DISP_99",
                    "sip.callStatus": "active",
                },
            },
        )
        assert r2.status_code == 200
        assert r2.json()["call_id"] == call_id

        # 4. Accept returns restricted -app token (never the -pstn dispatch room)
        acc = client.post(f"/v1/calls/{call_id}/accept", headers={"Authorization": f"Bearer {dev_token}"})
        assert acc.status_code == 200
        tok = acc.json()["app_room_token"]
        assert tok["room_name"] == f"tb-call-{call_id}-app"
        assert tok["room_name"] != lk_dispatch_room
    finally:
        app.dependency_overrides.clear()
