"""
Isolated Two-Room Passthrough Media Bridge.
Maintains strictly separate connections to:
  - tb-call-{session_id}-app (Android mobile participant)
  - tb-call-{session_id}-pstn (Exotel SIP PSTN participant)

Enforces:
  1. Separate worker identities & tokens per room.
  2. Authorized source track filtering (ignores worker echo & unauthorized 3rd parties).
  3. Bidirectional unmodified passthrough ONLY while session_active & PASSTHROUGH mode.
  4. Fail-closed behaviour in TRANSLATED mode when translator pipeline is unavailable.
  5. Bounded in-memory queues, zero disk persistence, zero transcript storage, and clean teardown.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum

from livekit import rtc

from app.audio_utils import AudioFrameChunker, PcmFrame
from app.config import validate_isolated_room_pair

logger = logging.getLogger("talkbridge.worker.bridge")


class BridgeMode(StrEnum):
    PASSTHROUGH = "passthrough"
    TRANSLATED = "translated"
    STOPPED = "stopped"


class BridgeDirection(StrEnum):
    APP_TO_PSTN = "app_to_pstn"
    PSTN_TO_APP = "pstn_to_app"


@dataclass(frozen=True)
class TrackMetadata:
    room_name: str
    participant_identity: str
    participant_kind: str  # e.g., "STANDARD", "SIP", "AGENT"
    track_sid: str
    is_audio: bool = True


FrameHandler = Callable[[TrackMetadata, PcmFrame], Awaitable[None]]
DisconnectHandler = Callable[[str], Awaitable[None]]


class RoomEndpoint(ABC):
    """Testable abstraction representing ONE isolated LiveKit room connection for the worker."""

    @property
    @abstractmethod
    def room_name(self) -> str: ...

    @property
    @abstractmethod
    def worker_identity(self) -> str: ...

    @property
    @abstractmethod
    def is_connected(self) -> bool: ...

    @abstractmethod
    async def connect(
        self,
        *,
        on_audio_frame: FrameHandler,
        on_disconnected: DisconnectHandler,
    ) -> None: ...

    @abstractmethod
    async def publish_audio_frame(self, frame: PcmFrame) -> None: ...

    async def publish_data(self, payload: bytes, *, topic: str = "tb.captions") -> None:
        """Publishes a reliable data packet (captions / worker status) into the room."""
        return None

    @abstractmethod
    async def disconnect(self) -> None: ...


class LiveKitRoomEndpoint(RoomEndpoint):
    """Production LiveKit Python RTC SDK connection for a single isolated room."""

    def __init__(
        self,
        *,
        server_url: str,
        token: str,
        room_name: str,
        worker_identity: str,
        sample_rate: int = 48000,
        num_channels: int = 1,
    ) -> None:
        self._server_url = server_url
        self._token = token
        self._room_name = room_name
        self._worker_identity = worker_identity
        self._sample_rate = sample_rate
        self._num_channels = num_channels
        self._room = rtc.Room()
        self._audio_source: rtc.AudioSource | None = None
        self._local_track: rtc.LocalAudioTrack | None = None
        self._published_track_sid: str | None = None
        self._stream_tasks: set[asyncio.Task[None]] = set()
        self._subscribed_track_sids: set[str] = set()
        self._connected = False
        self._closing = False

    @property
    def room_name(self) -> str:
        return self._room_name

    @property
    def worker_identity(self) -> str:
        return self._worker_identity

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def connect(
        self,
        *,
        on_audio_frame: FrameHandler,
        on_disconnected: DisconnectHandler,
    ) -> None:
        loop = asyncio.get_running_loop()
        self._closing = False
        self._audio_source = rtc.AudioSource(sample_rate=self._sample_rate, num_channels=self._num_channels)

        def _attach_remote_audio_track(
            track: rtc.Track,
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant,
        ) -> None:
            if track.kind != rtc.TrackKind.KIND_AUDIO:
                return
            track_sid = getattr(publication, "sid", "") or getattr(track, "sid", "")
            if track_sid and track_sid in self._subscribed_track_sids:
                return
            if track_sid:
                self._subscribed_track_sids.add(track_sid)
            kind_name = rtc.ParticipantKind.Name(participant.kind).removeprefix("PARTICIPANT_KIND_")
            meta = TrackMetadata(
                room_name=self._room_name,
                participant_identity=participant.identity,
                participant_kind=kind_name,
                track_sid=track_sid,
                is_audio=True,
            )
            task = loop.create_task(self._consume_audio_track(track, meta, on_audio_frame))
            self._stream_tasks.add(task)
            task.add_done_callback(self._stream_tasks.discard)

        @self._room.on("track_subscribed")
        def _on_track_subscribed(
            track: rtc.Track,
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant,
        ) -> None:
            _attach_remote_audio_track(track, publication, participant)

        @self._room.on("disconnected")
        def _on_disconnected(*_args: object) -> None:
            self._closing = True
            self._connected = False
            loop.create_task(on_disconnected(self._room_name))

        await self._room.connect(self._server_url, self._token)
        # Attach any audio tracks already subscribed before connect() returned
        for participant in self._room.remote_participants.values():
            for publication in participant.track_publications.values():
                if publication.track is not None:
                    _attach_remote_audio_track(publication.track, publication, participant)

        self._connected = True
        local_track = rtc.LocalAudioTrack.create_audio_track("tb-bridge-audio", self._audio_source)
        self._local_track = local_track
        opts = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        publication = await self._room.local_participant.publish_track(local_track, opts)
        self._published_track_sid = getattr(publication, "sid", None)

    async def _consume_audio_track(
        self,
        track: rtc.Track,
        meta: TrackMetadata,
        on_audio_frame: FrameHandler,
    ) -> None:
        audio_stream = rtc.AudioStream(
            track,
            sample_rate=self._sample_rate,
            num_channels=self._num_channels,
        )
        try:
            async for event in audio_stream:
                if self._closing:
                    break
                f = event.frame
                pcm = PcmFrame(
                    data=bytes(f.data),
                    sample_rate=f.sample_rate,
                    num_channels=f.num_channels,
                    samples_per_channel=f.samples_per_channel,
                )
                await on_audio_frame(meta, pcm)
        except asyncio.CancelledError:
            raise
        finally:
            await audio_stream.aclose()

    async def publish_audio_frame(self, frame: PcmFrame) -> None:
        if not self._connected or self._audio_source is None:
            return
        lk_frame = rtc.AudioFrame(
            data=frame.data,
            sample_rate=frame.sample_rate,
            num_channels=frame.num_channels,
            samples_per_channel=frame.samples_per_channel,
        )
        await self._audio_source.capture_frame(lk_frame)

    async def publish_data(self, payload: bytes, *, topic: str = "tb.captions") -> None:
        if not self._connected or self._closing:
            return
        with contextlib.suppress(Exception):
            await self._room.local_participant.publish_data(payload, reliable=True, topic=topic)

    async def disconnect(self) -> None:
        self._closing = True
        self._connected = False
        tasks = list(self._stream_tasks)
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._stream_tasks.clear()

        # Unpublish local track and disconnect room BEFORE closing AudioSource
        # so livekit_ffi handles are released in strict reverse ownership order.
        if self._published_track_sid:
            with contextlib.suppress(Exception):
                await self._room.local_participant.unpublish_track(self._published_track_sid)
            self._published_track_sid = None
        self._local_track = None

        with contextlib.suppress(Exception):
            await self._room.disconnect()

        if self._audio_source is not None:
            with contextlib.suppress(Exception):
                await self._audio_source.aclose()
            self._audio_source = None


@dataclass
class FakeRoomEndpoint(RoomEndpoint):
    """Deterministic in-memory RoomEndpoint test double simulating isolated room transport."""

    _room_name: str
    _worker_identity: str
    _connected: bool = False
    _on_audio_frame: FrameHandler | None = None
    _on_disconnected: DisconnectHandler | None = None
    published_frames: list[PcmFrame] = field(default_factory=list)
    published_data: list[tuple[str, bytes]] = field(default_factory=list)
    connect_calls: int = 0
    disconnect_calls: int = 0

    @property
    def room_name(self) -> str:
        return self._room_name

    @property
    def worker_identity(self) -> str:
        return self._worker_identity

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def connect(
        self,
        *,
        on_audio_frame: FrameHandler,
        on_disconnected: DisconnectHandler,
    ) -> None:
        self._on_audio_frame = on_audio_frame
        self._on_disconnected = on_disconnected
        self._connected = True
        self.connect_calls += 1

    async def publish_audio_frame(self, frame: PcmFrame) -> None:
        if self._connected:
            self.published_frames.append(frame)

    async def publish_data(self, payload: bytes, *, topic: str = "tb.captions") -> None:
        if self._connected:
            self.published_data.append((topic, payload))

    async def disconnect(self) -> None:
        self._connected = False
        self.disconnect_calls += 1

    async def simulate_incoming_frame(self, meta: TrackMetadata, frame: PcmFrame) -> None:
        if self._connected and self._on_audio_frame is not None:
            await self._on_audio_frame(meta, frame)

    async def simulate_disconnect_event(self) -> None:
        self._connected = False
        if self._on_disconnected is not None:
            await self._on_disconnected(self._room_name)


class TwoRoomPassthroughBridge:
    """
    Controlled bidirectional unmodified voice bridge connecting an isolated App room
    and an isolated PSTN room via separate worker connections.
    """

    def __init__(
        self,
        *,
        app_endpoint: RoomEndpoint,
        pstn_endpoint: RoomEndpoint,
        expected_app_identity: str,
        expected_pstn_identity: str | None = None,
        sample_rate: int = 48000,
        frame_duration_ms: int = 20,
        max_queue_frames: int = 50,
        translator_available: bool = False,
    ) -> None:
        validate_isolated_room_pair(app_endpoint.room_name, pstn_endpoint.room_name)
        if app_endpoint.worker_identity == pstn_endpoint.worker_identity:
            raise ValueError("Worker identities across App and PSTN rooms must be distinct")

        self.app_endpoint = app_endpoint
        self.pstn_endpoint = pstn_endpoint
        self.expected_app_identity = expected_app_identity
        self.expected_pstn_identity = expected_pstn_identity
        self.translator_available = translator_available
        self.max_queue_frames = max_queue_frames

        self._mode: BridgeMode = BridgeMode.PASSTHROUGH
        self._session_active: bool = False
        self._app_chunker = AudioFrameChunker(
            target_sample_rate=sample_rate,
            target_channels=1,
            frame_duration_ms=frame_duration_ms,
        )
        self._pstn_chunker = AudioFrameChunker(
            target_sample_rate=sample_rate,
            target_channels=1,
            frame_duration_ms=frame_duration_ms,
        )
        self._app_to_pstn_queue: asyncio.Queue[PcmFrame] = asyncio.Queue(maxsize=max_queue_frames)
        self._pstn_to_app_queue: asyncio.Queue[PcmFrame] = asyncio.Queue(maxsize=max_queue_frames)
        self._relay_tasks: list[asyncio.Task[None]] = []

        # Technical metrics only (never transcripts or audio content)
        self.forwarded_app_to_pstn_frames: int = 0
        self.forwarded_pstn_to_app_frames: int = 0
        self.rejected_unauthorized_frames: int = 0
        self.dropped_translated_fail_closed_frames: int = 0

    @property
    def mode(self) -> BridgeMode:
        return self._mode

    @property
    def is_running(self) -> bool:
        return self._session_active and self._mode != BridgeMode.STOPPED

    async def start(self, *, initial_mode: BridgeMode = BridgeMode.PASSTHROUGH) -> None:
        if initial_mode == BridgeMode.STOPPED:
            raise ValueError("Cannot start bridge in STOPPED mode")
        self._mode = initial_mode
        self._session_active = True

        await self.app_endpoint.connect(
            on_audio_frame=self._handle_app_room_frame,
            on_disconnected=self._handle_room_disconnected,
        )
        await self.pstn_endpoint.connect(
            on_audio_frame=self._handle_pstn_room_frame,
            on_disconnected=self._handle_room_disconnected,
        )

        self._relay_tasks = [
            asyncio.create_task(
                self._relay_loop(self._app_to_pstn_queue, self.pstn_endpoint, BridgeDirection.APP_TO_PSTN)
            ),
            asyncio.create_task(
                self._relay_loop(self._pstn_to_app_queue, self.app_endpoint, BridgeDirection.PSTN_TO_APP)
            ),
        ]

    def set_mode(self, new_mode: BridgeMode) -> None:
        """
        Transitions bridge mode cleanly and flushes buffered audio to avoid cross-mode mixing.
        If TRANSLATED is requested while translator_available=False, bridge fails closed
        by halting raw passthrough forwarding completely.
        """
        if not self._session_active and new_mode != BridgeMode.STOPPED:
            return
        self._mode = new_mode
        self._flush_queues_and_chunkers()
        if new_mode == BridgeMode.TRANSLATED and not self.translator_available:
            logger.warning(
                "Bridge entered TRANSLATED mode without an active translator worker; failing closed (raw audio muted)."
            )

    def is_authorized_source(self, meta: TrackMetadata, *, from_app_room: bool) -> bool:
        """Authorizes source participant tracks and prevents self-echo and 3rd-party injection."""
        if not meta.is_audio:
            return False
        if from_app_room:
            if meta.room_name != self.app_endpoint.room_name:
                return False
            if meta.participant_identity == self.app_endpoint.worker_identity:
                return False
            return meta.participant_identity == self.expected_app_identity

        # From PSTN room
        if meta.room_name != self.pstn_endpoint.room_name:
            return False
        if meta.participant_identity == self.pstn_endpoint.worker_identity:
            return False
        if self.expected_pstn_identity is not None:
            return meta.participant_identity == self.expected_pstn_identity
        return meta.participant_kind == "SIP"

    async def _handle_app_room_frame(self, meta: TrackMetadata, frame: PcmFrame) -> None:
        await self._ingest_frame(meta=meta, frame=frame, from_app_room=True)

    async def _handle_pstn_room_frame(self, meta: TrackMetadata, frame: PcmFrame) -> None:
        await self._ingest_frame(meta=meta, frame=frame, from_app_room=False)

    async def _ingest_frame(self, *, meta: TrackMetadata, frame: PcmFrame, from_app_room: bool) -> None:
        if not self.is_running:
            return
        if not self.is_authorized_source(meta, from_app_room=from_app_room):
            self.rejected_unauthorized_frames += 1
            return

        # Strict mode enforcement: passthrough ONLY when BridgeMode.PASSTHROUGH
        if self._mode != BridgeMode.PASSTHROUGH:
            if self._mode == BridgeMode.TRANSLATED and not self.translator_available:
                self.dropped_translated_fail_closed_frames += 1
            return

        chunker = self._app_chunker if from_app_room else self._pstn_chunker
        queue = self._app_to_pstn_queue if from_app_room else self._pstn_to_app_queue

        for chunk in chunker.push(frame):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            await queue.put(chunk)

    async def _relay_loop(
        self,
        queue: asyncio.Queue[PcmFrame],
        target_endpoint: RoomEndpoint,
        direction: BridgeDirection,
    ) -> None:
        try:
            while self.is_running:
                frame = await queue.get()
                if not self.is_running or self._mode != BridgeMode.PASSTHROUGH:
                    continue
                await target_endpoint.publish_audio_frame(frame)
                if direction == BridgeDirection.APP_TO_PSTN:
                    self.forwarded_app_to_pstn_frames += 1
                else:
                    self.forwarded_pstn_to_app_frames += 1
        except asyncio.CancelledError:
            raise

    async def _handle_room_disconnected(self, room_name: str) -> None:
        logger.info("Room '%s' disconnected; stopping two-room bridge.", room_name)
        await self.stop()

    def _flush_queues_and_chunkers(self) -> None:
        self._app_chunker.clear()
        self._pstn_chunker.clear()
        for q in (self._app_to_pstn_queue, self._pstn_to_app_queue):
            while not q.empty():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()

    async def stop(self) -> None:
        """Stops all forwarding, clears in-memory audio buffers, and disconnects both rooms."""
        if self._mode == BridgeMode.STOPPED and not self._session_active:
            return
        self._session_active = False
        self._mode = BridgeMode.STOPPED

        for task in self._relay_tasks:
            task.cancel()
        for task in self._relay_tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._relay_tasks.clear()

        self._flush_queues_and_chunkers()
        await self.app_endpoint.disconnect()
        await self.pstn_endpoint.disconnect()
