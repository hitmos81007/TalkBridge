"""
Manual bounded live smoke test for Sprint 5 (Checkpoints 6 & 7):
Verifies REAL Sarvam AI (Saaras v4 STT -> Mayura v1 Translate -> Bulbul v4 Flash TTS)
and REAL LiveKit Cloud two-room media transport using short synthetic voice samples in memory.

Never runs continuously in CI, never writes audio or transcripts to disk, never logs secrets.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from livekit import api, rtc

ROOT_DIR = Path(__file__).resolve().parent.parent
WORKER_DIR = ROOT_DIR / "services" / "worker"
sys.path.insert(0, str(WORKER_DIR))

from app.audio_utils import PcmFrame  # noqa: E402
from app.bridge import BridgeMode, LiveKitRoomEndpoint  # noqa: E402
from app.bulbul_tts import BulbulTtsConfig, SarvamBulbulTtsClient  # noqa: E402
from app.config import WorkerSettings, get_app_room_name, get_pstn_room_name, mint_worker_room_token  # noqa: E402
from app.interpreter_worker import BidirectionalInterpreterWorker  # noqa: E402
from app.mayura_translate import SarvamMayuraTranslationClient  # noqa: E402
from app.saaras_stt import SaarasSttConfig, SarvamSaarasSttClient  # noqa: E402


async def run_direct_sarvam_direction_test(
    *,
    api_key: str,
    src_lang: str,
    dst_lang: str,
    seed_phrase: str,
) -> dict[str, object]:
    """Generates a short in-memory voice sample and runs Saaras -> Mayura -> Bulbul live."""
    tts = SarvamBulbulTtsClient(
        api_key=api_key,
        config=BulbulTtsConfig(speech_sample_rate=22050, target_sample_rate=48000, frame_duration_ms=20),
    )
    seed_frames: list[PcmFrame] = []
    async for ev in tts.stream_synthesis(utterance_id=f"seed-{src_lang}", text=seed_phrase, target_language=src_lang):
        seed_frames.append(ev.frame)

    stt = SarvamSaarasSttClient(
        api_key=api_key,
        direction=f"{src_lang}_to_{dst_lang}",
        config=SaarasSttConfig(language_code=src_lang, sample_rate=16000, silence_duration_ms=700),
    )
    translator = SarvamMayuraTranslationClient(api_key=api_key)

    final_event = asyncio.Event()
    captured: dict[str, object] = {}

    async def on_tx(tx) -> None:
        if tx.is_final and tx.text.strip():
            captured["stt_text_len"] = len(tx.text)
            captured["stt_lat_ms"] = tx.stt_latency_ms
            captured["text"] = tx.text
            final_event.set()

    await stt.start(on_transcript=on_tx)
    for f in seed_frames:
        await stt.push_audio_frame(f)
        await asyncio.sleep(0.01)

    # Send 1.5s silence for clean VAD endpointing
    silence = PcmFrame(data=b"\x00" * 1920, sample_rate=48000, num_channels=1, samples_per_channel=960)
    for _ in range(75):
        await stt.push_audio_frame(silence)
        await asyncio.sleep(0.01)
    await stt.flush()

    t_wait0 = time.perf_counter()
    await asyncio.wait_for(final_event.wait(), timeout=15.0)
    stt_wall_ms = (time.perf_counter() - t_wait0) * 1000.0
    await stt.stop()

    tr_res = await translator.translate(
        utterance_id=f"smoke-{src_lang}",
        direction=f"{src_lang}_to_{dst_lang}",
        text=str(captured["text"]),
        source_language=src_lang,
        target_language=dst_lang,
    )
    await translator.close()

    out_frames = 0
    tts_ttfc_ms = None
    async for out_ev in tts.stream_synthesis(
        utterance_id=f"out-{dst_lang}",
        text=tr_res.translated_text,
        target_language=dst_lang,
    ):
        if out_ev.is_first_chunk:
            tts_ttfc_ms = out_ev.ttfc_ms
        out_frames += 1

    return {
        "pair": f"{src_lang}->{dst_lang}",
        "seed_frames": len(seed_frames),
        "stt_text_len": captured["stt_text_len"],
        "stt_final_latency_ms": round(float(captured["stt_lat_ms"] or stt_wall_ms), 1),
        "translation_latency_ms": round(tr_res.latency_ms, 1),
        "translated_text_len": len(tr_res.translated_text),
        "tts_ttfc_ms": round(float(tts_ttfc_ms or 0.0), 1),
        "tts_output_frames": out_frames,
    }


async def run_livekit_translated_cloud_smoke(settings: WorkerSettings) -> dict[str, object]:
    """Tests BidirectionalInterpreterWorker across two REAL LiveKit Cloud rooms in TRANSLATED mode."""
    assert settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret and settings.sarvam_api_key
    sid = uuid.uuid4()
    app_room = get_app_room_name(sid)
    pstn_room = get_pstn_room_name(sid)
    app_uid = f"smoke-app-{sid.hex[:6]}"
    pstn_uid = f"smoke-pstn-{sid.hex[:6]}"
    w_app = f"worker-app-{sid.hex[:6]}"
    w_pstn = f"worker-pstn-{sid.hex[:6]}"

    tts_cfg = BulbulTtsConfig(speech_sample_rate=22050, target_sample_rate=48000, frame_duration_ms=20)
    seed_tts = SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=tts_cfg)
    seed_frames = [
        ev.frame
        async for ev in seed_tts.stream_synthesis(
            utterance_id="lk-seed",
            text="நான் ஐந்து நிமிடங்களில் வருவேன்",
            target_language="ta-IN",
        )
    ]

    worker = BidirectionalInterpreterWorker(
        app_endpoint=LiveKitRoomEndpoint(
            server_url=settings.livekit_url,
            token=mint_worker_room_token(
                api_key=settings.livekit_api_key,
                api_secret=settings.livekit_api_secret,
                room_name=app_room,
                worker_identity=w_app,
            ),
            room_name=app_room,
            worker_identity=w_app,
        ),
        pstn_endpoint=LiveKitRoomEndpoint(
            server_url=settings.livekit_url,
            token=mint_worker_room_token(
                api_key=settings.livekit_api_key,
                api_secret=settings.livekit_api_secret,
                room_name=pstn_room,
                worker_identity=w_pstn,
            ),
            room_name=pstn_room,
            worker_identity=w_pstn,
        ),
        expected_app_identity=app_uid,
        expected_pstn_identity=pstn_uid,
        my_language="ta-IN",
        other_language="te-IN",
        stt_app=SarvamSaarasSttClient(
            api_key=settings.sarvam_api_key,
            direction="app_to_pstn",
            config=SaarasSttConfig(language_code="ta-IN", silence_duration_ms=700),
        ),
        stt_pstn=SarvamSaarasSttClient(
            api_key=settings.sarvam_api_key,
            direction="pstn_to_app",
            config=SaarasSttConfig(language_code="te-IN", silence_duration_ms=700),
        ),
        translator=SarvamMayuraTranslationClient(api_key=settings.sarvam_api_key),
        tts_app=SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=tts_cfg),
        tts_pstn=SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=tts_cfg),
        consent_confirmed=True,
    )

    await worker.start(initial_mode=BridgeMode.TRANSLATED, consent_confirmed=True)

    app_client = rtc.Room()
    pstn_client = rtc.Room()
    pstn_frames_received = 0
    got_translated_audio = asyncio.Event()

    @pstn_client.on("track_subscribed")
    def on_pstn_sub(track, _pub, _participant):
        async def consume():
            nonlocal pstn_frames_received
            st = rtc.AudioStream(track, sample_rate=48000, num_channels=1)
            async for ev in st:
                # Only count meaningful synthesized speech energy (ignore Opus DTX comfort noise < 200 int16 peak)
                import struct

                pcm = bytes(ev.frame.data)
                if len(pcm) >= 200:
                    peak = max(abs(x) for x in struct.unpack(f"<{len(pcm) // 2}h", pcm))
                    if peak >= 200 and worker.metrics.utterances_completed.get("app_to_pstn", 0) >= 1:
                        pstn_frames_received += 1
                        if pstn_frames_received >= 5:
                            got_translated_audio.set()
                            break
            await st.aclose()

        asyncio.create_task(consume())

    tok_a = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(app_uid)
        .with_grants(api.VideoGrants(room_join=True, room=app_room, can_publish=True, can_subscribe=True))
        .to_jwt()
    )
    tok_p = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(pstn_uid)
        .with_grants(api.VideoGrants(room_join=True, room=pstn_room, can_publish=True, can_subscribe=True))
        .to_jwt()
    )
    await app_client.connect(settings.livekit_url, tok_a)
    await pstn_client.connect(settings.livekit_url, tok_p)

    src = rtc.AudioSource(48000, 1)
    trk = rtc.LocalAudioTrack.create_audio_track("app-mic", src)
    await app_client.local_participant.publish_track(trk, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
    await asyncio.sleep(0.5)

    for f in seed_frames:
        await src.capture_frame(rtc.AudioFrame(f.data, f.sample_rate, f.num_channels, f.samples_per_channel))
        await asyncio.sleep(0.02)
    silence = b"\x00" * 1920
    for _ in range(70):
        await src.capture_frame(rtc.AudioFrame(silence, 48000, 1, 960))
        await asyncio.sleep(0.02)

    try:
        await asyncio.wait_for(got_translated_audio.wait(), timeout=25.0)
    except asyncio.TimeoutError:
        pass

    summary = worker.metrics.summary()
    result = {
        "worker_state": worker.state.value,
        "pstn_frames_received": pstn_frames_received,
        "forwarded_passthrough_frames": worker.forwarded_passthrough_frames,
        "metrics": summary,
    }

    await app_client.disconnect()
    await pstn_client.disconnect()
    await worker.stop()
    lk = api.LiveKitAPI(settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret)
    for r in (app_room, pstn_room):
        try:
            await lk.room.delete_room(api.DeleteRoomRequest(room=r))
        except Exception:
            pass
    await lk.aclose()
    return result


async def main() -> None:
    load_dotenv(WORKER_DIR / ".env")
    settings = WorkerSettings.from_env()
    if not settings.is_sarvam_configured:
        print("SARVAM_API_KEY missing")
        sys.exit(1)
    assert settings.sarvam_api_key

    print("[1/3] Running live Tamil -> Telugu pipeline smoke...")
    r_ta_te = await run_direct_sarvam_direction_test(
        api_key=settings.sarvam_api_key,
        src_lang="ta-IN",
        dst_lang="te-IN",
        seed_phrase="நான் ஐந்து நிமிடங்களில் வருவேன்",
    )
    print("RESULT_TA_TE:", r_ta_te)

    print("[2/3] Running live Telugu -> Tamil pipeline smoke...")
    r_te_ta = await run_direct_sarvam_direction_test(
        api_key=settings.sarvam_api_key,
        src_lang="te-IN",
        dst_lang="ta-IN",
        seed_phrase="మీరు ఎక్కడ ఉన్నారు",
    )
    print("RESULT_TE_TA:", r_te_ta)

    if settings.is_livekit_configured:
        print("[3/3] Running live LiveKit Cloud isolated two-room TRANSLATED smoke...")
        r_lk = await run_livekit_translated_cloud_smoke(settings)
        print("RESULT_LIVEKIT_CLOUD:", r_lk)


if __name__ == "__main__":
    asyncio.run(main())
