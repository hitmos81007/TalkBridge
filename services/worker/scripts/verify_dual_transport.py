"""
Checkpoint 5 Live Cloud Verification Script (Non-Billable):
Verifies BidirectionalInterpreterWorker over real LiveKit Cloud isolated rooms
(-app <-> -peer Internet Call transport) and real Sarvam AI APIs (Saaras v4 STT,
Mayura v1 Translate, Bulbul v4-flash TTS).

Strictly technical telemetry only: NEVER logs API keys, tokens, raw audio, or transcript text.
Usage:
    cd services/worker
    ./.venv/Scripts/python.exe scripts/verify_dual_transport.py
"""

from __future__ import annotations

import asyncio
import os
import struct
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from livekit import api, rtc

WORKER_ROOT = Path(__file__).resolve().parents[1]
if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from app.audio_utils import PcmFrame  # noqa: E402
from app.bridge import BridgeMode, LiveKitRoomEndpoint  # noqa: E402
from app.bulbul_tts import BulbulTtsConfig, SarvamBulbulTtsClient  # noqa: E402
from app.config import (  # noqa: E402
    WorkerSettings,
    get_app_room_name,
    get_peer_room_name,
    mint_worker_room_token,
    validate_isolated_room_pair,
)
from app.interpreter_worker import BidirectionalInterpreterWorker, EphemeralCaptionEvent, WorkerState  # noqa: E402
from app.mayura_translate import SarvamMayuraTranslationClient  # noqa: E402
from app.saaras_stt import SaarasSttConfig, SarvamSaarasSttClient  # noqa: E402


def _mint_participant_token(*, api_key: str, api_secret: str, room_name: str, identity: str) -> str:
    grants = api.VideoGrants(room_join=True, room=room_name, can_publish=True, can_subscribe=True)
    return (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_name(f"Synth-{identity}")
        .with_grants(grants)
        .to_jwt()
    )


async def _synthesize_test_speech(tts: SarvamBulbulTtsClient, text: str, lang: str) -> list[PcmFrame]:
    frames: list[PcmFrame] = []
    async for chunk in tts.stream_synthesis(
        utterance_id=f"synth-{uuid.uuid4().hex[:8]}",
        text=text,
        target_language=lang,
    ):
        frames.append(chunk.frame)
    # Pad 1.2s trailing silence (60 x 20ms @ 48kHz) so Saaras VAD fires speech_end cleanly
    silence = PcmFrame(
        data=struct.pack("<960h", *([0] * 960)),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )
    frames.extend([silence] * 60)
    return frames


class _SyntheticWebRtcClient:
    """Minimal LiveKit WebRTC client sending & receiving 48kHz PCM frames without logging audio/text."""

    def __init__(self, *, url: str, token: str, identity: str) -> None:
        self.url = url
        self.token = token
        self.identity = identity
        self.room = rtc.Room()
        self.audio_source = rtc.AudioSource(sample_rate=48000, num_channels=1)
        self.track_pub: rtc.LocalTrackPublication | None = None
        self.received_frames_total = 0
        self.received_frames_phase = 0
        self.active_rx_total = 0
        self.active_rx_phase = 0
        self._rx_tasks: list[asyncio.Task[None]] = []

    async def connect(self) -> None:
        @self.room.on("track_subscribed")
        def _on_sub(track: rtc.Track, pub: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant) -> None:
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                self._rx_tasks.append(asyncio.create_task(self._consume_track(track)))

        await self.room.connect(self.url, self.token, options=rtc.RoomOptions(auto_subscribe=True))
        track = rtc.LocalAudioTrack.create_audio_track(f"{self.identity}-mic", self.audio_source)
        self.track_pub = await self.room.local_participant.publish_track(
            track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        )

    async def _consume_track(self, track: rtc.Track) -> None:
        stream = rtc.AudioStream(track, sample_rate=48000, num_channels=1)
        try:
            async for event in stream:
                self.received_frames_total += 1
                self.received_frames_phase += 1
                raw_bytes = bytes(event.frame.data)
                if len(raw_bytes) >= 2:
                    usable = len(raw_bytes) - (len(raw_bytes) % 2)
                    samples = memoryview(raw_bytes[:usable]).cast("h")
                    if any(s > 80 or s < -80 for s in samples):
                        self.active_rx_total += 1
                        self.active_rx_phase += 1
        except asyncio.CancelledError:
            pass
        finally:
            await stream.aclose()

    def reset_phase_counter(self) -> None:
        self.received_frames_phase = 0
        self.active_rx_phase = 0

    async def send_frames(self, frames: list[PcmFrame]) -> None:
        for frame in frames:
            lk_frame = rtc.AudioFrame(
                data=frame.data,
                sample_rate=frame.sample_rate,
                num_channels=frame.num_channels,
                samples_per_channel=frame.samples_per_channel,
            )
            await self.audio_source.capture_frame(lk_frame)
            await asyncio.sleep(0.02)

    async def disconnect(self) -> None:
        for t in self._rx_tasks:
            t.cancel()
        if self._rx_tasks:
            await asyncio.gather(*self._rx_tasks, return_exceptions=True)
        if self.track_pub is not None:
            try:
                await self.room.local_participant.unpublish_track(self.track_pub.sid)
            except Exception:
                pass
        await self.room.disconnect()
        await self.audio_source.aclose()


async def main() -> int:
    load_dotenv(WORKER_ROOT / ".env", override=False)
    settings = WorkerSettings.from_env()
    if not settings.is_livekit_configured or not settings.sarvam_api_key:
        print("BLOCKED: LIVEKIT_* or SARVAM_API_KEY missing in services/worker/.env")
        return 2

    session_id = uuid.uuid4()
    app_room = get_app_room_name(session_id)
    peer_room = get_peer_room_name(session_id)
    validate_isolated_room_pair(app_room, peer_room)

    caller_id = "caller-dev-1"
    peer_id = "peer-dev-2"

    caller_client = _SyntheticWebRtcClient(
        url=settings.livekit_url,  # type: ignore[arg-type]
        token=_mint_participant_token(
            api_key=settings.livekit_api_key,  # type: ignore[arg-type]
            api_secret=settings.livekit_api_secret,  # type: ignore[arg-type]
            room_name=app_room,
            identity=caller_id,
        ),
        identity=caller_id,
    )
    peer_client = _SyntheticWebRtcClient(
        url=settings.livekit_url,  # type: ignore[arg-type]
        token=_mint_participant_token(
            api_key=settings.livekit_api_key,  # type: ignore[arg-type]
            api_secret=settings.livekit_api_secret,  # type: ignore[arg-type]
            room_name=peer_room,
            identity=peer_id,
        ),
        identity=peer_id,
    )

    worker_app_ep = LiveKitRoomEndpoint(
        server_url=settings.livekit_url,  # type: ignore[arg-type]
        token=mint_worker_room_token(
            api_key=settings.livekit_api_key,  # type: ignore[arg-type]
            api_secret=settings.livekit_api_secret,  # type: ignore[arg-type]
            room_name=app_room,
            worker_identity=f"worker-app-{session_id.hex[:6]}",
        ),
        room_name=app_room,
        worker_identity=f"worker-app-{session_id.hex[:6]}",
    )
    worker_peer_ep = LiveKitRoomEndpoint(
        server_url=settings.livekit_url,  # type: ignore[arg-type]
        token=mint_worker_room_token(
            api_key=settings.livekit_api_key,  # type: ignore[arg-type]
            api_secret=settings.livekit_api_secret,  # type: ignore[arg-type]
            room_name=peer_room,
            worker_identity=f"worker-peer-{session_id.hex[:6]}",
        ),
        room_name=peer_room,
        worker_identity=f"worker-peer-{session_id.hex[:6]}",
    )

    stt_app = SarvamSaarasSttClient(
        api_key=settings.sarvam_api_key,
        direction="app_to_pstn",
        config=SaarasSttConfig(language_code="ta-IN", silence_duration_ms=700),
    )
    stt_peer = SarvamSaarasSttClient(
        api_key=settings.sarvam_api_key,
        direction="pstn_to_app",
        config=SaarasSttConfig(language_code="te-IN", silence_duration_ms=700),
    )
    translator = SarvamMayuraTranslationClient(api_key=settings.sarvam_api_key)
    tts_app = SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=BulbulTtsConfig())
    tts_peer = SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=BulbulTtsConfig())

    caption_events: list[tuple[str, bool]] = []

    def _on_caption(ev: EphemeralCaptionEvent) -> None:
        # Record strictly technical metadata (direction & is_final), never transcript text
        caption_events.append((ev.direction, ev.is_final))

    worker = BidirectionalInterpreterWorker(
        app_endpoint=worker_app_ep,
        peer_endpoint=worker_peer_ep,
        call_type="internet",
        expected_app_identity=caller_id,
        expected_peer_identity=peer_id,
        my_language="ta-IN",
        other_language="te-IN",
        stt_app=stt_app,
        stt_pstn=stt_peer,
        translator=translator,
        tts_app=tts_app,
        tts_pstn=tts_peer,
        consent_confirmed=True,
        on_caption=_on_caption,
    )

    # Pre-synthesize test prompts into RAM before joining call rooms
    synth_gen = SarvamBulbulTtsClient(api_key=settings.sarvam_api_key)
    ta_speech_frames = await _synthesize_test_speech(synth_gen, "வணக்கம், நான் நலமாக இருக்கிறேன்.", "ta-IN")
    te_speech_frames = await _synthesize_test_speech(synth_gen, "నమస్కారం, నేను బాగున్నాను.", "te-IN")

    try:
        await asyncio.gather(caller_client.connect(), peer_client.connect())
        await worker.start(initial_mode=BridgeMode.PASSTHROUGH, consent_confirmed=True)
        await asyncio.sleep(1.0)  # allow track subscriptions to settle

        # Phase A: Passthrough verification (active non-silent audio frames must traverse -app -> worker -> -peer)
        caller_client.reset_phase_counter()
        peer_client.reset_phase_counter()
        tone = [
            PcmFrame(
                data=struct.pack("<960h", *([450] * 960)),
                sample_rate=48000,
                num_channels=1,
                samples_per_channel=960,
            )
        ] * 25
        await caller_client.send_frames(tone)
        deadline_p = time.perf_counter() + 4.0
        while peer_client.active_rx_phase == 0 and time.perf_counter() < deadline_p:
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.4)
        passthrough_peer_active_rx = peer_client.active_rx_phase

        # Phase B: Switch to TRANSLATED and verify both directions
        st = await worker.set_mode(BridgeMode.TRANSLATED, consent_confirmed=True)
        assert st == WorkerState.READY_TRANSLATED, f"Unexpected worker state: {st}"

        # Assert zero raw leakage while sending a brief non-silent tone that triggers no speech transcript
        caller_client.reset_phase_counter()
        peer_client.reset_phase_counter()
        await caller_client.send_frames(tone[:5])
        await asyncio.sleep(0.5)
        raw_leak_active_frames = peer_client.active_rx_phase

        # Direction 1: Tamil speech in -app -> Translated Telugu speech received in -peer
        peer_client.reset_phase_counter()
        t_ta_start = time.perf_counter()
        await caller_client.send_frames(ta_speech_frames)
        deadline = time.perf_counter() + 18.0
        while (
            peer_client.active_rx_phase == 0 or worker.metrics.utterances_completed.get("app_to_pstn", 0) < 1
        ) and time.perf_counter() < deadline:
            await asyncio.sleep(0.1)
        ta_to_te_first_audio_ms = round((time.perf_counter() - t_ta_start) * 1000.0, 1)
        await asyncio.sleep(1.5)
        peer_translated_active_rx = peer_client.active_rx_phase

        # Direction 2: Telugu speech in -peer -> Translated Tamil speech received in -app
        caller_client.reset_phase_counter()
        t_te_start = time.perf_counter()
        await peer_client.send_frames(te_speech_frames)
        deadline = time.perf_counter() + 18.0
        while (
            caller_client.active_rx_phase == 0 or worker.metrics.utterances_completed.get("pstn_to_app", 0) < 1
        ) and time.perf_counter() < deadline:
            await asyncio.sleep(0.1)
        te_to_ta_first_audio_ms = round((time.perf_counter() - t_te_start) * 1000.0, 1)
        await asyncio.sleep(1.5)
        app_translated_active_rx = caller_client.active_rx_phase

        summary = worker.metrics.summary()
        print("=== CHECKPOINT 5 LIVE CLOUD VERIFICATION SUMMARY ===")
        print(f"session_id={session_id}")
        print(f"app_room={app_room} peer_room={peer_room}")
        print(f"passthrough_peer_active_rx_frames={passthrough_peer_active_rx}")
        print(f"raw_leak_active_frames_in_translated_mode={raw_leak_active_frames}")
        print(f"translated_peer_active_rx_frames={peer_translated_active_rx}")
        print(f"translated_app_active_rx_frames={app_translated_active_rx}")
        print(f"ta_to_te_turn_plus_e2e_ms={ta_to_te_first_audio_ms}")
        print(f"te_to_ta_turn_plus_e2e_ms={te_to_ta_first_audio_ms}")
        print(f"caption_events_emitted={len(caption_events)}")
        print(f"stt_app_finals={stt_app.final_utterance_count} stt_app_errors={stt_app.error_count}")
        print(f"stt_peer_finals={stt_peer.final_utterance_count} stt_peer_errors={stt_peer.error_count}")
        print(f"metrics_summary={summary}")
        print(f"metrics_tts_utterances_app_to_other={tts_peer.synthesis_count}")
        print(f"metrics_tts_utterances_other_to_app={tts_app.synthesis_count}")
        print(f"metrics_blocked_raw_frames_translated={worker.blocked_raw_frames_in_translated_mode}")
        print(f"metrics_rejected_unauthorized_frames={worker.rejected_unauthorized_frames}")
        passed = (
            passthrough_peer_active_rx > 0
            and raw_leak_active_frames == 0
            and peer_translated_active_rx > 0
            and app_translated_active_rx > 0
            and worker.metrics.utterances_completed.get("app_to_pstn", 0) >= 1
            and worker.metrics.utterances_completed.get("pstn_to_app", 0) >= 1
        )
        print("RESULT=PASS" if passed else "RESULT=FAILED")
        return 0 if passed else 1
    finally:
        await worker.stop()
        await caller_client.disconnect()
        await peer_client.disconnect()
        # Clean up ephemeral cloud rooms
        lk_http_url = settings.livekit_url.replace("wss://", "https://").replace("ws://", "http://")  # type: ignore[union-attr]
        async with api.LiveKitAPI(lk_http_url, settings.livekit_api_key, settings.livekit_api_secret) as lk:
            for rname in (app_room, peer_room):
                try:
                    await lk.room.delete_room(api.DeleteRoomRequest(room=rname))
                except Exception:
                    pass


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(asyncio.run(main()))
