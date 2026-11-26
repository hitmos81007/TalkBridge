"""
Saaras v4 Real-Time Streaming Speech-to-Text Client.
Uses wss://api.sarvam.ai/speech-to-text-realtime/ws with persistent authenticated
sessions, 16 kHz linear16 PCM conversion, server VAD endpointing, bounded retries,
keepalives, and safe cancellation.

Privacy: Never logs or stores raw audio or transcript text.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from urllib.parse import urlencode

import websockets

from app.audio_utils import PcmFrame, resample_pcm_int16

logger = logging.getLogger("talkbridge.worker.saaras")

SAARAS_REALTIME_WS_URL = "wss://api.sarvam.ai/speech-to-text-realtime/ws"


@dataclass(frozen=True)
class SaarasSttConfig:
    """Configuration for a directional Saaras v4 streaming STT session."""

    language_code: str
    model: str = "saaras:v4"
    sample_rate: int = 16000
    encoding: str = "linear16"
    stream_type: str = "balanced"
    mode: str = "transcribe"
    turn_detection: str = "vad"
    threshold: float = 0.3
    prefix_padding_ms: int = 300
    silence_duration_ms: int = 800
    min_speech_duration_ms: int = 250
    chunk_duration_ms: int = 100
    connect_timeout_s: float = 10.0
    recv_timeout_s: float = 30.0
    keepalive_interval_s: float = 20.0
    max_reconnect_attempts: int = 3
    reconnect_backoff_s: float = 0.5

    def __post_init__(self) -> None:
        if self.language_code not in ("ta-IN", "te-IN"):
            raise ValueError(f"Unsupported Saaras v4 source language '{self.language_code}'")
        if self.sample_rate not in (8000, 16000):
            raise ValueError(f"Unsupported Saaras sample_rate '{self.sample_rate}' (must be 8000 or 16000)")
        if self.encoding != "linear16":
            raise ValueError("Saaras STT requires uncompressed linear16 PCM encoding")

    def build_ws_url(self) -> str:
        params = urlencode(
            {
                "language_code": self.language_code,
                "model": self.model,
                "encoding": self.encoding,
                "sample_rate": str(self.sample_rate),
                "stream_type": self.stream_type,
                "mode": self.mode,
                "turn_detection": self.turn_detection,
                "threshold": str(self.threshold),
                "prefix_padding_ms": str(self.prefix_padding_ms),
                "silence_duration_ms": str(self.silence_duration_ms),
                "min_speech_duration_ms": str(self.min_speech_duration_ms),
            }
        )
        return f"{SAARAS_REALTIME_WS_URL}?{params}"


@dataclass(frozen=True)
class SaarasTranscriptEvent:
    """Typed STT output emitted by Saaras v4."""

    utterance_id: str
    utterance_idx: int
    direction: str
    language_code: str
    text: str
    is_final: bool
    received_monotonic: float = field(default_factory=time.perf_counter)
    speech_end_monotonic: float | None = None
    stt_latency_ms: float | None = None


@dataclass(frozen=True)
class SaarasVadEvent:
    """VAD milestone event from Saaras server."""

    event_type: str  # "vad.speech_start" or "vad.speech_end"
    direction: str
    utterance_idx: int
    confidence: float | None = None
    timestamp_monotonic: float = field(default_factory=time.perf_counter)


TranscriptCallback = Callable[[SaarasTranscriptEvent], Awaitable[None]]
VadCallback = Callable[[SaarasVadEvent], Awaitable[None]]
ErrorCallback = Callable[[str, str], Awaitable[None]]  # (code, sanitized_message)


def parse_saaras_server_message(
    raw_msg: str,
    *,
    direction: str,
    default_language: str,
    speech_end_timestamps: dict[int, float],
) -> tuple[str, SaarasTranscriptEvent | SaarasVadEvent | dict[str, object] | None]:
    """
    Parses a single JSON event string from Saaras v4 Realtime WS without logging transcript content.
    """
    data = json.loads(raw_msg)
    event_type = str(data.get("event") or "")
    utterance_idx = int(data.get("utterance_idx") or 0)
    now = time.perf_counter()

    if event_type == "vad.speech_start":
        return event_type, SaarasVadEvent(
            event_type="vad.speech_start",
            direction=direction,
            utterance_idx=utterance_idx,
            confidence=data.get("confidence"),
            timestamp_monotonic=now,
        )

    if event_type == "vad.speech_end":
        speech_end_timestamps[utterance_idx] = now
        return event_type, SaarasVadEvent(
            event_type="vad.speech_end",
            direction=direction,
            utterance_idx=utterance_idx,
            confidence=data.get("confidence"),
            timestamp_monotonic=now,
        )

    if event_type in ("transcript.partial", "transcript.final"):
        is_final = event_type == "transcript.final"
        text = str(data.get("text") or data.get("transcript") or "").strip()
        lang = str(data.get("language_code") or default_language)
        speech_end_ts = speech_end_timestamps.get(utterance_idx)
        stt_lat = (now - speech_end_ts) * 1000.0 if (is_final and speech_end_ts is not None) else None
        return event_type, SaarasTranscriptEvent(
            utterance_id=f"{direction}:{utterance_idx}",
            utterance_idx=utterance_idx,
            direction=direction,
            language_code=lang,
            text=text,
            is_final=is_final,
            received_monotonic=now,
            speech_end_monotonic=speech_end_ts,
            stt_latency_ms=stt_lat,
        )

    return event_type, data


class SaarasSttClient(ABC):
    """Abstract streaming STT session contract per conversation direction."""

    @abstractmethod
    async def start(
        self,
        *,
        on_transcript: TranscriptCallback,
        on_vad: VadCallback | None = None,
        on_error: ErrorCallback | None = None,
    ) -> None: ...

    @abstractmethod
    async def push_audio_frame(self, frame: PcmFrame) -> None: ...

    @abstractmethod
    async def flush(self) -> None: ...

    @abstractmethod
    async def stop(self) -> None: ...


class SarvamSaarasSttClient(SaarasSttClient):
    """
    Persistent authenticated WebSocket client for Sarvam saaras:v4 realtime STT.
    Converts incoming PCM frames into 16 kHz mono linear16 chunks, maintains bounded queues,
    tracks utterance deduplication, and retries transient disconnects cleanly.
    """

    def __init__(
        self,
        *,
        api_key: str,
        direction: str,
        config: SaarasSttConfig,
        max_audio_queue_chunks: int = 100,
    ) -> None:
        if not api_key:
            raise ValueError("SARVAM_API_KEY is required for Saaras STT")
        self._api_key = api_key
        self.direction = direction
        self.config = config
        self._bytes_per_chunk = (config.sample_rate * config.chunk_duration_ms // 1000) * 2
        self._pcm_buffer = bytearray()
        self._chunk_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=max_audio_queue_chunks)
        self._speech_end_timestamps: dict[int, float] = {}
        self._seen_final_indices: set[int] = set()

        self._on_transcript: TranscriptCallback | None = None
        self._on_vad: VadCallback | None = None
        self._on_error: ErrorCallback | None = None

        self._running = False
        self._runner_task: asyncio.Task[None] | None = None
        self._active_ws: object | None = None

        # Technical metrics (no transcript/audio contents)
        self.reconnect_count = 0
        self.final_utterance_count = 0
        self.partial_event_count = 0
        self.error_count = 0

    async def start(
        self,
        *,
        on_transcript: TranscriptCallback,
        on_vad: VadCallback | None = None,
        on_error: ErrorCallback | None = None,
    ) -> None:
        if self._running:
            return
        self._on_transcript = on_transcript
        self._on_vad = on_vad
        self._on_error = on_error
        self._running = True
        self._runner_task = asyncio.create_task(self._session_loop())

    async def push_audio_frame(self, frame: PcmFrame) -> None:
        """Converts incoming PCM frame to target 16kHz mono int16 and enqueues bounded chunks."""
        if not self._running:
            return
        converted = resample_pcm_int16(
            frame.data,
            src_rate=frame.sample_rate,
            dst_rate=self.config.sample_rate,
            num_channels=frame.num_channels,
        )
        if not converted:
            return
        self._pcm_buffer.extend(converted)
        while len(self._pcm_buffer) >= self._bytes_per_chunk:
            chunk = bytes(self._pcm_buffer[: self._bytes_per_chunk])
            del self._pcm_buffer[: self._bytes_per_chunk]
            if self._chunk_queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._chunk_queue.get_nowait()
            await self._chunk_queue.put(chunk)

    async def flush(self) -> None:
        """Flushes any remaining partial PCM bytes (< chunk size) and sends WS flush."""
        if self._pcm_buffer:
            chunk = bytes(self._pcm_buffer)
            self._pcm_buffer.clear()
            if self._chunk_queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    self._chunk_queue.get_nowait()
            await self._chunk_queue.put(chunk)
        ws = self._active_ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.send(json.dumps({"event": "flush"}))  # type: ignore[attr-defined]

    async def _session_loop(self) -> None:
        attempt = 0
        url = self.config.build_ws_url()
        headers = {"Api-Subscription-Key": self._api_key}

        while self._running:
            try:
                async with websockets.connect(
                    url,
                    additional_headers=headers,
                    open_timeout=self.config.connect_timeout_s,
                    ping_interval=None,
                ) as ws:
                    self._active_ws = ws
                    attempt = 0
                    ready_event = asyncio.Event()
                    sender = asyncio.create_task(self._sender_loop(ws, ready_event))
                    receiver = asyncio.create_task(self._receiver_loop(ws, ready_event))
                    keepalive = asyncio.create_task(self._keepalive_loop(ws))
                    done, pending = await asyncio.wait(
                        {sender, receiver, keepalive},
                        return_when=asyncio.FIRST_EXCEPTION,
                    )
                    for task in pending:
                        task.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await task
                    for task in done:
                        exc = task.exception()
                        if exc is not None and not isinstance(exc, asyncio.CancelledError):
                            raise exc
                    if not self._running:
                        break
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._active_ws = None
                self.error_count += 1
                if not self._running:
                    break
                attempt += 1
                logger.warning(
                    "Saaras STT connection issue direction=%s attempt=%d err=%s",
                    self.direction,
                    attempt,
                    type(exc).__name__,
                )
                if attempt > self.config.max_reconnect_attempts:
                    if self._on_error is not None:
                        await self._on_error("STT_RECONNECT_EXHAUSTED", "Saaras STT retries exhausted")
                    break
                self.reconnect_count += 1
                backoff_s = min(8.0, self.config.reconnect_backoff_s * (2 ** (attempt - 1)))
                await asyncio.sleep(backoff_s)
            finally:
                self._active_ws = None

    async def _sender_loop(self, ws: object, ready_event: asyncio.Event) -> None:
        await ready_event.wait()
        while self._running:
            chunk = await self._chunk_queue.get()
            b64 = base64.b64encode(chunk).decode("ascii")
            await ws.send(json.dumps({"event": "audio_input", "audio": b64}))  # type: ignore[attr-defined]

    async def _keepalive_loop(self, ws: object) -> None:
        while self._running:
            await asyncio.sleep(self.config.keepalive_interval_s)
            if self._running:
                await ws.send(json.dumps({"event": "ping"}))  # type: ignore[attr-defined]

    async def _receiver_loop(self, ws: object, ready_event: asyncio.Event) -> None:
        while self._running:
            raw_msg = await asyncio.wait_for(
                ws.recv(),  # type: ignore[attr-defined]
                timeout=self.config.recv_timeout_s,
            )
            ev_type, parsed = parse_saaras_server_message(
                str(raw_msg),
                direction=self.direction,
                default_language=self.config.language_code,
                speech_end_timestamps=self._speech_end_timestamps,
            )
            if ev_type == "session.begin":
                ready_event.set()
            elif isinstance(parsed, SaarasVadEvent):
                if self._on_vad is not None:
                    await self._on_vad(parsed)
            elif isinstance(parsed, SaarasTranscriptEvent):
                if parsed.is_final:
                    if parsed.utterance_idx in self._seen_final_indices:
                        continue
                    self._seen_final_indices.add(parsed.utterance_idx)
                    if not parsed.text:
                        continue
                    self.final_utterance_count += 1
                else:
                    self.partial_event_count += 1
                if self._on_transcript is not None:
                    await self._on_transcript(parsed)
            elif ev_type == "error" and isinstance(parsed, dict):
                self.error_count += 1
                is_fatal = bool(parsed.get("is_fatal", False))
                code = str(parsed.get("code") or "STT_ERROR")
                if self._on_error is not None:
                    await self._on_error(code, "Saaras STT upstream error")
                if is_fatal:
                    raise RuntimeError(f"Fatal Saaras STT error ({code})")
            elif ev_type == "session.end":
                break

    async def stop(self) -> None:
        """Gracefully closes WebSocket stream, cancels background loops, and clears PCM buffers."""
        if not self._running and self._runner_task is None:
            return
        self._running = False
        ws = self._active_ws
        if ws is not None:
            with contextlib.suppress(Exception):
                await ws.send(json.dumps({"event": "end"}))  # type: ignore[attr-defined]
                await ws.close()  # type: ignore[attr-defined]
        if self._runner_task is not None:
            self._runner_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._runner_task
            self._runner_task = None
        self._pcm_buffer.clear()
        while not self._chunk_queue.empty():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._chunk_queue.get_nowait()


class FakeSaarasSttClient(SaarasSttClient):
    """Deterministic fake STT client for unit and bidirectional worker orchestration tests."""

    def __init__(self, *, direction: str, language_code: str) -> None:
        self.direction = direction
        self.language_code = language_code
        self.started = False
        self.stopped = False
        self.received_frames: list[PcmFrame] = []
        self._on_transcript: TranscriptCallback | None = None
        self._on_vad: VadCallback | None = None
        self._on_error: ErrorCallback | None = None

    async def start(
        self,
        *,
        on_transcript: TranscriptCallback,
        on_vad: VadCallback | None = None,
        on_error: ErrorCallback | None = None,
    ) -> None:
        self.started = True
        self._on_transcript = on_transcript
        self._on_vad = on_vad
        self._on_error = on_error

    async def push_audio_frame(self, frame: PcmFrame) -> None:
        if self.started and not self.stopped:
            self.received_frames.append(frame)

    async def flush(self) -> None:
        pass

    async def stop(self) -> None:
        self.stopped = True
        self.started = False

    async def emit_partial(self, text: str, utterance_idx: int = 0) -> None:
        if self._on_transcript and not self.stopped:
            await self._on_transcript(
                SaarasTranscriptEvent(
                    utterance_id=f"{self.direction}:{utterance_idx}",
                    utterance_idx=utterance_idx,
                    direction=self.direction,
                    language_code=self.language_code,
                    text=text,
                    is_final=False,
                )
            )

    async def emit_final(self, text: str, utterance_idx: int = 0, stt_latency_ms: float = 180.0) -> None:
        if self._on_transcript and not self.stopped:
            now = time.perf_counter()
            await self._on_transcript(
                SaarasTranscriptEvent(
                    utterance_id=f"{self.direction}:{utterance_idx}",
                    utterance_idx=utterance_idx,
                    direction=self.direction,
                    language_code=self.language_code,
                    text=text,
                    is_final=True,
                    received_monotonic=now,
                    speech_end_monotonic=now - (stt_latency_ms / 1000.0),
                    stt_latency_ms=stt_latency_ms,
                )
            )

    async def emit_vad(self, event_type: str, utterance_idx: int = 0) -> None:
        if self._on_vad and not self.stopped:
            await self._on_vad(
                SaarasVadEvent(
                    event_type=event_type,
                    direction=self.direction,
                    utterance_idx=utterance_idx,
                )
            )
