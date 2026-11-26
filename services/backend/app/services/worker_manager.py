"""
Backend-controlled interpreter worker lifecycle coordinator.
Spawns, supervises, monitors heartbeats, dispatches authenticated mode commands,
and terminates per-call Python worker processes across both
Mode A ('internet': -app <-> -peer) and Mode B ('regular_number': -app <-> -pstn).

Note on single-host prototype scope:
- Local subprocess supervision assumes backend and worker run on the same host
  and communicate over authenticated 127.0.0.1 loopback control URLs.
- For multi-instance horizontal backend scaling, replace LocalSubprocessRunner
  with an external worker orchestrator (e.g., LiveKit Cloud Agents / Kubernetes).
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx

from app.core.config import Settings
from app.core.security import create_worker_session_token, get_worker_secret

logger = logging.getLogger("talkbridge.worker_manager")

CallTypeLiteral = Literal["internet", "regular_number"]
WorkerStatusLiteral = Literal["idle", "starting", "ready", "failed", "stopped"]
TranslationModeLiteral = Literal["passthrough", "translated"]

DEFAULT_HEARTBEAT_STALE_SECONDS = 15.0


@dataclass
class ManagedWorkerRecord:
    """Authoritative runtime supervision metadata for one CallSession's worker."""

    call_id: uuid.UUID
    call_type: CallTypeLiteral
    app_room_name: str
    other_room_name: str
    worker_token: str = field(default="", repr=False)
    status: WorkerStatusLiteral = "idle"
    active_audio_mode: str = "passthrough"
    translation_ready: bool = False
    control_url: str | None = None
    pid: int | None = None
    command_seq: int = 0
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_heartbeat_at: datetime | None = None
    failure_reason: str | None = None
    process: subprocess.Popen[bytes] | None = field(default=None, repr=False)
    ready_event: asyncio.Event = field(default_factory=asyncio.Event, repr=False)


@dataclass(frozen=True)
class ModeSyncResult:
    """Authoritative acknowledgement returned after backend <-> worker mode sync."""

    ok: bool
    active_mode: str
    worker_state: str
    reason: str | None = None


class WorkerCoordinator(ABC):
    """Testable abstraction for starting, supervising, synchronizing mode, and stopping workers."""

    @abstractmethod
    async def start_worker(
        self,
        *,
        call_id: uuid.UUID,
        call_type: CallTypeLiteral,
        app_room_name: str,
        other_room_name: str,
        my_language: str,
        other_language: str,
        caller_identity: str,
        other_identity: str | None,
        settings: Settings,
        wait_for_ready: bool = False,
    ) -> WorkerStatusLiteral:
        """Starts or deduplicates an isolated two-room worker for a call session."""

    @abstractmethod
    def get_worker_status(self, call_id: uuid.UUID) -> WorkerStatusLiteral:
        """Returns live health-checked worker status (detects exited subprocesses)."""

    @abstractmethod
    def get_worker_record(self, call_id: uuid.UUID) -> ManagedWorkerRecord | None:
        """Returns runtime supervision record if tracked."""

    @abstractmethod
    def mark_worker_ready(
        self,
        call_id: uuid.UUID,
        *,
        control_url: str | None = None,
        pid: int | None = None,
        audio_mode: str | None = None,
        translation_ready: bool = True,
    ) -> None:
        """Authoritatively records runtime worker readiness & control endpoint."""

    @abstractmethod
    def mark_worker_failed(self, call_id: uuid.UUID, reason: str) -> None:
        """Marks worker failed so translated mode fails closed cleanly."""

    @abstractmethod
    async def request_mode_change(
        self,
        *,
        call_id: uuid.UUID,
        target_mode: TranslationModeLiteral,
        consent_confirmed: bool,
        request_id: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> ModeSyncResult:
        """Sends authenticated control command to running worker and awaits positive ack."""

    @abstractmethod
    async def stop_worker(self, call_id: uuid.UUID) -> None:
        """Stops running worker cleanly via control channel + process termination."""

    async def stop_all(self) -> None:
        """Stops all supervised workers during server shutdown."""
        return None


def resolve_worker_python(worker_dir: Path) -> Path:
    """Resolves cross-platform Python interpreter inside services/worker virtualenv."""
    candidates = [
        worker_dir / ".venv" / "Scripts" / "python.exe",
        worker_dir / ".venv" / "bin" / "python",
        Path(sys.executable),
    ]
    for c in candidates:
        if c.exists():
            return c
    return Path(sys.executable)


class InProcessWorkerCoordinator(WorkerCoordinator):
    """
    Production backend coordinator that actually spawns and supervises per-call
    `services/worker` subprocesses, monitors heartbeats/exit codes, dispatches
    authenticated mode commands over loopback HTTP, and reaps dead/orphan workers.
    """

    def __init__(
        self,
        *,
        spawn_subprocess: bool = True,
        backend_url: str | None = None,
        command_builder: Callable[..., list[str]] | None = None,
    ) -> None:
        self._records: dict[str, ManagedWorkerRecord] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._spawn_subprocess = spawn_subprocess
        self._backend_url_override = backend_url
        self._command_builder = command_builder

    def _lock_for(self, call_id: uuid.UUID) -> asyncio.Lock:
        key = str(call_id)
        if key not in self._locks:
            self._locks[key] = asyncio.Lock()
        return self._locks[key]

    def _effective_backend_url(self, settings: Settings) -> str:
        if self._backend_url_override:
            return self._backend_url_override.rstrip("/")
        if settings.APP_BASE_URL:
            return settings.APP_BASE_URL.rstrip("/")
        host = "127.0.0.1" if settings.HOST in ("0.0.0.0", "::", "") else settings.HOST
        return f"http://{host}:{settings.PORT}"

    def _default_command(
        self,
        *,
        worker_dir: Path,
        python_exe: Path,
        call_id: uuid.UUID,
        call_type: CallTypeLiteral,
        my_language: str,
        other_language: str,
        caller_identity: str,
        other_identity: str | None,
        backend_url: str,
    ) -> list[str]:
        cmd = [
            str(python_exe),
            "-m",
            "app.main",
            "--session-id",
            str(call_id),
            "--device-id",
            caller_identity,
            "--call-type",
            call_type,
            "--my-language",
            my_language,
            "--other-language",
            other_language,
            "--backend-url",
            backend_url,
            "--control-port",
            "0",
        ]
        if other_identity:
            cmd.extend(["--peer-identity" if call_type == "internet" else "--sip-identity", other_identity])
        return cmd

    async def start_worker(
        self,
        *,
        call_id: uuid.UUID,
        call_type: CallTypeLiteral,
        app_room_name: str,
        other_room_name: str,
        my_language: str,
        other_language: str,
        caller_identity: str,
        other_identity: str | None,
        settings: Settings,
        wait_for_ready: bool = False,
    ) -> WorkerStatusLiteral:
        lock = self._lock_for(call_id)
        async with lock:
            self.cleanup_orphans(max_age_seconds=float(settings.CALL_MAX_DURATION_SECONDS + 120))
            key = str(call_id)
            existing = self._records.get(key)
            if existing is not None:
                live_status = self.get_worker_status(call_id)
                if live_status in ("starting", "ready"):
                    if wait_for_ready and live_status == "starting":
                        return await self.wait_until_ready(call_id, settings.WORKER_STARTUP_TIMEOUT_SECONDS)
                    return live_status

            worker_secret = get_worker_secret(settings)
            session_worker_token = create_worker_session_token(call_id, worker_secret)

            rec = ManagedWorkerRecord(
                call_id=call_id,
                call_type=call_type,
                app_room_name=app_room_name,
                other_room_name=other_room_name,
                worker_token=session_worker_token,
                status="starting",
                started_at=datetime.now(UTC),
            )
            self._records[key] = rec

            should_spawn = (
                self._spawn_subprocess
                and settings.ENABLE_LOCAL_WORKER_SPAWN
                and (
                    self._command_builder is not None
                    or bool(settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET)
                )
            )
            if should_spawn:
                configured_dir = os.environ.get("WORKER_SERVICE_DIR", "").strip()
                worker_dir = Path(configured_dir) if configured_dir else Path(__file__).resolve().parents[3] / "worker"
                python_exe = resolve_worker_python(worker_dir)
                backend_url = self._effective_backend_url(settings)
                if self._command_builder is not None:
                    cmd = self._command_builder(
                        call_id=call_id,
                        call_type=call_type,
                        my_language=my_language,
                        other_language=other_language,
                        caller_identity=caller_identity,
                        other_identity=other_identity,
                        backend_url=backend_url,
                    )
                else:
                    cmd = self._default_command(
                        worker_dir=worker_dir,
                        python_exe=python_exe,
                        call_id=call_id,
                        call_type=call_type,
                        my_language=my_language,
                        other_language=other_language,
                        caller_identity=caller_identity,
                        other_identity=other_identity,
                        backend_url=backend_url,
                    )

                env = os.environ.copy()
                env["TALKBRIDGE_WORKER_TOKEN"] = session_worker_token
                try:
                    proc = subprocess.Popen(cmd, cwd=str(worker_dir), env=env)
                    rec.process = proc
                    rec.pid = proc.pid
                    logger.info(
                        "Launched worker subprocess pid=%s call_id=%s call_type=%s",
                        proc.pid,
                        call_id,
                        call_type,
                    )
                except Exception as exc:
                    logger.warning("Failed to spawn worker call_id=%s: %s", call_id, type(exc).__name__)
                    rec.status = "failed"
                    rec.failure_reason = f"spawn_failed:{type(exc).__name__}"
                    return rec.status

            if wait_for_ready and rec.status == "starting":
                return await self.wait_until_ready(call_id, settings.WORKER_STARTUP_TIMEOUT_SECONDS)
            return rec.status

    async def wait_until_ready(self, call_id: uuid.UUID, timeout_seconds: float) -> WorkerStatusLiteral:
        rec = self._records.get(str(call_id))
        if rec is None:
            return "idle"
        deadline = asyncio.get_running_loop().time() + timeout_seconds
        while asyncio.get_running_loop().time() < deadline:
            status = self.get_worker_status(call_id)
            if status in ("ready", "failed", "stopped"):
                return status
            remaining = min(0.15, max(0.01, deadline - asyncio.get_running_loop().time()))
            try:
                await asyncio.wait_for(rec.ready_event.wait(), timeout=remaining)
            except TimeoutError:
                pass
        if rec.status == "starting":
            rec.status = "failed"
            rec.failure_reason = "worker_startup_timeout"
            await self.stop_worker(call_id)
        return rec.status

    def get_worker_status(self, call_id: uuid.UUID) -> WorkerStatusLiteral:
        rec = self._records.get(str(call_id))
        if rec is None:
            return "idle"
        if rec.process is not None:
            rc = rec.process.poll()
            if rc is not None and rec.status not in ("stopped", "failed"):
                rec.status = "failed"
                rec.failure_reason = f"worker_exited_{rc}"
                rec.ready_event.set()
        if (
            rec.status == "ready"
            and rec.last_heartbeat_at is not None
            and (datetime.now(UTC) - rec.last_heartbeat_at).total_seconds() > DEFAULT_HEARTBEAT_STALE_SECONDS
            and rec.process is not None
            and rec.process.poll() is not None
        ):
            rec.status = "failed"
            rec.failure_reason = "worker_heartbeat_stale"
        return rec.status

    def get_worker_record(self, call_id: uuid.UUID) -> ManagedWorkerRecord | None:
        self.get_worker_status(call_id)
        return self._records.get(str(call_id))

    def mark_worker_ready(
        self,
        call_id: uuid.UUID,
        *,
        control_url: str | None = None,
        pid: int | None = None,
        audio_mode: str | None = None,
        translation_ready: bool = True,
    ) -> None:
        key = str(call_id)
        rec = self._records.get(key)
        if rec is None:
            rec = ManagedWorkerRecord(
                call_id=call_id,
                call_type="internet",
                app_room_name=f"tb-call-{call_id}-app",
                other_room_name=f"tb-call-{call_id}-peer",
                status="ready",
            )
            self._records[key] = rec
        rec.status = "ready"
        rec.failure_reason = None
        rec.last_heartbeat_at = datetime.now(UTC)
        rec.translation_ready = translation_ready
        if control_url:
            rec.control_url = control_url
        if pid is not None:
            rec.pid = pid
        if audio_mode:
            rec.active_audio_mode = audio_mode
        rec.ready_event.set()

    def mark_worker_failed(self, call_id: uuid.UUID, reason: str) -> None:
        key = str(call_id)
        rec = self._records.get(key)
        if rec is not None:
            rec.status = "failed"
            rec.failure_reason = reason
            rec.active_audio_mode = "stopped"
            rec.ready_event.set()

    async def request_mode_change(
        self,
        *,
        call_id: uuid.UUID,
        target_mode: TranslationModeLiteral,
        consent_confirmed: bool,
        request_id: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> ModeSyncResult:
        rec = self.get_worker_record(call_id)
        if rec is None or rec.status != "ready":
            return ModeSyncResult(
                ok=False,
                active_mode="passthrough",
                worker_state=rec.status if rec else "idle",
                reason="worker_not_ready",
            )
        if not rec.control_url:
            return ModeSyncResult(
                ok=False,
                active_mode=rec.active_audio_mode,
                worker_state="missing_control_channel",
                reason="worker_control_channel_unavailable",
            )

        rec.command_seq += 1
        cmd_id = request_id or uuid.uuid4().hex
        payload = {
            "mode": target_mode,
            "consent_confirmed": consent_confirmed,
            "request_id": cmd_id,
            "seq": rec.command_seq,
        }
        headers = {"Authorization": f"Bearer {rec.worker_token}"} if rec.worker_token else {}
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(f"{rec.control_url}/control/mode", json=payload, headers=headers)
            body = resp.json() if resp.content else {}
            if resp.status_code == 200 and body.get("ok") is True:
                confirmed_mode = str(body.get("mode", target_mode))
                rec.active_audio_mode = confirmed_mode
                rec.last_heartbeat_at = datetime.now(UTC)
                return ModeSyncResult(
                    ok=True,
                    active_mode=confirmed_mode,
                    worker_state=str(body.get("worker_state", "ready")),
                )
            reason = str(body.get("reason") or f"worker_rejected_{resp.status_code}")
            if target_mode == "translated":
                rec.active_audio_mode = "stopped"
                rec.status = "failed"
                rec.failure_reason = reason
            return ModeSyncResult(
                ok=False,
                active_mode=str(body.get("mode", rec.active_audio_mode)),
                worker_state=str(body.get("worker_state", rec.status)),
                reason=reason,
            )
        except Exception as exc:
            logger.warning("Worker mode sync failed call_id=%s err=%s", call_id, type(exc).__name__)
            rec.status = "failed"
            rec.failure_reason = f"mode_sync_error:{type(exc).__name__}"
            return ModeSyncResult(
                ok=False,
                active_mode="stopped",
                worker_state="failed",
                reason=rec.failure_reason,
            )

    def cleanup_orphans(self, *, max_age_seconds: float = 900.0) -> int:
        """Terminates lingering subprocesses exceeding call duration or already exited."""
        now = datetime.now(UTC)
        cleaned = 0
        for rec in list(self._records.values()):
            if rec.process is None:
                continue
            rc = rec.process.poll()
            if rc is not None:
                if rec.status not in ("stopped", "failed"):
                    rec.status = "failed"
                    rec.failure_reason = f"worker_exited_{rc}"
                continue
            age = (now - rec.started_at).total_seconds()
            if age > max_age_seconds or rec.status == "stopped":
                try:
                    rec.process.terminate()
                    rec.process.wait(timeout=2)
                except Exception:
                    rec.process.kill()
                rec.status = "stopped"
                cleaned += 1
        return cleaned

    async def stop_worker(self, call_id: uuid.UUID) -> None:
        rec = self._records.get(str(call_id))
        if rec is None:
            return
        if rec.control_url and rec.worker_token and rec.status != "stopped":
            try:
                async with httpx.AsyncClient(timeout=2.0) as client:
                    await client.post(
                        f"{rec.control_url}/control/stop",
                        headers={"Authorization": f"Bearer {rec.worker_token}"},
                    )
            except Exception:
                pass
        if rec.process is not None and rec.process.poll() is None:
            rec.process.terminate()
            try:
                rec.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                rec.process.kill()
        rec.status = "stopped"
        rec.active_audio_mode = "stopped"
        rec.ready_event.set()

    async def stop_all(self) -> None:
        for key in list(self._records.keys()):
            await self.stop_worker(uuid.UUID(key))

    def clear(self) -> None:
        for rec in self._records.values():
            if rec.process is not None and rec.process.poll() is None:
                rec.process.kill()
        self._records.clear()
        self._locks.clear()


class FakeWorkerCoordinator(WorkerCoordinator):
    """Deterministic in-memory WorkerCoordinator simulating real worker ack & fail-closed checks."""

    def __init__(
        self,
        *,
        auto_ready: bool = True,
        fail_start: bool = False,
        fail_mode_sync: bool = False,
        fail_mode_reason: str = "translation_pipeline_unavailable",
    ) -> None:
        self.auto_ready = auto_ready
        self.fail_start = fail_start
        self.fail_mode_sync = fail_mode_sync
        self.fail_mode_reason = fail_mode_reason
        self.records: dict[str, ManagedWorkerRecord] = {}
        self.started_calls: list[uuid.UUID] = []
        self.stopped_calls: list[uuid.UUID] = []
        self.mode_commands: list[tuple[uuid.UUID, str, bool]] = []
        self.seen_request_ids: set[str] = set()

    async def start_worker(
        self,
        *,
        call_id: uuid.UUID,
        call_type: CallTypeLiteral,
        app_room_name: str,
        other_room_name: str,
        my_language: str,
        other_language: str,
        caller_identity: str,
        other_identity: str | None,
        settings: Settings,
        wait_for_ready: bool = False,
    ) -> WorkerStatusLiteral:
        if call_id not in self.started_calls:
            self.started_calls.append(call_id)
        status: WorkerStatusLiteral = "failed" if self.fail_start else ("ready" if self.auto_ready else "starting")
        self.records[str(call_id)] = ManagedWorkerRecord(
            call_id=call_id,
            call_type=call_type,
            app_room_name=app_room_name,
            other_room_name=other_room_name,
            worker_token=create_worker_session_token(call_id, get_worker_secret(settings)),
            status=status,
            translation_ready=(not self.fail_start and self.auto_ready),
        )
        return status

    def get_worker_status(self, call_id: uuid.UUID) -> WorkerStatusLiteral:
        rec = self.records.get(str(call_id))
        return rec.status if rec else "idle"

    def get_worker_record(self, call_id: uuid.UUID) -> ManagedWorkerRecord | None:
        return self.records.get(str(call_id))

    def mark_worker_ready(
        self,
        call_id: uuid.UUID,
        *,
        control_url: str | None = None,
        pid: int | None = None,
        audio_mode: str | None = None,
        translation_ready: bool = True,
    ) -> None:
        key = str(call_id)
        rec = self.records.get(key)
        if rec is None:
            rec = ManagedWorkerRecord(
                call_id=call_id,
                call_type="regular_number",
                app_room_name=f"tb-call-{call_id}-app",
                other_room_name=f"tb-call-{call_id}-pstn",
                status="ready",
            )
            self.records[key] = rec
        rec.status = "ready"
        rec.translation_ready = translation_ready
        if control_url:
            rec.control_url = control_url
        if pid is not None:
            rec.pid = pid
        if audio_mode:
            rec.active_audio_mode = audio_mode

    def mark_worker_failed(self, call_id: uuid.UUID, reason: str) -> None:
        rec = self.records.get(str(call_id))
        if rec:
            rec.status = "failed"
            rec.failure_reason = reason

    async def request_mode_change(
        self,
        *,
        call_id: uuid.UUID,
        target_mode: TranslationModeLiteral,
        consent_confirmed: bool,
        request_id: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> ModeSyncResult:
        if request_id:
            if request_id in self.seen_request_ids:
                rec = self.records.get(str(call_id))
                return ModeSyncResult(
                    ok=True,
                    active_mode=rec.active_audio_mode if rec else "passthrough",
                    worker_state=rec.status if rec else "idle",
                    reason="duplicate_idempotent",
                )
            self.seen_request_ids.add(request_id)

        rec = self.records.get(str(call_id))
        if rec is None or rec.status != "ready":
            return ModeSyncResult(
                ok=False,
                active_mode="passthrough",
                worker_state=rec.status if rec else "idle",
                reason="worker_not_ready",
            )
        self.mode_commands.append((call_id, target_mode, consent_confirmed))
        if self.fail_mode_sync and target_mode == "translated":
            rec.active_audio_mode = "stopped"
            rec.status = "failed"
            return ModeSyncResult(
                ok=False,
                active_mode="stopped",
                worker_state="translation_unavailable_fail_closed",
                reason=self.fail_mode_reason,
            )
        if target_mode == "translated" and not consent_confirmed:
            return ModeSyncResult(
                ok=False,
                active_mode="passthrough",
                worker_state="translation_unavailable_fail_closed",
                reason="consent_required",
            )
        rec.active_audio_mode = target_mode
        return ModeSyncResult(
            ok=True,
            active_mode=target_mode,
            worker_state=f"ready_{target_mode}",
        )

    async def stop_worker(self, call_id: uuid.UUID) -> None:
        if call_id not in self.stopped_calls:
            self.stopped_calls.append(call_id)
        rec = self.records.get(str(call_id))
        if rec:
            rec.status = "stopped"
            rec.active_audio_mode = "stopped"


# Default module-level coordinator: genuinely spawns & supervises local worker subprocesses!
_default_worker_coordinator = InProcessWorkerCoordinator(spawn_subprocess=True)


def get_default_worker_coordinator() -> WorkerCoordinator:
    return _default_worker_coordinator


def get_worker_coordinator() -> WorkerCoordinator:
    """FastAPI dependency returning active WorkerCoordinator (overridable in tests)."""
    return get_default_worker_coordinator()
