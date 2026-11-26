"""
Comprehensive integration tests for BidirectionalInterpreterWorker (Sprint 5 Checkpoints 5 & 6).
Verifies concurrent Tamil <-> Telugu translation, reverse language pair, partial vs final caption
handling, zero raw audio leak in TRANSLATED mode, mode switching, fail-closed gating,
single-direction error resilience, teardown cancellation, and privacy-preserving metrics.
"""

import asyncio
import struct
import uuid

from app.audio_utils import PcmFrame
from app.bridge import BridgeMode, FakeRoomEndpoint, TrackMetadata
from app.bulbul_tts import FakeBulbulTtsClient, TtsError
from app.config import get_app_room_name, get_pstn_room_name
from app.interpreter_worker import (
    BidirectionalInterpreterWorker,
    EphemeralCaptionEvent,
    WorkerState,
)
from app.mayura_translate import FakeTranslationClient, TranslationError, TranslationErrorCode
from app.saaras_stt import FakeSaarasSttClient


def _pcm_frame(val: int = 777) -> PcmFrame:
    return PcmFrame(
        data=struct.pack("<960h", *([val] * 960)),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )


async def test_bidirectional_tamil_telugu_interpretation_and_no_raw_audio_leak():
    """Tests full concurrent Direction A (ta->te) and Direction B (te->ta) with zero raw passthrough leak."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)

    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")
    stt_app = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    stt_pstn = FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN")
    translator = FakeTranslationClient(simulated_delay_s=0.01)
    tts_app = FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.005)
    tts_pstn = FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.005)

    captions: list[EphemeralCaptionEvent] = []

    async def on_caption(ev: EphemeralCaptionEvent) -> None:
        captions.append(ev)

    worker = BidirectionalInterpreterWorker(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        expected_app_identity="device-1",
        expected_pstn_identity="sip-1",
        my_language="ta-IN",
        other_language="te-IN",
        stt_app=stt_app,
        stt_pstn=stt_pstn,
        translator=translator,
        tts_app=tts_app,
        tts_pstn=tts_pstn,
        on_caption=on_caption,
        consent_confirmed=True,
    )

    await worker.start(initial_mode=BridgeMode.TRANSLATED, consent_confirmed=True)
    assert worker.state == WorkerState.READY_TRANSLATED

    # Feed raw frames from App & PSTN rooms -> must feed STT ONLY, NEVER passthrough!
    raw_app_marker = _pcm_frame(12345)
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="device-1", participant_kind="STANDARD", track_sid="T1"),
        raw_app_marker,
    )
    await pstn_ep.simulate_incoming_frame(
        TrackMetadata(room_name=pstn_room, participant_identity="sip-1", participant_kind="SIP", track_sid="T2"),
        _pcm_frame(23456),
    )
    # Unauthorized self-echo & intruder must be rejected
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="worker-app", participant_kind="AGENT", track_sid="T3"),
        raw_app_marker,
    )
    assert worker.rejected_unauthorized_frames == 1
    assert worker.forwarded_passthrough_frames == 0
    assert len(stt_app.received_frames) == 1
    assert len(stt_pstn.received_frames) == 1

    # Partial transcripts -> ephemeral caption ONLY, zero translation/TTS
    await stt_app.emit_partial("நான்", utterance_idx=0)
    await asyncio.sleep(0.02)
    assert len(translator.calls) == 0
    assert len(pstn_ep.published_frames) == 0

    # Concurrent finalized utterances in both directions
    await asyncio.gather(
        stt_app.emit_final("நான் வருகிறேன்", utterance_idx=0),
        stt_pstn.emit_final("నేను వస్తున్నాను", utterance_idx=0),
    )
    for _ in range(40):
        if len(pstn_ep.published_frames) >= 2 and len(app_ep.published_frames) >= 2:
            break
        await asyncio.sleep(0.01)

    assert len(pstn_ep.published_frames) == 2
    assert len(app_ep.published_frames) == 2
    assert all(f.data != raw_app_marker.data for f in pstn_ep.published_frames)
    assert tts_app.synthesized_utterances == [("app_to_pstn:0", "te-IN")]
    assert tts_pstn.synthesized_utterances == [("pstn_to_app:0", "ta-IN")]
    assert any(c.is_final and c.direction == "app_to_pstn" for c in captions)
    assert any(c.is_final and c.direction == "pstn_to_app" for c in captions)

    summary = worker.metrics.summary()
    assert summary["utterances_completed"]["app_to_pstn"] == 1
    assert summary["utterances_completed"]["pstn_to_app"] == 1
    assert summary["latency_ms"]["end_to_end_p50"] is not None

    await worker.stop()
    assert worker.state == WorkerState.STOPPED
    assert stt_app.stopped is True
    assert stt_pstn.stopped is True
    assert translator.closed is True


async def test_reverse_language_pair_mode_switch_and_fail_closed_behavior():
    """Tests reverse te-IN <-> ta-IN, mode transitions passthrough<->translated, and fail-closed safety."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)
    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")

    # 1. Fail-closed when translator components are missing
    unwired_worker = BidirectionalInterpreterWorker(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        expected_app_identity="device-2",
        my_language="te-IN",
        other_language="ta-IN",
    )
    await unwired_worker.start(initial_mode=BridgeMode.PASSTHROUGH)
    assert unwired_worker.state == WorkerState.READY_PASSTHROUGH

    # Passthrough works before translation activated
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="device-2", participant_kind="STANDARD", track_sid="T1"),
        _pcm_frame(111),
    )
    await asyncio.sleep(0.03)
    assert len(pstn_ep.published_frames) == 1

    # Activating TRANSLATED without pipeline MUST fail closed and mute raw audio
    state = await unwired_worker.set_mode(BridgeMode.TRANSLATED, consent_confirmed=True)
    assert state == WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED
    await app_ep.simulate_incoming_frame(
        TrackMetadata(room_name=app_room, participant_identity="device-2", participant_kind="STANDARD", track_sid="T1"),
        _pcm_frame(222),
    )
    await asyncio.sleep(0.03)
    assert len(pstn_ep.published_frames) == 1  # No extra raw frame leaked!
    assert unwired_worker.metrics.utterances_dropped_fail_closed == 1
    await unwired_worker.stop()

    # 2. Fail-closed when consent_confirmed is False even when pipeline is wired
    app_ep2 = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep2 = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")
    wired = BidirectionalInterpreterWorker(
        app_endpoint=app_ep2,
        pstn_endpoint=pstn_ep2,
        expected_app_identity="device-2",
        my_language="te-IN",
        other_language="ta-IN",
        stt_app=FakeSaarasSttClient(direction="app_to_pstn", language_code="te-IN"),
        stt_pstn=FakeSaarasSttClient(direction="pstn_to_app", language_code="ta-IN"),
        translator=FakeTranslationClient(),
        tts_app=FakeBulbulTtsClient(frames_per_utterance=1),
        tts_pstn=FakeBulbulTtsClient(frames_per_utterance=1),
        consent_confirmed=False,
    )
    await wired.start(initial_mode=BridgeMode.TRANSLATED, consent_confirmed=False)
    assert wired.state == WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED

    # Confirm consent -> activates READY_TRANSLATED -> pause returns to READY_PASSTHROUGH
    assert await wired.set_mode(BridgeMode.TRANSLATED, consent_confirmed=True) == WorkerState.READY_TRANSLATED
    assert await wired.set_mode(BridgeMode.PASSTHROUGH) == WorkerState.READY_PASSTHROUGH
    await wired.stop()


async def test_single_direction_failure_does_not_crash_opposite_direction():
    """If one direction hits a provider TTS/translate error, the opposite direction keeps working cleanly."""
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)
    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")

    stt_app = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    stt_pstn = FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN")

    worker = BidirectionalInterpreterWorker(
        app_endpoint=app_ep,
        pstn_endpoint=pstn_ep,
        expected_app_identity="device-3",
        expected_pstn_identity="sip-3",
        stt_app=stt_app,
        stt_pstn=stt_pstn,
        translator=FakeTranslationClient(),
        tts_app=FakeBulbulTtsClient(fail_with=TtsError("TTS_DOWN", "Simulated direction A TTS failure")),
        tts_pstn=FakeBulbulTtsClient(frames_per_utterance=2, chunk_delay_s=0.002),
        consent_confirmed=True,
    )
    await worker.start(initial_mode=BridgeMode.TRANSLATED, consent_confirmed=True)

    await stt_app.emit_final("நான் வருகிறேன்", utterance_idx=0)
    await stt_pstn.emit_final("నేను వస్తున్నాను", utterance_idx=0)

    for _ in range(40):
        if len(app_ep.published_frames) >= 2:
            break
        await asyncio.sleep(0.01)

    assert len(pstn_ep.published_frames) == 0
    assert len(app_ep.published_frames) == 2
    assert worker.metrics.provider_errors["tts"] == 1
    assert worker.metrics.utterances_completed["pstn_to_app"] == 1
    await worker.stop()

    # Verify translation error path too without crashing
    app_ep_e = FakeRoomEndpoint(_room_name=app_room, _worker_identity="worker-app")
    pstn_ep_e = FakeRoomEndpoint(_room_name=pstn_room, _worker_identity="worker-pstn")
    stt_a = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    stt_p = FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN")
    worker_err = BidirectionalInterpreterWorker(
        app_endpoint=app_ep_e,
        pstn_endpoint=pstn_ep_e,
        expected_app_identity="device-3",
        stt_app=stt_a,
        stt_pstn=stt_p,
        translator=FakeTranslationClient(fail_with=TranslationError(TranslationErrorCode.TIMEOUT, "timeout")),
        tts_app=FakeBulbulTtsClient(),
        tts_pstn=FakeBulbulTtsClient(),
        consent_confirmed=True,
    )
    await worker_err.start(initial_mode=BridgeMode.TRANSLATED, consent_confirmed=True)
    await stt_a.emit_final("வணக்கம்", utterance_idx=0)
    await asyncio.sleep(0.05)
    assert worker_err.metrics.provider_errors["translate"] == 1
    await worker_err.stop()
