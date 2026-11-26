"""
Tests for WorkerControlServer (Checkpoint 2):
- Bearer token auth enforcement (401 on missing/wrong token)
- Replay protection (request_id idempotency & monotonic seq rejection)
- Authorized PASSTHROUGH <-> TRANSLATED synchronization and fail-closed rejection
"""

from __future__ import annotations

import uuid

import httpx

from app.bridge import BridgeMode, FakeRoomEndpoint
from app.bulbul_tts import FakeBulbulTtsClient
from app.config import get_app_room_name, get_peer_room_name
from app.interpreter_worker import BidirectionalInterpreterWorker, WorkerState
from app.main import WorkerControlServer
from app.mayura_translate import FakeTranslationClient
from app.saaras_stt import FakeSaarasSttClient


async def test_worker_control_server_auth_replay_and_mode_sync():
    sid = uuid.uuid4()
    worker = BidirectionalInterpreterWorker(
        app_endpoint=FakeRoomEndpoint(_room_name=get_app_room_name(sid), _worker_identity="w-app"),
        peer_endpoint=FakeRoomEndpoint(_room_name=get_peer_room_name(sid), _worker_identity="w-peer"),
        call_type="internet",
        expected_app_identity="caller-1",
        expected_peer_identity="peer-2",
        stt_app=FakeSaarasSttClient(direction="app_to_pstn", language_code="ta-IN"),
        stt_pstn=FakeSaarasSttClient(direction="pstn_to_app", language_code="te-IN"),
        translator=FakeTranslationClient(),
        tts_app=FakeBulbulTtsClient(),
        tts_pstn=FakeBulbulTtsClient(),
        consent_confirmed=False,
    )
    await worker.start(initial_mode=BridgeMode.PASSTHROUGH, consent_confirmed=False)

    import asyncio

    stop_ev = asyncio.Event()
    srv = WorkerControlServer(
        worker=worker,
        session_id=sid,
        worker_token="tb_wrk.test.secret",
        stop_event=stop_ev,
    )
    port = await srv.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer tb_wrk.test.secret"}

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            # 1. Rejects unauthenticated or wrong Bearer token (401)
            assert (await client.get(f"{base}/health")).status_code == 401
            assert (
                await client.post(
                    f"{base}/control/mode",
                    json={"mode": "translated", "consent_confirmed": True, "seq": 1},
                    headers={"Authorization": "Bearer wrong"},
                )
            ).status_code == 401

            # 2. Health returns live runtime metadata
            h = await client.get(f"{base}/health", headers=headers)
            assert h.status_code == 200
            assert h.json()["audio_mode"] == "passthrough"
            assert h.json()["translation_ready"] is True

            # 3. Mode TRANSLATED without consent fails closed cleanly (ok=False)
            fail_r = await client.post(
                f"{base}/control/mode",
                json={"mode": "translated", "consent_confirmed": False, "request_id": "req-1", "seq": 1},
                headers=headers,
            )
            assert fail_r.status_code == 200
            assert fail_r.json()["ok"] is False
            assert worker.state == WorkerState.TRANSLATION_UNAVAILABLE_FAIL_CLOSED

            # 4. Stale seq rejected with 409
            stale = await client.post(
                f"{base}/control/mode",
                json={"mode": "passthrough", "consent_confirmed": True, "request_id": "req-stale", "seq": 1},
                headers=headers,
            )
            assert stale.status_code == 409

            # 5. Valid TRANSLATED with consent activates cleanly
            ok_tr = await client.post(
                f"{base}/control/mode",
                json={"mode": "translated", "consent_confirmed": True, "request_id": "req-2", "seq": 2},
                headers=headers,
            )
            assert ok_tr.status_code == 200
            assert ok_tr.json()["ok"] is True
            assert worker.state == WorkerState.READY_TRANSLATED

            # 6. Duplicate request_id is idempotent
            dup = await client.post(
                f"{base}/control/mode",
                json={"mode": "translated", "consent_confirmed": True, "request_id": "req-2", "seq": 2},
                headers=headers,
            )
            assert dup.status_code == 200
            assert dup.json()["reason"] == "duplicate_idempotent"

            # 7. Valid return to PASSTHROUGH
            ok_pass = await client.post(
                f"{base}/control/mode",
                json={"mode": "passthrough", "consent_confirmed": True, "request_id": "req-3", "seq": 3},
                headers=headers,
            )
            assert ok_pass.status_code == 200
            assert worker.state == WorkerState.READY_PASSTHROUGH

            # 8. Control stop sets stop_ev
            st = await client.post(f"{base}/control/stop", headers=headers)
            assert st.status_code == 200
            assert stop_ev.is_set()
    finally:
        await srv.close()
        await worker.stop()
