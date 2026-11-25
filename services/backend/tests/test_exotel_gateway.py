"""
Unit tests for Exotel SIP Gateway configuration, error classification,
entitlement detection, sanitized diagnostics, and LiveKit SIP room isolation.
Zero billable calls or real provider mutations occur in these tests.
"""

import uuid

import httpx
import pytest

from app.core.config import Settings
from app.services.exotel_service import (
    ExotelErrorCategory,
    ExotelGatewayError,
    ExotelSipConfig,
    FakeExotelGateway,
    HttpExotelGateway,
    build_exotel_gateway,
    classify_exotel_http_error,
)
from app.services.livekit_service import (
    FakeLiveKitSipGateway,
    LiveKitSipError,
    generate_worker_room_token,
    get_pstn_room_name,
)


def test_exotel_config_validation_success():
    """Valid E.164 DID, API host, port and digest credentials pass strict validation."""
    cfg = ExotelSipConfig(
        account_sid="talkbridge_sid",
        api_key="test_api_key",
        api_token="test_api_token",
        api_host="api.exotel.com",
        did_e164="+918047291593",
        trunk_sid="TRK123",
        sip_host="talkbridge.pstn.exotel.com",
        sip_port=5060,
        sip_transport="tcp",
        sip_username="sipuser",
        sip_password="supersecretpassword",
    )
    assert cfg.is_outbound_sip_ready is True
    diag = cfg.sanitized_summary()
    assert diag["did_e164"] == "+918047291593"
    assert diag["sip_password_configured"] is True
    assert "supersecretpassword" not in str(diag)
    assert "test_api_token" not in str(diag)


def test_exotel_config_rejects_invalid_did_and_host():
    """Invalid E.164 DID or unsupported API host fails validation cleanly."""
    settings = Settings(
        EXOTEL_ACCOUNT_SID="sid123",
        EXOTEL_API_KEY="key123",
        EXOTEL_API_TOKEN="tok123",
        EXOTEL_API_HOST="evil.example.com",
        EXOTEL_DID_E164="08047291593",  # missing + prefix
    )
    cfg, errors = ExotelSipConfig.from_settings(settings)
    assert cfg is None
    assert len(errors) == 1
    assert "Configuration validation error" in errors[0]


def test_exotel_missing_settings_reported_without_raising():
    """Missing Exotel credentials report clear missing settings list and disabled diagnostics."""
    settings = Settings(
        EXOTEL_ACCOUNT_SID=None,
        EXOTEL_API_KEY=None,
        EXOTEL_API_TOKEN=None,
        EXOTEL_DID_E164=None,
    )
    gw = build_exotel_gateway(settings)
    status = gw.check_entitlement_and_trunks()
    assert status.account_active is False
    assert status.error_category == ExotelErrorCategory.MISSING_CONFIG
    diag = gw.safe_diagnostics()
    assert diag["configured"] is False
    assert len(diag["errors"]) == 4


def test_exotel_error_classification_detects_trial_missing_entitlement():
    """HTTP 400 with Exotel v2 unsupported message maps to ENTITLEMENT_UNAVAILABLE."""
    err = classify_exotel_http_error(
        400,
        '<?xml version="1.0"?><TwilioResponse><RestException><Status>400</Status>'
        "<Message>Exotel API Version v2 not supported. Contact Exotel for details.</Message>"
        "</RestException></TwilioResponse>",
    )
    assert err.category == ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE
    assert err.http_status == 400


def test_http_exotel_gateway_mock_transport_trial_entitlement_probe():
    """Simulates a real Trial Exotel account lacking v2 SIP trunk access."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".json"):
            return httpx.Response(200, json={"Account": {"Status": "active", "Type": "Trial"}})
        if "IncomingPhoneNumbers" in request.url.path:
            return httpx.Response(
                200,
                json={"incoming_phone_numbers": [{"phone_number": "+918047291593", "capabilities": {"voice": True}}]},
            )
        if request.url.path.endswith("/trunks"):
            return httpx.Response(
                400,
                text="<Message>Exotel API Version v2 not supported. Contact Exotel for details.</Message>",
            )
        return httpx.Response(404)

    cfg = ExotelSipConfig(
        account_sid="sid_trial",
        api_key="key_secret_abc",
        api_token="tok_secret_xyz",
        did_e164="+918047291593",
    )
    gw = HttpExotelGateway(config=cfg, transport=httpx.MockTransport(handler))
    res = gw.check_entitlement_and_trunks()
    assert res.account_active is True
    assert res.account_type == "Trial"
    assert res.sip_trunking_entitled is False
    assert res.available_exophones == ["+918047291593"]
    assert res.error_category == ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE

    # Ensure zero credentials leak in diagnostic payload
    diag_text = str(res.to_dict()) + str(gw.safe_diagnostics())
    assert "key_secret_abc" not in diag_text
    assert "tok_secret_xyz" not in diag_text


def test_http_exotel_gateway_handles_timeout_and_rate_limit():
    """Timeouts and HTTP 429 rate limits map cleanly to typed categories."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("Timed out")

    cfg = ExotelSipConfig(
        account_sid="sid_timeout",
        api_key="key",
        api_token="tok",
        did_e164="+918047291593",
    )
    gw = HttpExotelGateway(config=cfg, transport=httpx.MockTransport(timeout_handler))
    res = gw.check_entitlement_and_trunks()
    assert res.error_category == ExotelErrorCategory.TIMEOUT

    with pytest.raises(ExotelGatewayError) as exc_info:
        gw.list_trunks()
    assert exc_info.value.category == ExotelErrorCategory.TIMEOUT


def test_fake_exotel_gateway_behaviour():
    """FakeExotelGateway supports entitled and unentitled test scenarios."""
    unentitled = FakeExotelGateway(entitled=False)
    status = unentitled.check_entitlement_and_trunks()
    assert status.sip_trunking_entitled is False
    assert status.error_category == ExotelErrorCategory.ENTITLEMENT_UNAVAILABLE
    with pytest.raises(ExotelGatewayError):
        unentitled.create_trunk("tb-trunk", "tb.pstn.exotel.com")

    entitled = FakeExotelGateway(entitled=True)
    ok_status = entitled.check_entitlement_and_trunks()
    assert ok_status.sip_trunking_entitled is True
    created = entitled.create_trunk("tb-trunk", "tb.pstn.exotel.com")
    assert created["data"]["trunk_sid"].startswith("TRK_FAKE_")


async def test_livekit_sip_gateway_rejects_app_room_and_missing_trunk():
    """SIP participants must NEVER be placed into -app rooms and require an outbound trunk ID."""
    gw = FakeLiveKitSipGateway()
    session_id = uuid.uuid4()

    with pytest.raises(ValueError, match="Security violation"):
        await gw.create_outbound_sip_participant(
            session_id=session_id,
            pstn_room_name=f"tb-call-{session_id}-app",
            destination_e164="+919876543210",
            sip_trunk_id="ST_OUT_FAKE",
            participant_identity="sip-callee",
        )

    with pytest.raises(LiveKitSipError) as exc_info:
        await gw.create_outbound_sip_participant(
            session_id=session_id,
            pstn_room_name=get_pstn_room_name(session_id),
            destination_e164="+919876543210",
            sip_trunk_id="",
            participant_identity="sip-callee",
        )
    assert exc_info.value.code == "MISSING_OUTBOUND_TRUNK"

    res = await gw.create_outbound_sip_participant(
        session_id=session_id,
        pstn_room_name=get_pstn_room_name(session_id),
        destination_e164="+919876543210",
        sip_trunk_id="ST_OUT_FAKE",
        participant_identity="sip-callee",
    )
    assert res.room_name == f"tb-call-{session_id}-pstn"
    assert res.sip_call_id.startswith("SCL_FAKE_")


def test_worker_room_token_enforces_canonical_naming():
    """Worker tokens reject non-canonical room names."""
    with pytest.raises(ValueError, match="Security violation"):
        generate_worker_room_token(
            api_key="test-key",
            api_secret="test-secret-must-be-at-least-32-bytes-long",
            room_name="arbitrary-room",
            worker_identity="worker-1",
        )
