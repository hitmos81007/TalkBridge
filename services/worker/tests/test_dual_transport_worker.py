"""
Tests for dual transport worker support (-app <-> -peer for Internet Call
and -app <-> -pstn for Regular Number), PSTN consent notice playback hook,
and clean LiveKitRoomEndpoint disconnect teardown ordering (FFI cleanup fix).
"""

from __future__ import annotations

import asyncio
import struct
import uuid
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest

from app.audio_utils import PcmFrame
from app.bridge import BridgeMode, FakeRoomEndpoint, LiveKitRoomEndpoint, TrackMetadata
from app.bulbul_tts import FakeBulbulTtsClient
from app.config import (
    get_app_room_name,
    get_peer_room_name,
    get_pstn_room_name,
    mint_worker_room_token,
    validate_isolated_room_pair,
)
from app.interpreter_worker import BidirectionalInterpreterWorker, WorkerState
from app.mayura_translate import FakeTranslationClient
from app.saaras_stt import FakeSaarasSttClient


def _frame(val: int = 500) -> PcmFrame:
    return PcmFrame(
        data=struct.pack("<960h", *([val] * 960)),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )


def test_peer_room_isolation_and_data_channel_grants():
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    peer_room = get_peer_room_name(sid)
    pstn_room = get_pstn_room_name(sid)

    validate_isolated_room_pair(app_room, peer_room)
    validate_isolated_room_pair(app_room, pstn_room)

    with pytest.raises(ValueError):
        validate_isolated_room_pair(app_room, app_room)

    secret = "worker-test-secret-must-be-at-least-32-bytes"
    tok_peer = mint_worker_room_token(
        api_key="lk_key",
        api_secret=secret,
        room_name=peer_room,
        worker_identity="worker-peer-1",
    )
    decoded = jwt.decode(tok_peer, secret, algorithms=["HS256"], options={"verify_aud": False})
    assert decoded["video"]["room"] == peer_room
    assert decoded["video"]["canPublishData"] is True


async def test_internet_peer_worker_bidirectional_translation_and_passthrough():
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    peer_room = get_peer_room_name(sid)

    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    peer_ep = FakeRoomEndpoint(_room_name=peer_room, _worker_identity="worker-peer")
    stt_app = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    stt_peer = FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN")
    translator = FakeTranslationClient(simulated_delay_s=0.005)
    tts_app = FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.002)
    tts_peer = FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.002)

    worker = BidirectionalInterpreterWorker(
        app_endpoint=app_ep,
        peer_endpoint=peer_ep,
        call_type="internet",
        expected_app_identity="caller-dev-1",
        expected_peer_identity="peer-dev-2",
        my_language="ta-IN",
        other_language="te-IN",
        stt_app=stt_app,
        stt_pstn=stt_peer,
        translator=translator,
        tts_app=tts_app,
        tts_pstn=tts_peer,
        consent_confirmed=True,
    )

    # Starts in PASSTHROUGH safely
    await worker.start(initial_mode=BridgeMode.PASSTHROUGH, consent_confirmed=True)
    assert worker.state == WorkerState.READY_PASSTHROUGH

    # Peer STANDARD participant audio passes cleanly in passthrough, AGENT/self echo rejected
    await peer_ep.simulate_incoming_frame(
        TrackMetadata(
            room_name=peer_room, participant_identity="peer-dev-2", participant_kind="STANDARD", track_sid="TP"
        ),
        _frame(444),
    )
    await peer_ep.simulate_incoming_frame(
        TrackMetadata(
            room_name=peer_room, participant_identity="worker-peer", participant_kind="AGENT", track_sid="TW"
        ),
        _frame(444),
    )
    await asyncio.sleep(0.03)
    assert worker.rejected_unauthorized_frames == 1
    assert len(app_ep.published_frames) == 1

    # Switch to TRANSLATED -> translates peer -> app & app -> peer without raw forwarding
    await worker.set_mode(BridgeMode.TRANSLATED, consent_confirmed=True)
    assert worker.state == WorkerState.READY_TRANSLATED
    await stt_app.emit_final("utt-net-1", "வணக்கம்")
    await stt_peer.emit_final("utt-net-2", "నమస్కారం")
    await asyncio.sleep(0.08)

    assert len(peer_ep.published_frames) == 2
    assert len(app_ep.published_frames) == 3  # 1 passthrough + 2 translated TTS frames
    await worker.stop()


async def test_pstn_consent_notice_playback_unlocks_consent():
    sid = uuid.uuid4()
    app_ep = FakeRoomEndpoint(_room_name=get_app_room_name(sid), _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=get_pstn_room_name(sid), _worker_identity="worker-pstn")
    stt_app = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    stt_pstn = FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN")
    tts_app = FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.002)
    tts_pstn = FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.002)

    worker = BidirectionalInterpreterWorker(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        call_type="regular_number",
        expected_app_identity="caller-dev",
        my_language="ta-IN",
        other_language="te-IN",
        stt_app=stt_app,
        stt_pstn=stt_pstn,
        translator=FakeTranslationClient(),
        tts_app=tts_app,
        tts_pstn=tts_pstn,
        consent_confirmed=False,
    )
    await worker.start(initial_mode=BridgeMode.PASSTHROUGH, consent_confirmed=False)

    # Fails closed before PSTN audible disclosure played
    st_fail = await worker.set_mode(BridgeMode.TRANSLATED)
    assert st_fail == WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED

    # Play audible disclosure into PSTN room
    played = await worker.announce_pstn_consent_notice()
    assert played is True
    assert worker.disclosure_generated is True
    assert worker.disclosure_published is True
    # Publishing TTS disclosure must NOT auto-confirm remote human consent.
    assert worker.consent_confirmed is False

    # TRANSLATED mode must remain fail-closed until positive remote consent evidence arrives.
    fail_state = await worker.set_mode(BridgeMode.TRANSLATED)
    assert fail_state == WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED

    # Record verified DTMF consent evidence -> consent_confirmed becomes True -> TRANSLATED succeeds.
    assert worker.record_remote_consent(evidence="dtmf:1") is True
    assert worker.consent_confirmed is True
    ok_state = await worker.set_mode(BridgeMode.TRANSLATED, consent_confirmed=True)
    assert ok_state == WorkerState.READY_TRANSLATED
    assert len(pstn_ep.published_frames) == 2

    st_ok = await worker.set_mode(BridgeMode.TRANSLATED)
    assert st_ok == WorkerState.READY_TRANSLATED
    await worker.stop()


async def test_livekit_room_endpoint_disconnect_order_unpublishes_before_aclose():
    """Verifies cleanup order: unpublish_track -> room.disconnect -> audio_source.aclose."""
    ep = LiveKitRoomEndpoint(
        server_url="wss://test.livekit.cloud",
        token="tok",
        room_name=get_app_room_name(uuid.uuid4()),
        worker_identity="worker-app-1",
    )
    call_order: list[str] = []

    mock_lp = MagicMock()

    async def fake_unpublish(sid: str) -> None:
        call_order.append(f"unpublish:{sid}")

    mock_lp.unpublish_track = AsyncMock(side_effect=fake_unpublish)

    mock_room = MagicMock()
    mock_room.local_participant = mock_lp

    async def fake_disconnect() -> None:
        call_order.append("room_disconnect")

    mock_room.disconnect = AsyncMock(side_effect=fake_disconnect)

    mock_source = MagicMock()

    async def fake_aclose() -> None:
        call_order.append("audio_source_aclose")

    mock_source.aclose = AsyncMock(side_effect=fake_aclose)

    ep._room = mock_room
    ep._audio_source = mock_source
    ep._published_track_sid = "TR_LOCAL_1"
    ep._connected = True

    await ep.disconnect()
    assert call_order == ["unpublish:TR_LOCAL_1", "room_disconnect", "audio_source_aclose"]
