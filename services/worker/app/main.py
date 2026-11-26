"""
CLI entrypoint for launching the isolated two-room TalkBridge interpreter worker for a CallSession.
Runs a session-token-authenticated loopback control server for backend mode synchronization
and reports readiness/heartbeats back to the FastAPI control plane.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import hmac
import json
import logging
import os
import signal
import uuid
from typing import Any

import httpx

from app.bridge import BridgeMode, LiveKitRoomEndpoint
from app.bulbul_tts import SarvamBulbulTtsClient
from app.config import (
    WorkerSettings,
    get_app_room_name,
    get_peer_room_name,
    get_pstn_room_name,
    mint_worker_room_token,
)
from app.interpreter_worker import BidirectionalInterpreterWorker, WorkerState, default_bulbul_config
from app.mayura_translate import SarvamMayuraTranslationClient
from app.saaras_stt import SaarasSttConfig, SarvamSaarasSttClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("talkbridge.worker")


class WorkerControlServer:
    """
    Lightweight loopback HTTP/1.1 control server embedded in the worker runtime.
    Enforces Bearer token auth (TALKBRIDGE_WORKER_TOKEN), replay protection (request_id),
    and monotonic sequence ordering on backend -> worker mode transitions.
    """

    def __init__(
        self,
        *,
        worker: BidirectionalInterpreterWorker,
        session_id: uuid.UUID,
        worker_token: str | None,
        stop_event: asyncio.Event,
    ) -> None:
        self.worker = worker
        self.session_id = session_id
        self.worker_token = worker_token
        self.stop_event = stop_event
        self._server: asyncio.AbstractServer | None = None
        self.bound_port: int | None = None
        self._seen_request_ids: set[str] = set()
        self._last_seq: int = -1

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> int:
        self._server = await asyncio.start_server(self._handle_conn, host, port)
        sockets = self._server.sockets or []
        self.bound_port = sockets[0].getsockname()[1] if sockets else port
        return self.bound_port

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def _send_json(self, writer: asyncio.StreamWriter, status_code: int, body: dict[str, Any]) -> None:
        raw = json.dumps(body).encode("utf-8")
        reason = {200: "OK", 400: "Bad Request", 401: "Unauthorized", 404: "Not Found", 409: "Conflict"}.get(
            status_code, "Error"
        )
        header = (
            f"HTTP/1.1 {status_code} {reason}\r\n"
            f"Content-Type: application/json\r\n"
            f"Content-Length: {len(raw)}\r\n"
            f"Connection: close\r\n\r\n"
        ).encode("ascii")
        writer.write(header + raw)
        await writer.drain()

    async def _handle_conn(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request_line = (
                (await asyncio.wait_for(reader.readline(), timeout=2.0)).decode("utf-8", errors="ignore").strip()
            )
            if not request_line:
                return
            parts = request_line.split(" ")
            method, path = (parts[0], parts[1]) if len(parts) >= 2 else ("GET", "/")

            headers: dict[str, str] = {}
            while True:
                line = (await asyncio.wait_for(reader.readline(), timeout=2.0)).decode("utf-8", errors="ignore").strip()
                if not line:
                    break
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            content_length = int(headers.get("content-length", "0") or "0")
            raw_body = (
                await asyncio.wait_for(reader.readexactly(content_length), timeout=2.0) if content_length > 0 else b""
            )

            if self.worker_token:
                auth = headers.get("authorization", "")
                supplied = auth.split(" ", 1)[1].strip() if auth.lower().startswith("bearer ") else ""
                if not supplied or not hmac.compare_digest(supplied, self.worker_token):
                    await self._send_json(writer, 401, {"ok": False, "reason": "unauthorized"})
                    return

            if method == "GET" and path == "/health":
                await self._send_json(
                    writer,
                    200,
                    {
                        "ok": True,
                        "session_id": str(self.session_id),
                        "pid": os.getpid(),
                        "worker_state": self.worker.state.value,
                        "audio_mode": self.worker.mode.value,
                        "translation_ready": self.worker.is_translation_pipeline_ready,
                        "app_connected": self.worker.app_endpoint.is_connected,
                        "other_connected": self.worker.pstn_endpoint.is_connected,
                    },
                )
                return

            if method == "POST" and path == "/control/mode":
                payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                req_id = payload.get("request_id")
                seq = int(payload.get("seq", 0))
                if req_id:
                    if req_id in self._seen_request_ids:
                        await self._send_json(
                            writer,
                            200,
                            {
                                "ok": True,
                                "mode": self.worker.mode.value,
                                "worker_state": self.worker.state.value,
                                "reason": "duplicate_idempotent",
                            },
                        )
                        return
                    self._seen_request_ids.add(str(req_id))
                if seq and seq <= self._last_seq:
                    await self._send_json(writer, 409, {"ok": False, "reason": "stale_sequence"})
                    return
                if seq:
                    self._last_seq = seq

                target_mode = BridgeMode(payload["mode"])
                consent_ok = bool(payload.get("consent_confirmed", False))
                new_state = await self.worker.set_mode(target_mode, consent_confirmed=consent_ok)
                if target_mode == BridgeMode.TRANSLATED and new_state != WorkerState.READY_TRANSLATED:
                    await self._send_json(
                        writer,
                        200,
                        {
                            "ok": False,
                            "mode": self.worker.mode.value,
                            "worker_state": new_state.value,
                            "reason": "translation_fail_closed",
                        },
                    )
                    return

                await self._send_json(
                    writer,
                    200,
                    {
                        "ok": True,
                        "mode": self.worker.mode.value,
                        "worker_state": new_state.value,
                    },
                )
                return

            if method == "POST" and path == "/control/pstn-consent":
                payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                played = await self.worker.announce_pstn_consent_notice(
                    notice_text=payload.get("notice_text"),
                )
                await self._send_json(
                    writer,
                    200 if played else 400,
                    {
                        "ok": played,
                        "disclosure_generated": self.worker.disclosure_generated,
                        "disclosure_published": self.worker.disclosure_published,
                        "consent_notice_published": played,
                        "remote_consent_received": self.worker.remote_consent_evidence is not None,
                        "consent_confirmed": self.worker.consent_confirmed,
                    },
                )
                return

            if method == "POST" and path == "/control/pstn-consent-confirm":
                payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                evidence = str(payload.get("evidence") or "").strip()
                confirmed = self.worker.record_remote_consent(evidence=evidence)
                if not confirmed:
                    code = 409 if not self.worker.disclosure_published else 400
                    await self._send_json(
                        writer,
                        code,
                        {
                            "ok": False,
                            "disclosure_published": self.worker.disclosure_published,
                            "consent_confirmed": self.worker.consent_confirmed,
                            "error": (
                                "Disclosure must be published before recording remote consent"
                                if not self.worker.disclosure_published
                                else "Valid consent evidence is required"
                            ),
                        },
                    )
                    return
                await self._send_json(
                    writer,
                    200,
                    {
                        "ok": True,
                        "disclosure_generated": self.worker.disclosure_generated,
                        "disclosure_published": self.worker.disclosure_published,
                        "remote_consent_received": True,
                        "consent_confirmed": True,
                        "evidence": self.worker.remote_consent_evidence,
                    },
                )
                return

            if method == "POST" and path == "/control/stop":
                self.stop_event.set()
                await self._send_json(writer, 200, {"ok": True, "worker_state": "stopping"})
                return

            await self._send_json(writer, 404, {"ok": False, "reason": "not_found"})
        except Exception as exc:
            with contextlib.suppress(Exception):
                await self._send_json(writer, 400, {"ok": False, "reason": type(exc).__name__})
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


async def _post_worker_status(
    *,
    backend_url: str | None,
    session_id: uuid.UUID,
    worker_token: str | None,
    worker_status: str,
    control_url: str | None,
    audio_mode: str,
    translation_ready: bool,
    pstn_consent_played: bool = False,
    reason: str | None = None,
) -> None:
    if not backend_url or not worker_token:
        return
    url = f"{backend_url.rstrip('/')}/v1/internet-calls/{session_id}/worker-status"
    payload: dict[str, Any] = {
        "worker_status": worker_status,
        "pstn_consent_played": pstn_consent_played,
        "control_url": control_url,
        "pid": os.getpid(),
        "audio_mode": audio_mode,
        "translation_ready": translation_ready,
    }
    if reason:
        payload["reason"] = reason[:64]
    headers = {"Authorization": f"Bearer {worker_token}"}
    with contextlib.suppress(Exception):
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(url, json=payload, headers=headers)


async def run_worker(
    *,
    session_id: uuid.UUID,
    device_id: uuid.UUID,
    call_type: str = "regular_number",
    sip_identity: str | None = None,
    peer_identity: str | None = None,
    my_language: str = "ta-IN",
    other_language: str = "te-IN",
    mode: BridgeMode = BridgeMode.PASSTHROUGH,
    consent_confirmed: bool = False,
    backend_url: str | None = None,
    control_port: int = 0,
    settings: WorkerSettings,
) -> None:
    if not settings.is_livekit_configured:
        raise RuntimeError("LiveKit Cloud credentials (LIVEKIT_URL, API_KEY, API_SECRET) are required")

    assert settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret
    worker_token = os.environ.get("TALKBRIDGE_WORKER_TOKEN")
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
        session_id=str(session_id),
    )

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    control_server = WorkerControlServer(
        worker=worker,
        session_id=session_id,
        worker_token=worker_token,
        stop_event=stop_event,
    )
    bound_port = await control_server.start("127.0.0.1", control_port)
    control_url = f"http://127.0.0.1:{bound_port}"

    async def _heartbeat_loop() -> None:
        while not stop_event.is_set():
            await _post_worker_status(
                backend_url=backend_url,
                session_id=session_id,
                worker_token=worker_token,
                worker_status="ready"
                if worker.state in (WorkerState.READY_PASSTHROUGH, WorkerState.READY_TRANSLATED)
                else "failed",
                control_url=control_url,
                audio_mode=worker.mode.value,
                translation_ready=worker.is_translation_pipeline_ready,
            )
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=5.0)

    hb_task: asyncio.Task[None] | None = None
    try:
        await worker.start(initial_mode=mode, consent_confirmed=consent_confirmed)
        logger.info(
            "Interpreter worker ready session=%s call_type=%s state=%s control_url=%s",
            session_id,
            call_type,
            worker.state.value,
            control_url,
        )
        hb_task = asyncio.create_task(_heartbeat_loop())
        await stop_event.wait()
    except Exception as exc:
        logger.exception("Worker failed session=%s: %s", session_id, type(exc).__name__)
        await _post_worker_status(
            backend_url=backend_url,
            session_id=session_id,
            worker_token=worker_token,
            worker_status="failed",
            control_url=None,
            audio_mode="stopped",
            translation_ready=False,
            reason=f"worker_error:{type(exc).__name__}",
        )
        raise
    finally:
        stop_event.set()
        if hb_task is not None:
            hb_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await hb_task
        await worker.stop()
        await _post_worker_status(
            backend_url=backend_url,
            session_id=session_id,
            worker_token=worker_token,
            worker_status="stopped",
            control_url=None,
            audio_mode="stopped",
            translation_ready=False,
        )
        await control_server.close()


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
    parser.add_argument("--backend-url", default=None)
    parser.add_argument("--control-port", default=0, type=int)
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
            backend_url=args.backend_url,
            control_port=args.control_port,
            settings=settings,
        )
    )


if __name__ == "__main__":
    main()
