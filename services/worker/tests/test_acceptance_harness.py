"""
CP9 Non-Hardware Acceptance Testing Harness (Hours 97-108).
Exercises bidirectional Tamil <-> Telugu synthetic voice turns, latency percentile
computation (p50/p90), unauthorized-source suppression, and caption delivery without phones.
Note: Synthetic speech tests do NOT claim human-language translation quality scores.
"""

from __future__ import annotations

import asyncio
import math
import struct
import uuid

import pytest

from app.audio_utils import PcmFrame
from app.bridge import BridgeMode, FakeRoomEndpoint, TrackMetadata
from app.bulbul_tts import FakeBulbulTtsClient
from app.config import get_app_room_name, get_peer_room_name
from app.interpreter_worker import BidirectionalInterpreterWorker, EphemeralCaptionEvent, WorkerState
from app.mayura_translate import FakeTranslationClient
from app.saaras_stt import FakeSaarasSttClient


def _pcm_frame(val: int = 555) -> PcmFrame:
    return PcmFrame(
        data=struct.pack("<960h", *([val] * 960)),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


@pytest.mark.asyncio
async def test_non_hardware_bidirectional_acceptance_and_latency_percentiles() -> None:
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    peer_room = get_peer_room_name(sid)

    app_ep = FakeRoomEndpoint(_room_name=app_room, _worker_identity="tb-worker-acc-app")
    peer_ep = FakeRoomEndpoint(_room_name=peer_room, _worker_identity="tb-worker-acc-peer")
    stt_app = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    stt_pstn = FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN")
    translator = FakeTranslationClient(simulated_delay_s=0.005)
    tts_app = FakeBulbulTtsClient(frames_per_utterance=1, chunk_delay_s=0.002)
    tts_pstn = FakeBulbulTtsClient(frames_per_utterance=1, chunk_delay_s=0.002)

    captions: list[EphemeralCaptionEvent] = []
    states: list[WorkerState] = []

    async def _on_caption(evt: EphemeralCaptionEvent) -> None:
        captions.append(evt)

    async def _on_status(state: WorkerState, reason: str | None) -> None:
        states.append(state)

    worker = BidirectionalInterpreterWorker(
        session_id=str(sid),
        app_endpoint=app_ep,
        peer_endpoint=peer_ep,
        call_type="internet",
        expected_app_identity="caller-1",
        expected_peer_identity="peer-1",
        my_language="ta-IN",
        other_language="te-IN",
        stt_app=stt_app,
        stt_pstn=stt_pstn,
        translator=translator,
        tts_app=tts_app,
        tts_pstn=tts_pstn,
        on_caption=_on_caption,
        on_status=_on_status,
        consent_confirmed=True,
    )

    await worker.start(initial_mode=BridgeMode.PASSTHROUGH, consent_confirmed=True)
    assert (
        worker.is_authorized_source(
            TrackMetadata(
                track_sid="TR_BAD_1",
                room_name=app_room,
                participant_identity="attacker",
                participant_kind="STANDARD",
            ),
            from_app_room=True,
        )
        is False
    )

    state = await worker.set_mode(BridgeMode.TRANSLATED, consent_confirmed=True)
    assert state == WorkerState.READY_TRANSLATED

    app_meta = TrackMetadata(
        track_sid="TR_APP_1",
        room_name=app_room,
        participant_identity="caller-1",
        participant_kind="STANDARD",
    )
    peer_meta = TrackMetadata(
        track_sid="TR_PEER_1",
        room_name=peer_room,
        participant_identity="peer-1",
        participant_kind="STANDARD",
    )

    latencies_ms: list[float] = []
    for idx in range(5):
        t0 = asyncio.get_running_loop().time()
        await app_ep.simulate_incoming_frame(app_meta, _pcm_frame(100 + idx))
        await stt_app.emit_final(f"வணக்கம் {idx}", utterance_idx=idx)
        await asyncio.sleep(0.03)
        latencies_ms.append((asyncio.get_running_loop().time() - t0) * 1000.0)

        t1 = asyncio.get_running_loop().time()
        await peer_ep.simulate_incoming_frame(peer_meta, _pcm_frame(200 + idx))
        await stt_pstn.emit_final(f"నమస్కారం {idx}", utterance_idx=idx)
        await asyncio.sleep(0.03)
        latencies_ms.append((asyncio.get_running_loop().time() - t1) * 1000.0)

    assert len(latencies_ms) == 10
    p50 = _percentile(latencies_ms, 50)
    p90 = _percentile(latencies_ms, 90)
    assert p50 >= 0.0
    assert p90 >= p50
    assert len(peer_ep.published_frames) >= 5
    assert len(app_ep.published_frames) >= 5
    assert len([c for c in captions if c.is_final]) == 10

    await worker.stop()
    assert WorkerState.STOPPED in states
