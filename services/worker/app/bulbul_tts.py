"""
Bulbul v4 Flash Real-Time Streaming Text-to-Speech Client.
Connects to wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true
using linear16 (raw 16-bit mono PCM @ 22050 Hz) and resamples chunks into 48 kHz 20ms PcmFrames
for LiveKit AudioSource playback with cancellation and bounded queue protection.

Privacy: Never logs or writes synthesized text or audio to disk.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

import websockets

from app.audio_utils import AudioFrameChunker, PcmFrame

logger = logging.getLogger("talkbridge.worker.bulbul")

BULBUL_WS_URL = "wss://api.sarvam.ai/text-to-speech/ws"

# Verified bulbul:v4-flash Tamil & Telugu speaker personas (retrieved live from Sarvam API)
DEFAULT_SPEAKERS: dict[str, str] = {
    "ta-IN": "gokul_ta_narration",
    "te-IN": "kavitha_te_conversation",
}
VALID_SPEAKERS: dict[str, frozenset[str]] = {
    "ta-IN": frozenset({"gokul_ta_narration", "aravind_ta_ads", "aravind_ta_suspense", "vijay_ta_narration"}),
    "te-IN": frozenset(
        {"kavitha_te_conversation", "kavitha_te_narration", "pooja_te_conversation", "tarun_te_narration"}
    ),
}
MAX_TTS_CHARS = 1000


class TtsError(Exception):
    """Typed Bulbul TTS failure without exposing conversational text."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class BulbulTtsConfig:
    """Configuration for Bulbul v4 Flash streaming PCM synthesis."""

    model: str = "bulbul:v4-flash"
    output_audio_codec: str = "linear16"
    speech_sample_rate: int = 22050
    target_sample_rate: int = 48000
    frame_duration_ms: int = 20
    connect_timeout_s: float = 10.0
    chunk_timeout_s: float = 12.0
    max_retries: int = 2
    retry_backoff_s: float = 0.25
    speaker_overrides: dict[str, str] | None = None

    def __post_init__(self) -> None:
        if self.output_audio_codec != "linear16":
            raise ValueError("Bulbul TTS requires linear16 raw PCM codec (never feed MP3 bytes into PCM AudioSource)")

    def resolve_speaker(self, target_language: str) -> str:
        if target_language not in DEFAULT_SPEAKERS:
            raise ValueError(f"Unsupported TTS target language '{target_language}'")
        if self.speaker_overrides and target_language in self.speaker_overrides:
            spk = self.speaker_overrides[target_language]
            if spk not in VALID_SPEAKERS[target_language]:
                raise ValueError(f"Invalid speaker '{spk}' for {target_language} on {self.model}")
            return spk
        return DEFAULT_SPEAKERS[target_language]

    def build_ws_url(self) -> str:
        return f"{BULBUL_WS_URL}?model={self.model}&send_completion_event=true"


@dataclass(frozen=True)
class TtsAudioChunkEvent:
    """One synthesized PCM frame ready for destination AudioSource playback."""

    utterance_id: str
    frame: PcmFrame
    is_first_chunk: bool
    ttfc_ms: float | None = None


def strip_wav_header_if_present(raw_bytes: bytes) -> bytes:
    """Strips 44-byte RIFF/WAVE header defensively if upstream emits WAV framing."""
    if len(raw_bytes) >= 44 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        return raw_bytes[44:]
    return raw_bytes


def ensure_even_int16_bytes(raw_bytes: bytes, trailing_byte: bytearray) -> bytes:
    """Aligns streamed PCM byte boundaries to 2-byte int16 samples without sample drift."""
    combined = bytes(trailing_byte) + raw_bytes
    trailing_byte.clear()
    if len(combined) % 2 == 1:
        trailing_byte.append(combined[-1])
        combined = combined[:-1]
    return combined


class TtsClient(ABC):
    """Abstract streaming TTS client emitting 48kHz mono PcmFrames."""

    @abstractmethod
    def stream_synthesis(
        self,
        *,
        utterance_id: str,
        text: str,
        target_language: str,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[TtsAudioChunkEvent]: ...


class SarvamBulbulTtsClient(TtsClient):
    """
    Streams linear16 22.05 kHz PCM from Sarvam bulbul:v4-flash WebSocket and emits
    normalized 48 kHz mono 20 ms PcmFrames in real time.
    """

    def __init__(self, *, api_key: str, config: BulbulTtsConfig | None = None) -> None:
        if not api_key:
            raise ValueError("SARVAM_API_KEY is required for Bulbul TTS")
        self._api_key = api_key
        self.config = config or BulbulTtsConfig()
        self.synthesis_count = 0
        self.error_count = 0
        self.retry_count = 0

    async def stream_synthesis(
        self,
        *,
        utterance_id: str,
        text: str,
        target_language: str,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[TtsAudioChunkEvent]:
        cleaned = text.strip()
        if not cleaned:
            raise TtsError("EMPTY_TEXT", "Cannot synthesize empty translated text")
        if len(cleaned) > MAX_TTS_CHARS:
            cleaned = cleaned[:MAX_TTS_CHARS]

        speaker = self.config.resolve_speaker(target_language)
        url = self.config.build_ws_url()
        headers = {"Api-Subscription-Key": self._api_key}
        last_err: TtsError | None = None

        for attempt in range(self.config.max_retries + 1):
            if cancel_event is not None and cancel_event.is_set():
                return

            chunker = AudioFrameChunker(
                target_sample_rate=self.config.target_sample_rate,
                target_channels=1,
                frame_duration_ms=self.config.frame_duration_ms,
            )
            trailing = bytearray()
            t0 = time.perf_counter()
            first_chunk_emitted = False
            produced_frames = 0

            try:
                async with websockets.connect(
                    url,
                    additional_headers=headers,
                    open_timeout=self.config.connect_timeout_s,
                ) as ws:
                    await ws.send(
                        json.dumps(
                            {
                                "type": "config",
                                "data": {
                                    "target_language_code": target_language,
                                    "speaker": speaker,
                                    "output_audio_codec": self.config.output_audio_codec,
                                    "speech_sample_rate": self.config.speech_sample_rate,
                                    "enable_preprocessing": True,
                                },
                            }
                        )
                    )
                    await ws.send(json.dumps({"type": "text", "data": {"text": cleaned}}))
                    await ws.send(json.dumps({"type": "flush"}))

                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            chunker.clear()
                            return

                        raw_msg = await asyncio.wait_for(ws.recv(), timeout=self.config.chunk_timeout_s)
                        payload = json.loads(raw_msg)
                        msg_type = payload.get("type")

                        if msg_type == "audio":
                            b64 = payload.get("data", {}).get("audio", "")
                            if not b64:
                                continue
                            raw_pcm = ensure_even_int16_bytes(
                                strip_wav_header_if_present(base64.b64decode(b64)),
                                trailing,
                            )
                            if not raw_pcm:
                                continue
                            src_frame = PcmFrame(
                                data=raw_pcm,
                                sample_rate=self.config.speech_sample_rate,
                                num_channels=1,
                                samples_per_channel=len(raw_pcm) // 2,
                            )
                            for out_frame in chunker.push(src_frame):
                                if cancel_event is not None and cancel_event.is_set():
                                    chunker.clear()
                                    return
                                produced_frames += 1
                                is_first = not first_chunk_emitted
                                ttfc = (time.perf_counter() - t0) * 1000.0 if is_first else None
                                first_chunk_emitted = True
                                yield TtsAudioChunkEvent(
                                    utterance_id=utterance_id,
                                    frame=out_frame,
                                    is_first_chunk=is_first,
                                    ttfc_ms=ttfc,
                                )

                        elif msg_type == "completion" or (
                            msg_type == "event" and payload.get("data", {}).get("event_type") == "final"
                        ):
                            break

                        elif msg_type == "error":
                            err_data = payload.get("data", {})
                            code = str(err_data.get("code") or "TTS_UPSTREAM_ERROR")
                            raise TtsError(code, "Bulbul TTS returned an upstream error")

                    if produced_frames == 0:
                        raise TtsError("EMPTY_AUDIO", "Bulbul TTS produced zero audio frames")
                    self.synthesis_count += 1
                    return

            except asyncio.CancelledError:
                chunker.clear()
                raise
            except TtsError as exc:
                self.error_count += 1
                last_err = exc
                if exc.code in ("EMPTY_TEXT", "422"):
                    raise
            except Exception as exc:
                self.error_count += 1
                last_err = TtsError("TTS_CONNECTION_ERROR", f"Bulbul TTS error: {type(exc).__name__}")

            if attempt < self.config.max_retries and not first_chunk_emitted:
                self.retry_count += 1
                await asyncio.sleep(self.config.retry_backoff_s * (attempt + 1))
            else:
                break

        assert last_err is not None
        raise last_err


class FakeBulbulTtsClient(TtsClient):
    """Deterministic fake TTS emitting synthetic 48 kHz mono 20 ms PcmFrames."""

    def __init__(
        self,
        *,
        frames_per_utterance: int = 3,
        chunk_delay_s: float = 0.005,
        fail_with: TtsError | None = None,
    ) -> None:
        self.frames_per_utterance = frames_per_utterance
        self.chunk_delay_s = chunk_delay_s
        self.fail_with = fail_with
        self.synthesized_utterances: list[tuple[str, str]] = []

    async def stream_synthesis(
        self,
        *,
        utterance_id: str,
        text: str,
        target_language: str,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[TtsAudioChunkEvent]:
        if not text.strip():
            raise TtsError("EMPTY_TEXT", "Empty TTS text")
        if target_language not in DEFAULT_SPEAKERS:
            raise TtsError("INVALID_LANGUAGE", f"Unsupported target language {target_language}")
        if self.fail_with is not None:
            raise self.fail_with

        self.synthesized_utterances.append((utterance_id, target_language))
        t0 = time.perf_counter()
        pcm_bytes = b"\x10\x00" * 960  # deterministic non-zero 20ms @ 48kHz mono
        for idx in range(self.frames_per_utterance):
            if cancel_event is not None and cancel_event.is_set():
                return
            if self.chunk_delay_s > 0:
                await asyncio.sleep(self.chunk_delay_s)
            if cancel_event is not None and cancel_event.is_set():
                return
            yield TtsAudioChunkEvent(
                utterance_id=utterance_id,
                frame=PcmFrame(data=pcm_bytes, sample_rate=48000, num_channels=1, samples_per_channel=960),
                is_first_chunk=(idx == 0),
                ttfc_ms=(time.perf_counter() - t0) * 1000.0 if idx == 0 else None,
            )


async def drain_tts_into_queue(
    *,
    tts_client: TtsClient,
    utterance_id: str,
    text: str,
    target_language: str,
    playback_queue: asyncio.Queue[tuple[str, PcmFrame]],
    cancel_event: asyncio.Event,
) -> float | None:
    """Streams TTS frames into a bounded playback queue respecting cancellation; returns TTFC ms."""
    ttfc_ms: float | None = None
    async for ev in tts_client.stream_synthesis(
        utterance_id=utterance_id,
        text=text,
        target_language=target_language,
        cancel_event=cancel_event,
    ):
        if cancel_event.is_set():
            break
        if ev.is_first_chunk and ev.ttfc_ms is not None:
            ttfc_ms = ev.ttfc_ms
        if playback_queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                playback_queue.get_nowait()
        await playback_queue.put((utterance_id, ev.frame))
    return ttfc_ms
