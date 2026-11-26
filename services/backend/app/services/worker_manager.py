"""
Backend-controlled interpreter worker lifecycle coordinator.
Tracks per-session worker startup, health, and teardown across both
Mode A ('internet': -app <-> -peer) and Mode B ('regular_number': -app <-> -pstn).
"""

from __future__ import annotations

import logging
import subprocess
import sys
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from app.core.config import Settings

logger = logging.getLogger("talkbridge.worker_manager")

CallTypeLiteral = Literal["internet", "regular_number"]
WorkerStatusLiteral = Literal["idle", "starting", "ready", "failed", "stopped"]


@dataclass
class ManagedWorkerRecord:
    """Authoritative runtime tracking for a single CallSession's interpreter worker."""

    call_id: uuid.UUID
    call_type: CallTypeLiteral
    app_room_name: str
    other_room_name: str
    status: WorkerStatusLiteral = "idle"
    failure_reason: str | None = None
    process: subprocess.Popen[bytes] | None = field(default=None, repr=False)


class WorkerCoordinator(ABC):
    """Testable abstraction for starting, checking readiness, and stopping isolated workers."""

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
    ) -> WorkerStatusLiteral:
        """Starts or queues an isolated two-room interpreter worker for a call session."""

    @abstractmethod
    def get_worker_status(self, call_id: uuid.UUID) -> WorkerStatusLiteral:
        """Returns the current authoritative worker status."""

    @abstractmethod
    def mark_worker_ready(self, call_id: uuid.UUID) -> None:
        """Authoritatively marks a worker as ready to process audio."""

    @abstractmethod
    def mark_worker_failed(self, call_id: uuid.UUID, reason: str) -> None:
        """Marks a worker as failed so translated mode fails closed."""

    @abstractmethod
    async def stop_worker(self, call_id: uuid.UUID) -> None:
        """Stops and cleans up any running worker resources for the terminated session."""


class InProcessWorkerCoordinator(WorkerCoordinator):
    """
    Production backend coordinator tracking per-call worker state and optionally
    launching `services/worker/app/main.py` when runtime LiveKit & Sarvam credentials exist.
    """

    def __init__(self, *, spawn_subprocess: bool = False) -> None:
        self._records: dict[str, ManagedWorkerRecord] = {}
        self._spawn_subprocess = spawn_subprocess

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
    ) -> WorkerStatusLiteral:
        key = str(call_id)
        existing = self._records.get(key)
        if existing and existing.status in ("starting", "ready"):
            return existing.status

        proc: subprocess.Popen[bytes] | None = None
        initial_status: WorkerStatusLiteral = "starting"

        if self._spawn_subprocess and settings.LIVEKIT_URL and settings.LIVEKIT_API_KEY and settings.LIVEKIT_API_SECRET:
            worker_dir = Path(__file__).resolve().parents[3] / "worker"
            venv_python = worker_dir / ".venv" / "Scripts" / "python.exe"
            if not venv_python.exists():
                venv_python = Path(sys.executable)
            cmd = [
                str(venv_python),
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
            ]
            if other_identity:
                cmd.extend(["--peer-identity" if call_type == "internet" else "--sip-identity", other_identity])
            try:
                proc = subprocess.Popen(cmd, cwd=str(worker_dir))
                logger.info("Spawned interpreter worker pid=%s call_id=%s call_type=%s", proc.pid, call_id, call_type)
            except Exception as exc:
                logger.warning("Failed to spawn worker subprocess call_id=%s: %s", call_id, type(exc).__name__)
                initial_status = "failed"

        self._records[key] = ManagedWorkerRecord(
            call_id=call_id,
            call_type=call_type,
            app_room_name=app_room_name,
            other_room_name=other_room_name,
            status=initial_status,
            process=proc,
        )
        return initial_status

    def get_worker_status(self, call_id: uuid.UUID) -> WorkerStatusLiteral:
        rec = self._records.get(str(call_id))
        if rec is None:
            return "idle"
        if rec.process is not None and rec.process.poll() is not None and rec.status not in ("stopped", "failed"):
            rec.status = "failed"
            rec.failure_reason = f"worker_exited_{rec.process.returncode}"
        return rec.status

    def mark_worker_ready(self, call_id: uuid.UUID) -> None:
        key = str(call_id)
        if key in self._records:
            self._records[key].status = "ready"
            self._records[key].failure_reason = None

    def mark_worker_failed(self, call_id: uuid.UUID, reason: str) -> None:
        key = str(call_id)
        if key in self._records:
            self._records[key].status = "failed"
            self._records[key].failure_reason = reason

    async def stop_worker(self, call_id: uuid.UUID) -> None:
        key = str(call_id)
        rec = self._records.get(key)
        if rec is None:
            return
        if rec.process is not None and rec.process.poll() is None:
            rec.process.terminate()
            try:
                rec.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                rec.process.kill()
        rec.status = "stopped"

    def clear(self) -> None:
        self._records.clear()


class FakeWorkerCoordinator(WorkerCoordinator):
    """Deterministic in-memory WorkerCoordinator for unit testing lifecycle & fail-closed checks."""

    def __init__(self, *, auto_ready: bool = True, fail_start: bool = False) -> None:
        self.auto_ready = auto_ready
        self.fail_start = fail_start
        self.records: dict[str, ManagedWorkerRecord] = {}
        self.started_calls: list[uuid.UUID] = []
        self.stopped_calls: list[uuid.UUID] = []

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
    ) -> WorkerStatusLiteral:
        self.started_calls.append(call_id)
        status: WorkerStatusLiteral = "failed" if self.fail_start else ("ready" if self.auto_ready else "starting")
        self.records[str(call_id)] = ManagedWorkerRecord(
            call_id=call_id,
            call_type=call_type,
            app_room_name=app_room_name,
            other_room_name=other_room_name,
            status=status,
        )
        return status

    def get_worker_status(self, call_id: uuid.UUID) -> WorkerStatusLiteral:
        rec = self._records_lookup(call_id)
        return rec.status if rec else "idle"

    def _records_lookup(self, call_id: uuid.UUID) -> ManagedWorkerRecord | None:
        return self.records.get(str(call_id))

    def mark_worker_ready(self, call_id: uuid.UUID) -> None:
        rec = self.records.get(str(call_id))
        if rec:
            rec.status = "ready"

    def mark_worker_failed(self, call_id: uuid.UUID, reason: str) -> None:
        rec = self.records.get(str(call_id))
        if rec:
            rec.status = "failed"
            rec.failure_reason = reason

    async def stop_worker(self, call_id: uuid.UUID) -> None:
        self.stopped_calls.append(call_id)
        rec = self.records.get(str(call_id))
        if rec:
            rec.status = "stopped"


# Default module-level coordinator singleton (dependency-overridable in tests)
_default_worker_coordinator = InProcessWorkerCoordinator(spawn_subprocess=False)


def get_default_worker_coordinator() -> WorkerCoordinator:
    return _default_worker_coordinator
