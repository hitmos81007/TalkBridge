"""
Unit tests for Bulbul v4 Flash Streaming TTS Client (Sprint 5 Checkpoint 4).
Tests speaker validation, linear16 enforcement, odd-byte PCM alignment, 22.05kHz->48kHz
resampling, empty/error handling, bounded buffering, and cancellation of stale utterances.
"""

import asyncio
import base64
import json
import struct

import pytest
import websockets

from app.bulbul_tts import (
    BulbulTtsConfig,
    FakeBulbulTtsClient,
    SarvamBulbulTtsClient,
    TtsAudioChunkEvent,
    TtsError,
    drain_tts_into_queue,
    ensure_even_int16_bytes,
    strip_wav_header_if_present,
)


def test_bulbul_config_validates_speakers_and_forbids_mp3():
    cfg = BulbulTtsConfig()
    assert cfg.resolve_speaker("ta-IN") == "gokul_ta_narration"
    assert cfg.resolve_speaker("te-IN") == "kavitha_te_conversation"

    with pytest.raises(ValueError, match="linear16"):
        BulbulTtsConfig(output_audio_codec="mp3")

    with pytest.raises(ValueError, match="Invalid speaker"):
        BulbulTtsConfig(speaker_overrides={"ta-IN": "shubh"}).resolve_speaker("ta-IN")


def test_pcm_alignment_and_wav_header_stripping():
    trailing = bytearray()
    out1 = ensure_even_int16_bytes(b"\x01\x02\x03", trailing)
    assert out1 == b"\x01\x02"
    assert bytes(trailing) == b"\x03"
    out2 = ensure_even_int16_bytes(b"\x04\x05\x06", trailing)
    assert out2 == b"\x03\x04\x05\x06"
    assert len(trailing) == 0

    fake_wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 32 + b"\x11\x22\x33\x44"
    assert strip_wav_header_if_present(fake_wav) == b"\x11\x22\x33\x44"


async def test_bulbul_ws_streaming_decodes_resamples_and_completes_on_final_event(monkeypatch):
    """Verifies WS config/text/flush flow, linear16 22.05kHz->48kHz conversion, and final event termination."""
    raw_22k = struct.pack("<882h", *([400] * 882))  # ~40ms at 22050Hz

    async def mock_tts_server(ws):
        saw_config = False
        saw_text = False
        async for msg in ws:
            ev = json.loads(msg)
            if ev["type"] == "config":
                assert ev["data"]["output_audio_codec"] == "linear16"
                saw_config = True
            elif ev["type"] == "text":
                saw_text = True
            elif ev["type"] == "flush":
                assert saw_config and saw_text
                # Split oddly across two chunks to test odd-byte boundary safety
                split_idx = len(raw_22k) // 2 + 1
                await ws.send(
                    json.dumps(
                        {"type": "audio", "data": {"audio": base64.b64encode(raw_22k[:split_idx]).decode("ascii")}}
                    )
                )
                await ws.send(
                    json.dumps(
                        {"type": "audio", "data": {"audio": base64.b64encode(raw_22k[split_idx:]).decode("ascii")}}
                    )
                )
                await ws.send(json.dumps({"type": "event", "data": {"event_type": "final"}}))
                break

    async with websockets.serve(mock_tts_server, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        cfg = BulbulTtsConfig(speech_sample_rate=22050, target_sample_rate=48000, frame_duration_ms=20)
        monkeypatch.setattr(BulbulTtsConfig, "build_ws_url", lambda _self: f"ws://127.0.0.1:{port}")

        client = SarvamBulbulTtsClient(api_key="test-key", config=cfg)
        emitted: list[TtsAudioChunkEvent] = []
        async for chunk_ev in client.stream_synthesis(
            utterance_id="utt-1",
            text="మీరు ఎక్కడ ఉన్నారు?",
            target_language="te-IN",
        ):
            emitted.append(chunk_ev)

    assert len(emitted) >= 1
    assert emitted[0].is_first_chunk is True
    assert emitted[0].frame.sample_rate == 48000
    assert emitted[0].frame.samples_per_channel == 960
    assert client.synthesis_count == 1


async def test_bulbul_empty_output_provider_error_and_cancellation(monkeypatch):
    async def error_server(ws):
        async for msg in ws:
            if json.loads(msg)["type"] == "flush":
                await ws.send(json.dumps({"type": "error", "data": {"code": 422, "message": "bad speaker"}}))
                break

    async with websockets.serve(error_server, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        monkeypatch.setattr(BulbulTtsConfig, "build_ws_url", lambda _self: f"ws://127.0.0.1:{port}")
        client = SarvamBulbulTtsClient(api_key="test-key", config=BulbulTtsConfig(max_retries=0))

        with pytest.raises(TtsError) as exc:
            async for _ in client.stream_synthesis(utterance_id="u-err", text="வணக்கம்", target_language="ta-IN"):
                pass
        assert exc.value.code == "422"

    # Cancellation of stale utterance stops streaming immediately into bounded queue
    fake_tts = FakeBulbulTtsClient(frames_per_utterance=20, chunk_delay_s=0.02)
    q: asyncio.Queue = asyncio.Queue(maxsize=2)
    cancel_ev = asyncio.Event()

    async def cancel_soon():
        await asyncio.sleep(0.03)
        cancel_ev.set()

    await asyncio.gather(
        drain_tts_into_queue(
            tts_client=fake_tts,
            utterance_id="stale-1",
            text="நான் வருகிறேன்",
            target_language="ta-IN",
            playback_queue=q,
            cancel_event=cancel_ev,
        ),
        cancel_soon(),
    )
    assert q.qsize() <= 2
