"""
Unit tests for Saaras v4 Realtime Streaming STT Client (Sprint 5 Checkpoint 2).
Uses local mock WebSocket server and deterministic fixtures; zero disk persistence.
"""

import asyncio
import json
import struct

import pytest
import websockets

from app.audio_utils import PcmFrame
from app.saaras_stt import (
    FakeSaarasSttClient,
    SaarasSttConfig,
    SaarasTranscriptEvent,
    SaarasVadEvent,
    SarvamSaarasSttClient,
    parse_saaras_server_message,
)


def _tone_frame_48k_20ms() -> PcmFrame:
    return PcmFrame(
        data=struct.pack("<960h", *([500] * 960)),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )


def test_saaras_config_validates_supported_languages_and_rate():
    cfg = SaarasSttConfig(language_code="ta-IN", sample_rate=16000)
    url = cfg.build_ws_url()
    assert "model=saaras%3Av4" in url
    assert "language_code=ta-IN" in url
    assert "sample_rate=16000" in url

    with pytest.raises(ValueError, match="Unsupported Saaras v4 source language"):
        SaarasSttConfig(language_code="fr-FR")


def test_parse_saaras_server_message_tracks_vad_partial_and_final():
    speech_ends: dict[int, float] = {}

    ev1, obj1 = parse_saaras_server_message(
        json.dumps({"event": "vad.speech_start", "utterance_idx": 0, "confidence": 0.95}),
        direction="app_to_pstn",
        default_language="ta-IN",
        speech_end_timestamps=speech_ends,
    )
    assert ev1 == "vad.speech_start"
    assert isinstance(obj1, SaarasVadEvent)

    ev2, obj2 = parse_saaras_server_message(
        json.dumps({"event": "transcript.partial", "utterance_idx": 0, "text": "வணக்கம்"}),
        direction="app_to_pstn",
        default_language="ta-IN",
        speech_end_timestamps=speech_ends,
    )
    assert ev2 == "transcript.partial"
    assert isinstance(obj2, SaarasTranscriptEvent)
    assert obj2.is_final is False
    assert obj2.text == "வணக்கம்"

    parse_saaras_server_message(
        json.dumps({"event": "vad.speech_end", "utterance_idx": 0}),
        direction="app_to_pstn",
        default_language="ta-IN",
        speech_end_timestamps=speech_ends,
    )
    ev3, obj3 = parse_saaras_server_message(
        json.dumps({"event": "transcript.final", "utterance_idx": 0, "text": "வணக்கம் நண்பரே"}),
        direction="app_to_pstn",
        default_language="ta-IN",
        speech_end_timestamps=speech_ends,
    )
    assert ev3 == "transcript.final"
    assert isinstance(obj3, SaarasTranscriptEvent)
    assert obj3.is_final is True
    assert obj3.utterance_id == "app_to_pstn:0"
    assert obj3.stt_latency_ms is not None and obj3.stt_latency_ms >= 0.0


async def test_saaras_client_streams_pcm_handles_dedup_and_reconnects(monkeypatch):
    """Tests mocked WebSocket lifecycle: 48kHz->16kHz conversion, partial/final handling, dedup & reconnect."""
    received_audio_chunks: list[bytes] = []
    connection_count = 0

    async def mock_handler(ws):
        nonlocal connection_count
        connection_count += 1

        if connection_count == 1:
            # Simulate sudden transient drop on first connection before handshake completes
            await ws.close(code=1011, reason="transient")
            return

        await ws.send(json.dumps({"event": "session.begin", "request_id": f"req-{connection_count}"}))

        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("event") == "audio_input":
                import base64

                received_audio_chunks.append(base64.b64decode(msg["audio"]))
                if len(received_audio_chunks) == 1:
                    await ws.send(json.dumps({"event": "vad.speech_start", "utterance_idx": 1}))
                    await ws.send(json.dumps({"event": "transcript.partial", "utterance_idx": 1, "text": "மீ"}))
                    await ws.send(json.dumps({"event": "vad.speech_end", "utterance_idx": 1}))
                    await ws.send(json.dumps({"event": "transcript.final", "utterance_idx": 1, "text": "మీరు"}))
                    # Duplicate final utterance_idx=1 must be ignored
                    await ws.send(json.dumps({"event": "transcript.final", "utterance_idx": 1, "text": "మీరు"}))
            elif msg.get("event") == "end":
                import contextlib

                with contextlib.suppress(Exception):
                    await ws.send(json.dumps({"event": "session.end"}))
                break

    async with websockets.serve(mock_handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        cfg = SaarasSttConfig(
            language_code="te-IN",
            sample_rate=16000,
            chunk_duration_ms=100,
            reconnect_backoff_s=0.05,
            max_reconnect_attempts=2,
        )
        monkeypatch.setattr(SaarasSttConfig, "build_ws_url", lambda _self: f"ws://127.0.0.1:{port}")

        client = SarvamSaarasSttClient(api_key="test-key", direction="pstn_to_app", config=cfg)
        events: list[SaarasTranscriptEvent] = []
        vads: list[SaarasVadEvent] = []

        async def on_tx(ev: SaarasTranscriptEvent) -> None:
            events.append(ev)

        async def on_vad(ev: SaarasVadEvent) -> None:
            vads.append(ev)

        await client.start(on_transcript=on_tx, on_vad=on_vad)
        # Push 5 frames of 48kHz x 20ms = 100ms total -> resamples to 16kHz 100ms chunk (3200 bytes)
        for _ in range(5):
            await client.push_audio_frame(_tone_frame_48k_20ms())

        for _ in range(40):
            if any(e.is_final for e in events):
                break
            await asyncio.sleep(0.05)

        await client.stop()

    assert connection_count >= 2
    assert client.reconnect_count >= 1
    assert len(received_audio_chunks) >= 1
    assert len(received_audio_chunks[0]) == 3200  # 16kHz * 0.1s * 2 bytes
    finals = [e for e in events if e.is_final]
    partials = [e for e in events if not e.is_final]
    assert len(partials) == 1
    assert len(finals) == 1  # duplicate final deduplicated!
    assert finals[0].text == "మీరు"
    assert len(vads) == 2


async def test_fake_saaras_client_stops_cleanly():
    fake = FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN")
    seen: list[SaarasTranscriptEvent] = []

    async def on_tx(ev: SaarasTranscriptEvent) -> None:
        seen.append(ev)

    await fake.start(on_transcript=on_tx)
    await fake.emit_partial("நான்")
    await fake.emit_final("நான் வருகிறேன்", utterance_idx=0)
    await fake.stop()
    await fake.emit_final("ignored after stop", utterance_idx=1)

    assert len(seen) == 2
    assert seen[0].is_final is False
    assert seen[1].is_final is True
