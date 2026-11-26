"""
CLI entrypoint for launching the isolated two-room TalkBridge interpreter worker for a CallSession.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import uuid

from app.bridge import BridgeMode, LiveKitRoomEndpoint
from app.bulbul_tts import SarvamBulbulTtsClient
from app.config import (
    WorkerSettings,
    get_app_room_name,
    get_peer_room_name,
    get_pstn_room_name,
    mint_worker_room_token,
)
from app.interpreter_worker import BidirectionalInterpreterWorker, default_bulbul_config
from app.mayura_translate import SarvamMayuraTranslationClient
from app.saaras_stt import SaarasSttConfig, SarvamSaarasSttClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("talkbridge.worker")


async def run_worker(
    *,
    session_id: uuid.UUID,
    device_id: uuid.UUID,
    call_type: str = "regular_number",
    sip_identity: str | None = None,
    peer_identity: str | None = None,
    my_language: str,
    other_language: str,
    mode: BridgeMode,
    consent_confirmed: bool,
    settings: WorkerSettings,
) -> None:
    if not settings.is_livekit_configured:
        raise RuntimeError("LiveKit Cloud credentials (LIVEKIT_URL, API_KEY, API_SECRET) are required")

    assert settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret
    app_room = get_app_room_name(session_id)
    counterpart_room = get_peer_room_name(session_id) if call_type == "internet" else get_pstn_room_name(session_id)
    app_worker_id = f"worker-app-{session_id.hex[:8]}"
    counterpart_worker_id = (
        f"worker-peer-{session_id.hex[:8]}" if call_type == "internet" else f"worker-pstn-{session_id.hex[:8]}"
    )

    app_token = mint_worker_room_token(
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        room_name=app_room,
        worker_identity=app_worker_id,
    )
    counterpart_token = mint_worker_room_token(
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        room_name=counterpart_room,
        worker_identity=counterpart_worker_id,
    )

    stt_app = None
    stt_pstn = None
    translator = None
    tts_app = None
    tts_pstn = None

    if settings.sarvam_api_key:
        stt_app = SarvamSaarasSttClient(
            api_key=settings.sarvam_api_key,
            direction="app_to_pstn",
            config=SaarasSttConfig(language_code=my_language),
        )
        stt_pstn = SarvamSaarasSttClient(
            api_key=settings.sarvam_api_key,
            direction="pstn_to_app",
            config=SaarasSttConfig(language_code=other_language),
        )
        translator = SarvamMayuraTranslationClient(api_key=settings.sarvam_api_key)
        tts_cfg = default_bulbul_config()
        tts_app = SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=tts_cfg)
        tts_pstn = SarvamBulbulTtsClient(api_key=settings.sarvam_api_key, config=tts_cfg)

    worker = BidirectionalInterpreterWorker(
        app_endpoint=LiveKitRoomEndpoint(
            server_url=settings.livekit_url,
            token=app_token,
            room_name=app_room,
            worker_identity=app_worker_id,
            sample_rate=settings.sample_rate,
            num_channels=settings.num_channels,
        ),
        pstn_endpoint=LiveKitRoomEndpoint(
            server_url=settings.livekit_url,
            token=counterpart_token,
            room_name=counterpart_room,
            worker_identity=counterpart_worker_id,
            sample_rate=settings.sample_rate,
            num_channels=settings.num_channels,
        ),
        call_type=call_type,
        expected_app_identity=str(device_id),
        expected_pstn_identity=peer_identity if call_type == "internet" else sip_identity,
        my_language=my_language,
        other_language=other_language,
        stt_app=stt_app,
        stt_pstn=stt_pstn,
        translator=translator,
        tts_app=tts_app,
        tts_pstn=tts_pstn,
        sample_rate=settings.sample_rate,
        frame_duration_ms=settings.frame_duration_ms,
        consent_confirmed=consent_confirmed,
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    await worker.start(initial_mode=mode, consent_confirmed=consent_confirmed)
    logger.info(
        "Interpreter worker started session=%s call_type=%s state=%s",
        session_id,
        call_type,
        worker.state.value,
    )
    await stop_event.wait()
    await worker.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TalkBridge isolated two-room interpreter worker")
    parser.add_argument("--session-id", required=True, type=uuid.UUID)
    parser.add_argument("--device-id", required=True, type=uuid.UUID)
    parser.add_argument("--call-type", default="regular_number", choices=["internet", "regular_number"])
    parser.add_argument("--sip-identity", default=None)
    parser.add_argument("--peer-identity", default=None)
    parser.add_argument("--my-language", default="ta-IN", choices=["ta-IN", "te-IN"])
    parser.add_argument("--other-language", default="te-IN", choices=["ta-IN", "te-IN"])
    parser.add_argument("--mode", default="passthrough", choices=["passthrough", "translated"])
    parser.add_argument("--consent-confirmed", action="store_true")
    args = parser.parse_args()

    settings = WorkerSettings.from_env()
    asyncio.run(
        run_worker(
            session_id=args.session_id,
            device_id=args.device_id,
            call_type=args.call_type,
            sip_identity=args.sip_identity,
            peer_identity=args.peer_identity,
            my_language=args.my_language,
            other_language=args.other_language,
            mode=BridgeMode(args.mode),
            consent_confirmed=args.consent_confirmed,
            settings=settings,
        )
    )


if __name__ == "__main__":
    main()
