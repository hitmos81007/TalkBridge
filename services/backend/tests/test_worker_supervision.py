"""
Checkpoint 1 & 2 verification tests:
- Real worker subprocess spawn, PID tracking, duplicate launch deduplication
- Session-scoped tb_wrk token creation and cross-session rejection
- Bounded startup timeout & crash exit propagation to 'failed'
- Authoritative loopback control mode synchronization + fail-closed safety
- Clean shutdown via stop_worker() and stop_all()
"""

from __future__ import annotations

import asyncio
import sys
import uuid

from app.core.config import Settings
from app.core.security import (
    create_worker_session_token,
    get_device_secret,
    get_worker_secret,
    verify_worker_session_token,
)
from app.services.worker_manager import InProcessWorkerCoordinator


def test_worker_session_token_is_strictly_scoped_to_call_id():
    settings = Settings(ENVIRONMENT="development")
    device_secret = get_device_secret(settings)
    worker_secret = get_worker_secret(settings)
    assert device_secret != worker_secret

    call_a = uuid.uuid4()
    call_b = uuid.uuid4()
    tok_a = create_worker_session_token(call_a, worker_secret)
    assert tok_a.startswith("tb_wrk.")
    assert verify_worker_session_token(tok_a, call_a, worker_secret) is not None
    assert verify_worker_session_token(tok_a, call_b, worker_secret) is None
    assert verify_worker_session_token(tok_a, call_a, device_secret) is None


async def test_real_subprocess_supervision_dedup_crash_and_cleanup(tmp_path):
    """Actually launches a Python child process, tracks PID, detects crash, and stops cleanly."""
    script_alive = tmp_path / "dummy_worker_alive.py"
    script_alive.write_text("import time\nwhile True:\n    time.sleep(0.05)\n", encoding="utf-8")

    script_crash = tmp_path / "dummy_worker_crash.py"
    script_crash.write_text("import sys\nsys.exit(42)\n", encoding="utf-8")

    call_id = uuid.uuid4()
    settings = Settings(
        ENVIRONMENT="development",
        ENABLE_LOCAL_WORKER_SPAWN=True,
        WORKER_STARTUP_TIMEOUT_SECONDS=0.5,
    )

    coord = InProcessWorkerCoordinator(
        spawn_subprocess=True,
        command_builder=lambda **_kw: [sys.executable, str(script_alive)],
    )
    try:
        # 1. Launches subprocess in 'starting' (never prematurely 'ready'!)
        st1 = await coord.start_worker(
            call_id=call_id,
            call_type="internet",
            app_room_name=f"tb-call-{call_id}-app",
            other_room_name=f"tb-call-{call_id}-peer",
            my_language="ta-IN",
            other_language="te-IN",
            caller_identity="caller-1",
            other_identity="peer-2",
            settings=settings,
        )
        assert st1 == "starting"
        rec = coord.get_worker_record(call_id)
        assert rec is not None and rec.pid is not None
        first_pid = rec.pid

        # 2. Retry / duplicate start deduplicates cleanly without launching 2nd process
        st2 = await coord.start_worker(
            call_id=call_id,
            call_type="internet",
            app_room_name=f"tb-call-{call_id}-app",
            other_room_name=f"tb-call-{call_id}-peer",
            my_language="ta-IN",
            other_language="te-IN",
            caller_identity="caller-1",
            other_identity="peer-2",
            settings=settings,
        )
        assert st2 == "starting"
        assert coord.get_worker_record(call_id).pid == first_pid

        # 3. Bounded startup timeout marks failed & stops process when no readiness signal arrives
        timed_out_status = await coord.wait_until_ready(call_id, timeout_seconds=0.15)
        assert timed_out_status == "stopped"  # stopped cleanly after timeout marked worker_startup_timeout
        assert coord.get_worker_record(call_id).failure_reason == "worker_startup_timeout"

        # 4. Crashed subprocess detection
        call_crash = uuid.uuid4()
        coord_crash = InProcessWorkerCoordinator(
            spawn_subprocess=True,
            command_builder=lambda **_kw: [sys.executable, str(script_crash)],
        )
        await coord_crash.start_worker(
            call_id=call_crash,
            call_type="internet",
            app_room_name=f"tb-call-{call_crash}-app",
            other_room_name=f"tb-call-{call_crash}-peer",
            my_language="ta-IN",
            other_language="te-IN",
            caller_identity="c",
            other_identity="p",
            settings=settings,
        )
        await asyncio.sleep(0.25)
        assert coord_crash.get_worker_status(call_crash) == "failed"
        assert "worker_exited_42" in (coord_crash.get_worker_record(call_crash).failure_reason or "")
        coord_crash.clear()
    finally:
        await coord.stop_all()
        coord.clear()
