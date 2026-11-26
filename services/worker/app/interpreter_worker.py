"""
Complete Bidirectional Real-Time Interpretation Worker.
Orchestrates two isolated LiveKit room connections (-app and -pstn) and runs concurrent,
independent interpretation pipelines:

  Direction A (app_to_pstn): App audio -> Saaras STT -> Mayura translation -> Bulbul TTS -> PSTN room
  Direction B (pstn_to_app): PSTN audio -> Saaras STT -> Mayura translation -> Bulbul TTS -> App room

Enforces:
- Explicit WorkerState & PASSTHROUGH / TRANSLATED mode isolation.
- Never forwards raw untranslated source audio while TRANSLATED mode is requested/active.
- Fails closed (no raw audio leakage) when translator pipeline is unavailable.
- Single bounded consumer loop per direction (strict utterance order, no task spawning storm).
- Clean cancellation on mode switch or hang-up, zero disk persistence, zero transcript logs.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum

from app.audio_utils import AudioFrameChunker, PcmFrame
from app.bridge import BridgeDirection, BridgeMode, RoomEndpoint, TrackMetadata
from app.bulbul_tts import BulbulTtsConfig, TtsClient, TtsError
from app.config import validate_isolated_room_pair
from app.mayura_translate import TranslationClient, TranslationError, validate_language_pair
from app.metrics import PipelineMetricsTracker, UtteranceTimingRecord
from app.saaras_stt import SaarasSttClient, SaarasTranscriptEvent, SaarasVadEvent

logger = logging.getLogger("talkbridge.worker.interpreter")


class WorkerState(StrEnum):
    IDLE = "idle"
    STARTING = "starting"
    READY_PASSTHROUGH = "ready_passthrough"
    READY_TRANSLATED = "ready_translated"
    TRANSLATION_UNAVAILABLE_FAIL_CLOSED = "translation_unavailable_fail_closed"
    STOPPED = "stopped"


@dataclass(frozen=True)
class EphemeralCaptionEvent:
    """In-memory caption metadata pushed strictly to App room data channel (never persisted)."""

    utterance_id: str
    direction: str
    source_language: str
    target_language: str
    source_text: str
    translated_text: str | None
    is_final: bool


CaptionCallback = Callable[[EphemeralCaptionEvent], Awaitable[None]]
StatusCallback = Callable[[WorkerState, str | None], Awaitable[None]]


class BidirectionalInterpreterWorker:
    """
    Production orchestrator unifying isolated two-room LiveKit endpoints with concurrent
    bidirectional Saaras -> Mayura -> Bulbul interpretation and explicit PASSTHROUGH gating.
    """

    def __init__(
        self,
        *,
        app_endpoint: RoomEndpoint,
        pstn_endpoint: RoomEndpoint | None = None,
        peer_endpoint: RoomEndpoint | None = None,
        call_type: str = "regular_number",
        expected_app_identity: str,
        expected_pstn_identity: str | None = None,
        expected_peer_identity: str | None = None,
        my_language: str = "ta-IN",
        other_language: str = "te-IN",
        stt_app: SaarasSttClient | None = None,
        stt_pstn: SaarasSttClient | None = None,
        translator: TranslationClient | None = None,
        tts_app: TtsClient | None = None,
        tts_pstn: TtsClient | None = None,
        on_caption: CaptionCallback | None = None,
        on_status: StatusCallback | None = None,
        sample_rate: int = 48000,
        frame_duration_ms: int = 20,
        max_queue_items: int = 32,
        consent_confirmed: bool = False,
        session_id: str | None = None,
    ) -> None:
        other_endpoint = peer_endpoint or pstn_endpoint
        if other_endpoint is None:
            raise ValueError("Either pstn_endpoint or peer_endpoint must be provided")
        if call_type not in ("internet", "regular_number"):
            raise ValueError(f"Unsupported call_type '{call_type}'")

        validate_isolated_room_pair(app_endpoint.room_name, other_endpoint.room_name)
        if app_endpoint.worker_identity == other_endpoint.worker_identity:
            raise ValueError("Worker identities across App and counterpart rooms must remain distinct")
        validate_language_pair(my_language, other_language)

        self.session_id = session_id or ""

        self.app_endpoint = app_endpoint
        self.pstn_endpoint = other_endpoint
        self.peer_endpoint = other_endpoint
        self.call_type = call_type
        self.expected_app_identity = expected_app_identity
        self.expected_pstn_identity = (
            expected_peer_identity if expected_peer_identity is not None else expected_pstn_identity
        )
        self.my_language = my_language
        self.other_language = other_language

        self.stt_app = stt_app
        self.stt_pstn = stt_pstn
        self.translator = translator
        self.tts_app = tts_app  # synthesizes other_language -> published to PSTN room (for Direction A)
        self.tts_pstn = tts_pstn  # synthesizes my_language -> published to App room (for Direction B)
        self.on_caption = on_caption
        self.on_status = on_status
        self.consent_confirmed = consent_confirmed
        self.disclosure_generated = False
        self.disclosure_published = False
        self.remote_consent_evidence: str | None = None

        self._state: WorkerState = WorkerState.IDLE
        self._mode: BridgeMode = BridgeMode.PASSTHROUGH
        self._mode_generation: int = 0
        self._mode_cancel_event = asyncio.Event()
        self._mode_lock = asyncio.Lock()
        self._running = False

        # Passthrough framing & queues
        self._app_chunker = AudioFrameChunker(
            target_sample_rate=sample_rate, target_channels=1, frame_duration_ms=frame_duration_ms
        )
        self._pstn_chunker = AudioFrameChunker(
            target_sample_rate=sample_rate, target_channels=1, frame_duration_ms=frame_duration_ms
        )
        self._pass_app_to_pstn_q: asyncio.Queue[PcmFrame] = asyncio.Queue(maxsize=max_queue_items)
        self._pass_pstn_to_app_q: asyncio.Queue[PcmFrame] = asyncio.Queue(maxsize=max_queue_items)

        # Finalized utterance queues (single sequential worker per direction guarantees ordering)
        self._utt_q_app_to_pstn: asyncio.Queue[tuple[int, SaarasTranscriptEvent]] = asyncio.Queue(
            maxsize=max_queue_items
        )
        self._utt_q_pstn_to_app: asyncio.Queue[tuple[int, SaarasTranscriptEvent]] = asyncio.Queue(
            maxsize=max_queue_items
        )
        self._seen_utterances: set[str] = set()
        self._tasks: list[asyncio.Task[None]] = []

        self.metrics = PipelineMetricsTracker()
        self.forwarded_passthrough_frames = 0
        self.rejected_unauthorized_frames = 0
        self.blocked_raw_frames_in_translated_mode = 0

    @property
    def state(self) -> WorkerState:
        return self._state

    @property
    def mode(self) -> BridgeMode:
        return self._mode

    @property
    def is_translation_pipeline_ready(self) -> bool:
        return bool(
            self.stt_app is not None
            and self.stt_pstn is not None
            and self.translator is not None
            and self.tts_app is not None
            and self.tts_pstn is not None
        )

    async def _set_state(self, new_state: WorkerState, reason: str | None = None) -> None:
        self._state = new_state
        if self.on_status is not None:
            with contextlib.suppress(Exception):
                await self.on_status(new_state, reason)

    async def start(
        self,
        *,
        initial_mode: BridgeMode = BridgeMode.PASSTHROUGH,
        consent_confirmed: bool | None = None,
    ) -> None:
        if initial_mode == BridgeMode.STOPPED:
            raise ValueError("Cannot start worker in STOPPED mode")
        if consent_confirmed is not None:
            self.consent_confirmed = consent_confirmed

        await self._set_state(WorkerState.STARTING)
        self._running = True

        # Always start STT streams if wired so mid-call activation is low-latency,
        # OR start them safely in background
        if self.stt_app is not None:
            await self.stt_app.start(
                on_transcript=self._on_stt_app_transcript,
                on_vad=self._on_vad_event,
                on_error=self._on_stt_error,
            )
        if self.stt_pstn is not None:
            await self.stt_pstn.start(
                on_transcript=self._on_stt_pstn_transcript,
                on_vad=self._on_vad_event,
                on_error=self._on_stt_error,
            )

        await self.app_endpoint.connect(
            on_audio_frame=self._handle_app_room_frame,
            on_disconnected=self._handle_room_disconnected,
        )
        await self.pstn_endpoint.connect(
            on_audio_frame=self._handle_pstn_room_frame,
            on_disconnected=self._handle_room_disconnected,
        )

        self._tasks = [
            asyncio.create_task(self._passthrough_loop(self._pass_app_to_pstn_q, self.pstn_endpoint)),
            asyncio.create_task(self._passthrough_loop(self._pass_pstn_to_app_q, self.app_endpoint)),
            asyncio.create_task(
                self._interpretation_direction_loop(
                    direction=BridgeDirection.APP_TO_PSTN.value,
                    queue=self._utt_q_app_to_pstn,
                    source_language=self.my_language,
                    target_language=self.other_language,
                    tts_client=self.tts_app,
                    dest_endpoint=self.pstn_endpoint,
                )
            ),
            asyncio.create_task(
                self._interpretation_direction_loop(
                    direction=BridgeDirection.PSTN_TO_APP.value,
                    queue=self._utt_q_pstn_to_app,
                    source_language=self.other_language,
                    target_language=self.my_language,
                    tts_client=self.tts_pstn,
                    dest_endpoint=self.app_endpoint,
                )
            ),
        ]

        await self.set_mode(initial_mode, consent_confirmed=self.consent_confirmed)

    async def set_mode(self, new_mode: BridgeMode, *, consent_confirmed: bool | None = None) -> WorkerState:
        """
        Transitions safely between PASSTHROUGH and TRANSLATED modes under _mode_lock.
        - Stops raw passthrough immediately BEFORE draining queues and activating translation.
        - Bumps generation and cancels stale TTS before switching.
        - Fails closed (no raw audio forwarded) if translator pipeline or consent is missing.
        """
        async with self._mode_lock:
            if not self._running and new_mode != BridgeMode.STOPPED:
                return self._state
            if consent_confirmed is not None:
                self.consent_confirmed = consent_confirmed

            # Enter safe transition barrier first: halt raw forwarding and flush queues
            self._mode = BridgeMode.STOPPED
            self._mode_generation += 1
            self._mode_cancel_event.set()
            self._flush_all_queues()
            self._mode_cancel_event = asyncio.Event()

            if new_mode == BridgeMode.STOPPED:
                await self.stop()
                return self._state

            if new_mode == BridgeMode.PASSTHROUGH:
                self._mode = BridgeMode.PASSTHROUGH
                await self._set_state(WorkerState.READY_PASSTHROUGH)
                return self._state

            # Requested TRANSLATED mode: keep raw forwarding permanently halted during & after
            self._mode = BridgeMode.TRANSLATED
            if not self.is_translation_pipeline_ready:
                await self._set_state(
                    WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED,
                    reason="translation_pipeline_unavailable",
                )
                return self._state
            if not self.consent_confirmed:
                await self._set_state(
                    WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED,
                    reason="pstn_consent_notice_required",
                )
                return self._state

            await self._set_state(WorkerState.READY_TRANSLATED)
            return self._state

    def is_authorized_source(self, meta: TrackMetadata, *, from_app_room: bool) -> bool:
        if not meta.is_audio:
            return False
        if from_app_room:
            if meta.room_name != self.app_endpoint.room_name:
                return False
            if meta.participant_identity == self.app_endpoint.worker_identity:
                return False
            return meta.participant_identity == self.expected_app_identity

        if meta.room_name != self.pstn_endpoint.room_name:
            return False
        if meta.participant_identity == self.pstn_endpoint.worker_identity:
            return False
        if self.expected_pstn_identity is not None:
            return meta.participant_identity == self.expected_pstn_identity
        if self.call_type == "internet":
            return meta.participant_kind == "STANDARD"
        return meta.participant_kind == "SIP"

    async def announce_pstn_consent_notice(self, *, notice_text: str | None = None) -> bool:
        """
        Synthesizes and publishes the mandatory audible AI translation disclosure notice
        into the PSTN room before entering TRANSLATED mode for regular-number calls.
        Separates disclosure generation/publication from human remote consent confirmation.
        """
        if self.call_type != "regular_number":
            self.disclosure_generated = True
            self.disclosure_published = True
            self.consent_confirmed = True
            return True
        if self.tts_app is None:
            return False

        default_notices = {
            "ta-IN": "இந்த அழைப்பில் AI குரல் மொழிபெயர்ப்பு இயக்கப்பட உள்ளது. தொடர 1 ஐ அழுத்தவும்.",
            "te-IN": "ఈ కాల్‌లో AI వాయిస్ అనువాదం ప్రారంభించబడుతుంది. కొనసాగడానికి 1 నొక్కండి.",
        }
        phrase = notice_text or default_notices.get(
            self.other_language,
            "AI voice translation is about to start on this call. Press 1 to continue.",
        )
        played_any = False
        async for chunk in self.tts_app.stream_synthesis(
            utterance_id="pstn-consent-notice",
            text=phrase,
            target_language=self.other_language,
        ):
            self.disclosure_generated = True
            await self.pstn_endpoint.publish_audio_frame(chunk.frame)
            played_any = True
        if played_any:
            self.disclosure_published = True
        # IMPORTANT: Publishing TTS audio never auto-confirms remote human consent.
        return played_any

    def record_remote_consent(self, *, evidence: str) -> bool:
        """
        Records positive remote participant consent (e.g. verified DTMF '1' event)
        strictly after the audible disclosure has been published into -pstn.
        """
        cleaned = (evidence or "").strip()
        if not cleaned or not self.disclosure_published:
            return False
        self.remote_consent_evidence = cleaned[:64]
        self.consent_confirmed = True
        return True

    async def _handle_app_room_frame(self, meta: TrackMetadata, frame: PcmFrame) -> None:
        await self._ingest_audio(meta=meta, frame=frame, from_app_room=True)

    async def _handle_pstn_room_frame(self, meta: TrackMetadata, frame: PcmFrame) -> None:
        await self._ingest_audio(meta=meta, frame=frame, from_app_room=False)

    async def _ingest_audio(self, *, meta: TrackMetadata, frame: PcmFrame, from_app_room: bool) -> None:
        if not self._running or self._mode == BridgeMode.STOPPED:
            return
        if not self.is_authorized_source(meta, from_app_room=from_app_room):
            self.rejected_unauthorized_frames += 1
            return

        if self._mode == BridgeMode.PASSTHROUGH:
            chunker = self._app_chunker if from_app_room else self._pstn_chunker
            q = self._pass_app_to_pstn_q if from_app_room else self._pass_pstn_to_app_q
            for chunk in chunker.push(frame):
                if q.full():
                    with contextlib.suppress(asyncio.QueueEmpty):
                        q.get_nowait()
                await q.put(chunk)
            return

        # In TRANSLATED mode: NEVER allow raw audio into passthrough queues!
        self.blocked_raw_frames_in_translated_mode += 1
        if self._state != WorkerState.READY_TRANSLATED:
            self.metrics.utterances_dropped_fail_closed += 1
            return

        stt_client = self.stt_app if from_app_room else self.stt_pstn
        if stt_client is not None:
            await stt_client.push_audio_frame(frame)

    async def _passthrough_loop(self, q: asyncio.Queue[PcmFrame], target: RoomEndpoint) -> None:
        try:
            while self._running:
                frame = await q.get()
                if not self._running or self._mode != BridgeMode.PASSTHROUGH:
                    continue
                await target.publish_audio_frame(frame)
                self.forwarded_passthrough_frames += 1
        except asyncio.CancelledError:
            raise

    async def _on_vad_event(self, ev: SaarasVadEvent) -> None:
        # Hook reserved for barge-in/telemetry without logging conversational content
        logger.debug("VAD %s direction=%s idx=%d", ev.event_type, ev.direction, ev.utterance_idx)

    async def _on_stt_error(self, code: str, _msg: str) -> None:
        self.metrics.increment_error("stt")
        logger.warning("STT upstream error code=%s", code)

    async def _on_stt_app_transcript(self, ev: SaarasTranscriptEvent) -> None:
        await self._route_transcript_event(
            ev=ev,
            direction=BridgeDirection.APP_TO_PSTN.value,
            source_language=self.my_language,
            target_language=self.other_language,
            queue=self._utt_q_app_to_pstn,
        )

    async def _on_stt_pstn_transcript(self, ev: SaarasTranscriptEvent) -> None:
        await self._route_transcript_event(
            ev=ev,
            direction=BridgeDirection.PSTN_TO_APP.value,
            source_language=self.other_language,
            target_language=self.my_language,
            queue=self._utt_q_pstn_to_app,
        )

    async def _route_transcript_event(
        self,
        *,
        ev: SaarasTranscriptEvent,
        direction: str,
        source_language: str,
        target_language: str,
        queue: asyncio.Queue[tuple[int, SaarasTranscriptEvent]],
    ) -> None:
        if not self._running or self._mode != BridgeMode.TRANSLATED or self._state != WorkerState.READY_TRANSLATED:
            return
        if not ev.text.strip():
            return

        # Partial transcripts -> optional ephemeral live caption ONLY (never translated or spoken!)
        if not ev.is_final:
            if self.on_caption is not None:
                with contextlib.suppress(Exception):
                    await self.on_caption(
                        EphemeralCaptionEvent(
                            utterance_id=ev.utterance_id,
                            direction=direction,
                            source_language=source_language,
                            target_language=target_language,
                            source_text=ev.text,
                            translated_text=None,
                            is_final=False,
                        )
                    )
            seq_num = 0
            raw_seq = getattr(ev, "utterance_idx", 0)
            if isinstance(raw_seq, int):
                seq_num = raw_seq
            elif isinstance(raw_seq, str) and raw_seq.isdigit():
                seq_num = int(raw_seq)

            # Publish live partial caption packet over data channel
            caption_data = json.dumps(
                {
                    "type": "caption",
                    "session_id": str(getattr(self, "session_id", "") or ""),
                    "seq": seq_num,
                    "utterance_id": ev.utterance_id,
                    "direction": direction,
                    "source_language": source_language,
                    "target_language": target_language,
                    "source_text": ev.text,
                    "translated_text": "",
                    "is_final": False,
                }
            ).encode("utf-8")
            with contextlib.suppress(Exception):
                await self.app_endpoint.publish_data(caption_data, topic="tb.captions")
                if self.call_type == "internet":
                    await self.pstn_endpoint.publish_data(caption_data, topic="tb.captions")
            return

        # Deduplicate final utterances before enqueueing
        if ev.utterance_id in self._seen_utterances:
            return
        self._seen_utterances.add(ev.utterance_id)

        if queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                queue.get_nowait()
        await queue.put((self._mode_generation, ev))
        self.metrics.set_queue_depth(direction, queue.qsize())

    async def _interpretation_direction_loop(
        self,
        *,
        direction: str,
        queue: asyncio.Queue[tuple[int, SaarasTranscriptEvent]],
        source_language: str,
        target_language: str,
        tts_client: TtsClient | None,
        dest_endpoint: RoomEndpoint,
    ) -> None:
        """Single sequential consumer per direction guaranteeing strict utterance order and bounded execution."""
        try:
            while self._running:
                gen, ev = await queue.get()
                self.metrics.set_queue_depth(direction, queue.qsize())

                if (
                    not self._running
                    or gen != self._mode_generation
                    or self._mode != BridgeMode.TRANSLATED
                    or self._state != WorkerState.READY_TRANSLATED
                ):
                    continue
                if self.translator is None or tts_client is None:
                    self.metrics.utterances_dropped_fail_closed += 1
                    continue

                cancel_ev = self._mode_cancel_event
                timing_start = ev.speech_end_monotonic or ev.received_monotonic

                # 1. Translate finalized utterance
                try:
                    tr_res = await self.translator.translate(
                        utterance_id=ev.utterance_id,
                        direction=direction,
                        text=ev.text,
                        source_language=source_language,
                        target_language=target_language,
                    )
                except asyncio.CancelledError:
                    raise
                except TranslationError as err:
                    self.metrics.increment_error("translate")
                    logger.warning("Translation skipped direction=%s code=%s", direction, err.code)
                    continue

                if not self._running or gen != self._mode_generation or cancel_ev.is_set():
                    continue

                # Emit final ephemeral caption ONLY to app UI callback (never logged/persisted)
                if self.on_caption is not None:
                    with contextlib.suppress(Exception):
                        await self.on_caption(
                            EphemeralCaptionEvent(
                                utterance_id=ev.utterance_id,
                                direction=direction,
                                source_language=source_language,
                                target_language=target_language,
                                source_text=ev.text,
                                translated_text=tr_res.translated_text,
                                is_final=True,
                            )
                        )
                seq_num = 0
                raw_seq = getattr(ev, "utterance_idx", 0)
                if isinstance(raw_seq, int):
                    seq_num = raw_seq
                elif isinstance(raw_seq, str) and raw_seq.isdigit():
                    seq_num = int(raw_seq)

                # Publish final caption packet over LiveKit room data channel
                caption_final_data = json.dumps(
                    {
                        "type": "caption",
                        "session_id": str(getattr(self, "session_id", "") or ""),
                        "seq": seq_num,
                        "utterance_id": ev.utterance_id,
                        "direction": direction,
                        "source_language": source_language,
                        "target_language": target_language,
                        "source_text": ev.text,
                        "translated_text": tr_res.translated_text,
                        "is_final": True,
                    }
                ).encode("utf-8")
                with contextlib.suppress(Exception):
                    await self.app_endpoint.publish_data(caption_final_data, topic="tb.captions")
                    if self.call_type == "internet":
                        await self.pstn_endpoint.publish_data(caption_final_data, topic="tb.captions")

                # 2. Stream TTS chunks and publish directly to opposite destination room
                first_ttfc_ms: float | None = None
                playback_start_lat_ms: float | None = None
                e2e_lat_ms: float | None = None
                try:
                    async for chunk in tts_client.stream_synthesis(
                        utterance_id=ev.utterance_id,
                        text=tr_res.translated_text,
                        target_language=target_language,
                        cancel_event=cancel_ev,
                    ):
                        if not self._running or gen != self._mode_generation or cancel_ev.is_set():
                            break
                        if chunk.is_first_chunk:
                            first_ttfc_ms = chunk.ttfc_ms
                            now = time.perf_counter()
                            playback_start_lat_ms = (now - ev.received_monotonic) * 1000.0
                            e2e_lat_ms = (now - timing_start) * 1000.0
                        await dest_endpoint.publish_audio_frame(chunk.frame)
                except asyncio.CancelledError:
                    raise
                except TtsError as err:
                    self.metrics.increment_error("tts")
                    logger.warning("TTS failed direction=%s code=%s", direction, err.code)
                    continue

                self.metrics.record_utterance(
                    UtteranceTimingRecord(
                        utterance_id=ev.utterance_id,
                        direction=direction,
                        stt_final_latency_ms=ev.stt_latency_ms,
                        translation_latency_ms=tr_res.latency_ms,
                        tts_ttfc_ms=first_ttfc_ms,
                        playback_start_latency_ms=playback_start_lat_ms,
                        end_to_end_latency_ms=e2e_lat_ms,
                    )
                )
        except asyncio.CancelledError:
            raise

    def _flush_all_queues(self) -> None:
        self._app_chunker.clear()
        self._pstn_chunker.clear()
        for q in (
            self._pass_app_to_pstn_q,
            self._pass_pstn_to_app_q,
            self._utt_q_app_to_pstn,
            self._utt_q_pstn_to_app,
        ):
            while not q.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()

    async def _handle_room_disconnected(self, room_name: str) -> None:
        logger.info("Room '%s' disconnected; stopping interpreter worker.", room_name)
        await self.stop()

    async def stop(self) -> None:
        """Stops all tasks, cancels STT/TTS/Translation, drains buffers, and disconnects rooms."""
        if not self._running and self._state == WorkerState.STOPPED:
            return
        self._running = False
        self._mode = BridgeMode.STOPPED
        self._mode_generation += 1
        self._mode_cancel_event.set()

        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks.clear()

        if self.stt_app is not None:
            with contextlib.suppress(Exception):
                await self.stt_app.stop()
        if self.stt_pstn is not None:
            with contextlib.suppress(Exception):
                await self.stt_pstn.stop()
        if self.translator is not None:
            with contextlib.suppress(Exception):
                await self.translator.close()

        self._flush_all_queues()
        await self.app_endpoint.disconnect()
        await self.pstn_endpoint.disconnect()
        await self._set_state(WorkerState.STOPPED)


def default_bulbul_config() -> BulbulTtsConfig:
    return BulbulTtsConfig(model="bulbul:v4-flash", output_audio_codec="linear16", speech_sample_rate=22050)
