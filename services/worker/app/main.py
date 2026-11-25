"""
CLI entrypoint for launching the isolated two-room passthrough bridge worker for a CallSession.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import uuid

from app.bridge import BridgeMode, LiveKitRoomEndpoint, TwoRoomPassthroughBridge
from app.config import (
    WorkerSettings,
    get_app_room_name,
    get_pstn_room_name,
    mint_worker_room_token,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("talkbridge.worker")


async def run_bridge(
    *,
    session_id: uuid.UUID,
    device_id: uuid.UUID,
    sip_identity: str | None,
    mode: BridgeMode,
    settings: WorkerSettings,
) -> None:
    if not settings.is_livekit_configured:
        raise RuntimeError("LiveKit Cloud credentials (LIVEKIT_URL, API_KEY, API_SECRET) are required")

    assert settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret
    app_room = get_app_room_name(session_id)
    pstn_room = get_pstn_room_name(session_id)
    app_worker_id = f"worker-app-{session_id.hex[:8]}"
    pstn_worker_id = f"worker-pstn-{session_id.hex[:8]}"

    app_token = mint_worker_room_token(
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        room_name=app_room,
        worker_identity=app_worker_id,
    )
    pstn_token = mint_worker_room_token(
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
        room_name=pstn_room,
        worker_identity=pstn_worker_id,
    )

    bridge = TwoRoomPassthroughBridge(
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
            token=pstn_token,
            room_name=pstn_room,
            worker_identity=pstn_worker_id,
            sample_rate=settings.sample_rate,
            num_channels=settings.num_channels,
        ),
        expected_app_identity=str(device_id),
        expected_pstn_identity=sip_identity,
        sample_rate=settings.sample_rate,
        frame_duration_ms=settings.frame_duration_ms,
        max_queue_frames=settings.max_queue_frames,
        translator_available=False,
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    await bridge.start(initial_mode=mode)
    logger.info("Two-room passthrough bridge started for session=%s mode=%s", session_id, mode.value)
    await stop_event.wait()
    await bridge.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TalkBridge isolated two-room audio bridge")
    parser.add_argument("--session-id", required=True, type=uuid.UUID)
    parser.add_argument("--device-id", required=True, type=uuid.UUID)
    parser.add_argument("--sip-identity", default=None)
    parser.add_argument("--mode", default="passthrough", choices=["passthrough", "translated"])
    args = parser.parse_args()

    settings = WorkerSettings.from_env()
    asyncio.run(
        run_bridge(
            session_id=args.session_id,
            device_id=args.device_id,
            sip_identity=args.sip_identity,
            mode=BridgeMode(args.mode),
            settings=settings,
        )
    )


if __name__ == "__main__":
    main()
