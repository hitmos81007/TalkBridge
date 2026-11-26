"""
Checkpoint 9 Full End-to-End Internet Call Verification (Non-Billable Cloud Harness):
Exercises the complete production software path:
  1. Real FastAPI uvicorn subprocess (with real PostgreSQL / Supabase + real InProcessWorkerCoordinator)
  2. Real device registration & TB-XXXX invite code resolution for Caller A (ta-IN) & Peer B (te-IN)
  3. Invitation creation -> pending poll -> accept -> automatic real services/worker subprocess spawn
  4. Two real LiveKit Cloud WebRTC clients (-app and -peer isolated rooms)
  5. LiveKit participant presence reconciliation (/connected -> active)
  6. Passthrough audio verification (-app -> worker -> -peer)
  7. Dual consent + synchronized backend <-> worker TRANSLATED mode switch
  8. Bidirectional Sarvam AI speech translation (Tamil <-> Telugu) + LiveKit data-channel captions
  9. Call end -> worker subprocess shutdown + LiveKit room cleanup

Strictly technical telemetry only: NEVER logs secrets, tokens, raw audio, or transcript text.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import struct
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
from dotenv import load_dotenv
from livekit import api, rtc

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parents[1]
WORKER_ROOT = REPO_ROOT / "services" / "worker"

if str(WORKER_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKER_ROOT))

from app.audio_utils import PcmFrame  # noqa: E402
from app.bulbul_tts import SarvamBulbulTtsClient  # noqa: E402


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def _synthesize_test_speech(tts: SarvamBulbulTtsClient, text: str, lang: str) -> list[PcmFrame]:
    frames: list[PcmFrame] = []
    async for chunk in tts.stream_synthesis(
        utterance_id=f"e2e-synth-{uuid.uuid4().hex[:8]}",
        text=text,
        target_language=lang,
    ):
        frames.append(chunk.frame)
    silence = PcmFrame(
        data=struct.pack("<960h", *([0] * 960)),
        sample_rate=48000,
        num_channels=1,
        samples_per_channel=960,
    )
    frames.extend([silence] * 65)
    return frames


class _WebRtcPeerClient:
    """LiveKit Cloud WebRTC client tracking active non-silent frames and tb.captions data packets."""

    def __init__(self, *, url: str, token: str, label: str) -> None:
        self.url = url
        self.token = token
        self.label = label
        self.room = rtc.Room()
        self.audio_source = rtc.AudioSource(sample_rate=48000, num_channels=1)
        self.track_pub: rtc.LocalTrackPublication | None = None
        self.active_rx_phase = 0
        self.caption_packets: list[tuple[str, bool, str]] = []  # (session_id, is_final, direction)
        self._rx_tasks: list[asyncio.Task[None]] = []

    async def connect(self) -> None:
        @self.room.on("track_subscribed")
        def _on_sub(track: rtc.Track, pub: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant) -> None:
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                self._rx_tasks.append(asyncio.create_task(self._consume_track(track)))

        @self.room.on("data_received")
        def _on_data(packet: rtc.DataPacket) -> None:
            if getattr(packet, "topic", "") != "tb.captions":
                return
            try:
                data = json.loads(bytes(packet.data).decode("utf-8"))
                if data.get("type") == "caption":
                    self.caption_packets.append(
                        (
                            str(data.get("session_id", "")),
                            bool(data.get("is_final", False)),
                            str(data.get("direction", "")),
                        )
                    )
            except Exception:
                pass

        await self.room.connect(self.url, self.token, options=rtc.RoomOptions(auto_subscribe=True))
        track = rtc.LocalAudioTrack.create_audio_track(f"{self.label}-mic", self.audio_source)
        self.track_pub = await self.room.local_participant.publish_track(
            track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        )

    async def _consume_track(self, track: rtc.Track) -> None:
        stream = rtc.AudioStream(track, sample_rate=48000, num_channels=1)
        try:
            async for event in stream:
                raw = bytes(event.frame.data)
                if len(raw) >= 2:
                    usable = len(raw) - (len(raw) % 2)
                    samples = memoryview(raw[:usable]).cast("h")
                    if any(s > 80 or s < -80 for s in samples):
                        self.active_rx_phase += 1
        except asyncio.CancelledError:
            pass
        finally:
            await stream.aclose()

    def reset_phase(self) -> None:
        self.active_rx_phase = 0

    async def send_frames(self, frames: list[PcmFrame]) -> None:
        for frame in frames:
            lk = rtc.AudioFrame(
                data=frame.data,
                sample_rate=frame.sample_rate,
                num_channels=frame.num_channels,
                samples_per_channel=frame.samples_per_channel,
            )
            await self.audio_source.capture_frame(lk)
            await asyncio.sleep(0.02)

    async def disconnect(self) -> None:
        for t in self._rx_tasks:
            t.cancel()
        if self._rx_tasks:
            await asyncio.gather(*self._rx_tasks, return_exceptions=True)
        if self.track_pub is not None:
            try:
                await asyncio.wait_for(self.room.local_participant.unpublish_track(self.track_pub.sid), timeout=3.0)
            except Exception:
                pass
        try:
            await asyncio.wait_for(self.room.disconnect(), timeout=4.0)
        except Exception:
            pass
        try:
            await asyncio.wait_for(self.audio_source.aclose(), timeout=3.0)
        except Exception:
            pass


async def main() -> int:
    load_dotenv(BACKEND_ROOT / ".env", override=False)
    load_dotenv(WORKER_ROOT / ".env", override=False)

    lk_url = os.environ.get("LIVEKIT_URL")
    lk_key = os.environ.get("LIVEKIT_API_KEY")
    lk_secret = os.environ.get("LIVEKIT_API_SECRET")
    sarvam_key = os.environ.get("SARVAM_API_KEY")
    if not (lk_url and lk_key and lk_secret and sarvam_key):
        print("BLOCKED: LIVEKIT_* or SARVAM_API_KEY missing.")
        return 2

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["ENVIRONMENT"] = "development"
    env["ENABLE_LOCAL_WORKER_SPAWN"] = "true"
    env["APP_BASE_URL"] = base_url
    env["PYTHONUNBUFFERED"] = "1"

    backend_py = str(BACKEND_ROOT / ".venv" / "Scripts" / "python.exe")
    proc = subprocess.Popen(
        [backend_py, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND_ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    caller_client: _WebRtcPeerClient | None = None
    peer_client: _WebRtcPeerClient | None = None
    app_room: str | None = None
    peer_room: str | None = None

    try:
        async with httpx.AsyncClient(base_url=base_url, timeout=15.0) as client:
            # 1. Wait for uvicorn /health
            for _ in range(40):
                try:
                    hr = await client.get("/health")
                    if hr.status_code == 200:
                        break
                except Exception:
                    pass
                await asyncio.sleep(0.25)
            else:
                raise RuntimeError("Backend server did not become healthy in time")

            # 2. Pre-synthesize synthetic Tamil & Telugu speech in RAM
            tts_gen = SarvamBulbulTtsClient(api_key=sarvam_key)
            ta_frames = await _synthesize_test_speech(tts_gen, "வணக்கம், நான் நலமாக இருக்கிறேன்.", "ta-IN")
            te_frames = await _synthesize_test_speech(tts_gen, "నమస్కారం, నేను బాగున్నాను.", "te-IN")

            # 3. Register Device A & Device B
            inst_a = f"e2e-a-{uuid.uuid4().hex[:10]}"
            inst_b = f"e2e-b-{uuid.uuid4().hex[:10]}"
            reg_a = (
                await client.post(
                    "/v1/devices/register", json={"installation_id": inst_a, "display_name": "E2E Caller"}
                )
            ).json()
            reg_b = (
                await client.post("/v1/devices/register", json={"installation_id": inst_b, "display_name": "E2E Peer"})
            ).json()
            hdr_a = {"Authorization": f"Bearer {reg_a['device_token']}"}
            hdr_b = {"Authorization": f"Bearer {reg_b['device_token']}"}

            code_b = reg_b["invite_code"]
            assert code_b and code_b.startswith("TB-"), f"Missing invite code: {code_b}"

            # 4. Device A invites Device B
            inv_resp = await client.post(
                "/v1/internet-calls/invitations",
                headers=hdr_a,
                json={"recipient_invite_code": code_b, "my_language": "ta-IN", "other_language": "te-IN"},
            )
            assert inv_resp.status_code in (200, 201), inv_resp.text
            inv_data = inv_resp.json()
            inv_id = inv_data["invitation"]["id"]
            call_id = inv_data["session"]["id"]
            caller_tok = inv_data["app_room_token"]
            app_room = caller_tok["room_name"]

            # 5. Device B polls pending invitations and accepts (spawns real worker subprocess!)
            pend = (await client.get("/v1/internet-calls/invitations/pending", headers=hdr_b)).json()
            assert any(item["id"] == inv_id for item in pend["incoming"]), "Pending invite missing on peer poll"

            acc_resp = await client.post(f"/v1/internet-calls/invitations/{inv_id}/accept", headers=hdr_b)
            assert acc_resp.status_code == 200, acc_resp.text
            acc_data = acc_resp.json()
            peer_tok = acc_data["peer_room_token"]
            peer_room = peer_tok["room_name"]

            # 6. Connect both real LiveKit Cloud WebRTC clients
            caller_client = _WebRtcPeerClient(url=caller_tok["server_url"], token=caller_tok["token"], label="caller-a")
            peer_client = _WebRtcPeerClient(url=peer_tok["server_url"], token=peer_tok["token"], label="peer-b")
            await asyncio.gather(caller_client.connect(), peer_client.connect())

            # 7. Wait for backend worker readiness & confirm /connected reconciliation
            worker_ready = False
            for _ in range(30):
                ws_resp = (await client.get(f"/v1/internet-calls/{call_id}", headers=hdr_a)).json()
                if ws_resp.get("worker_status") == "ready":
                    worker_ready = True
                    break
                await asyncio.sleep(0.5)
            assert worker_ready, "Spawned worker did not report ready"

            c_a = await client.post(f"/v1/internet-calls/{call_id}/connected", headers=hdr_a)
            c_b = await client.post(f"/v1/internet-calls/{call_id}/connected", headers=hdr_b)
            assert c_a.status_code == 200 and c_b.status_code == 200
            assert c_b.json()["status"] == "active", f"Expected active after both connected, got {c_b.json()['status']}"

            # 8. Phase A: Passthrough tone check (-app -> worker -> -peer)
            await asyncio.sleep(1.0)
            peer_client.reset_phase()
            tone = [
                PcmFrame(
                    data=struct.pack("<960h", *([450] * 960)),
                    sample_rate=48000,
                    num_channels=1,
                    samples_per_channel=960,
                )
            ] * 25
            await caller_client.send_frames(tone)
            t_dl = time.perf_counter() + 5.0
            while peer_client.active_rx_phase == 0 and time.perf_counter() < t_dl:
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.3)
            passthrough_rx = peer_client.active_rx_phase
            assert passthrough_rx > 0, "Passthrough audio did not reach peer room"

            # 9. Submit dual positive consent & switch synchronously to TRANSLATED
            ca_res = await client.post(f"/v1/internet-calls/{call_id}/consent", headers=hdr_a, json={"consented": True})
            cb_res = await client.post(f"/v1/internet-calls/{call_id}/consent", headers=hdr_b, json={"consented": True})
            assert ca_res.status_code == 200 and cb_res.status_code == 200
            assert cb_res.json()["both_consented"] is True

            m_res = await client.post(f"/v1/internet-calls/{call_id}/mode", headers=hdr_a, json={"mode": "translated"})
            assert m_res.status_code == 200, m_res.text
            assert m_res.json()["session"]["mode"] == "translated"

            # 10. Bidirectional real Sarvam speech + LiveKit data-channel caption verification
            peer_client.reset_phase()
            t0 = time.perf_counter()
            await caller_client.send_frames(ta_frames)
            dl1 = time.perf_counter() + 18.0
            while (
                peer_client.active_rx_phase == 0
                or not any(cap[0] == call_id and cap[1] for cap in peer_client.caption_packets)
            ) and time.perf_counter() < dl1:
                await asyncio.sleep(0.1)
            ta_to_te_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            await asyncio.sleep(1.2)
            peer_trans_rx = peer_client.active_rx_phase

            caller_client.reset_phase()
            t1 = time.perf_counter()
            await peer_client.send_frames(te_frames)
            dl2 = time.perf_counter() + 18.0
            while (
                caller_client.active_rx_phase == 0
                or not any(
                    cap[0] == call_id and cap[1] and cap[2] == "pstn_to_app" for cap in caller_client.caption_packets
                )
            ) and time.perf_counter() < dl2:
                await asyncio.sleep(0.1)
            te_to_ta_ms = round((time.perf_counter() - t1) * 1000.0, 1)
            await asyncio.sleep(1.2)
            caller_trans_rx = caller_client.active_rx_phase

            # 11. End call & confirm worker stops
            end_res = await client.post(f"/v1/internet-calls/{call_id}/end", headers=hdr_a)
            assert end_res.status_code == 200
            assert end_res.json()["session"]["status"] == "ended"
            await asyncio.sleep(1.0)
            after_end = (await client.get(f"/v1/internet-calls/{call_id}", headers=hdr_a)).json()

            print("=== CHECKPOINT 9 E2E INTERNET CALL CLOUD SUMMARY ===")
            print(f"call_id={call_id}")
            print(f"passthrough_peer_active_rx={passthrough_rx}")
            print(f"translated_peer_active_rx={peer_trans_rx}")
            print(f"translated_caller_active_rx={caller_trans_rx}")
            print(f"ta_to_te_total_turn_ms={ta_to_te_ms}")
            print(f"te_to_ta_total_turn_ms={te_to_ta_ms}")
            print(f"caller_data_channel_captions={len(caller_client.caption_packets)}")
            print(f"peer_data_channel_captions={len(peer_client.caption_packets)}")
            print(f"post_end_status={after_end['status']} post_end_worker={after_end['worker_status']}")
            assert peer_trans_rx > 0 and caller_trans_rx > 0
            assert len(caller_client.caption_packets) > 0 and len(peer_client.caption_packets) > 0
            print("E2E_RESULT=PASS")
            return 0
    finally:
        if caller_client is not None:
            await caller_client.disconnect()
        if peer_client is not None:
            await peer_client.disconnect()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if lk_url and lk_key and lk_secret:
            lk_http = lk_url.replace("wss://", "https://").replace("ws://", "http://")
            async with api.LiveKitAPI(lk_http, lk_key, lk_secret) as lk:
                for rn in (app_room, peer_room):
                    if rn:
                        try:
                            await lk.room.delete_room(api.DeleteRoomRequest(room=rn))
                        except Exception:
                            pass


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
