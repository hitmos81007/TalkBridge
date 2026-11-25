"""
Tests for isolated Two-Room Passthrough Audio Bridge (Sprint 4 Checkpoint 4).
Verifies room isolation, token scoping, self-echo & 3rd-party rejection, bidirectional
passthrough routing, fail-closed TRANSLATED enforcement, and clean hang-up teardown.
"""

import asyncio
import struct
import uuid

import jwt
import pytest

from app.audio_utils import PcmFrame
from app.bridge import (
    BridgeMode,
    FakeRoomEndpoint,
    TrackMetadata,
    TwoRoomPassthroughBridge,
)
from app.config import (
    WorkerSettings,
    get_app_room_name,
    get_pstn_room_name,
    mint_worker_room_token,
    validate_isolated_room_pair,
)


def _synthetic_20ms_frame(sample_value: int = 1234) -> PcmFrame:
    samples = [sample_value] * 960
    return PcmFrame(
        data=struct.pack("<960h", *samples),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )


def test_worker_tokens_strictly_scoped_to_separate_rooms():
    """Worker mints distinct least-privilege tokens for -app and -pstn rooms."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)
    validate_isolated_room_pair(app_room, pstn_room)

    secret = "worker-test-secret-must-be-at-least-32-bytes"
    tok_app = mint_worker_room_token(
        api_key="lk_key",
        api_secret=secret,
        room_name=app_room,
        worker_identity="worker-app",
    )
    tok_pstn = mint_worker_room_token(
        api_key="lk_key",
        api_secret=secret,
        room_name=pstn_room,
        worker_identity="worker-pstn",
    )

    dec_app = jwt.decode(tok_app, secret, algorithms=["HS256"], options={"verify_aud": False})
    dec_pstn = jwt.decode(tok_pstn, secret, algorithms=["HS256"], options={"verify_aud": False})

    assert dec_app["video"]["room"] == app_room
    assert dec_app["video"]["canPublishData"] is True
    assert dec_pstn["video"]["room"] == pstn_room
    assert dec_pstn["video"]["canPublishData"] is False
    assert dec_app["sub"] != dec_pstn["sub"]

    with pytest.raises(ValueError, match="Security violation"):
        mint_worker_room_token(
            api_key="lk_key",
            api_secret=secret,
            room_name="merged-room",
            worker_identity="worker-x",
        )


def test_bridge_rejects_same_room_or_same_worker_identity():
    """Two-room bridge refuses merged rooms or shared worker identities."""
    sid = uuid.uuid4()
    app_ep = FakeRoomEndpoint(_room_name=get_app_room_name(sid), _worker_identity="same-id")
    pstn_ep = FakeRoomEndpoint(_room_name=get_pstn_room_name(sid), _worker_identity="same-id")

    with pytest.raises(ValueError, match="distinct"):
        TwoRoomPassthroughBridge(
            app_endpoint=app_ep,
            pstn_endpoint=pstn_ep,
            expected_app_identity="device-1",
        )


async def test_bidirectional_passthrough_routing_and_echo_isolation():
    """App audio goes ONLY to PSTN room; PSTN audio goes ONLY to App room; worker echo & 3rd parties rejected."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)

    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")
    bridge = TwoRoomPassthroughBridge(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        expected_app_identity="device-uuid-1",
        expected_pstn_identity="sip-callee-1",
    )

    await bridge.start(initial_mode=BridgeMode.PASSTHROUGH)
    assert app_ep.is_connected is True
    assert pstn_ep.is_connected is True

    app_frame = _synthetic_20ms_frame(1111)
    pstn_frame = _synthetic_20ms_frame(2222)

    # 1. Authorized App frame -> forwarded to PSTN ONLY
    await app_ep.simulate_incoming_frame(
        TrackMetadata(
            room_name=app_room, participant_identity="device-uuid-1", participant_kind="STANDARD", track_sid="T1"
        ),
        app_frame,
    )
    # 2. Authorized PSTN frame -> forwarded to App ONLY
    await pstn_ep.simulate_incoming_frame(
        TrackMetadata(room_name=pstn_room, participant_identity="sip-callee-1", participant_kind="SIP", track_sid="T2"),
        pstn_frame,
    )
    # 3. Worker self-echo frame & unauthorized 3rd party -> rejected
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="worker-app", participant_kind="AGENT", track_sid="T3"),
        app_frame,
    )
    await pstn_ep.simulate_incoming_frame(
        TrackMetadata(
            room_name=pstn_room, participant_identity="intruder", participant_kind="STANDARD", track_sid="T4"
        ),
        pstn_frame,
    )

    await asyncio.sleep(0.05)

    assert len(pstn_ep.published_frames) == 1
    assert pstn_ep.published_frames[0].data == app_frame.data
    assert len(app_ep.published_frames) == 1
    assert app_ep.published_frames[0].data == pstn_frame.data
    assert bridge.forwarded_app_to_pstn_frames == 1
    assert bridge.forwarded_pstn_to_app_frames == 1
    assert bridge.rejected_unauthorized_frames == 2

    await bridge.stop()
    assert app_ep.is_connected is False
    assert pstn_ep.is_connected is False


async def test_translated_mode_fails_closed_and_halts_raw_passthrough():
    """When mode switches to TRANSLATED without translator worker, raw audio NEVER leaks across rooms."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)
    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")

    bridge = TwoRoomPassthroughBridge(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        expected_app_identity="device-1",
        expected_pstn_identity="sip-1",
        translator_available=False,
    )
    await bridge.start(initial_mode=BridgeMode.PASSTHROUGH)

    # Switch to TRANSLATED -> fail closed because Sarvam pipeline is not enabled in Sprint 4
    bridge.set_mode(BridgeMode.TRANSLATED)

    frame = _synthetic_20ms_frame(3333)
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="device-1", participant_kind="STANDARD", track_sid="T1"),
        frame,
    )
    await pstn_ep.simulate_incoming_frame(
        TrackMetadata(room_name=pstn_room, participant_identity="sip-1", participant_kind="SIP", track_sid="T2"),
        frame,
    )
    await asyncio.sleep(0.05)

    assert len(pstn_ep.published_frames) == 0
    assert len(app_ep.published_frames) == 0
    assert bridge.dropped_translated_fail_closed_frames == 2

    await bridge.stop()


async def test_room_disconnect_tears_down_both_rooms_and_blocks_post_stop_frames():
    """If either room disconnects, the bridge stops cleanly, clears buffers, and ignores late frames."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)
    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")

    bridge = TwoRoomPassthroughBridge(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        expected_app_identity="device-1",
        expected_pstn_identity="sip-1",
    )
    await bridge.start()

    # PSTN leg hangs up -> triggers disconnect event
    await pstn_ep.simulate_disconnect_event()
    await asyncio.sleep(0.02)

    assert bridge.is_running is False
    assert bridge.mode == BridgeMode.STOPPED
    assert app_ep.is_connected is False
    assert pstn_ep.is_connected is False

    # Late frame after stop does not forward
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="device-1", participant_kind="STANDARD", track_sid="T1"),
        _synthetic_20ms_frame(4444),
    )
    await asyncio.sleep(0.02)
    assert len(pstn_ep.published_frames) == 0


def test_worker_settings_safe_summary_redacts_secrets():
    settings = WorkerSettings(
        livekit_url="wss://test.livekit.cloud",
        livekit_api_key="super-secret-key",
        livekit_api_secret="super-secret-secret",
    )
    summary = str(settings.safe_summary())
    assert "super-secret-key" not in summary
    assert "super-secret-secret" not in summary
